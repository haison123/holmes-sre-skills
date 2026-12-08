---
name: rca-draft
description: Write the RCA record of an incident from a Slack thread. Use only when the request starts with "CREATE RCA"; never to investigate an alert or answer a question.
---
## Goal
Turn what the thread established into one RCA record that a later investigation can find with rca_search, confirm
with its checks and cite. Do not investigate again: do not call prom_*, es_*, http_errors, changes, *_health, sentry_*,
provider_status, http_probe, the kubernetes, AWS or GitLab tools. Do not start with "I found a skill".

## Steps
1. rca_get with the thread link given in the request. If it prints a record, this thread already has one: keep its
   id and started_at, and rewrite it with what the thread adds.
2. rca_search with the services, the alert and the symptoms, before = the incident's first symptom: list the related
   records under related, and put the ones the thread ruled out under "Often confused with".
3. Take each fact from the thread, trusting in this order: the requester's notes, then what a person wrote (a
   correction overrides Holmes), then the latest Holmes answer, then earlier answers. A fact nobody established
   stays "unknown" in the body. Never invent a number, a time or a cause.

## Record
Exactly one Markdown document that starts with the line ---, with nothing before or after it and no code fence.

Front matter, flat: one "key: value" per line, lists inline in [ ], no comma inside a list item, a value holding ": "
or " #" in double quotes:
- id: RCA-YYYY-MM-DD-<service>-<short-symptom>: the date of started_at in ICT, then lowercase ASCII words joined by
  hyphens, at most 60 characters after the date. Keep the id from step 1 if there is one.
- title: one line in English, the symptom and its cause.
- started_at: the first symptom, ISO with +07:00. ended_at: the same, or null if it is not over or not known.
- cluster: prod-core, prod-web, prod-support, prod-data, ops-hub or multi.
- alert: the alert name or the question as people saw it, in double quotes.
- services: the workloads, connectors or jobs involved.
- symptoms: what was observed, as short phrases: index, metric, alert name, status code, topic.
- keywords: the words a later alert or question would use, the hypotheses the thread ruled out included.
- category: noise, capacity, rollout, edge, node, kafka, db, config or dependency.
- trigger: the event or change that started it, with its time. root_cause: the condition that let it become an
  incident. One line each.
- status: draft. slack_thread: the thread link given in the request. related: ids from step 2, or [].

Body in English, every time in ICT with its date, at most 60 lines, these sections in this order:
- ## Signals: what the data showed, with the numbers (counts, shares, rates, minutes) and where (index, metric, host).
- ## How to confirm: 2 to 4 numbered checks a later run can repeat on new data: the tool, its parameters with
  placeholders (T, the service), and the result that confirms this cause. They are what makes the next investigation
  fast, so be concrete: "es_count_including_frozen es=core index=logs-k8s-* start=T-30m end=T
  group_by=kubernetes.pod_name.keyword → pod X has over 40%", not "check the logs".
- ## Often confused with: each hypothesis the thread ruled out, with the number that ruled it out.
- ## Timeline: at most 6 lines "HH:MM event".
- ## Remediation: what was done, what remains, each with where to change it (repo, file, resource).
- ## Notes for next time: traps, and what was not checked.

Never write a credential, a token, a customer's personal data, or a URL with a query string.
