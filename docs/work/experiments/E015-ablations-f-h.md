---
id: E015
title: Ablations F and H; call-type invocation arm of G
created: 2026-11-23
---

# E015 · Ablations F and H; call-type invocation arm of G

## Question

Is constrained local vocabulary extension worth its cost against a frozen vocabulary with aliases, is RRF with rule routing enough, and do conditionally triggered calls beat fixed calls at equal call budget? Serves component claims C2, C3, C5 and C6.

## Design

Narrowed by D011 to ablation F (revised 2026-11-30, before the first formal run; the routing and fusion arms of H are dropped as answered by E012, and the call-type invocation arm of G is the maintenance call's trigger precision). The title is kept for the file name.

| Item | Value |
| --- | --- |
| Question | Is local vocabulary extension, with or without the vocabulary-maintenance call (T032), worth its cost against a frozen vocabulary with aliases? Serves C5 and the call-type arm of C6 |
| Only factor changed | The writer's vocabulary policy; everything else is the main configuration (Qwen3-32B writer, session units; Qwen3-8B planner and answering; Qwen3-Embedding-0.6B) |
| Arms | `frozen-seed`: `unknown_predicates: drop` over the seed vocabulary (7 predicates) plus an alias table into it (arm 1 as assigned). `frozen-core`: `drop` over a frozen development core (the seed plus the 73 most widespread writer-added predicates, 80 in all, the writer's predicate-list capacity) plus an alias table into it (arm 1 variant, added because the rule yields no alias into the seed; see below). `local`: the main configuration (`configs/engines/grace.yaml`, inline local extension). `maintenance`: `configs/engines/grace-vocab-maintenance.yaml` (T032) |
| Alias tables | Built once by `grace.cli.ablation_f build-vocab` from the writer states of the shared final-writer development ingests (LoCoMo `E007-20261128T174115Z-1b02`, LongMemEval-S `E007-20261128T174321Z-ac51` and `-8bf2`, controlled sequences `E008-20261129T195639Z-9b86`; 125 histories, 1,842 writer-added names) by a mechanical lexical rule, no hand mapping and no evaluation readout: two names are one predicate when their lowerCamelCase tokens agree after dropping a leading auxiliary (has, have, is, are, does) and a third-person or plural `s` (tense kept); a name counts when used in at least 2 source histories. Result: no alias into the seed (the seed table keeps its 4 seed aliases), 11 into the core (for example `hasBudget` -> `budget`, `interests` -> `hasInterest`). Committed as `configs/experiments/E015/vocabulary-{seed,core}-aliases.yaml` with `vocabulary-construction.json`. Built on development data; held-out runs would need these tables fixed as committed. The D011 near-synonym clusters were not used (they stay a held-back check; the core keeps `hasHobby`, `hasInterest`, `likes` apart) |
| How a frozen vocabulary reaches the engine | The engine has no option for another seed vocabulary; the driver replaces `load_vocabulary` in `context/engine.py` and `context/pipeline/update/updater.py` for the duration of a stage (`ablation_f.arm_vocabulary`; no engine code changed). The version label (`v1-e015-seed`, `v1-e015-core`) is the seed label of every writer state and change set; `arm.json` in every run names the file and its SHA-256 |
| Benchmarks and splits (development only) | LoCoMo dev (conv-26, conv-49; 308 end-of-history reads, categories 1-4): ingest + read at 1,024 per arm. LongMemEval-S dev (the 67 histories of `ac51`): write side only (no LongMemEval-S judge before T035); the `local` arm reuses `ac51` (write path unchanged since its code except T032's option, which is off and tested to resolve exactly as before). Controlled sequences (T015 model-rendered dev set): set match under per-turn reading on the five rho-10 sequences (E010 v2), and the arm's writer over all 25 whole sequences for graph quality and linking |
| Predicate-linking probe (fixed before the runs) | On the 25 controlled sequences, against the generator's gold predicates. Anchor pairs: one-to-one matches of writer and gold claim occurrences on the same message with the same object and subject (E006 matcher, `graph_sequences.match_occurrences`). **Linking to gold**: share of anchor pairs whose writer predicate the E006 predicate matcher (lexical, then the `predicate-judge` of Qwen3-8B) judges equivalent to the gold predicate. **Consistency**: per (sequence, gold predicate), the anchor pairs after the first; share on the writer predicate of the first pair, i.e. how often later, differently worded expressions of one gold predicate end up on the same predicate. Anchor recall is reported beside them (a frozen arm drops claims). Held-back check on natural dialogue: the D011 near-synonym clusters, reported only |
| Schema growth | Per history: predicates added (at 25/50/75/100% of its messages), aliases and splits committed, distinct predicates used, accepted claim items (writer state `vocabulary`) |
| Prompt cost | Writer and maintenance tokens per history (call types `extract` and `vocabulary`, ledger category W) |
| Trigger precision | Committed aliases of the maintenance call judged SAME (E006 `predicate-judge`, Qwen3-8B: candidate as written vs alias target on the candidate's subject, object and message text; `judge-merges` probe) / maintenance calls; also / committed aliases. A `new` proposal or a split joins the candidate only to predicates the same call creates, so it merges no existing expressions; both are counted, not judged. On the controlled sequences also against gold: SAME when the gold predicate of the candidate's own claim is the majority gold predicate of the alias target's anchor-matched occurrences |
| Quality per read | LoCoMo rule-based F1 at 1,024 (registered); change-seq set match at 1,024 (registered); graph quality loose F1 on the 25 sequences (E006 scorer) |
| Comparisons and intervals | maintenance − local (primary), frozen-seed − local, frozen-core − local, maintenance − frozen-core. 95% percentile bootstrap, 10,000 resamples, seed 20261130: LoCoMo F1 read level; set match family cluster and read level; graph F1 and linking family cluster; schema growth and W tokens history level |
| Seeds and budget | Seed 0, temperature 0; display budget 1,024 |
| Config | `configs/experiments/E015-ablation-f.yaml` (arms, frozen-vocabulary construction, targets, readouts); arm configs under `configs/experiments/E015/` |
| Analysis | `python -m grace.cli.ablation_f analyse` (`src/grace/eval/analysis/metrics/vocabulary.py`) over a runs manifest |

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
- 2026-11-29: scope narrowed by D011 (user decision): ablation F only (frozen with aliases, current inline local extension, local extension with the T032 maintenance call), with the maintenance call's trigger precision as the call-type arm; the routing and fusion arms of ablation H are dropped as answered by E012. The Design table is to be revised accordingly before the first formal run.
- 2026-11-30: worker session `w01-E015` (directed by the integration owner of round 2026-11-29, no manager layer) on `task/E015-ablation-f`; Issue #214. Dependencies T032 (PR #212) and T025 done.
- 2026-11-30: Design table revised to the narrowed scope before the first formal run (`w01-E015`): four arms (the assigned frozen arm over the seed, a frozen development-core variant, local, maintenance), the alias-table rule and its result, the linking probe, trigger precision and comparisons fixed; config `configs/experiments/E015-ablation-f.yaml`.
