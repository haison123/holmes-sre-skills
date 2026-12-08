#!/usr/bin/env python3
"""Check the RCA records and skills of this repo. CI runs it on every push and pull request (merge request on GitLab).

    python3 scripts/rca_lint.py [--allow-draft]

Records (rca/<YYYY>/<id>.md): front matter in the flat form the Holmes tool reads (holmes-sre-agent
rca/rca_tools.py, parse_front_matter): one "key: value" per line, lists inline as [a, b] with no
comma inside an item, a value holding ": " or " #" in double quotes, nothing nested. Then the required fields, the id
(the file name, unique, dated like started_at in ICT), the times, the category, the status, the sections Holmes prints
(Signals, How to confirm, Often confused with) and anything that looks like a credential.

status: draft fails unless --allow-draft: CREATE RCA opens every merge request as a draft, and the reviewer sets
verified once the record is checked, so only reviewed records reach the default branch and Holmes.

Skills (skills/<name>/SKILL.md): front matter with a description, which Holmes needs to list the skill, a name equal
to the folder, and some content.

Standard library only.
"""
import datetime as dt
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICT = dt.timezone(dt.timedelta(hours=7))
REQUIRED = ("id", "title", "started_at", "ended_at", "cluster", "alert", "services", "symptoms", "keywords",
            "category", "trigger", "root_cause", "status", "slack_thread", "related")
NON_EMPTY = ("id", "title", "started_at", "cluster", "services", "keywords", "category", "trigger", "root_cause")
LISTS = ("services", "symptoms", "keywords", "related")
CLUSTERS = ("prod-core", "prod-web", "prod-support", "prod-data", "ops-hub", "multi")
CATEGORIES = ("noise", "capacity", "rollout", "edge", "node", "kafka", "db", "config", "dependency")
STATUSES = ("draft", "verified")
SECTIONS = ("Signals", "How to confirm", "Often confused with")
ID = re.compile(r"^RCA-(\d{4}-\d{2}-\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*$")
TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})$")
FIELD = re.compile(r"^([a-z_]+):(?: (.*))?$")
MAX_LINES = 90
# Same patterns as holmes-slackbot's redact(): Slack, GitLab, OpenAI-style and AWS keys, JWTs, private keys.
SECRET = re.compile(
    r"\bxox[a-z]-[A-Za-z0-9-]{10,}|\bxapp-\d-[A-Za-z0-9-]{10,}"
    r"|\bgl(?:pat|dt|rt|ptt|cbt|imt|agent|ffct|soat|ft|oas)-[A-Za-z0-9_.\-]{20,}"
    r"|\bsk-[A-Za-z0-9_\-]{20,}|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"
    r"|\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----")


def front_matter(text):
    """(raw values by key, body, problems)."""
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return {}, text, ["the first line must be ---"]
    fields, problems = {}, []
    for i, line in enumerate(lines[1:], 1):
        if line == "---":
            return fields, "\n".join(lines[i + 1:]), problems
        if not line.strip() or line.startswith("#"):
            continue
        m = FIELD.match(line)
        if not m:
            problems.append("line %d: not a flat \"key: value\" line: %s" % (i + 1, line[:80]))
            continue
        key, value = m.group(1), (m.group(2) or "").strip()
        if key in fields:
            problems.append("%s is set twice" % key)
        quoted = len(value) >= 2 and value[0] == value[-1] == '"'
        if not quoted and not value.startswith("[") and (": " in value or " #" in value):
            problems.append("%s: put the value in double quotes (it holds \": \" or \" #\")" % key)
        fields[key] = value
    return fields, "", problems + ["the front matter is not closed by ---"]


def unquote(value):
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value


def items(value):
    if not (value.startswith("[") and value.endswith("]")):
        return None
    inner = value[1:-1].strip()
    return [unquote(v.strip()) for v in inner.split(",")] if inner else []


def parse_time(value):
    value = unquote(value)
    if not TIME.match(value):
        return None
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def check_record(path, ids, allow_draft):
    rel = os.path.relpath(path, ROOT)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    fields, body, problems = front_matter(text)
    for key in REQUIRED:
        if key not in fields:
            problems.append("missing field %s (use null or [] when there is nothing)" % key)
    for key in NON_EMPTY:
        if key in fields and unquote(fields[key]) in ("", "null", "[]", "unknown"):
            problems.append("%s must not be empty" % key)
    for key in LISTS:
        if key in fields:
            values = items(fields[key])
            if values is None:
                problems.append("%s must be an inline list [a, b]" % key)
            elif any(not v for v in values):
                problems.append("%s has an empty item (no comma inside an item)" % key)
    rid = unquote(fields.get("id", ""))
    m = ID.match(rid)
    if not m:
        problems.append("id %r must look like RCA-YYYY-MM-DD-service-short-symptom (lowercase, hyphens)" % rid)
    else:
        if os.path.splitext(os.path.basename(path))[0] != rid:
            problems.append("the file must be named %s.md" % rid)
        if os.path.basename(os.path.dirname(path)) != rid[4:8]:
            problems.append("the file must sit in rca/%s/" % rid[4:8])
        if rid in ids:
            problems.append("id %s is also used by %s" % (rid, ids[rid]))
        ids[rid] = rel
    started = parse_time(fields.get("started_at", ""))
    if not started:
        problems.append("started_at must be ISO with an offset, e.g. 2026-01-15T10:30:00+07:00")
    elif m and started.astimezone(ICT).strftime("%Y-%m-%d") != m.group(1):
        problems.append("the id's date must be started_at's date in ICT (%s)" % started.astimezone(ICT).date())
    ended = fields.get("ended_at", "null")
    if ended not in ("null", ""):
        end = parse_time(ended)
        if not end:
            problems.append("ended_at must be null or ISO with an offset")
        elif started and end < started:
            problems.append("ended_at is before started_at")
    if unquote(fields.get("cluster", "")) not in CLUSTERS:
        problems.append("cluster must be one of %s" % ", ".join(CLUSTERS))
    if unquote(fields.get("category", "")) not in CATEGORIES:
        problems.append("category must be one of %s" % ", ".join(CATEGORIES))
    status = unquote(fields.get("status", ""))
    if status not in STATUSES:
        problems.append("status must be draft or verified")
    elif status == "draft" and not allow_draft:
        problems.append("status is draft: review the record, then set status: verified")
    thread = unquote(fields.get("slack_thread", "null"))
    if thread != "null" and not re.match(r"^https://[a-z0-9.-]*slack\.com/archives/[A-Z0-9]+/p\d{16}", thread):
        problems.append("slack_thread must be a Slack message link or null")
    for name in SECTIONS:
        if not re.search(r"(?m)^##\s+%s\s*$" % re.escape(name), body):
            problems.append("missing section ## %s" % name)
    if len(text.split("\n")) > MAX_LINES:
        problems.append("longer than %d lines: keep a record short enough to read during an incident" % MAX_LINES)
    if SECRET.search(text):
        problems.append("something that looks like a credential")
    return ["%s: %s" % (rel, p) for p in problems]


def check_skill(path):
    rel = os.path.relpath(path, ROOT)
    with open(path, encoding="utf-8") as f:
        fields, body, problems = front_matter(f.read())
    if not unquote(fields.get("description", "")):
        problems.append("the front matter needs a description: Holmes lists the skill by it")
    folder = os.path.basename(os.path.dirname(path))
    if unquote(fields.get("name", folder)) != folder:
        problems.append("name must be the folder name (%s): the skills reference each other by it" % folder)
    if not body.strip():
        problems.append("the skill has no content after the front matter")
    return ["%s: %s" % (rel, p) for p in problems]


def main(argv):
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    allow_draft = "--allow-draft" in argv
    problems, ids = [], {}
    records = sorted(glob.glob(os.path.join(ROOT, "rca", "**", "*.md"), recursive=True))
    for path in records:
        problems += check_record(path, ids, allow_draft)
    skills = sorted(glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md")))
    for path in skills:
        problems += check_skill(path)
    for line in problems:
        print("error: " + line)
    print("%d record(s), %d skill(s), %d problem(s)" % (len(records), len(skills), len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
