# holmes-sre-skills

> **Architecture of the agent (diagrams):** [open the page](https://haison123.github.io/holmes-sre-agent/doc/architecture.html) — how Holmes loads these skills and
> searches these RCA records ([skills in the architecture](https://haison123.github.io/holmes-sre-agent/doc/architecture.html#c-skills)).

Skills and RCA records for a [HolmesGPT](https://github.com/robusta-dev/holmesgpt) SRE agent: the agent's
investigation playbooks and its memory of past incidents. The agent itself (deployment, custom toolsets, Slack bot,
benchmark) lives in **[holmes-sre-agent](https://github.com/haison123/holmes-sre-agent)**.

> This is a sanitised, personal version of a production pilot. The RCA records are modelled on real incidents, but
> their services, hosts, dates, times and figures are illustrative; the mechanism, the signals and the reasoning are
> what they are meant to teach. The environment is generic: prod clusters `prod-core`, `prod-web`,
> `prod-support`, `prod-data`, and `example.com` domains.

## How the agent uses this repository

Holmes keeps nothing between investigations: this repository is the part of it that learns. Holmes pulls it every
five minutes (`skillRepos`), rebuilds its skill catalog on every request and re-reads a skill file each time it loads
it, so **merging to `main` is the release**: no redeploy, no restart.

| Folder | What Holmes does with it |
|---|---|
| `skills/<name>/SKILL.md` | The model sees each skill's `name` and `description` in its catalog and calls `fetch_skill` when a question matches. A skill fixes the order of an investigation and the shape of the answer |
| `rca/<year>/<id>.md` | `rca_search` / `rca_get` (toolset `platform-rca`) read these records. In the first round of an incident the agent searches for a record that looks alike, re-runs its **How to confirm** steps on today's data, and writes the result as one line of the answer |

The precedent line has exactly three outcomes:

```
Precedent: [RCA-2026-09-24-prod-core-node-ram-overcommit-503](link) — matched 3/3 signals (...)   steps pass on today's data
Ruled out: like [RCA-...](link)? No: <the number that failed>                                    looked alike, a step failed
Precedent: no similar RCA (checked 7 RCAs)                                                        nothing alike
```

A precedent never raises confidence on its own: "high" still needs two independent signals from the incident at
hand. `rca_search` hides records that start after T−30 min, so replaying an old incident never shows its own answer.

## Skills

| Skill | Used for | Core of the skill |
|---|---|---|
| [`incident-analysis`](skills/incident-analysis/SKILL.md) | A pasted alert, 5xx, downtime, slowness | Round 1: past RCAs, HTTP errors around the alert, changes in the hour before, the Sentry issue. Round 2: health of at most three workloads and of every node they share. Errors elsewhere within 2 minutes are consequences until compared. Fixed six-part answer |
| [`kafka-consumer-lag`](skills/kafka-consumer-lag/SKILL.md) | Consumer group lag | Demand vs. the group's consume ceiling, the same hour on other days, rollouts at 1-minute steps, CPU contention on the node, partition and uReplicator facts |
| [`kafka-service-flow`](skills/kafka-service-flow/SKILL.md) | "What is the flow of service X?" | Fixed order over the topology tools; a text diagram ≤ 78 columns and a topic / cluster / writer / reader table |
| [`rca-draft`](skills/rca-draft/SKILL.md) | The Slack command `CREATE RCA` | Writes a record from the thread only; human corrections beat the agent's own answer; no new investigation |

Each skill has a `HISTORY.md` next to it: the date, what changed and which run or benchmark showed the need. Holmes
loads only `SKILL.md`, so the history costs no tokens.

## RCA library

| Record | Cluster | What happened |
|---|---|---|
| [`RCA-2026-08-06-prod-core-logs-kong-consumer-ceiling-lag`](rca/2026/RCA-2026-08-06-prod-core-logs-kong-consumer-ceiling-lag.md) | prod-core | Evening demand stayed above a consumer group's fixed per-partition ceiling for hours; a rollout then cut the group's members from 12 to about 6 and lag reached 1.75M. Adding pods would not have helped |
| [`RCA-2026-08-19-prod-web-kong-log-hostpath-diskpressure`](rca/2026/RCA-2026-08-19-prod-web-kong-log-hostpath-diskpressure.md) | prod-web | A Kong access log on a hostPath was never rotated: DiskPressure, then an eviction loop that freed nothing because the file is outside every pod |
| [`RCA-2026-09-03-prod-core-es-hot-heap-breaker-log-lag`](rca/2026/RCA-2026-09-03-prod-core-es-hot-heap-breaker-log-lag.md) | prod-core | Search load from a bulk email campaign pushed Elasticsearch hot-node heap to 97%; the parent circuit breaker rejected bulk writes with 429 and the log-shipping consumer groups lagged |
| [`RCA-2026-09-10-prod-core-replica-replay-stall-orphan-backend`](rca/2026/RCA-2026-09-10-prod-core-replica-replay-stall-orphan-backend.md) | prod-core | An orphan backend stuck in `ClientWrite` blocked WAL replay on a Postgres read replica: lag grew at exactly 1 s/s for 18 minutes and reads went stale |
| [`RCA-2026-09-24-prod-core-node-ram-overcommit-503`](rca/2026/RCA-2026-09-24-prod-core-node-ram-overcommit-503.md) | prod-core | Pods used several times their memory requests, so a node hung; a single-replica portal returned 503 and a single-pod Redis was down ~9 minutes waiting for its EBS volume |
| [`RCA-2026-10-15-prod-core-kafka-connect-info-log-volume`](rca/2026/RCA-2026-10-15-prod-core-kafka-connect-info-log-volume.md) | prod-core | Kafka Connect logged three INFO lines per JDBC write and became half of all container logs |
| [`RCA-2026-10-21-prod-data-eni-detach-pod-dns-blackhole`](rca/2026/RCA-2026-10-21-prod-data-eni-detach-pod-dns-blackhole.md) | prod-data | An ENA kernel panic during an ENI detach left pods with IPs from a deleted ENI; the app logged name-resolution errors that looked like a database outage |

Each one is written so the next investigation is faster: the signals with numbers, confirmation steps that name the
tool, its parameters and the expected result, the hypotheses that were ruled out with the number that ruled them
out, the timeline, the remediation and the traps.

## Writing an RCA

**From Slack:** in the thread of a concluded incident, type `@SRE-Agent CREATE RCA` (optionally followed by a
correction, e.g. `@SRE-Agent CREATE RCA: the trigger was release 2.4.1, not the crawler`; the correction wins over the
thread).
1. Holmes drafts the record from the thread with the `rca-draft` skill; people's corrections in the thread win over
   Holmes's own answer.
2. The bot opens a merge request from branch `rca/slack-<thread>` with `status: draft` and posts the link. The same
   command in the same thread updates that merge request.
3. A reviewer checks it against the data and the thread, fills in anything marked `unknown`, sets
   `status: verified` and merges.
4. About five minutes later, `rca_search` finds it.

**By hand:** copy [`templates/rca.md`](templates/rca.md) to `rca/<year>/<id>.md`, fill it in, run
`python3 scripts/rca_lint.py --allow-draft`, and open a pull request.

A record is flat front matter plus sections:

```yaml
---
id: RCA-YYYY-MM-DD-<cluster>-<short-symptom>    # equals the file name
title: one line, symptom and cause
started_at: 2026-01-15T10:30:00+07:00
ended_at: 2026-01-15T10:42:00+07:00
cluster: prod-core
alert: "the alert or question exactly as people saw it"
services: [service-a, service-b]
symptoms: [index, metric, alert, error code]
keywords: [words a future alert will use, hypotheses that were ruled out]
category: node
trigger: the event that started it, with its time
root_cause: the condition that turned the trigger into an incident
status: verified
slack_thread: null
related: []
---
## Signals
## How to confirm
## Often confused with
## Timeline
## Remediation
## Notes for next time
```

Tips that make the next investigation faster:
- **`keywords` and `symptoms`**: the words the next alert or question will use (alert names, indices, metrics,
  topics, error codes) and the hypotheses that were ruled out. `rca_search` ranks `services`, `keywords` and `alert`
  highest.
- **How to confirm**: each step names the tool, its parameters (with `T` and service names as placeholders) and the
  result that confirms this cause and no other. Two or three independent steps.
- **Often confused with**: every hypothesis that looked plausible, each with the number that rejects it. This is
  what stops the agent from repeating the same wrong turn.

## Changing a skill

1. Edit `skills/<name>/SKILL.md` and add a line to `skills/<name>/HISTORY.md`: the date, what changed and why.
2. Write general rules. Never encode the answer of one benchmark case (its service, time or forbidden claim): that
   case would pass without showing that answers to new alerts got better. Example values stay neutral
   (`2026-01-15 10:30`, `ip-10-0-1-23`).
3. For a large change, replay an incident with a known answer before merging, then re-run the benchmark in
   holmes-sre-agent.
4. A skill that uses a new tool or parameter merges only after that tool is live.
5. A bad merge is undone by reverting it; Holmes is back on the previous version within one pull.

## CI

[`scripts/rca_lint.py`](scripts/rca_lint.py) runs on every push and pull request
([GitHub Actions](.github/workflows/rca-lint.yml); a GitLab CI job is kept in `.gitlab-ci.yml`). It fails when:
- front matter is malformed, a field is missing, or the id does not match the file name (or its date);
- `cluster`, `category` or `status` is not one of the allowed values (`category`: noise, capacity, rollout, edge,
  node, kafka, db, config, dependency), or a time does not parse;
- one of the sections `Signals`, `How to confirm`, `Often confused with` is missing, or the record is longer than
  90 lines (it has to be readable during an incident);
- a line looks like a credential;
- a record is still `status: draft`;
- a skill's front matter lacks `name` (equal to its folder) or `description`, or the skill is empty.

```bash
python3 scripts/rca_lint.py               # what CI runs
python3 scripts/rca_lint.py --allow-draft # while writing a record
```

## License

[MIT](LICENSE)
