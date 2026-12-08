# incident-analysis: history

Before 2026-11-05 this skill lived inline in holmes-sre-agent `values/skill-incident-analysis.yaml`; below is that file's header comment, carried over. Since 2026-11-05 every change adds a line at the end of this file, in the same merge request.

Holmes loads only `SKILL.md`; this file never reaches the prompt.

holmesgpt values: skill incident-analysis (see skill-kafka-consumer-lag.yaml for how skills work).
Merged with ../values.yaml through kustomization.yaml (additionalValuesFiles).
The sections keep what the Google SRE postmortem, PagerDuty, AWS COE and Azure PIR templates share (outcome and
impact first, trigger apart from root cause, actions), plus what an agent's report needs: sources on the facts the
conclusion rests on, a confidence, and what was not checked.
History:
- 2026-10-18: first version, accepted with deepseek-pro through additional_system_prompt before the sync.
- 2026-10-18: steps 4-7 rewritten after a synced run missed the rollout that started the incident. The run listed
  the node's pods as of now (the instant tool has no time parameter) and ruled rollouts out from the current
  ReplicaSets.
- 2026-10-19: answer made lean and numbered for engineers reading Slack, after the first Slack test. Problems
  that run showed:
  - 4,400 characters, opening with which skill it used;
  - a web service called "same node", although it runs on another cluster;
  - no commit for the rollout that triggered it;
  - DiskPressure misread from the status series, so the node step now filters it;
  - the memory timeline shifted 3 minutes by converting unix seconds by hand (conventions).
  The checks the model kept skipping run in its first turn, since it does the first steps reliably and drops
  later ones (Google SRE: about 70% of outages follow a change). A worked example of another incident sets the
  length.
- 2026-10-19: the changes tool (toolset-changes.yaml) replaces the manual rollout and list_commits lookups.
  The node step compares memory requests with use, and the rollout step compares the new pod with the old one.
  Both come from a review of the Slack answer: "root cause" named the mechanism (node out of memory), not the
  overcommit, and the first action blamed the new version, whose memory matched the old one's. Formatting now
  uses Markdown, since the bot posts with markdown_text.
- 2026-10-19: the user-agent count joined the first turn. On a 499 burst, deepseek-pro never grouped by user
  agent and called a link-preview crawler's requests (almost the whole burst) "real users from ads": it
  generalized from a 20-row sample whose URLs carried campaign parameters (only a handful had an ad click id).
- 2026-10-19: the answer ignores fetch_skill's request to open with "I found a skill named ..." and a ✅/❌ step
  list: 8 of 36 answers in the Phase 0 benchmark (doc/benchmark) did it. The Slack bot also strips it.
- 2026-10-19: prom_query (toolset-prom.yaml) replaces the built-in Prometheus tools: step 3 sets its time instead
  of writing @ T, and step 7 compares the ICT times it prints instead of converting unix seconds.
- 2026-10-19: every time in the answer is ICT, the timeline included (requested by the team); UTC was allowed next
  to quoted evidence, and a benchmark answer put "last 503 at 09:59:05Z" in its timeline.
- 2026-10-19 (upgrade plan step 2.6): steps 2-6 use http_errors, workload_health, node_health and sentry_issue, so
  two turns gather what about ten took: in the 2.1 benchmark the incidents took 14 to 29 LLM rounds.
- 2026-10-21: the actions are checked against the conventions and the answer's own findings (same rule as
  kafka-consumer-lag, where a benchmark answer advised what the conventions forbid).
- 2026-10-23 (0.17.0): a web 499 alert printed UTC on a 12-hour clock, and the run started on the wrong night
  (step 1 now takes T from the reading whose count matched). The same run blamed a crawl that began minutes after
  the 499s rose for every client, during a CDN outage it had no tool to see (step 4 now checks the edge when the
  upstream answered fast, step 7 orders trigger and amplifier by their first minute).
- 2026-10-24 (0.17.1), from the two 0.17.0 runs on that alert, both right (the CDN):
  - no source tags or "(inferred)" marks: the team found "[Prometheus web, node_health]" and
    "(inferred) [Cloudflare status]" to be noise in Slack, and one tag named a tool;
  - a stop point: one run found the cause in 2 minutes and then spent 4 more ruling out the database, DNS and
    unrelated logs;
  - actions follow the findings: one answer advised a shorter fetch timeout although it had measured a fast
    upstream, and rate-limiting a crawler the business needs only to lower the 499 count; the other added a
    CPU request unrelated to the incident.
- 2026-11-05 (0.18.0): past RCAs (toolset platform-rca, requested by the team): rca_search joins the first turn, the
  confirm checks of a record it returns run in the second, and the conclusion names the precedent ("Precedent") or
  says there is none, so an engineer sees which past incident the answer leans on. A record that looked alike but
  failed its checks goes under "Ruled out". A precedent never raises the confidence by itself (anchoring). The
  limit grows from 2,000 to 2,200 characters for that line. General rule, no eval case named.
- 2026-11-05: rca_search moves from step 2d to a step 0 that runs in the first turn whatever the symptom. In the
  RCA check after 0.19.0 it ran in the first turn only for the alert-shaped questions (2 of 4): a log-volume
  question skipped the HTTP block 2a-2d and found its precedent at call 19 of 26, and a "was there a 503?" question
  that found none never searched. General rule, no case named.
- 2026-11-05: two rules from the rerun after step 0. A "was there a 503?" answer put a record whose checks all
  failed on the Precedent line as "matched 0/2": the line now names a record only when more than half of its
  checks matched. A replay of an old alert found that incident's own record through a GitLab code search and
  rca_get, past the before cutoff: step 0 now allows only the records rca_search prints. General rules, no case
  named.
- 2026-11-05: step 3, a service that fails in the same minutes without a pod on the failing node or workload is a
  consequence until its errors' target is compared with what ran there; step 8, an action names today's value and
  reports what was already done. From a blind replay of an old node failure that called a cache client's errors
  "a separate incident" and asked for a request already raised. Judged on held-out cases (the dependency
  benchmark), not on that replay. General rules, no case named.
- 2026-11-05: the example date is a neutral 2026-01-15. The old one was the time of benchmark case I2, so every run
  saw that case's alert time as a format example. Same change in holmes-sre-agent's tool descriptions and
  conventions (a node name, two incident times, an RCA id).
- 2026-12-07: public version with generic cluster, service and host names; the answer's sections are Conclusion,
  Cause, Impact, Timeline, Next steps, Not checked. The worked example uses neutral repo paths and tags. Same steps
  and rules.
