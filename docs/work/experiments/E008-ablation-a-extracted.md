---
id: E008
title: Ablation A on extracted graphs
created: 2026-11-23
---

# E008 · Ablation A on extracted graphs

## Question

With extracted graphs, how much stale content reaches the answering LLM under each strategy, and how much of it is due to extraction and not to detection? Serves RQ2.

## Design

Written on 2026-11-29 before the first formal run (worker session `w01-E008`, Issue #202). E003 (PR #201) is the template: same sequences, arms, schedules, instance definition, change types, statistics and rebuild pricing; what changes is the graph the views are maintained on (the writer's) and the second reference (the event log, through an alignment of the writer's graph to gold keys).

| Item | Value |
| --- | --- |
| Benchmarks and splits | Controlled change sequences, development families only: the 25 sequences (5 families, 200 messages, densities 1, 3, 10, 30) of `T015-devmodel-20261125T192037Z` read with the inline benchmark config of E003 (manifest `9b147185…` verified). No held-out data |
| Extracted graphs | One shared harness `ingest` run of the 25 sequences with GRACE's main configuration (`configs/engines/grace.yaml`: writer Qwen3-32B at port 8253, session units, prompt `extract-claims` `44bf11d6`, current engine with the PR #195 fixes). No existing run covers all 25 sequences with the final writer (E006 `ee5e` and E007 `456a` together cover 15, at `dee3edb`). Every message is written, then `finish()`; no read happens during the ingest, so extraction units are whole sessions. The writer stamps one change set per message version, and the replay commits each at its version: a read at r sees the claims of messages up to r, extracted with their whole session as context (a deployed per-turn system would flush the open unit before each read; extraction latency is not studied here) |
| Gold graphs | As E003: built from the event log, cross-checked against the stored graph and the generator's labels |
| Alignment (matching rule) | E006's claim-occurrence matching, unchanged (`graph_sequences.match_occurrences`, loose level): a gold and a writer occurrence match when on the same message, with the same object (`same_name`), the same subject unless the gold subject is a task entity, and an equivalent predicate (E006's `PredicateMatcher`, method `judge`: normalised or lexical equality, else the Qwen3-8B predicate judge, prompt `predicate-judge`, at port 8252; calls in the probe's `calls.jsonl`); one-to-one per message, highest score first. From the matched pairs: (a) **claim map**: writer claim -> gold claim (majority over its matched occurrences); (b) **binding map**: an entity-predicate gold binding (V1..V3) -> the majority writer (subject representative, predicate) over the pairs whose gold claim has the binding's subject and predicate; a task binding (V4..V6, gold task `k<n>`) -> V4..V6 on the majority writer subject over the pairs whose gold subject is the task, the speaker entities `user` and `assistant` excluded. A gold binding with no such pair has no writer view (`unbound`). The maps use the whole sequence (an experimenter's choice of which views are resident, as E003 chooses the gold bindings). The probe also writes E006's graph-quality summary of the same matching (`graph_sequences.score_run`) |
| Resident views | One per gold binding, on its writer binding, family from the gold template; built at L0 on the extracted graph and resident afterwards; view settings as E003 (`state_speaker: user`, `choice_predicate: selectedService`), the store following the writer's vocabulary in force (`LocalVocabulary.at`). Two gold bindings may map to one writer binding; each keeps its own instance. Template rendering, no model call |
| Systems and baselines | The nine arms of `configs/views/staleness.yaml` and the repaired variants of the three unsound arms (as E003; repaired against re-query on the extracted graph), each on its own view store over the same extracted graph |
| Read schedules | As E003: primary per turn (every version after L0), secondary native (A20d1 at density 10, U10 otherwise) |
| Graph-level reference | As E003, on the extracted graph: re-query of the arm's own view at r, compared by answer, witness and evidence fingerprints; missed, carried, over-marked as E003 |
| End-to-end reference | The event log. Per instance (read r, gold binding b, interval (r_prev, r]): the gold view of b is evaluated on the gold graph at r_prev (G0) and at r (G1); event-log level = `compare(G0, G1)` (answer, citation or none; cross-checked against the generator's labels). The gold change is ΔW+ = witness claims of G1 not in G0 and ΔW− the reverse; ΔE+ / ΔE− the same for evidence message IDs. A writer view V reflects the change when, with M(V) the gold claims its witness claims map to (claim map) and E(V) its evidence message IDs: for answer staleness ΔW+ ⊆ M(V) and ΔW− ∩ M(V) = ∅ (if both ΔW are empty, the evidence test); for citation staleness ΔE+ ⊆ E(V) and ΔE− ∩ E(V) = ∅. **End-to-end miss**: event-log-stale and the served view after the arm's read (S) does not reflect the change; an unbound binding is always a miss. **Extraction-induced**: the re-query of the writer view at r (Q) does not reflect it either (or unbound). **Detection-induced**: Q reflects it and S does not. For the sound arms and the repaired variants (the re-query trajectory) S = Q whenever the arm did not miss at graph level, so their end-to-end misses split exactly into the two parts. Cause of an extraction-induced miss (first that applies): `unbound`; `add_unextracted` (a ΔW+ gold claim has no aligned writer claim in the sequence); `add_not_in_view` (aligned, but not in Q: other predicate, subject or not current); `removal_not_reflected` (a ΔW− claim's writer counterpart still in Q, e.g. no supersession); `citation_not_reflected`; `other` |
| Change types | As E003 (generator labels of the gold binding over the interval: C1..C7, `none`, `mixed`; focus macros secondary); template family (V1..V6) and sequence family as further strata |
| Metrics | (1) graph-level miss and over-marking rates of every arm against re-query on the extracted graph (as E003); (2) end-to-end miss rate against the event log (over event-log-stale instances); (3) its split into extraction-induced and detection-induced misses, the extraction-induced share, and the causes; (4) rebuilds, units rendered and rebuild tokens priced from E005 (as E003); (5) answer and citation staleness separately throughout; (6) the confusion of event-log level and extracted-graph level per instance (stale in the log but not in the graph: missed changes; stale in the graph but not in the log: spurious changes); (7) sensitivity S1/S2 below; (8) alignment coverage: bound bindings, gold claims with an aligned writer claim, and E006's graph-quality summary; (9) secondary: D008 contrasts recomputed on extracted graphs |
| Statistics | As E003: cluster bootstrap over sequences clustered by template family (5 clusters, D002), 10,000 resamples, seed 20261129, 95% percentile intervals; sensitivity: sequence as the unit. Paired contrasts over the same event-log-stale instances (identical across arms) |
| Decision rules | Soundness: the six sound arms must have 0 graph-level misses on the extracted graph; any miss is a bug and stops the report. RQ2 narrowing (plan 4.2): narrowed if the upper bound of the 95% family interval of the paired end-to-end miss difference `claim_pattern` − X is ≥ 0 for X = `used_claims@repaired` or `used_claims_patterns@repaired`; the staleness result is then stated for gold graphs and the bottleneck reported as extraction (D009 evidence). E003 and E008 rows are compared but no further rule is set |
| Sensitivity (user decision 2026-11-29) | Instances whose interval contains a flagged message are dropped (all bindings of that sequence and read point). S1: the 8 messages labelled `missing` or `extra` in `docs/research/annotations/sequence-audit/labels-agent-m01-T016.csv` (agent pre-annotation, not the human audit). S2: S1 plus the T016 program-scan pattern over the whole development set: a `past`-skeleton message whose events add a `livesIn` or `homeAirport` claim and whose text matches "was/were in/at" (residence or home airport rendered as a stay) |
| Seeds and budget | Writer and judge at temperature 0, seed 0; replay deterministic given the ingest and the verdicts; bootstrap seed 20261129. One ingest run (Qwen3-32B, shared server), one probe per schedule (CPU plus judge calls) |
| Config | `configs/experiments/E008-ablation-a-extracted.yaml` |
| Driver | `uv run python -m grace.cli.ablation_a_extracted ingest --config <config> --base-url <8B> --embed-url <emb> --writer-url <32B>`; `probe --config <config> --ingest <ingest run dir> --schedule <per_turn|native> --judge-url <8B>`; `summary --config <config> --run <probe run dir>` (analysis in `eval/analysis/metrics/ablation_a_extracted.py`, reads run files only). The replay reuses E003's `replay_sequence` logic; E003 code and tests are unchanged |

## Acceptance

- [ ] Every number traces to a run report.

## Runs

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |

## Results

Not run.

## Conclusion

Pending.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-29: worker session `w01-E008` (directed by the integration owner of round 2026-11-29, no manager layer) on `task/E008-ablation-a-extracted`; Issue #202. Dependencies T022, T019, E003 done. User decision of the same day: runs on development data before T016's human audit, with T016's agent-flagged mismatching messages as a sensitivity analysis.
