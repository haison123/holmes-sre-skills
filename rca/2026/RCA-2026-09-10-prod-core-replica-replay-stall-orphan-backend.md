---
id: RCA-2026-09-10-prod-core-replica-replay-stall-orphan-backend
title: Slow-update alerts came from a stale read replica; WAL replay stopped for 18 minutes behind an orphan backend of a pod on a hard-terminated node
started_at: 2026-09-10T09:19:30+07:00
ended_at: 2026-09-10T09:39:00+07:00
cluster: prod-core
alert: "[orders_hourly] slow update, last updated 610 seconds ago (Sentry, report-worker)"
services: [pg-main-replica, db-sync-worker, report-worker]
symptoms: [ReplicaLag +60 s per minute, slow update alerts, Client:ClientWrite, conflict with recovery, could not send data to client, stale reads]
keywords: [replica lag, read replica, WAL replay stopped, recovery conflict, snapshot conflict, orphan connection, orphan backend, dead pod IP, ClientWrite, pg_terminate_backend, tcp_user_timeout, hot_standby_feedback, max_standby_streaming_delay, startup reconciliation, db sync, slow update, node terminated]
category: db
trigger: "09:12:10 a hung prod-core node was terminated from the console without OS shutdown while a db-sync-worker pod on it was reading a long SELECT from pg-main-replica; at 09:19:30 a snapshot-conflict WAL record needed that query cancelled"
root_cause: "The orphan backend was blocked writing to a dead client socket (wait Client:ClientWrite), where PostgreSQL cannot act on a query cancel, so replay waited until the kernel TCP timeout at 09:37:45; pg-main-replica is the only replica the apps read, so every reader was stale by the full lag"
status: verified
slack_thread: null
related: [RCA-2026-09-24-prod-core-node-ram-overcommit-503]
---
## Signals
- CloudWatch `ReplicaLag` of pg-main-replica rose exactly 60 s per minute from 09:19:30 to 09:37:45 ICT 2026-09-10
  (~1,095 s), then fell to 0 within a minute. Replica CPU and IO were idle during the climb: replay was stopped, not
  slow.
- The alerts' "last updated N s" matched the lag at the same minute: ~610 s at 09:29:40, ~950 s at 09:35:20. The
  alerting jobs read the replica, and both replica DNS names point to it.
- Performance Insights on the replica: `db.load.avg` filtered on `db.wait_event.name=Client:ClientWrite` = exactly 1.0
  session from 09:12 to 09:38, from host 10.20.45.67: a paged `SELECT ... ORDER BY updated_at OFFSET/LIMIT` of the
  sync worker (its normal incremental sync, not its startup step).
- `kube_pod_info{pod_ip="10.20.45.67"}` → the old db-sync-worker pod on the node terminated at 09:12:10 (CloudTrail
  `TerminateInstances`, `skipOsShutdown: true`): no FIN or RST ever reached the database.
- Replica log at 09:37:45: `could not send data to client: Connection timed out`, then a `conflict with recovery`
  termination, then `FATAL: connection to client lost`; replay resumed the same minute.

## How to confirm
1. `call_aws` `cloudwatch get-metric-statistics --namespace AWS/RDS --metric-name ReplicaLag --dimensions
   Name=DBInstanceIdentifier,Value=<replica> --period 60` from T-30m to T+30m → the lag grows by 60 s every minute (a
   slow replay grows by less) and drops to 0 within a minute at the end. If it equals the alert's "last updated N s"
   within seconds, the alert is replica staleness, not a stopped pipeline.
2. `call_aws` `pi get-resource-metrics` on the replica, metric `db.load.avg`, filter `db.wait_event.name` =
   `Client:ClientWrite` (with the prefix), grouped by `db.host` → about 1.0 session through the whole stall from one
   client IP; then `prom_query` prometheus=core `kube_pod_info{pod_ip="<that IP>"}` at T-30m → a pod on a node that
   left the cluster just before.
3. `call_aws` `logs filter-log-events --log-group-name /aws/rds/instance/<replica>/postgresql` with the pattern
   `could not send data to client`, around the end of the stall → that line, then a recovery-conflict termination, at
   the minute the lag starts to fall.

## Often confused with
- Startup load of the new sync pods (the first explanation given): from 09:13:30 they pushed the replica to ~180
  connections, ~80% CPU and its storage read-throughput cap while the lag stayed under 30 s; later the same day it sat
  at the cap again with lag under 30 s. Load slows replay; only a blocked conflict stops it at exactly 1 s/s.
- A stopped reporting pipeline (Kafka, stream processing, Connect sink): the alert ages equal the replica lag within
  seconds.
- A replay crawl from IO starvation (the variant in the notes): there the lag grows a little under 1 s/s,
  Client:ClientWrite is about 0 and replica read throughput sits at its cap.

## Timeline
- 09:12:10 hung node terminated from the console without OS shutdown; the backend of its sync pod stays open.
- 09:13:30 new sync pods start; replica busy, lag under 30 s.
- 09:19:30 snapshot-conflict WAL record arrives; replay stops; lag +60 s per minute.
- 09:29 "slow update" alert at ~610 s; 09:35 the next at ~950 s.
- 09:37:45 kernel TCP timeout ends the orphan backend; replay resumes, lag ~1,095 s → 0 within a minute.

## Remediation
- Done: nothing during the stall; it ended at the TCP timeout. Next time: lag growing exactly 1 s/s = find
  `pg_stat_activity` rows with `wait_event = 'ClientWrite'` from a dead pod IP and `pg_terminate_backend` them (a
  cancel does not get through).
- Remaining: bound how long a backend can block on a dead client: the replica parameter group sets no
  `tcp_user_timeout`, and TCP keepalives do not fire while unacknowledged data is outstanding (the IaC repo).
- Remaining: per-role `statement_timeout` for the ETL and dashboard roles; `client_connection_check_interval` for
  orphans that are still executing; a ReplicaLag alert (Prometheus has no RDS replica lag, only CloudWatch).

## Notes for next time
- Variant seen on the same replica: an ETL query that wrapped the partitioned `time` column in a time-zone conversion
  (no partition pruning, every partition scanned) kept read throughput at the cap; lag rose just under 1 s/s and PI
  `db.Transactions.max_used_xact_ids` moved about 100× slower than usual. Its orphan kept running for a while after
  the pod was deleted, and replay recovered when it ended. The startup process's wait event was never captured.
- Do not raise `max_standby_streaming_delay`: this is the only replica the apps read, so reads go stale. Turn on
  `hot_standby_feedback` only after the role timeouts: it holds master vacuum for as long as the longest replica query,
  orphans included. Almost all of this replica's recovery cancels are snapshot conflicts.
- PI keeps 7 days, RDS log files in the console 3 days, CloudWatch Logs longer. The AWS CLI prints local time.
