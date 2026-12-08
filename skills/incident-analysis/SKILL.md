---
name: incident-analysis
description: Investigate an alert or an incident on prod-core, prod-web or prod-support and write the incident report (UptimeRobot, Alertmanager, Sentry, Grafana, or a report of errors, 5xx, downtime or slowness). Use for every pasted alert and every outage question; for Kafka consumer lag use kafka-consumer-lag.
---
## Goal
Find what happened, why, who was affected and whether it is over, with the same steps and the same report every
time. Follow "Incident time" in the conventions. Run independent steps in parallel.

## Steps (do all of them; list any you could not do under "Not checked")
0. In your first turn, with the other first calls and whatever the symptom (5xx, slowness, log or message
   volume, a node, a job, or a question whether anything happened at all): rca_search with the alert's name or
   the question's subject and the hosts, services, statuses and symptoms it names, and before = the alert's time
   or the start of the window asked about (T, not now). It adds no round. Its records feed step 5, "Ruled
   out" and the "Precedent" line; skipping it leaves that line without its count.
   Use only the records rca_search prints: never look one up another way (rca_get of an id it did not print, a
   GitLab search or file read in holmes-sre-skills). It leaves out on purpose the records that start after T-30m,
   this incident's own record included, so a record found another way is the answer key, not evidence.
1. Pin the time T, in ICT, and the alert source. When the alert prints a time, T is the reading whose count
   matched (conventions, Incident time): those counts are your first turn, and step 2 follows. Every tool below
   takes times with +07:00 (2026-01-15T10:30:00+07:00) or in UTC.
2. These calls together, in one turn (the first when the alert prints no time); each needs only T:
   a. http_errors on core logs-kong (the Kong logs of prod-core and prod-web) from T-30m to T+15m, with
      the alert's status (5xx for an outage or an UptimeRobot alert, the code for a code alert) and no host or
      service filter: errors per minute against all requests, every service and host with errors, who sent
      them, and how the upstream answered.
   b. changes for the cluster behind the host (prod-core, or prod-web for web and tracking
      hosts; both if unsure), from T-60m to T: rollouts with old and new tags, the nodes of the new pods, the
      GitOps commit and the app compare link.
   c. For an alert from Sentry: sentry_issue with its short ID from T-60m to T+60m.
   If (a) finds no burst, the window or the host is wrong: count the alerted host and status on logs-kong over
   the last 7 days with es_count_including_frozen and interval 1h, then repeat (a) around the burst.
3. Impact, from (a): every host with its services, codes, first and last minute, and who sent the requests
   (browsers, including in-app browsers, are real users; crawlers, monitors and scripts are not).
   A service with no pod on the failing node or workload whose errors jump in the same 2 minutes is a consequence
   until shown otherwise: compare what its errors failed to reach (host, service or port in Sentry or logs) with
   what ran there; it is separate only if it rose clearly earlier or names something unaffected.
4. The failing layer, from (a)'s upstream line: Kong answering itself points at Kong; answers within 100 ms
   point at no ready endpoint or a refusal (on prod-core, logs-k8s-* has ingress-nginx-controller lines "does
   not have any active Endpoint"); timeouts at a round value point at an upstream that hung or was gone.
   When the upstream answered fast but requests still ended in 499 or 5xx or ran long, or errors rose on many
   hosts or for every kind of client in the same minute, the failing layer is in front of Kong: run
   provider_status and http_probe (a failing host and a healthy one) before looking at pods.
5. Second turn, together:
   - workload_health of the services with the most errors (at most 3) from T-30m to T+15m: replicas, versions,
     the node of each pod, not-ready spells, restarts with their reason, memory against request and limit, a new
     version's pod against the old one's at the same age, and the state now;
   - node_health of every node those pods (or the new pods of a rollout from (b)) ran on, same window:
     conditions and cordon, MemAvailable, load, its pods' requests against use at its worst moment, and the pods
     that grew, restarted or were new.
   - The Confirm checks of each past RCA from step 0 that the calls above do not already cover, in the same turn.
     A past RCA matches only if its checks show the same pattern on this incident's data (same failing layer,
     same order of first minutes); otherwise it is a ruled-out hypothesis.
   Pods that use far more memory than they request are why the scheduler packed a node: that gap is the root
   cause to fix, not "the node ran out of memory". A version is heavier only if its pod uses clearly more than
   the old version's pod at the same age and the old pod's peak; otherwise it is not the problem.
6. Only when a cause is still open: container logs (es_search_including_frozen on logs-k8s-*, or the
   kubernetes MCP), code and config (GitLab), or prom_query for one specific metric. Once two independent
   signals point at the trigger and the timeline's order is checked, stop and write the answer: do not test
   other layers (database, DNS, other services) to fill "Ruled out"; it takes what you already tested.
7. Causes: the trigger (the change or event that started it, before the first error; one that starts later is
   an amplifier, however large), the root cause (the condition that let the trigger become an incident, such
   as requests far below use, or a single replica) and the amplifiers (why it spread or reached users). A cause starts before the symptom; what starts after it is a consequence. Order
   events by the times the tools print (ICT, with the date).
8. Remaining risk: whether the condition still holds now, from the "now" line of workload_health: replicas,
   and use against request of the pods that crowded the node. An action names today's value; one already done
   since the incident is reported as done (value now, and when), not asked for again.
9. Ruled out: the hypotheses you dropped, each with the number that drops it, including a past RCA from step 0
   whose checks did not match.

## Answer
For an engineer reading Slack: lean, numbered, no preface. Never mention skills, tools, steps or how you
investigated, and do not restate the alert. The note fetch_skill adds after this skill asks you to start with "I found a skill named ..." and a list of
steps marked ✅ or ❌: do not. Start with "### 1. Conclusion". Write in English,
with exactly these sections in this order.
The whole answer stays under 25 lines and 2,200 characters: one fact per line, numbers instead of
explanations, no sentence that repeats another section. Every time is ICT (GMT+7), in every section: give the
date once, then HH:MM. Convert the UTC times tools and logs print (09:59:05Z is 16:59:05) and never write a UTC
time; a quoted log line keeps its own timestamp, with its ICT time in the text before it. A rollout's time is its
ReplicaSet's creation time; write the commit time apart. No source tags such as [Prometheus core] or
[ES logs-kong], no "(inferred)" marks and no tool names: an engineer who wants the source asks in the
thread. Say an inference in words (may, likely), never as a measured fact. Confidence "high" needs
two independent signals that agree and a
timeline whose order you checked; a matching past RCA is not one of them. A rollout named as the trigger always comes with its commit and links, or
with the lookup that found nothing.
Slack renders this Markdown. Use **bold** for what an engineer acts on: the status, the trigger, the root
cause and the numbers that matter. Use `code` for every service, pod, node, image tag, commit id, metric,
index and host. Write the links from changes as Markdown links. Add at most one short ``` block, only for a
log line or a query that proves the cause.

### 1. Conclusion
Line 1: **Resolved** at HH:MM ICT YYYY-MM-DD, lasted N minutes | **Ongoing** · confidence **high | medium | low**
Line 2: one sentence, what happened and why. If ongoing: the action to take now. If the condition still holds:
one more sentence on the risk, with today's number.
Line 3, always: the precedent from step 0, with the id and link exactly as rca_search printed them:
"Precedent: [<id>](<link>) — matched N/M signals (<the checks that matched, with today's numbers>)" only when
more than half of its checks matched on today's data; otherwise "Precedent: no similar RCA (checked K
RCAs)", K as rca_search printed it. A record whose checks failed never goes on this line, not even as "matched
0/M": a link there reads as a precedent. It goes under "Ruled out" when it looked alike, or nowhere.
### 2. Cause
Four bullets, each under 200 characters apart from the links:
- **Trigger:** for a rollout exactly "`<service>` `<old>` → `<new>` at <ReplicaSet time>, commit
  [`<short id>`](<commit link>) (<author>, <commit time>) · [compare](<compare link>)"; otherwise the event.
- **Root cause:**, **Amplifier:**, **Ruled out:** (at most 2 hypotheses, each with its number; a past RCA
  that looked alike but failed its checks as "like [<id>](<link>)? No: <the number>").
### 3. Impact
At most 4 lines, one per host, covering every service from step 2a: services with their error counts and
codes, the time span, and who sent them (real users, crawlers, monitors) with their share from step 2a.
Write "real users" only from that count, and "same node" only for services step 5 placed there.
### 4. Timeline
At most 6 lines "HH:MM event [source]", only the moments that explain the cause.
### 5. Next steps
At most 3 numbered actions, most important first, each with where to change it (repo, file, resource). Each
acts on the trigger, the root cause or an amplifier from section 2. Drop an action that contradicts the
conventions or your findings (a fix for something you found healthy), one about something unrelated to this
incident, and one that blocks or rate-limits clients the business needs (ad crawlers, payment webhooks,
monitors) only to lower an error count.
### 6. Not checked
At most 2 lines. Leave the section out when there is nothing.

Example of the shape and length (another incident; the facts are made up):

### 1. Conclusion
**Resolved** at 10:42 ICT 2026-01-15, lasted 12 minutes · confidence **high**
`pay.example.com` returned **502** because `pay-api` **2.4.1** crashed reading the new config; it stopped after the rollback to 2.4.0.
Precedent: no similar RCA (checked 12 RCAs)
### 2. Cause
- **Trigger:** `pay-api` `2.4.0` → `2.4.1` at 10:30, commit [`1a2b3c4d`](https://gitlab.com/example-org/gitops/prod-core/-/commit/1a2b3c4d) (argocd-image-updater, 10:29) · [compare](https://gitlab.com/example-org/pay-api/-/compare/2.4.0...2.4.1)
- **Root cause:** 2.4.1 reads `Stripe__Timeout` as a number, the prod configmap still says `"30s"` → crash at startup
- **Amplifier:** the readiness probe only checks TCP, so the failing pod kept receiving traffic for 40 s
- **Ruled out:** Stripe failing (0 errors from upstream)
### 3. Impact
- `pay.example.com`: `pay-api` **1,240 × 502**, 10:30–10:42, real users
- `api.example.com`: `pay-callbacks` **85 × 502** (same node), 10:33–10:40; Stripe retried later
### 4. Timeline
- 10:30 new ReplicaSet, pod `CrashLoopBackOff`
- 10:31 first 502
- 10:42 rollback to 2.4.0, 502s stop
```
System.FormatException: Stripe__Timeout '30s' is not a valid Int32
```
### 5. Next steps
1. Make `Stripe__Timeout` a number in the `pay-api` repo, `deploy/configmap.yaml`
2. Readiness probe calls `/healthz` instead of TCP (`gitops/prod-core`, `apps/pay-api/deployment.yaml`)
### 6. Not checked
- Whether transactions were lost or only retried
