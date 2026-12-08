---
id: RCA-YYYY-MM-DD-service-short-symptom
title: One line in English, the symptom and its cause
started_at: 2026-01-15T10:30:00+07:00
ended_at: null
cluster: prod-core
alert: "The alert name or the question, exactly as people saw it"
services: [service-a, service-b]
symptoms: [index, metric, alert, status code]
keywords: [words a later alert would use, ruled-out hypotheses]
category: noise
trigger: The event or change that started it, with its time
root_cause: The condition that let the trigger become an incident
status: draft
slack_thread: null
related: []
---
## Signals
- What the data showed, with the numbers (counts, shares, rates, minutes) and where (index, metric, host).

## How to confirm
1. `tool` with its parameters (T and the service name as placeholders) → the result that confirms this cause.
2. A second check, independent of check 1.

## Often confused with
- A ruled-out hypothesis: the number that ruled it out.

## Timeline
- HH:MM event

## Remediation
- Done: …
- Remaining: … (repo, file, resource)

## Notes for next time
- Traps, and what was not checked.
