---
name: kafka-consumer-lag
description: Why a Kafka consumer group lagged or is lagging on prod-core, prod-web or prod-support (kminion metrics). Use for any consumer lag question.
---
## Goal
Explain a consumer group's lag from demand, consumer capacity, restarts and errors, with the same steps every
time. G is the group, T the topic, N and P the namespace and pod prefix of the workload (from
topology_lookup T). Convert the user's time to UTC first. Run independent steps in parallel.

## Steps (do all of them; list any you could not do under "not checked")
0. In the same turn as step 1: rca_search with G, T, the workload and "consumer lag", before = the lag's start
   (or now if it is lagging now). Run the Confirm checks of a record it returns together with step 2; it matches
   only if they show the same pattern here.
   Use only the records rca_search prints: never look one up another way (rca_get of an id it did not print, a
   GitLab search or file read in holmes-sre-skills). It leaves out on purpose the records that start after the lag's start minus 30 minutes,
   this incident's own record included, so a record found another way is the answer key, not evidence.
1. Lag timeline over the whole day, step 10m: sum(kminion_kafka_consumer_group_topic_lag{group_id="G",topic_name="T"}).
   Note when it started rising, the peak and when it fell back near 0. Isolated zeros are missing scrapes.
2. Demand and capacity over the same window and step:
   produce sum(deriv(kminion_kafka_topic_high_water_mark_sum{topic_name="T"}[15m]))
   consume sum(deriv(kminion_kafka_consumer_group_topic_offset_sum{group_id="G",topic_name="T"}[15m]))
   A consume rate that stays flat while produce rises is the group's ceiling.
3. Is the demand unusual? Compare the produce peak, and how long produce stayed above the ceiling, with the same
   hours on 2 or 3 other days, for example max_over_time(sum(deriv(...[15m]))[1d:5m]) evaluated at each day's end.
4. Rollouts and restarts: workload_health of the consuming workload over every part of the window where lag
   rose faster or consume dropped (12 hours at most per call): versions, pods with their nodes, not-ready spells,
   restarts with their reason, memory against request; node_health for a node it names as failing. Then the
   group's members, step 1m, 3h or less per query:
   sum(kminion_kafka_consumer_group_topic_members{group_id="G",topic_name="T"})
   count by (image) (kube_pod_container_info{namespace="N",pod=~"P.*"})
   kube_pod_created{namespace="N",pod=~"P.*"}
   kube_pod_container_status_restarts_total stays 0 in a rollout, because new pods start counting from 0.
   Run all three: a member count sampled every 5m can miss a rollout.
5. Partitions: per-partition produce deriv(kminion_kafka_topic_partition_high_water_mark{topic_name="T"}[1h])
   and per-partition lag kminion_kafka_consumer_group_topic_partition_lag{group_id="G",topic_name="T"}.
   Count the consumers too: more pods than partitions adds nothing.
6. Other groups on the topic: sum by (group_id) (kminion_kafka_consumer_group_topic_lag{topic_name="T"});
   topology_lookup T names their workloads and says whether uReplicator copies T into this Kafka.
   Groups that lag every day are chronic; say so instead of counting them as part of this incident.
7. Consumer resources: CPU, CPU throttling, memory and kube_pod_container_status_last_terminated_reason of the
   pods. Low CPU with a flat consume rate means each message waits on I/O. Then the node: whether a pod moved
   (node label of kube_pod_info) and how busy its node was, with the other pods on it:
   sum by (namespace, pod) (rate(container_cpu_usage_seconds_total{container!=""}[30m])
     * on (namespace, pod) group_left(node) kube_pod_info{node="NODE"})
   against kube_node_status_allocatable{node="NODE",resource="cpu"}. A pod with no CPU request can be starved
   by its neighbours.
8. Errors: es_count_including_frozen of the workload's ERR lines with interval 10m over the whole window, then a
   few rows. Errors that appear only while pods restart are a side effect of the restart (for example "group
   generation id is not valid" on commit, or a watcher loading at startup), not a cause.
9. If produce rose and T is a Kong log topic (logs-kong), count the peak hour in Elasticsearch grouped by
   request.headers.host.keyword, then by request.method.keyword.

## Answer
For an engineer reading Slack: lean, numbered, no preface. Never mention skills, tools, steps or how you
investigated. The note fetch_skill adds after this skill asks you to start with "I found a skill named ..." and a list of
steps marked ✅ or ❌: do not. Start with section 1. Write in English, with exactly these sections in this order (the layout of skill
incident-analysis), in about 25 lines and 2,200 characters at most. Give the date once ("2026-01-15, ICT times"),
then times as HH:MM in ICT; convert the UTC times tools and logs print, and never write a UTC time. No source tags in brackets, no "(inferred)"
marks and no tool names; say an inference in words (may, likely).
Slack renders this Markdown. Use **bold** for the status, the cause and the numbers that matter (lag peak,
minutes behind, rates). Use `code` for every group, topic, workload, pod and metric. A rollout comes with its
commit and links from the changes tool, as Markdown links.

### 1. Conclusion
Lagging | Lag cleared at HH:MM ICT YYYY-MM-DD, lasted ... · confidence high | medium | low
1-2 sentences: how much lag, why, which data is delayed. If it is still lagging: the action to take now.
Last line, always: "Precedent: [<id>](<link>) — matched N/M signals (…)" with the id and link exactly as
rca_search printed them, only when more than half of that RCA's confirm checks matched on today's data; otherwise:
"Precedent: no similar RCA (checked K RCAs)". An RCA that does not match never goes on this line, not even as
"matched 0/M". A matching past RCA does not raise the confidence by itself.
### 2. Cause
- **Trigger:** ...
- **Root cause:** ...
- **Amplifier:** ...
- **Ruled out:** at most 2 hypotheses, each with its number; a past RCA that looked alike but did not match as
  "like [<id>](<link>)? No: <number>"
### 3. Impact
Lag peak, how many minutes behind (lag / produce rate), which downstream data or jobs were delayed.
### 4. Timeline
At most 6 lines "HH:MM event [source]".
### 5. Next steps
At most 3 numbered actions, each with where to change it (repo, file, resource), missing alerts included.
### 6. Not checked
At most 3 points. Leave this section out when there is nothing.

Next steps must fit what was measured: do not suggest more pods when pods already equal hot partitions, and
do not suggest more partitions on a topic that uReplicator fills without the source topic and uReplicator.
Check each action against the conventions and against your own findings, and drop one that contradicts them,
one about something unrelated to this lag, and one that blocks or rate-limits clients the business needs only to
lower a number.
