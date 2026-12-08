---
id: RCA-2026-10-21-prod-data-eni-detach-pod-dns-blackhole
title: Pods on one prod-data node lost all network after an ENA kernel panic during an ENI detach; the app logged DB name-resolution errors that looked like a database outage
started_at: 2026-10-21T13:40:00+07:00
ended_at: 2026-10-21T14:25:00+07:00
cluster: prod-data
alert: "ai-notify-api cannot reach its database: asyncpg gaierror [Errno -3] Temporary failure in name resolution"
services: [ai-notify-api, aws-node, ai-media-worker]
symptoms: [gaierror Errno -3, Temporary failure in name resolution, DB errors from pods on one node only, node Rebooted event, Ready never false, kernel panic in ena, ENI deleted, pod IP on no attached ENI]
keywords: [DNS failure, name resolution, database down, RDS, CoreDNS, VPC CNI, ipamd, ENI, WARM_ENI_TARGET, ENI churn, DetachNetworkInterface, DeleteNetworkInterface, ENA driver, kernel panic, Oops, node reboot, blackhole, pod network, OOM storm, rollout surge]
category: node
trigger: "13:38:05 ipamd detached a spare ENI from node ip-10-50-72-31; the ENA driver hit an Oops in the hot-unplug path, the kernel panicked and the node rebooted about 10 s later"
root_cause: "After the reboot ipamd re-adopted the half-detached ENI and handed its IPs to recreated pods, then the ENI was deleted at 13:43:10, so those pods had no path anywhere (not even to CoreDNS); WARM_ENI_TARGET=1 with the node's pod IPs just under what two ENIs hold made every rollout surge attach and then detach a third ENI"
status: verified
slack_thread: null
related: []
---
## Signals
- `ai-notify-api` logged asyncpg `gaierror [Errno -3]` for its database host from 13:40 to 14:25 ICT 2026-10-21;
  its `/health` stayed 200 and RDS logged nothing for it. Pods of other workloads on the same node whose IPs sat on
  another ENI worked throughout.
- Node `ip-10-50-72-31` (t3.xlarge, AL2023 kernel 6.12, VPC CNI with WARM_ENI_TARGET=1): a `Rebooted` event at about
  13:38; the Ready condition never changed.
- `ec2 get-console-output --latest`: an Oops in `ena_reset_reason_info_free [ena]` under `__ena_shutoff`, reached from
  the ACPI hot-unplug of the ENI, then a kernel panic.
- CloudTrail for that ENI: created and attached 13:36:20, DetachNetworkInterface 13:38:05,
  ModifyNetworkInterfaceAttribute 13:38:40 (ipamd re-adopting it after the reboot), DeleteNetworkInterface 13:43:10.
  The failing pods' IPs came from it and were on no attached ENI afterwards.
- ENI churn before the crash: 5 detaches from this node in about 30 minutes (13:08–13:38), each ENI living 1–2
  minutes. Pods holding IPs sat just under what two ENIs hold, so every surge from a rollout (several of
  ai-media-worker, one of ai-notify-api) needed a third.
- A memcg OOM storm (a media-processing container) hit the node seconds before the panic.

## How to confirm
1. kubernetes MCP `events_list` on prod-data for the node (events last 1 hour) → `Rebooted` minutes before the first
   error while Ready never went False; then `call_aws` `ec2 get-console-output --instance-id <instance> --latest` → an
   `ena` Oops and panic trace. Read it before the node is replaced.
2. kubernetes MCP `pods_list` for the node's pods and their IPs, and `call_aws` `ec2 describe-network-interfaces
   --filters Name=attachment.instance-id,Values=<instance>` → the failing pods' IPs are on none of the attached ENIs;
   the healthy pods' IPs are.
3. `call_aws` `cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=DetachNetworkInterface`
   from T-1h to T, without --max-results → several detaches for this instance within 30 minutes, the last one seconds
   before the reboot; the same ENI id then shows DeleteNetworkInterface a few minutes later.
4. kubernetes MCP `pods_log` of a failing pod and of a pod of another workload on the same node → name-resolution
   errors only where the pod IP came from the deleted ENI.

## Often confused with
- A database outage: RDS logged no error in the window, and `gaierror -3` is raised by the lookup of the host name,
  before any connection to the database is tried.
- CoreDNS or VPC DNS failure: pods on the same node with IPs on a live ENI resolved and connected fine; the broken pods
  could reach no address at all, CoreDNS pod IPs included.
- The OOM storm seconds before the panic: a memcg OOM kills a container, not the kernel; the panic trace is in the ENA
  hot-unplug path.
- A bad app release: the same image worked as soon as its pods were recreated with IPs on a live ENI (14:25).

## Timeline
- 13:08–13:38 five ENI attach/detach cycles on the node, driven by rollout surges.
- 13:36:20 a third ENI attached; 13:38:05 DetachNetworkInterface; ENA Oops, kernel panic, reboot about 10 s later.
- 13:38:40 ipamd re-adopts the half-detached ENI and hands its IPs to recreated pods; 13:40 first gaierror.
- 13:43:10 DeleteNetworkInterface: those pod IPs no longer exist anywhere in the VPC.
- 14:25 ai-notify-api redeployed, errors stop; 14:31 node cordoned and drained.

## Remediation
- Done: the affected workload was redeployed (14:25); the node was cordoned, drained (14:31) and replaced.
- Remaining: stop the ENI churn on small nodes: WARM_IP_TARGET / MINIMUM_IP_TARGET instead of WARM_ENI_TARGET=1, or
  prefix delegation (VPC CNI add-on configuration in the IaC repo). The other nodes of the same node groups churn the
  same way.
- Remaining: move the nodes on that kernel to a newer AMI; whether that fixes the ENA bug is not verified.

## Notes for next time
- "One pod cannot resolve or connect, its neighbours can": compare the pod IP with the node's attached ENIs before
  suspecting DNS or the database.
- A panic with a fast reboot leaves Ready true and only a `Rebooted` event, which is gone after an hour: read the
  console output and CloudTrail instead.
- `cloudtrail lookup-events` with --max-results returns only the newest page: a detach can look absent.
- Not verified: an earlier aws-node container restart in this node group may have been the same crash.
