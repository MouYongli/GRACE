---
id: E015
title: Ablations F and H; call-type invocation arm of G
created: 2026-11-23
---

# E015 · Ablations F and H; call-type invocation arm of G

## Question

Is constrained local vocabulary extension worth its cost against a frozen vocabulary with aliases, is RRF with rule routing enough, and do conditionally triggered calls beat fixed calls at equal call budget? Serves component claims C2, C3, C5 and C6.

## Design

Narrowed by D011 to ablation F (revised before the first formal run; the routing and fusion arms of H are dropped as answered by E012, and the call-type invocation arm of G is the maintenance call's trigger precision). The title is kept for the file name.

| Item | Value |
| --- | --- |
| Question | Is local vocabulary extension, with or without the vocabulary-maintenance call (T032), worth its cost against a frozen vocabulary with aliases? Serves C5 and the call-type arm of C6 |
| Only factor changed | The writer's vocabulary policy; everything else is the main configuration (Qwen3-32B writer, session units; Qwen3-8B planner and answering; Qwen3-Embedding-0.6B) |
| Arms | `frozen-seed`: `unknown_predicates: drop` over the seed vocabulary (7 predicates) plus an alias table into it (arm 1 as assigned). `frozen-core`: `drop` over a frozen development core (the seed plus the 73 most widespread writer-added predicates, 80 in all, the writer's predicate-list capacity) plus an alias table into it (arm 1 variant, added because the rule yields no alias into the seed; see below). `local`: the main configuration (`configs/engines/grace.yaml`, inline local extension). `maintenance`: `configs/engines/grace-vocab-maintenance.yaml` (T032) |
| Alias tables | Built once by `grace.cli.ablation_f build-vocab` from the writer states of the shared final-writer development ingests (LoCoMo `E007-20261128T174115Z-1b02`, LongMemEval-S `E007-20261128T174321Z-ac51` and `-8bf2`, controlled sequences `E008-20261129T195639Z-9b86`; 125 histories, 1,842 writer-added names) by a mechanical lexical rule, no hand mapping and no evaluation readout: two names are one predicate when their lowerCamelCase tokens agree after dropping a leading auxiliary (has, have, is, are, does) and a third-person or plural `s` (tense kept); a name counts when used in at least 2 source histories. Result: no alias into the seed (the seed table keeps its 4 seed aliases), 11 into the core (for example `hasBudget` -> `budget`, `interests` -> `hasInterest`). Committed as `configs/experiments/E015/vocabulary-{seed,core}-aliases.yaml` with `vocabulary-construction.json`. Built on development data; held-out runs would need these tables fixed as committed. The D011 near-synonym clusters were not used (they stay a held-back check; the core keeps `hasHobby`, `hasInterest`, `likes` apart) |
| How a frozen vocabulary reaches the engine | The engine has no option for another seed vocabulary; the driver replaces `load_vocabulary` in `context/engine.py` and `context/pipeline/update/updater.py` for the duration of a stage (`ablation_f.arm_vocabulary`; no engine code changed). The version label (`v1-e015-seed`, `v1-e015-core`) is the seed label of every writer state and change set; `arm.json` in every run names the arm, its vocabulary file and the file's SHA-256 (three of them were overwritten by a concurrent run and corrected afterwards; see the Log) |
| Benchmarks and splits (development only) | LoCoMo dev (conv-26, conv-49; 308 end-of-history reads, categories 1-4): ingest + read at 1,024 per arm. LongMemEval-S dev (the 67 histories of `ac51`): write side only (no LongMemEval-S judge before T035); the `local` arm reuses `ac51` (code `dee3edb`; since then the write path changed only by T032's option, which has no behaviour change with the option off, tested). Controlled sequences (T015 model-rendered dev set): set match under per-turn reading on the five rho-10 sequences (E010 v2), and the arm's writer over all 25 whole sequences for graph quality and linking |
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

- [x] Every number traces to a run report (E015 runs below, each with `report.yaml`; the analysis directory lists every input run with its `run.json` checksum).

## Runs

All under `runs/E015/artifacts/w01-E015/E015/`; every completed run clean (`code_dirty: false`; the failed run `-1270` ran on a dirty tree). Ingest, system and extract runs at `d386869` (design commit); LongMemEval-S ingests, LoCoMo reads, graph scores, merge judgements at `aec8cb8`; later scores at `10b9795`. The two later commits change only the analysis (`analyse`), not anything a run executes before scoring.

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| E015-20261130T000037Z-5153 | 2026-11-30 | completed | d386869 | LoCoMo ingest, frozen-seed |
| E015-20261130T000039Z-755b | 2026-11-30 | completed | d386869 | LoCoMo ingest, frozen-core |
| E015-20261130T000041Z-f266 | 2026-11-30 | completed | d386869 | LoCoMo ingest, local |
| E015-20261130T000043Z-b10d | 2026-11-30 | completed | d386869 | LoCoMo ingest, maintenance |
| E015-20261130T000845Z-7969 | 2026-11-30 | completed | aec8cb8 | LoCoMo read 1,024, frozen-seed |
| E015-20261130T001222Z-3bae | 2026-11-30 | completed | aec8cb8 | LoCoMo read 1,024, frozen-core |
| E015-20261130T000849Z-7391 | 2026-11-30 | completed | aec8cb8 | LoCoMo read 1,024, local |
| E015-20261130T000847Z-c009 | 2026-11-30 | completed | aec8cb8 | LoCoMo read 1,024, maintenance |
| E015-20261130T001225Z-4c06 | 2026-11-30 | completed | aec8cb8 | LoCoMo F1 score, frozen-seed |
| E015-20261130T001645Z-04dc | 2026-11-30 | completed | 10b9795 | LoCoMo F1 score, frozen-core |
| E015-20261130T001226Z-54e6 | 2026-11-30 | completed | aec8cb8 | LoCoMo F1 score, local |
| E015-20261130T001227Z-217a | 2026-11-30 | completed | aec8cb8 | LoCoMo F1 score, maintenance |
| E015-20261130T000451Z-31cf | 2026-11-30 | completed | d386869 | change-seq system, frozen-seed |
| E015-20261130T000453Z-41f1 | 2026-11-30 | completed | d386869 | change-seq system, frozen-core |
| E015-20261130T000455Z-4fc2 | 2026-11-30 | completed | d386869 | change-seq system, local |
| E015-20261130T000457Z-7385 | 2026-11-30 | completed | d386869 | change-seq system, maintenance |
| E015-20261130T001918Z-22f4 | 2026-11-30 | completed | 10b9795 | change-seq set match, frozen-seed |
| E015-20261130T001921Z-fe38 | 2026-11-30 | completed | 10b9795 | change-seq set match, frozen-core |
| E015-20261130T001923Z-f7e8 | 2026-11-30 | completed | 10b9795 | change-seq set match, local |
| E015-20261130T001925Z-4af1 | 2026-11-30 | completed | 10b9795 | change-seq set match, maintenance |
| E015-20261130T000049Z-4323 | 2026-11-30 | completed | d386869 | 25 sequences writer extract, frozen-seed |
| E015-20261130T000051Z-1eb3 | 2026-11-30 | completed | d386869 | 25 sequences writer extract, frozen-core |
| E015-20261130T000053Z-faae | 2026-11-30 | completed | d386869 | 25 sequences writer extract, local |
| E015-20261130T000055Z-409d | 2026-11-30 | completed | d386869 | 25 sequences writer extract, maintenance |
| E015-20261130T001221Z-e514 | 2026-11-30 | completed | aec8cb8 | graph-quality score, frozen-seed |
| E015-20261130T001222Z-f770 | 2026-11-30 | completed | aec8cb8 | graph-quality score, frozen-core |
| E015-20261130T001223Z-8276 | 2026-11-30 | completed | aec8cb8 | graph-quality score, local |
| E015-20261130T001224Z-f8f1 | 2026-11-30 | completed | aec8cb8 | graph-quality score, maintenance |
| E015-20261130T001228Z-a411 | 2026-11-30 | completed | aec8cb8 | merge judgements, maintenance LoCoMo ingest |
| E015-20261130T001230Z-79a6 | 2026-11-30 | completed | aec8cb8 | merge judgements, maintenance sequence extract |
| E015-20261130T001239Z-b2d2 | 2026-11-30 | completed | aec8cb8 | LongMemEval-S ingest (67), frozen-seed |
| E015-20261130T001241Z-b2e4 | 2026-11-30 | completed | aec8cb8 | LongMemEval-S ingest (67), frozen-core |
| E015-20261130T001243Z-71d6 | 2026-11-30 | completed | aec8cb8 | LongMemEval-S ingest (67), maintenance |
| E015-20261130T123628Z-1270 | 2026-11-30 | failed | 10b9795 (dirty) | merge judgements of `71d6`: message log parse error (`unparsable_line`, texts with U+2028); fixed in `judge-merges`, no number from it |
| E015-20261130T123636Z-e2bf | 2026-11-30 | completed | a7afad9 | merge judgements, maintenance LongMemEval-S ingest |

The `local` arm's LongMemEval-S write side is the shared ingest `E007-20261128T174321Z-ac51` (main configuration, code `dee3edb`, run two days before the other arms; since then the write path changed only by T032's option, with no behaviour change with the option off), as fixed in the Design. On LongMemEval-S the local arm therefore differs from the other arms also by ingest run; run-to-run writer noise (about 15% of accepted items on LoCoMo, see Writer noise) is not in the history-level intervals.

## Results

From completed runs only; analysis `runs/E015/artifacts/w01-E015/E015/analysis-20261130T1400Z/` (`summary.json`, `manifest.yaml`; it supersedes `analysis-20261130T1240Z`, whose message counts per history split on U+2028 as well; the only changed values are two `added_at` 75% means in the third decimal, no reported number changes). Intervals: 95% percentile bootstrap, 10,000 resamples, seed 20261130 (LoCoMo read level; set match family and read level; graph and linking family level, 5 families; per-history readouts history level, which with two LoCoMo histories is degenerate and only descriptive).

**Quality per read and on the graph.**

| Arm | LoCoMo F1 (308 reads) [read CI] | change-seq set match (262 reads) [family CI] | graph loose F1, 25 sequences [family CI] | linking to gold [family CI] | consistency | anchor recall |
| --- | --- | --- | --- | --- | --- | --- |
| frozen-seed | 0.339 [0.295, 0.382] | 0.550 [0.508, 0.599] | 0.287 [0.097, 0.448] | 0.714 (332/465) [0.251, 0.973] | 0.964 (401/416) | 0.294 |
| frozen-core | 0.324 [0.281, 0.368] | 0.607 [0.566, 0.645] | 0.619 [0.456, 0.733] | 0.833 (932/1,119) [0.644, 0.941] | 0.948 (987/1,041) | 0.708 |
| local | 0.336 [0.293, 0.380] | 0.637 [0.582, 0.683] | 0.666 [0.590, 0.742] | 0.880 (1,058/1,202) [0.792, 0.961] | 0.986 (1,091/1,107) | 0.760 |
| maintenance | 0.344 [0.301, 0.388] | 0.630 [0.578, 0.669] | 0.670 [0.599, 0.739] | 0.881 (1,057/1,200) [0.802, 0.954] | 0.960 (1,059/1,103) | 0.759 |

Invalid answer outputs: LoCoMo 0 / 0 / 2 / 2 of 308; change-seq 5 / 6 / 7 / 7 of 262 (frozen-seed / frozen-core / local / maintenance). Historical change-seq reads (76, descriptive): 0.671 / 0.711 / 0.684 / 0.711.

**Paired differences** (a − b; discordant reads a only / b only):

| Pair | LoCoMo F1, read CI | set match, family CI | set match, read CI | graph loose F1, family CI | linking to gold, family CI |
| --- | --- | --- | --- | --- | --- |
| maintenance − local (primary) | +0.008 [−0.012, +0.029], 25 / 24 | −0.008 [−0.026, +0.008], 4 / 6 | [−0.031, +0.015] | +0.004 [−0.008, +0.019] | +0.001 [−0.011, +0.013] |
| frozen-seed − local | +0.003 [−0.014, +0.020], 25 / 25 | −0.088 [−0.119, −0.057], 12 / 35 | [−0.141, −0.038] | −0.379 [−0.569, −0.220] | −0.166 [−0.565, +0.112] |
| frozen-core − local | −0.012 [−0.032, +0.007], 23 / 29 | −0.031 [−0.063, +0.004], 11 / 19 | [−0.073, +0.011] | −0.047 [−0.137, +0.002] | −0.047 [−0.182, +0.054] |
| maintenance − frozen-core | +0.020 [−0.000, +0.042], 28 / 22 | +0.023 [0.000, +0.059], 17 / 11 | [−0.015, +0.061] | +0.052 [+0.003, +0.145] | +0.048 [−0.050, +0.192] |

**Schema growth and prompt cost** (writer states and call ledgers of the ingest and extract runs; W = call types `extract` + `vocabulary`).

| Arm | Benchmark | predicates added per history, mean (at 25/50/75/100% of messages) | distinct predicates used, mean | accepted claim items, total | W tokens in+out, total | maintenance calls (in / out tokens) | committed new / alias / split; rejected |
| --- | --- | --- | --- | --- | --- | --- | --- |
| frozen-seed | LoCoMo (2) | 0 | 3.0 | 20 | 292,518 | 0 | – |
| frozen-core | LoCoMo (2) | 0 | 28.0 | 671 | 379,296 | 0 | – |
| local | LoCoMo (2) | 36.5 (20.5 / 26.0 / 33.0 / 36.5) | 38.0 | 720 | 344,785 | 0 | – |
| maintenance | LoCoMo (2) | 35.0 (21.0 / 26.0 / 31.5 / 35.0) | 35.5 | 464 | 483,888 | 75 (129,833 / 5,665) | 54 / 5 / 2; 14 |
| frozen-seed | LongMemEval-S (67) | 0 | 4.0 | 3,241 | 25,695,098 | 0 | – |
| frozen-core | LongMemEval-S (67) | 0 | 28.6 | 17,470 | 29,582,094 | 0 | – |
| local (`ac51`) | LongMemEval-S (67) | 45.7 (17.4 / 28.8 / 37.9 / 45.7) | 48.0 | 16,252 | 27,974,110 | 0 | – |
| maintenance | LongMemEval-S (67) | 46.9 (17.1 / 28.8 / 38.1 / 46.9) | 47.4 | 15,727 | 32,716,734 | 2,535 (4,698,879 / 194,883) | 1,666 / 187 / 162; 476 |
| frozen-seed | sequences (25) | 0 | 3.0 | 600 | 1,989,902 | 0 | – |
| frozen-core | sequences (25) | 0 | 5.6 | 1,214 | 2,093,058 | 0 | – |
| local | sequences (25) | 3.8 (3.0 / 3.5 / 3.6 / 3.8) | 6.1 | 1,337 | 1,945,475 | 0 | – |
| maintenance | sequences (25) | 4.3 (2.8 / 3.6 / 3.9 / 4.3) | 6.4 | 1,321 | 2,094,243 | 120 (152,072 / 7,956) | 92 / 4 / 8; 10 |

Paired per-history W tokens: maintenance − local +5,951 [+4,189, +8,216] per sequence (+7.6%); on LoCoMo +69,552 per history (+40%; 2 histories). Predicates added: maintenance − local +0.52 [−0.20, +1.60] per sequence; LoCoMo −1.5 per history. Frozen arms list more predicates in the writer prompt, so frozen-core costs more writer input than local (+5,903 [+2,999, +8,332] per sequence; LoCoMo +17,256 per history); frozen-seed costs less on LoCoMo (−26,134 per history) because the writer then sees almost no known claims. LongMemEval-S, per history (67; local is the reused `ac51` ingest, so these intervals do not contain run-to-run writer noise): maintenance − local W +70,785 [+61,546, +80,570] (+17%), predicates added +1.3 [−2.3, +4.8], distinct used −0.5 [−4.0, +3.0]; frozen-core − local W +24,000 [+19,266, +28,749], distinct used −19.3 [−22.6, −16.1]; frozen-seed − local W −34,015 [−39,204, −28,726], accepted items 3,241 against 16,252 (20%).

Claim items dropped as `unknown_predicate` on the 25 sequences: frozen-seed 722, frozen-core 162, local and maintenance 0 (`updates.jsonl`; ingest runs keep no dropped items, so on LoCoMo the accepted items above are the readout: frozen-seed keeps 20 of the writer's claims, 3% of local's 720).

**Maintenance call and trigger precision.**

| Benchmark | calls (unmapped / type) | committed: new / alias / split | `none` | rejected (reasons) | inline additions (trigger skipped by the one-call-per-message limit) | committed aliases judged SAME (judge) | trigger precision (SAME aliases / calls) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LoCoMo (2) | 75 (58 / 17) | 54 / 5 / 2 | 0 | 14 (`already_split` 8, `name_taken` 6) | 12 | 2 of 5 | 0.027 (2/75) |
| sequences (25) | 120 (95 / 25) | 92 / 4 / 8 | 6 | 10 (all splits) | 0 | 1 of 4 (gold: 1 SAME, 0 DIFFERENT, 3 unjudgeable) | 0.008 (1/120) |
| LongMemEval-S (67) | 2,535 (1,860 / 675) | 1,666 / 187 / 162 | 44 | 476 (`already_split` 443, `name_taken` 20, `unknown_target` 13) | 1,152 | 80 of 187 | 0.032 (80/2,535) |

Inline additions: entries of `vocabulary.added` without `source: maintenance` in the writer states (`snapshot/*/writer/writer.json`) of `E015-20261130T000043Z-b10d` (LoCoMo) and `E015-20261130T001243Z-71d6` (LongMemEval-S); the sequence extract `409d` has none (`graphs/*/writer.json`).

Judged aliases (candidate as written → target; predicate judge): LoCoMo `supports` → `wantsToSupport` SAME, `expressesEmotion` → `hasEmotionalState` SAME, `hasHobby` → `isInterestedIn` DIFFERENT, `activity` → `hasHobby` DIFFERENT, `wentSnowshoeing` → `hasHobby` DIFFERENT; sequences `craves` → `likes` SAME, `foundService` → `selectedService` DIFFERENT, `craves` → `diet` DIFFERENT, `livedIn` → `livesIn` DIFFERENT (gold: SAME, both on `livesIn`). Nearly every call is an `unmapped` trigger answered with `new` under the writer's own name, i.e. the call mostly re-confirms what the inline extension would have done, at one extra LLM call each.

**Held-back check (D011 near-synonym clusters).** LongMemEval-S (67 histories), mean distinct members per history using the cluster: interests local 1.67, maintenance 1.38, frozen-core 1.95; visits 1.44 / 1.30 / 1.51; plans 1.24 / 1.20 / 1.23; injury 1.0 in all. The call reduces fragmentation within the clusters somewhat; the frozen core does not. LoCoMo ( same readout):** interests (`hasHobby`, `hasInterest`, `isInterestedIn`, `likes`): local 1.5, maintenance 1.0, frozen-core 1.5; injury: local 2.0 (1 history), maintenance 1.0, frozen-core 1.0; plans and visits: 2.0 in every arm except frozen-seed (no member used). The maintenance call merged within two clusters on LoCoMo, but the judge counts the `hasHobby` → `isInterestedIn` merge as DIFFERENT.

**Linking errors** (non-equivalent anchor pairs, most frequent). Frozen arms force claims onto predicates that do not denote them: frozen-seed `homeAirport` → `maintains` (84), → `scheduledArrival` (15); frozen-core `homeAirport` → `scheduledArrival` (72), `followsDiet` → `eats` (31). Local and maintenance err on wording the judge rejects (`worksIn` → `jobTitle` 53 in maintenance).

**Writer noise.** Writer output differs between runs at temperature 0 (server batching): the four LoCoMo ingests share their first extraction unit exactly and diverge from the second. The main-configuration reference ingest `E007-20261128T174115Z-1b02` (same configuration, earlier code) accepted 627 items (sum of `vocabulary.uses` in its writer states, `snapshot/*/writer/writer.json`; the D011 table) against 720 for the local arm here; the maintenance arm's 464 lies outside that range on two histories, and its writer produced fewer output tokens (29,823 against 42,010); whether the maintenance call causes this (its committed descriptions and split marks change the writer's predicate list) cannot be separated from noise with two histories.

## Conclusion

On development data, the vocabulary-maintenance call does not pay for itself: against the inline local extension it changes no quality readout measurably (LoCoMo F1 +0.008 [−0.012, +0.029]; set match −0.008 [−0.026, +0.008]; graph loose F1 +0.004 [−0.008, +0.019]; linking to gold +0.001 [−0.011, +0.013]; consistency on repeat expressions 0.960 against 0.986), costs +7.6% writer tokens on the sequences, +17% on LongMemEval-S and +40% on LoCoMo, and its trigger precision is low (0.027 LoCoMo, 0.032 LongMemEval-S, 0.008 sequences): most calls confirm a new predicate under the writer's own name, and of 196 committed aliases the judge accepts 83 (42%). It reduces near-synonym fragmentation on LongMemEval-S somewhat (interests cluster 1.38 against 1.67 members per history), without a measurable effect on any quality readout. A frozen vocabulary is not a workable alternative: frozen to the seed it keeps 3% of LoCoMo claims and loses 0.088 set match [−0.119, −0.057] and 0.379 graph F1, with intervals excluding zero; a frozen core of 80 development predicates has lower point estimates on every graph-side readout, with intervals touching zero (set match −0.031 [−0.063, +0.004], graph F1 −0.047 [−0.137, +0.002], linking −0.047 [−0.182, +0.054]), at higher writer cost. LoCoMo F1 does not move with any arm (all within ±0.012 of local), consistent with E012 (the graph channel adds no measurable accuracy there). Proposal for D012: keep the inline local extension (main configuration) and leave the maintenance call off; no frozen vocabulary. Limits: development data only; two LoCoMo histories; the frozen tables are built from the writer output of the same histories that are evaluated here (the sources `1b02`, `ac51` and `9b86` cover the evaluated LoCoMo, LongMemEval-S and sequence histories), a bias in favour of frozen-core, so its shortfall is a conservative estimate; the LongMemEval-S local arm is the reused `ac51` ingest; the maintenance arm is limited by the one-call-per-message rule at session units (12 skipped triggers on LoCoMo, 1,152 on LongMemEval-S, added inline instead) and by the planner and retrieval not reading splits (T032 open items).

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-29: scope narrowed by D011 (user decision): ablation F only (frozen with aliases, current inline local extension, local extension with the T032 maintenance call), with the maintenance call's trigger precision as the call-type arm; the routing and fusion arms of ablation H are dropped as answered by E012. The Design table is to be revised accordingly before the first formal run.
- 2026-11-30: worker session `w01-E015` (directed by the integration owner of round 2026-11-29, no manager layer) on `task/E015-ablation-f`; Issue #214. Dependencies T032 (PR #212) and T025 done.
- 2026-11-30: Design table revised to the narrowed scope before the first formal run (`w01-E015`): four arms (the assigned frozen arm over the seed, a frozen development-core variant, local, maintenance), the alias-table rule and its result, the linking probe, trigger precision and comparisons fixed; config `configs/experiments/E015-ablation-f.yaml`.
- 2026-11-30: formal runs (`w01-E015`; all development data): LoCoMo ingest + read + score, change-seq system + score, 25-sequence extract + graph score per arm; LongMemEval-S ingests of three arms (local reuses `ac51`); merge judgements. One failed run (`E015-20261130T123628Z-1270`, judge-merges message-log parse error, dirty tree; fixed and rerun as `-e2bf`). Results, analysis `analysis-20261130T1240Z`.
- 2026-11-30: review of PR #219 (`s01-integration`), fixed:
  - `arm.json` race: the driver's `extract-sequences` wrote `arm.json` into every E015 run directory created while it ran, so concurrent runs got another arm's record. Wrong were `E015-20261130T000053Z-faae` (local extract, said frozen-core), `E015-20261130T000845Z-7969` (frozen-seed read, said maintenance), `E015-20261130T000849Z-7391` (local read, said maintenance). The runs themselves ran under their own arms: each run's `run.json` command (`--arm`) and `config_path`, and the writer-state seed label (`v1` for faae and for 7391's upstream `f266`, `v1-e015-seed` for 7969's upstream `5153`; a read restores only under the matching seed label). Their `arm.json` and the `arm` block of their `report.yaml` were corrected with a `corrected:` record (date, reason, evidence, the wrong value). The driver now draws the run ID itself and writes `arm.json` only into that run (unit test `test_extract_writes_arm_json_only_into_its_own_run`).
  - Reports: the 34 E015 `report.yaml` files are now written by the committed subcommand `ablation_f reports` (from `analysis-20261130T1400Z`); before, an uncommitted script wrote them. The report of the failed run `-1270` was written by hand.
  - E007 report overwrite: on 2026-11-30 the uncommitted script also wrote over the `report.yaml` of the reused ingest `E007-20261128T174321Z-ac51` (another experiment's run). It was rebuilt from that run's `run.json`, the sibling report of `-8bf2` and the E007 Log (claims, supersessions, duration, workers checked against the Log), with a top-level `reconstructed:` field; the original wording is lost; `run.json` and the artifacts were not touched. The `reports` subcommand skips runs of other experiments (unit test).
  - Message counts per history in the analysis split on newlines only (U+2028 in texts); analysis rerun as `analysis-20261130T1400Z` (no reported number changed). Conclusion wording on frozen-core (intervals touch zero), the same-histories bias of the frozen tables, the reused LongMemEval-S local ingest, the `none` outcome of the maintenance calls and the sources of the inline-addition and 627-item counts added.
