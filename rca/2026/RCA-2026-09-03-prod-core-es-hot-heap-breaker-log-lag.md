---
id: RCA-2026-09-03-prod-core-es-hot-heap-breaker-log-lag
title: Kong logs on ES core fell behind during a bulk email campaign; search load pushed hot-node heap to 97% and the parent circuit breaker rejected bulk writes with 429
started_at: 2026-09-03T20:40:00+07:00
ended_at: null
cluster: prod-core
alert: "Kong logs in ES core are 15 minutes behind and group logs-kong lags 650k on Kafka core (evening)"
services: [logstash, es-bulk-writer, elasticsearch]
symptoms: [logs-kong lag, kong-web-log lag, Kong logs behind in ES, circuit_breaking_exception, HTTP 429, parent breaker tripped, heap 97%, es-hot load above 10, hot search 3k q/s]
keywords: [elasticsearch, es-hot, heap, JVM heap, circuit breaker, parent breaker, 429, bulk rejected, logstash lag, index lag, search load, email campaign, thread pool reject, single primary shard, scale logstash, disk watermark, fielddata]
category: capacity
trigger: "A bulk email campaign in the evening (topic campaign-email-send ~30/s against ~2/s on quiet nights) raised hot-tier search to ~3k q/s, against ~1.8k on nights without a campaign"
root_cause: "The six hot nodes (4 vCPU, 16 GB heap) cannot absorb that search load: heap reached 95–97% on three of them and the parent breaker (real memory, 95%) tripped about a million times in 2 h, rejecting the logstash bulk writes with 429, so the consumer groups that write to ES fell behind"
status: verified
slack_thread: null
related: [RCA-2026-08-06-prod-core-logs-kong-consumer-ceiling-lag, RCA-2026-10-15-prod-core-kafka-connect-info-log-volume]
---
## Signals
- Kafka core `logs-kong`, group `logs-kong` (logstash `logging/logstash`, 1 member): lag from 20:40 ICT 2026-09-03 to
  ~650k at 22:40; the newest Kong row in ES core was 15 minutes old at 22:45. Produce 620–700 msg/s from 20:10
  (200–300 in the afternoon). Consume kept up to ~690/s until 20:35, fell to ~420/s at 21:10, matched produce
  21:40–22:10, then ~500/s at 22:40.
- Group `kong-web-log` (same logstash): lag ~1.5M at 21:30 and ~7M at 09:00 next day, consuming 40–80/s
  against 250–350/s produced. Its write index has a copy on two of the three heap-pressured nodes.
- ES hot tier (6 nodes, 4 vCPU / 16 GB heap / 32 GB RAM each): search ~3k q/s; heap 95–97% on es-hot-1, es-hot-3 and
  es-hot-5; parent breaker tripped about a million times in 2 h on those three only; load above 10; one of them
  averaged ~90% CPU.
- Clients saw only `circuit_breaking_exception` (HTTP 429): over 100k log lines from the logstash pipelines (kong,
  kong-web, k8s) and from es-bulk-writer. No thread-pool rejection.
- A bulk email campaign was running: `campaign-email-send` ~30/s and `campaign-email-created` ~12/s (quiet nights ~2/s
  and under 1/s). The searches that grew hit the customer and messaging indices the campaign looks contacts up in.

## How to confirm
1. `prom_query` prometheus=core `increase(elasticsearch_breakers_tripped{breaker="parent"}[2h])` at T and at the same
   hour of 3 other nights, with `elasticsearch_jvm_memory_used_bytes{area="heap"} / elasticsearch_jvm_memory_max_bytes{area="heap"}`
   → hundreds of thousands of trips and heap above 93% only on hot nodes and only on heavy-search nights; no trips and
   heap ~70% otherwise.
2. `prom_query` prometheus=core start=T-4h end=T+1h `sum(rate(elasticsearch_indices_search_query_total{name=~"es-hot-.*"}[5m]))`
   and `sum(deriv(kminion_kafka_topic_high_water_mark_sum{topic_name="campaign-email-send"}[15m]))` → hot search near
   3k q/s (under 2k on other nights) in the same hours as a campaign (tens of messages/s, a few per second otherwise).
3. `es_count_including_frozen` es=core index=logs-k8s-* start=T-2h end=T query=`circuit_breaking_exception`
   group_by=kubernetes.pod_name.keyword → logstash and bulk-writer pods; the same with `es_rejected_execution_exception`
   → about 0: a breaker problem, not a thread-pool one.
4. `workload_health` cluster=prod-core workload=logging/logstash, with the group's consume
   `sum(deriv(kminion_kafka_consumer_group_topic_offset_sum{group_id="logs-kong",topic_name="logs-kong"}[15m]))` →
   consume falls while CPU stays far below the limit and nothing restarts: logstash is waiting on ES.

## Often confused with
- Logstash too slow (scale it): well under its 1-core limit, almost no throttling, its node under a third busy, and it
  consumed ~690/s earlier the same evening; on a night without a campaign it kept up with the same demand.
- A single-primary write index pinned on the busiest node (the cause in an earlier episode): the write index now has 3
  primaries on 3 hot nodes, and the lag came anyway.
- Indexing load: hot indexing was the same as on quiet nights.
- Disk watermark: one hot node just past 85% crossed the low watermark, which only stops new shards from being
  allocated to it; writes are blocked only at the flood stage (95%).

## Timeline
- 20:10 produce on logs-kong reaches 620–700 msg/s with a campaign running.
- 20:40 group logs-kong starts to lag; 21:10 its consume is down to ~420/s.
- 21:30 kong-web-log lag ~1.5M; heap 95–97% and parent-breaker trips on es-hot-1/3/5.
- 22:40 logstash 429 bursts on the kong, kong-web and k8s pipelines; logs-kong lag ~650k.
- 22:45 Kong rows in ES are 15 minutes behind.
- Next morning: logs-kong and k8s caught up; kong-web-log still growing (~7M at 09:00).

## Remediation
- Done (after the earlier episode): the `logs-kong` index template got 3 primary shards instead of 1. It spreads the
  bulk writes but did not prevent this night.
- Done: data volume IOPS and throughput raised on three hot nodes. No gain on a node already at its instance type's
  baseline EBS bandwidth (burst balance at 0 for much of the week): a volume cannot go faster than its instance.
- Remaining (proposal): larger hot nodes (8 vCPU, ~30 GB heap) with more disk throughput, in the IaC repo.
- Remaining: the campaign and messaging owners trim their searches (one messaging index is queried on every backing
  index); alerts on parent-breaker trips and on the lag of the groups that write to ES.

## Notes for next time
- Kong logs late in ES in the evening: check for a bulk email campaign and hot heap/breakers before blaming logstash.
  Scaling logstash only adds bulk load on the nodes that are rejecting it.
- Amplifier: each campaign email costs dozens of shard queries (duplicate indices, a multi-step lookup fallback, full
  `_count` recounts), and a 429 reads as an empty result in that lookup, which then falls through to more indices.
  `_id` fielddata also holds 1–3 GB of heap per hot node (fielddata cache unbounded).
- `elasticsearch_os_cpu_percent` is -1 on many nodes: use `elasticsearch_process_cpu_percent`. Per-index rates from
  `elasticsearch_index_stats_*` jump after shard relocations or partial `_stats`: use them only to rank.
- While a logstash group lags, ES document counts are no proxy for the produce rate: read produce from kminion.
