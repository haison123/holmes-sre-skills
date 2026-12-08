---
id: RCA-2026-09-24-prod-core-node-ram-overcommit-503
title: prod-core node hung on overcommitted RAM; web-portal (1 replica) returned 503 and redis-cache (1 pod) was down for about 9 minutes
started_at: 2026-09-24T15:10:06+07:00
ended_at: 2026-09-24T15:21:10+07:00
cluster: prod-core
alert: "shop-web: HTTP 503 - Service Unavailable on https://app.example.com (UptimeRobot)"
services: [web-portal, redis-cache, order-admin, shop-api, memory-threshold-monitor]
symptoms: [UptimeRobot shop-web 503, app.example.com 503, "no active Endpoint", node NotReady, taint memory-threshold-reached, RedisConnectionException redis-cache, order-admin 500, redis-cache Pending waiting for EBS volume]
keywords: [node down, node hung, NotReady, cordon, memory-threshold-reached, memory overcommit, request below working set, MemAvailable, stopped reporting, 1 replica, single replica, Redis down, RedisConnectionException, EBS force detach 6 minutes, node terminated, new web-portal image]
category: node
trigger: "RAM of node ip-10-20-37-142 climbed from 14:46 as a new shop-api pod (request 1Gi) grew to about 7 GiB; at 15:10:06 it crossed 85% (taint memory-threshold-reached) and the kubelet stopped renewing its lease after 15:10:05"
root_cause: "Pods on the node used about 25 GiB of RAM but requested only about 7 GiB (redis-cache ~9 GiB on 512Mi, shop-api ~7 GiB on 1Gi), so the scheduler overpacked it; web-portal and redis-cache ran a single pod, so losing the node meant losing the service, and the Redis EBS volume was released from the dead node only after 6 minutes"
status: verified
slack_thread: null
related: [RCA-2026-09-10-prod-core-replica-replay-stall-orphan-backend]
---
## Signals
- Kong `logs-kong`, 15:10:15–15:21:10 ICT 2026-09-24: `api.example.com` order-admin ~250×500 (until 15:21:10),
  product-admin a dozen 500s, shop-api ~10×504 (15:10–15:11); `app.example.com` web-portal ~40×503 + 1×504
  (15:11:00–15:15:00); `vendor.example.com` vendor-portal a few 503s (15:13–15:14).
- Sentry order-admin: `RedisConnectionException` to `redis-cache.ops:6379` from 15:10 to 15:20 (~200 events "no
  connection became available"), then "Loading" 15:20–15:21 while the new Redis replayed its AOF.
- Node `ip-10-20-37-142` (m6i.2xlarge on-demand, default node group, 32 GiB): MemAvailable ~12 GiB at 14:45 → ~5.5 GiB
  at 15:03; its pods used ~25 GiB against ~7 GiB requested (3.5×). node-exporter stopped reporting after 15:09:30,
  the kubelet renewed its lease for the last time at 15:10:05.
- 15:10:06 `memory-threshold-monitor` added taint `memory-threshold-reached:NoSchedule` and cordoned the node, i.e.
  RAM ≥85%; seconds earlier it had tainted another node too (that node survived).
- EC2 `StatusCheckFailed` = 0 throughout: the hardware was fine, the node hung at the OS/kubelet level.
- redis-cache (Deployment, 1 pod, EBS PVC, AOF on): the replacement pod was Pending 15:13:50–15:19:50 because the
  volume was still attached to the dead instance; EBS CSI detached it at 15:19:50, and Redis was Ready at 15:20:20.

## How to confirm
1. `http_errors` es=core start=T-10m end=T+15m, no host filter → several prod-core services fail in the same minute
   (here web-portal 503, order-admin 500, shop-api 504): suspect a shared node before code or an image.
2. `prom_query` prometheus=core `kube_pod_info{pod=~"<pods of the failing services>.*"}` at T-5m → the pods share one
   node; then `node_health` cluster=prod-core node=<that node> start=T-30m end=T+10m → "stopped reporting" just before
   T, pods using 3× their request or more, and a new pod that grew by several GiB in the 30 minutes before.
3. `prom_query` prometheus=core `kube_node_spec_taint{key="memory-threshold-reached"}` from T-15m to T+5m → the node
   was tainted just before it went NotReady: RAM had reached 85%. No taint means this is not the same case.
4. `sentry_issues` project=<the client with Redis errors> start=T end=T+20m query=RedisConnectionException and
   `workload_health` cluster=prod-core workload=ops/redis-cache → Redis errors last until the new Redis pod is Ready; a
   new pod Pending for about 6 minutes is waiting for its EBS volume to detach from the dead node.

## Often confused with
- The new web-portal image (deployed 14:58): it ran 12 minutes without a restart, and every service with a pod on the
  node failed, not only web-portal.
- "The node still had free RAM" (MemAvailable ~5.5 GiB at 15:03): that sample is 7 minutes older than the hang.
  Prometheus carried the last value forward until 15:15 although node-exporter stopped after 15:09:30; the RAM
  evidence is the 85% taint at 15:10:06.
- Spot reclaim or hardware failure: the node is on-demand and EC2 status checks stayed 0; the instance was terminated
  only at 15:12:40 by the on-call engineer (CloudTrail `TerminateInstances`), after the node had hung.
- A few 504s on another host from 20 minutes earlier: before the incident and on another node.

## Timeline
- 14:46 a new shop-api pod lands on the node; MemAvailable ~12 GiB (14:45) → ~5.5 GiB (15:03).
- 15:10:05 last kubelet lease; 15:10:06 taint + cordon; 15:10:15 first 500 (Redis).
- 15:10:55 node NotReady, web-portal and redis-cache lose their endpoints; 15:11:40 uptime alert shop-web.
- 15:12:40 on-call terminates the instance; 15:13:10 node object deleted; 15:13:30 the ASG launches a new instance.
- 15:15:40 new web-portal Ready (last 503 at 15:15:00); 15:17 redis-cache edited in Rancher, request 512Mi → 10Gi.
- 15:19:50 EBS CSI detaches the Redis volume; 15:20:20 redis-cache Ready; 15:21:10 last 500.

## Remediation
- Done (same day, by hand in Rancher): redis-cache requests.memory 512Mi → 10Gi, limit 16Gi. This Deployment is not
  in git (not in the cluster's GitOps repo), so the change can be lost.
- Done (next day, in the cluster's GitOps repo): shop-api requests.memory 1Gi → 8Gi, limit 12Gi.
- Remaining: web-portal is still `replicas: 1`; raise it to at least 2 with node anti-affinity (its Deployment in the
  cluster's GitOps repo).
- Remaining: redis-cache is still one pod on one EBS volume; move it into the GitOps repo, then plan HA (replica +
  sentinel, or a managed Redis). Until then, losing its node costs at least 6 minutes of Redis (force detach).
- Remaining: review prod-core pods whose working set is many times their request (on this node, three more pods used
  5–8× their request).

## Notes for next time
- The same pattern (an overcommitted node taking a single-replica service with it) can recur on any node until
  requests match use.
- `memory-threshold-monitor` only cordons, it frees no RAM, and its logs do not reach ES. Who cordoned and when: EKS
  audit log `/aws/eks/<cluster>/cluster`.
- A console terminate without OS shutdown sends no FIN or RST: database sessions of the dead pods can linger as
  orphans and stall the read replica (see the related record).
- Unknown why the node went from just above 80% to hung in under a minute: the instance was terminated, so no kernel
  log.
- Not checked: a few 502s of order-admin half an hour later (looks unrelated), and whether Redis lost data (AOF on).
