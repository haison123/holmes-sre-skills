---
id: RCA-2026-10-15-prod-core-kafka-connect-info-log-volume
title: logs-k8s swelled because ops-kafka-connect logged 3 INFO lines per JDBC write, loading the hot nodes of ES core
started_at: 2026-10-15T18:20:00+07:00
ended_at: 2026-10-15T21:35:00+07:00
cluster: prod-core
alert: "please check kafka-connect-server (thread about two hot nodes of ES core being heavy this evening)"
services: [ops-kafka-connect]
symptoms: [logs-k8s volume, ES core hot node load, log lines per minute, Successfully wrote N records]
keywords: [kafka-connect, kafka-connect-server, jdbc sink, CONNECT_LOG4J_LOGGERS, log level, INFO log, log volume, duplicate connector, failing sink, es-hot]
category: noise
trigger: "JDBC sink traffic rose from 18:20 (reads went from ~1,500/s to ~2,500/s) with ever smaller batches"
root_cause: The worker did not set CONNECT_LOG4J_LOGGERS, so io.confluent.connect.jdbc logged 3 INFO lines for every DB write
status: verified
slack_thread: null
related: [RCA-2026-09-03-prod-core-es-hot-heap-breaker-log-lag]
---
## Signals
- 20:15–20:45 ICT 2026-10-15: `ops-kafka-connect` made **about 45%** of the `logs-k8s-*` lines on ES core (1.1M of
  2.4M), about 600 lines/s, and added to the load on two hot nodes. No user impact.
- Every DB write printed 3 INFO lines: `Successfully wrote N records`, `Completed write operation`, `Database
  connection established`. About 12,000 batches per minute (200/s) across 10 pods.
- Batches kept shrinking: about 30% of them held a single record, so the logs grew faster than the records.
- Uneven across pods: the busiest pod wrote about 7× the lines of the quietest (20:15–20:55).

## How to confirm
1. `es_count_including_frozen` es=core index=logs-k8s-* start=T-30m end=T group_by=kubernetes.pod_name.keyword → the
   `ops-kafka-connect-*` pods are at the top (10-15: ~45%). After the fix they are no longer in the top 8.
2. The same tool with query `kubernetes.pod_name.keyword:ops-kafka-connect*`, start=T-4h, interval=10m → about 360k
   lines per 10 minutes (10-15 20:30–20:50). After the fix the level is about 1,200 lines per 10 minutes.
3. `es_search_including_frozen` a few rows with the same query → `Successfully wrote N records (JdbcSinkTask)` and
   `Database connection established (CachedConnectionProvider)` repeat 1:1, once per batch.
4. kubernetes MCP `resources_get` Deployment `ops/ops-kafka-connect` on prod-core, container
   `ops-kafka-connect-server` → env `CONNECT_LOG4J_LOGGERS` contains `io.confluent.connect.jdbc=WARN`. Without this env
   the cause comes back (for example after an old manifest is applied again).

## Often confused with
- A duplicated connector: no `Starting task` or `Rebalance` line since 17:30; 10 pods weeks old, 0 restarts; about 80
  connectors RUNNING, 1 PAUSED, 0 `task_startup_failure`.
- A failing sink: about 0 real ERROR/WARN lines in 3 hours. The few hundred hits for "ERROR" are only a connector whose
  name starts with `error-`. Lag of the `connect-*` groups is small, the highest under 100k.

## Timeline
- 17:30–18:15 about 13k lines/minute (~30% of `logs-k8s`)
- 18:20 about 25k/minute; from 19:45 about 36–40k/minute
- 21:05 the SRE agent concluded in the thread (about 3 minutes)
- 21:20 rollout of `ops-kafka-connect` with `CONNECT_LOG4J_LOGGERS`
- 21:35 about 120 lines/minute left

## Remediation
- Done (21:20 ICT 10-15): `CONNECT_LOG4J_LOGGERS=io.confluent.connect.jdbc=WARN,org.apache.kafka.connect.runtime.rest=WARN`
  on Deployment `ops/ops-kafka-connect` (prod-core), edited directly on the cluster.
- Remaining: the prod manifest lives in a retired manifests repo and lacks this env. When `ops-kafka-connect` moves to
  the cluster's GitOps repo, the env must move with it.
- Unknown why each batch opens its connection again (`Database connection established` 1:1): look at `connection.*` in
  the sinks' config.

## Notes for next time
- The JDBC log lines do not name the connector, so which connector writes the most is unknown.
- When `logs-k8s` swells or es-hot is loaded: count by pod first. Many log lines are usually a symptom of traffic; if
  the traffic itself rose abnormally, that is a separate question.
