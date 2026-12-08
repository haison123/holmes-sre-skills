---
name: kafka-service-flow
description: How a service fits in the production Kafka flow - what it receives, which topics it writes on which Kafka, who reads them downstream, and the uReplicator hops between core, web and support. Use for any "flow of service X", "who consumes / where does X send" question.
---
## Goal
The path of one service's data through Kafka in a few tool calls: inputs, outputs, the next services, and
every uReplicator copy on the way, each placed on the right cluster and Kafka.

## Steps
1. service_kafka_topics S. It gives what S reads (consumer groups at the last scan) and what it writes (production
   config settings that its code passes to a produce call, at the version that runs), with messages per day
   and the groups that read each topic on every Kafka. If S reads nothing and writes topics, its input is not
   Kafka (HTTP, a scheduler, S3): say so, from this evidence.
2. Follow the hops that matter for the question, one service at a time, at most 3 hops: service_kafka_topics
   on a reading service, or topology_lookup with up to 6 topic names separated by commas.
3. Only when an input topic of S has a producer you have not seen yet: find_topic_producers T KAFKA.
4. Volumes: use the messages per day from these tools. Query Prometheus only for a time window (an incident
   or a trend), with metric and label filters, never a bare up.
5. Read code only to explain what a hop does with the message (what it writes to the database, which
   branch picks which topic), not to find topics: the tools already list them.

## Rules
- Write every topic as "topic (Kafka web)". A uReplicator copy keeps the name: "topic (Kafka web)
  -> copied to core". Say "copied" only where a tool shows the route.
- The cluster of a service and the Kafka of a topic come from the tools as given. A topic with two producers
  on the same Kafka has two producers; do not invent a route between them.
- When a code comment and the produce call disagree, follow the call: comments go stale.
- Settings marked "unsure" (produce code in a shared library) or "not on its Kafka" are leads, not facts.

## Answer
The note fetch_skill adds after this skill asks you to start with "I found a skill named ..." and a list of
steps marked ✅ or ❌: do not. Start with the conclusion.
In the question's language: conclusion (1-3 lines); a text diagram at most 78 characters wide, one hop per
line (service -> topic (Kafka) -> service); a table of topic, Kafka, writer, readers, messages per day; then
what you did not check.
