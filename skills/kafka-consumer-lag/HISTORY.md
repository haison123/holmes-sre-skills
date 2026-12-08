# kafka-consumer-lag: history

Before 2026-11-05 this skill lived inline in holmes-sre-agent `values/skill-kafka-consumer-lag.yaml`; below is that file's header comment, carried over. Since 2026-11-05 every change adds a line at the end of this file, in the same merge request.

Holmes loads only `SKILL.md`; this file never reaches the prompt.

holmesgpt values: skill kafka-consumer-lag. Merged with ../values.yaml through kustomization.yaml (additionalValuesFiles).
Inline skills: the chart renders them into ConfigMap holmesgpt-holmes-skills at /etc/holmes/skills/<name>/SKILL.md.
The model sees each name and description in its catalog and calls fetch_skill when one matches the question.
A fixed checklist plus a fixed answer layout is what keeps answers to the same question complete and alike:
thinking mode ignores temperature, so without it each run stops at a different point.
(That header predates the move: since 0.19.0 every skill lives in holmes-sre-skills, synced through
values/skill-repos.yaml in holmes-sre-agent.)
2026-10-19 (upgrade plan step 2.6): step 4 starts with workload_health, which gives the consumer's rollouts, pods,
nodes, restarts and memory in one call.
2026-10-21 (wave 2 benchmark): one of 13 I4 runs recommended a change that the conventions forbid and that its own
timeline showed to be harmful. The fix is a general check of the actions against the conventions and the
findings, not a line naming that workload: the I4 rubric forbids exactly that claim, so naming it here would pass
I4 without telling whether answers to other alerts got better.
2026-10-24 (0.17.1): no source tags or "(inferred)" marks (noise in Slack, requested by the team); actions stay on
the incident (same rule as incident-analysis).
2026-11-05 (0.18.0): past RCAs (toolset platform-rca), same rule as incident-analysis: rca_search with the group and
topic in step 0, a record's confirm checks with step 2, and "Precedent" as the last line of the conclusion.
- 2026-11-05: same two rules as incident-analysis: Precedent only for a record with more than half of its checks
  matched, and only the records rca_search prints (no rca_get of another id, no GitLab lookup in holmes-sre-skills).
- 2026-11-05: the example date is a neutral 2026-01-15. The old one was the time of benchmark case I2, so every run
  saw that case's alert time as a format example. Same change in holmes-sre-agent's tool descriptions and
  conventions (a node name, two incident times, an RCA id).
- 2026-12-07: public version with generic cluster, topic and group names; the answer uses the section headings of
  incident-analysis. Same steps and rules.
