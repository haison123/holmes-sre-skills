---
id: RCA-2026-08-19-prod-web-kong-log-hostpath-diskpressure
title: kong-gateway on prod-web piled up about 2,800 Evicted pods; the Kong access log on a hostPath was never rotated and filled two nodes' disks
started_at: 2026-08-19T08:15:00+07:00
ended_at: 2026-08-19T16:10:00+07:00
cluster: prod-web
alert: "kong/kong-gateway on prod-web is 5/6 ready with about 2,900 pods, most of them Evicted"
services: [kong-gateway, fluent-bit, kong-log-rotate]
symptoms: [Evicted pods, DiskPressure, "The node had condition: [DiskPressure]", eviction loop, deployment 5/6, nodefs.available, /var/tmp/kong.log, disk-pressure taint flapping]
keywords: [disk pressure, DiskPressure, eviction, evicted, ephemeral-storage, hostPath, log rotation, kong.log, file-log, Kong access log, fluent-bit tail, Rotate_Wait, podAntiAffinity, taint flapping, image garbage collection, node disk full]
category: node
trigger: "Two prod-web nodes reached the kubelet eviction threshold (nodefs.available below 15 GiB of 150 GiB) as /var/tmp/kong.log grew about 1.3 GB per hour per node"
root_cause: "The global Kong file-log plugin writes every request to /kong/kong.log, a hostPath (/var/tmp) that nothing rotated; hostPath bytes belong to no pod, so evicting pods freed nothing, the DiskPressure taint flapped, and the required anti-affinity kept placing the 6th kong-gateway replica on the pressured nodes"
status: verified
slack_thread: null
related: [RCA-2026-08-06-prod-core-logs-kong-consumer-ceiling-lag]
---
## Signals
- Namespace `kong` on prod-web: Deployment `kong-gateway` 5/6 ready with about 2,900 pods (~2,800 Evicted, ~100
  Completed); every failed pod sat on node `ip-10-30-41-17` or `ip-10-30-88-203`, a new one every few seconds.
- Both nodes in DiskPressure with nodefs.available bouncing around the 15 GiB threshold, so the
  `node.kubernetes.io/disk-pressure` taint came and went. Kubelet image GC had already left under 1 GB of images.
- `/kong/kong.log` in the kong-gateway proxy container = host `/var/tmp/kong.log`: 45–110 GB on nodes up
  1.5–3.5 days, growing about 1.3 GB per hour on every node that runs kong-gateway, with no rotated sibling.
- Pipeline: global KongClusterPlugin `file-log` (path /kong/kong.log, reopen true) → fluent-bit DaemonSet tail input
  (no DB, default Rotate_Wait of 5 s, a small Mem_Buf_Limit) → Kafka web topic `logs-kong`.

## How to confirm
1. `node_health` cluster=prod-web node=<node with evicted pods> start=T-12h end=T → free disk falling in a
   straight line (~1.3 GB/h) down to the eviction threshold, DiskPressure as many short ranges, and a long list of new
   and failed pods.
2. `prom_query` prometheus=web `count by (node) ((kube_pod_status_phase{namespace="kong",phase="Failed"} == 1) * on (namespace, pod) group_left(node) kube_pod_info)`
   → thousands of failed kong-gateway pods on 1–2 nodes, none elsewhere.
3. `prom_query` prometheus=web `min by (kubernetes_node) (node_filesystem_avail_bytes{mountpoint="/"})`
   start=T-3d end=T → every node that runs kong-gateway loses ~1.3 GB/h at the same slope until it is replaced; nodes
   without it stay flat.
4. kubernetes MCP `resources_get` KongClusterPlugin `file-log` and Deployment `kong/kong-gateway` → path
   `/kong/kong.log` on a hostPath volume `/var/tmp`; `resources_list` DaemonSet in `kong` → no rotator (or, since
   the fix, `kong-log-rotate`, whose logfmt lines `rotated` / `rotate_skipped reason=...` say whether it still works).

## Often confused with
- A pod filling its own ephemeral storage: the kubelet evicted every pod on the node and image GC left under 1 GB of
  images, yet available stayed at the threshold. hostPath bytes are charged to no pod, so eviction frees nothing.
- A broken Kong release: 5 of 6 replicas served from other nodes; only the 6th slot failed, and only on the two
  pressured nodes (required anti-affinity: one kong-gateway per node).
- A scheduler bug: the taint drops whenever available crosses back over the threshold, the scheduler binds the pod in
  that gap and the kubelet rejects it ("The node had condition: [DiskPressure]"); the ReplicaSet recreates it, over and
  over.

## Timeline
- Previous 1.5–3.5 days: kong.log grows about 1.3 GB per hour on each Kong node.
- 08:15 thousands of Evicted kong-gateway pods noticed; deploy 5/6; two nodes in DiskPressure.
- 10:05 cause found: `/var/tmp/kong.log` at ~110 GB on a pressured node, no rotation on any node.
- 13:40 rotator DaemonSet deployed through ArgoCD.
- 16:10 first rotations clean (unread 0, fluent-bit followed the new file within a minute); both nodes out of pressure.
- Next day: fluent-bit kong input patched by hand.

## Remediation
- Done (same day): ArgoCD app `kong-log-rotate` in the cluster's GitOps repo, a busybox DaemonSet in `kong` (hostPID,
  SYS_PTRACE + FOWNER, system-node-critical) run every hour: `mv` at 4 GiB only when fluent-bit's read offset (/proc
  fdinfo `pos`) is within 1 MiB of the file size, sampled twice; keep 2 rotated files, at most 12 GiB; below 10% free
  disk, rotate without that guard and delete every rotated file.
- Done (next day, by hand): fluent-bit kong tail input with a `DB` offset file, `Refresh_Interval 30`, a longer
  `Rotate_Wait` and `Buffer_Max_Size 512k` (a line over the 32k default had been dropped).
- Remaining: the fluent-bit Helm values are in no git repo, so a `helm upgrade` reverts that patch; move the release
  into the cluster's GitOps repo.
- Remaining: log less. About 40% of the lines are CORS preflight OPTIONS of the tracking host.

## Notes for next time
- Kong 3.x file-log with reopen=true opens the path again on every request, so a rename rotation is clean. fluent-bit 4.0
  purges a rotated file after Rotate_Wait even with unread bytes (only a warn "purged rotated file while data ingestion
  is paused"), hence the read-offset guard. Manual cleanup: mv, check fluent-bit for that warn, then rm.
- The fluent-bit image is distroless: inspect the file from a kong-gateway pod (proxy container, /kong/). crictl is
  not on PATH on the nodes.
- Daily rotation with 3 kept files would hold ~125 GB at ~31 GB per day: too much for a 150 GiB disk.
- Old noise in fluent-bit, not related: tail errors on a missing audit-log path, and "cannot increase buffer
  max=32000" from the kubernetes filter.
