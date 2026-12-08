---
id: RCA-2026-08-06-prod-core-logs-kong-consumer-ceiling-lag
title: traffic-analytics lag on logs-kong reached 1.75M; evening demand stayed above the group's fixed ceiling for about 4 hours, then a rollout during the backlog cut consumption
started_at: 2026-08-06T20:25:00+07:00
ended_at: null
cluster: prod-core
alert: "Why is consumer group traffic-analytics more than 1M behind on logs-kong tonight? (seen on the lag dashboard, no alert rule)"
services: [traffic-analytics-worker, urep-core, tracking-api]
symptoms: [kminion consumer group lag, logs-kong lag 1.75M, consume flat at about 600 msg/s, produce 660-720 msg/s, group members 12 to 6, group generation id is not valid]
keywords: [consumer lag, kafka lag, consumer ceiling, throughput ceiling, per-partition ceiling, hot partitions, sequential processing, Redis round trips, rebalance, rollout, add replicas, add partitions, uReplicator lag, CORS preflight, OPTIONS, demand above capacity, S3 errors]
category: kafka
trigger: "Produce on Kafka core logs-kong held 660–720 msg/s from 20:30 to 00:30 ICT, above the group's ~600 msg/s ceiling for about 240 minutes (other days at most ~120); a rollout of all 12 pods at 01:50–02:35 then cut consume to 150–400 msg/s"
root_cause: "traffic-analytics-worker handles each partition strictly in sequence at about 16 ms per message (dependent Redis round trips), so the group caps at about 60 msg/s per partition × 10 partitions that carry data; more pods cannot help (12 pods for 12 partitions, and uReplicator feeds only 10 of them)"
status: verified
slack_thread: null
related: [RCA-2026-09-03-prod-core-es-hot-heap-breaker-log-lag]
---
## Signals
- Kafka core, topic `logs-kong`, group `traffic-analytics` (ICT): lag 0 at 20:25 on 2026-08-06, ~650k at 22:30,
  ~1.3M at 00:30 on 08-07, ~1.75M at 02:55. The 7 days before peaked under 100k.
- Produce (deriv of the high-water mark) 660–720 msg/s from 20:30 to 00:30; consume flat at ~600 msg/s throughout.
  Per partition: 10 partitions at ~60 msg/s each, partitions 10 and 11 at a few msg/s.
- A flat rate, equal within ±1 msg/s on 10 pods on different nodes, is a sequential loop per partition (~16 ms per
  message), not a saturated shared backend. Pods 12/12 Running, 0.05–0.15 cores each (~2 ms of CPU per message), no
  CFS throttling, 0 restarts; network RX of tens of KB per message (all Redis), linear across rates.
- Minutes with produce above the ceiling: ~240 that night, under 60 on most days, at most ~120 on any other day of
  the last 4 weeks. The area between produce and the ceiling predicts ~1.25M of lag; ~1.3M was measured at 00:30.
- 01:50–02:35 rollout of `analytics/traffic-analytics-worker` (two image tags in a row): all 12 pods restarted, group
  members on the topic fell from 12 to about 6, consume dropped to 150–400 msg/s, lag rose from ~1.3M to ~1.75M.

## How to confirm
1. `prom_query` prometheus=core start=T-6h end=T+2h, `sum(deriv(kminion_kafka_topic_high_water_mark_sum{topic_name="logs-kong"}[15m]))`
   and `sum(deriv(kminion_kafka_consumer_group_topic_offset_sum{group_id="<group>",topic_name="logs-kong"}[15m]))` →
   consume flat at one level while produce sits above it. Same hours on 3 earlier days: this night has by far the most
   minutes above that level, and the lag ≈ the area between the lines.
2. `prom_query` prometheus=core `sum by (partition_id) (deriv(kminion_kafka_topic_partition_high_water_mark{topic_name="logs-kong"}[1h]))`
   → 10 of 12 partitions carry data; `workload_health` cluster=prod-core workload=analytics/traffic-analytics-worker →
   as many pods as partitions, CPU far below a core, no restarts: an I/O-bound ceiling that more pods cannot raise.
3. `changes` cluster=prod-core start=T end=T+8h, then `prom_query` prometheus=core step=1m
   `sum(kminion_kafka_consumer_group_topic_members{group_id="<group>",topic_name="logs-kong"})` → a rollout of the
   consumer while lag is high, members below the partition count and consume collapsing in the same minutes.
4. `es_count_including_frozen` es=core index=logs-k8s-* start=T end=T+8h interval=10m query=`kubernetes.pod_name.keyword:traffic-analytics-worker* AND "generation id is not valid"`
   → errors only inside the rollout window: a side effect of the rebalance, not the cause.

## Often confused with
- uReplicator lag on route `use1-apse1-0`: lag ÷ `ureplicator_worker_consumer_records_consumed_rate` ≈ half a minute
  every day, a fixed delay, not a backlog; its producer was starved (empty queue, request latency in tens of ms).
- The image deployed the day before: the ceiling in saturated windows was ~590 msg/s before and ~605 after: no
  regression.
- Redis network throttling (ElastiCache `NetworkBandwidthOutAllowanceExceeded`, chronic): nights that coped and nights
  that choked had about the same throttled counts, and server latency stayed around 10 µs.
- Too few pods or partitions: 12 pods for 12 partitions already. More core partitions do nothing: uReplicator fills
  them one to one from the 10 partitions of the source topic on Kafka web.
- Another group on the same topic lags every night on its own, smaller ceiling: chronic, not part of this incident.
- "S3 errors" or `group generation id is not valid` in the pod logs: both exist only inside 01:50–02:35, side effects
  of the rollout (startup and rebalance).

## Timeline
- 20:25 lag starts to rise; 20:30–00:30 produce 660–720 msg/s against a flat ~600 msg/s consume.
- 22:30 lag ~650k; 00:30 (08-07) lag ~1.3M, produce falls back to the ceiling and the lag holds.
- 01:50–02:35 rollout of traffic-analytics-worker, members 12 → ~6, consume 150–400 msg/s.
- 02:55 lag peaks at ~1.75M, then falls once all 12 members are back.

## Remediation
- Done (a few days later): the source topic `logs-kong` on Kafka web went from 10 to 12 partitions; uReplicator
  mirrored the new ones only after they were added on its controller by hand.
- Done (later): Kong stopped logging the CORS preflight of the tracking host (an OPTIONS-only route with file-log to
  /dev/null, in the web cluster's GitOps repo). That host was about 80% of the topic with one OPTIONS per POST,
  so OPTIONS were ~40% of it: peak demand drops from ~700 to ~420 msg/s.
- Remaining: overlap or batch the per-message chain of dependent Redis lookups, a code change. In the cluster's GitOps
  repo the worker's memory request is far below its use with no limit, and git pins an older image than the one
  running, so a sync would roll it back. No alert rule watches this lag.

## Notes for next time
- While a group keeps up, consume = produce and only shows demand: the ceiling is visible only while saturated, so
  measure it in windows where lag is above ~30k and rising. Use deriv, never rate, on kminion gauges (a scrape missing
  a partition reads as a counter reset: rate swung by 10× over one steady hour).
- Access-Control-Max-Age cannot remove the preflights: every tracking URL has a unique timestamp in its query string,
  so the browser's preflight cache never hits.
- uReplicator does not pick up a partition increase of a source topic (its controller only logs a periodic WARN). The
  source keeps about 1 day: expand on the controller within hours or the new partitions' data is lost.
- Not explained: the ceiling moves 10–15% between nights; neither the deploy nor the Redis throttle accounts for it.
