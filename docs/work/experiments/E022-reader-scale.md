---
id: E022
title: "Reader scale: Qwen3-32B planning and answering"
created: 2026-11-29
---

# E022 · Reader scale: Qwen3-32B planning and answering

## Question

Does GRACE's deficit against the text-retrieval and full-history baselines on development data (E014, LoCoMo dev at 1,024 tokens: GRACE 0.342, rrf 0.347, full history cached 0.359, Mem0 0.362) come from the Qwen3-8B planner and answering model? Every system plans (where it has a planner) and answers with Qwen3-32B; the writer stays Qwen3-32B. Added by user decision of 2026-11-29, before the configuration lock (D012), whose choice of the reading model it informs.

## Design

| Item | Value |
| --- | --- |
| Benchmarks and splits | Development data only: LoCoMo dev (308 reads), controlled sequences (the E010/E011 development sequences), LongMemEval-S dev stratified subset (the 67 main-text reads of E013/E014) |
| Systems and baselines | GRACE main configuration (read runs on the shared final-writer ingests and their view replays), rrf, full history (cached), Mem0, and the other E014 baselines as capacity allows; the same systems on Qwen3-8B are the reference (existing E014 / E009 / E010 runs or reruns where the code changed) |
| Metrics | The registered primary metrics per benchmark (LoCoMo F1; change-seq set match; LongMemEval-S judge accuracy, uncalibrated local judge, T035 pending); tokens and cost per read (E014 ledgers); paired differences 32B - 8B per system and GRACE - baseline per model |
| Seeds and budget | Seed 0, temperature 0; budget 1,024 (primary) |
| Config | `configs/experiments/E022-reader-scale.yaml` (committed at `491a7aa` before the first formal run); driver `grace.cli.reader_scale` (same commit) |

Only the reading model changes, and it changes for every system; prompts, budgets, retrieval and scorers are those of E014.

## Acceptance

- [x] Every number traces to a run report: every run below has `run.json` (completed, clean code `491a7aa`) and `report.yaml`; paired comparisons and costs in `compare-locomo-20261129/summary.json` and `compare-change-seq-20261129/summary.json`, re-derived with the difference in differences and input checks in `compare-locomo-20261130/` and `compare-change-seq-20261130/` (code `36b7032`; same numbers) (not runs; they list every input run with the SHA-256 of its `run.json`).

## Runs

Run directories: `runs/E022/artifacts/w01-E022/E022/<run-id>/` under PROJECT_ROOT (`report.yaml` in each). Comparison outputs (not run stages): `runs/E022/artifacts/w01-E022/compare-locomo-20261129/` and `compare-change-seq-20261129/` (`summary.json`, code `491a7aa`), and `compare-locomo-20261130/` and `compare-change-seq-20261130/` (code `36b7032`, adds the difference in differences and the input checks), from `manifest-locomo.yaml` and `manifest-change-seq.yaml` in the same directory.

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| `E022-20261129T230313Z-00dd` | 2026-11-29 | completed | `491a7aa` | locomo: system rrf @1024, reader Qwen3-32B, 308 reads |
| `E022-20261129T230313Z-6aa6` | 2026-11-29 | completed | `491a7aa` | locomo: system full-history-cached @full, reader Qwen3-8B, 308 reads |
| `E022-20261129T230313Z-7ca3` | 2026-11-29 | completed | `491a7aa` | locomo: read mem0 @1024, reader Qwen3-32B, upstream `E014-20261128T090720Z-c4f1`, 308 reads |
| `E022-20261129T230313Z-9342` | 2026-11-29 | completed | `491a7aa` | locomo: read grace @1024, reader Qwen3-8B, upstream `E009-20261129T063359Z-1e53`, 308 reads |
| `E022-20261129T230313Z-afb8` | 2026-11-29 | completed | `491a7aa` | locomo: system rrf @1024, reader Qwen3-8B, 308 reads |
| `E022-20261129T230313Z-d6c0` | 2026-11-29 | completed | `491a7aa` | locomo: read mem0 @1024, reader Qwen3-8B, upstream `E014-20261128T090720Z-c4f1`, 308 reads |
| `E022-20261129T230313Z-f940` | 2026-11-29 | completed | `491a7aa` | locomo: read grace @1024, reader Qwen3-32B, upstream `E009-20261129T063359Z-1e53`, 308 reads |
| `E022-20261129T230438Z-967c` | 2026-11-29 | completed | `491a7aa` | change-seq: system rrf @1024, reader Qwen3-8B, 338 reads |
| `E022-20261129T230438Z-fe6c` | 2026-11-29 | completed | `491a7aa` | change-seq: system rrf @1024, reader Qwen3-32B, 338 reads |
| `E022-20261129T230805Z-6943` | 2026-11-29 | completed | `491a7aa` | locomo: system full-history-cached @full, reader Qwen3-32B, 308 reads |
| `E022-20261129T230806Z-4cfb` | 2026-11-29 | completed | `491a7aa` | change-seq: system grace @1024, reader Qwen3-8B, 338 reads |
| `E022-20261129T230806Z-b21e` | 2026-11-29 | completed | `491a7aa` | change-seq: system grace @1024, reader Qwen3-32B, 338 reads |
| `E022-20261129T230812Z-6fd0` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230313Z-00dd` |
| `E022-20261129T230813Z-82d9` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230313Z-6aa6` |
| `E022-20261129T230814Z-821c` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230313Z-7ca3` |
| `E022-20261129T230815Z-2cac` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230313Z-9342` |
| `E022-20261129T230816Z-7d6c` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230313Z-afb8` |
| `E022-20261129T230818Z-21b6` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230313Z-d6c0` |
| `E022-20261129T230819Z-0698` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230438Z-967c` |
| `E022-20261129T230820Z-2e61` | 2026-11-29 | completed | `491a7aa` | longmemeval-s: read grace @1024, reader Qwen3-8B, upstream `E009-20261129T063409Z-2d47`, 67 reads |
| `E022-20261129T230821Z-288e` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230438Z-fe6c` |
| `E022-20261129T230821Z-3e6a` | 2026-11-29 | completed | `491a7aa` | longmemeval-s: system rrf @1024, reader Qwen3-8B, 98 reads |
| `E022-20261129T231226Z-fa51` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230313Z-f940` |
| `E022-20261129T231234Z-3f75` | 2026-11-29 | completed | `491a7aa` | longmemeval-s: read grace @1024, reader Qwen3-32B, upstream `E009-20261129T063409Z-2d47`, 67 reads |
| `E022-20261129T231247Z-980c` | 2026-11-29 | completed | `491a7aa` | longmemeval-s: system rrf @1024, reader Qwen3-32B, 98 reads |
| `E022-20261129T231613Z-d520` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230805Z-6943` |
| `E022-20261129T232018Z-3cce` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230806Z-4cfb` |
| `E022-20261129T233300Z-83ba` | 2026-11-29 | completed | `491a7aa` | score of `E022-20261129T230806Z-b21e` |

## Results

All numbers come from completed runs in Runs, all at code `491a7aa` (the 8B and 32B arms on the same commit, same snapshots, same servers' weights). Budget 1,024 (full history: `full`). Intervals: 95% percentile bootstrap, 10,000 resamples, seed 20261128; read-level interval primary (as E013/E014), conversation / family cluster interval as sensitivity (two LoCoMo conversations make it degenerate). "a / b" = reads where a scores above b / b above a. Invalid outputs count as 0.

**Inputs per pair (identical for both readers).** GRACE LoCoMo: read runs on view replay `E009-20261129T063359Z-1e53` (final-writer ingest `E007-20261128T174115Z-1b02`, Qwen3-32B writer). Mem0 LoCoMo: read runs on E014's Mem0 ingest `E014-20261128T090720Z-c4f1` (Mem0's memory LLM Qwen3-8B; only the answering model changes). rrf and full history (cached): system runs. change-seq: system runs (per-turn reading; GRACE's Qwen3-32B writer runs inside each run, so the GRACE pair also carries writer rerun noise: 917 of 1,000 committed change sets identical between `4cfb` and `b21e`). The 8B arms were rerun rather than reused; they reproduce the earlier references within rerun noise (GRACE 0.340 vs E009 `55d5` 0.339; rrf 0.343 vs E014/E001 0.347; full history cached 0.357 vs 0.359; Mem0 0.362 vs 0.362).

### LoCoMo dev (308 reads, F1, categories 1-4)

| System | Qwen3-8B F1 [read CI] | Qwen3-32B F1 [read CI] | 32B − 8B [read CI] (a / b) | cluster CI | unknown / invalid 8B → 32B |
| --- | --- | --- | --- | --- | --- |
| GRACE | 0.340 [0.296, 0.383] | 0.335 [0.292, 0.380] | −0.004 [−0.034, +0.026] (65 / 61) | [−0.014, +0.006] | 43 / 1 → 58 / 5 |
| rrf | 0.343 [0.300, 0.388] | 0.339 [0.295, 0.383] | −0.005 [−0.034, +0.023] (67 / 56) | [−0.016, +0.006] | 44 / 0 → 63 / 2 |
| full history (cached) | 0.357 [0.311, 0.403] | 0.348 [0.308, 0.388] | −0.009 [−0.046, +0.027] (92 / 77) | [−0.022, +0.003] | 27 / 23 → 48 / 2 |
| Mem0 | 0.362 [0.319, 0.406] | 0.387 [0.344, 0.430] | +0.026 [−0.006, +0.058] (64 / 58) | [+0.019, +0.032] | 60 / 2 → 57 / 5 |

GRACE − baseline under each reader:

| Pair | Qwen3-8B [read CI] (a / b) | Qwen3-32B [read CI] (a / b) |
| --- | --- | --- |
| GRACE − rrf | −0.004 [−0.022, +0.014] (23 / 23) | −0.003 [−0.026, +0.021] (34 / 35) |
| GRACE − full history (cached) | −0.018 [−0.056, +0.022] (63 / 65) | −0.012 [−0.053, +0.028] (75 / 90) |
| GRACE − Mem0 | −0.022 [−0.063, +0.018] (68 / 83) | −0.052 [−0.095, −0.005] (64 / 108) |

Per category (F1, 1 multi-hop / 2 temporal / 3 open-domain / 4 single-hop), 8B → 32B: GRACE 0.304 / 0.077 / 0.134 / 0.523 → 0.241 / 0.112 / 0.126 / 0.528; rrf 0.288 / 0.081 / 0.200 / 0.524 → 0.249 / 0.119 / 0.209 / 0.513; full history 0.425 / 0.055 / 0.105 / 0.518 → 0.324 / 0.150 / 0.166 / 0.489; Mem0 0.341 / 0.217 / 0.191 / 0.473 → 0.329 / 0.332 / 0.332 / 0.452. The larger reader gains on temporal questions in every system and loses on multi-hop in every system.

Why the token F1 barely moves (descriptive, from the predictions): Qwen3-32B answers longer and more paraphrastic (mean answer length 5.1 → 7.6 words for GRACE, 5.2 → 8.0 rrf, 6.4 → 11.1 full history, 5.3 → 8.6 Mem0; e.g. reference "self-care is really important": 8B "self-care is really important", 32B "Melanie realized that self-care is really important and that when she looks after herself, ..."), which token F1 penalises, and it abstains more often (`unknown` +15 to +21 reads in GRACE, rrf and full history). Length alone does not explain the flat scores: Mem0's 32B answers are longer too, yet Mem0 gains +0.026 (its `unknown` count does not rise, 60 → 57, and its temporal and open-domain categories gain most). Longer answers and more abstentions are a plausible partial account for GRACE, rrf and full history, not a demonstrated cause. Full history on 8B has 23 invalid outputs, on 32B 2. Whether a judge would score the 32B arms higher is open (no judge was served; see open items).

### Controlled sequences, change-seq (5 sequences, 338 reads, 262 scored; set match)

| System | Qwen3-8B [read CI] | Qwen3-32B [read CI] | 32B − 8B [read CI] (a / b) | family CI |
| --- | --- | --- | --- | --- |
| GRACE | 0.630 [0.569, 0.687] | 0.706 [0.653, 0.760] | +0.076 [+0.027, +0.126] (32 / 12) | [+0.046, +0.106] |
| rrf | 0.542 [0.481, 0.603] | 0.687 [0.630, 0.740] | +0.145 [+0.092, +0.198] (46 / 8) | [+0.111, +0.175] |

| Pair | Qwen3-8B [read CI] (a / b), family CI | Qwen3-32B [read CI] (a / b), family CI |
| --- | --- | --- |
| GRACE − rrf | +0.088 [+0.034, +0.141] (37 / 14), [+0.046, +0.137] | +0.019 [−0.027, +0.065] (23 / 18), [−0.012, +0.044] |

By question type (accuracy 8B → 32B; n = 35 abstention, 60 changed, 27 presupposition, 140 uniform): GRACE abstention 0.971 → 0.971, changed 0.450 → 0.550, presupposition 0.000 → 0.407, uniform 0.743 → 0.764; rrf 0.886 → 0.943, 0.350 → 0.533, 0.000 → 0.333, 0.643 → 0.757. The presupposition stratum (false-premise questions) goes from 0 to about 0.4 with the larger reader in both systems; it explains about 0.04 of GRACE's and 0.03 of rrf's gain.

### LongMemEval-S dev (67 main-text reads): predictions only, not scored

No judge server was running and none is reserved in `runs/compute.yaml` (checked 2026-11-29 and again after the runs); per the assignment none was started. Predictions exist for GRACE (read runs `2e61` 8B, `3f75` 32B on view replay `E009-20261129T063409Z-2d47`, the same 67 histories as E014) and rrf (system runs `3e6a` 8B, `980c` 32B; these ran all 98 dev histories because the config's target names no history list; the 67 main-text reads are a subset). Outputs on the 67: GRACE 8B 52 answer / 15 unknown / 0 invalid, 32B 51 / 14 / 2; rrf 8B 48 / 19 / 0, 32B 50 / 16 / 1. Full history is not run (does not fit the 32,768-token window, as E014).

### Tokens per read (read side, from each run's `calls.jsonl`)

U = planner (plan, repair; no read-time `render` call occurred in any GRACE run), A = answer. Logical = input + output. Computed = logical minus reported cached input tokens: only the Qwen3-32B server (8253) reports cached tokens, so the 8B column has no cache credit (upper bound; E014's imputed and probe accountings apply). Compute-weighted = logical with Qwen3-32B tokens × 4 (E014 weights). Writer and ingest cost (W) are identical across readers for every LoCoMo pair (same snapshot) and are not repeated here (E014: GRACE W, Mem0 ingest).

| Target | System | Reader | U / read | A / read | logical / read | planner share | computed (reported cache) / read | compute-weighted / read |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LoCoMo | GRACE | 8B | 4,216 | 1,532 | 5,748 | 0.73 | 5,748 (no report) | 5,748 |
| LoCoMo | GRACE | 32B | 3,612 | 1,603 | 5,215 | 0.69 | 1,584 | 20,861 |
| LoCoMo | rrf | 8B | 0 | 1,509 | 1,509 | 0 | 1,509 (no report) | 1,509 |
| LoCoMo | rrf | 32B | 0 | 1,564 | 1,564 | 0 | 1,057 | 6,256 |
| LoCoMo | full history (cached) | 8B | 0 | 29,071 | 29,071 | 0 | 29,071 (no report) | 29,071 |
| LoCoMo | full history (cached) | 32B | 0 | 26,782 | 26,782 | 0 | 249 | 107,128 |
| LoCoMo | Mem0 | 8B | 0 | 1,489 | 1,489 | 0 | 1,489 (no report) | 1,489 |
| LoCoMo | Mem0 | 32B | 0 | 1,532 | 1,532 | 0 | 1,021 | 6,128 |
| change-seq | GRACE | 8B | 3,668 | 1,215 | 4,882 | 0.75 | 4,882 (no report) | 4,882 |
| change-seq | GRACE | 32B | 3,458 | 1,219 | 4,678 | 0.74 | 974 | 18,710 |
| change-seq | rrf | 8B | 0 | 1,173 | 1,173 | 0 | 1,173 (no report) | 1,173 |
| change-seq | rrf | 32B | 0 | 1,264 | 1,264 | 0 | 579 | 5,056 |
| LongMemEval-S (67) | GRACE | 8B / 32B | 5,400 / 4,416 | 1,534 / 1,764 | 6,934 / 6,180 | 0.78 / 0.71 | n/a | 6,934 / 24,720 |
| LongMemEval-S (67) | rrf | 8B / 32B | 0 | 1,526 / 1,690 | 1,526 / 1,690 | 0 | n/a | 1,526 / 6,760 |

change-seq GRACE system runs also carry W (writer, Qwen3-32B in both arms): 2,475 / 2,477 logical tokens per read. Full history (cached) on 8B has 29,071 logical tokens per read against 26,782 on 32B because the 8B reader made 337 full-length answer calls for 308 reads (29 extra), 47 of them `invalid_output`: 19 reads failed on both of their two calls, 4 reads ended invalid after an ok call followed by two invalid calls, 1 read recovered on its second call (23 invalid predictions); 32B made 311 calls, 4 invalid.

## Conclusion

- The Qwen3-8B reader does not explain GRACE's LoCoMo deficit. With Qwen3-32B planning and answering for every system, LoCoMo F1 at 1,024 moves by −0.004 (GRACE), −0.005 (rrf), −0.009 (full history cached) and +0.026 (Mem0); all read-level intervals include 0. GRACE − rrf stays at −0.003 [−0.026, +0.021]; GRACE − full history at −0.012; GRACE − Mem0 widens to −0.052 [−0.095, −0.005], because Mem0 is the one system the larger reader helps (temporal 0.217 → 0.332). Mem0's memory LLM stays Qwen3-8B (E014 ingest) under both readers, so under the 32B reader GRACE − Mem0 compares GRACE with a Qwen3-32B writer against Mem0 with an 8B extractor, an asymmetry that favours GRACE; the gap widens anyway. Under token F1, the 32B reader's longer answers and extra abstentions plausibly offset part of its temporal gains in GRACE, rrf and full history, but Mem0's answers lengthen as much and it still gains, so length is not the whole account; a judge could read this differently (open item). The change in GRACE − Mem0 between readers, as a difference in differences, is −0.030 [−0.071, +0.011] (read level).
- On the controlled sequences the larger reader helps clearly: GRACE +0.076 [+0.027, +0.126], rrf +0.145 [+0.092, +0.198]. GRACE's lead over rrf shrinks from +0.088 [+0.034, +0.141] (8B) to +0.019 [−0.027, +0.065] (32B). The difference in differences ((GRACE − rrf) under 32B minus under 8B, paired over the 262 reads) is −0.069 [−0.130, −0.008] at read level, [−0.112, −0.034] over family clusters. This suggests that part of GRACE's change-seq advantage at 8B compensates for a weak reader, which a stronger reader supplies from raw retrieved text (changed reads 0.350 → 0.533, presupposition 0 → 0.333 for rrf); it rests on one seed per arm, and the GRACE pair also carries writer rerun noise (917 of 1,000 committed change sets identical).
- Cost: the planner is 69-75% of GRACE's read-side logical tokens under both readers; the 32B reader uses slightly fewer planner tokens (fewer repairs) but costs 4× per token compute-weighted (by the assumed ×4 weight, not measured) (GRACE LoCoMo 5,748 → 20,861 weighted tokens per read; rrf 1,509 → 6,256).
- For D012 (reading model): on development data the 32B reader buys no LoCoMo F1 for GRACE, rrf or full history, gains on change-seq for both GRACE and rrf (more for rrf), and costs about 4× compute per read token under the assumed parameter-count weight (Qwen3-32B tokens × 4, E014; not a measured GPU ratio). The evidence does not favour switching GRACE's reading model to Qwen3-32B on accuracy grounds for LoCoMo; on change-seq it would reduce GRACE's margin over rrf to non-significance. LongMemEval-S is unscored.

Open items: LongMemEval-S judge scoring of `2e61`, `3f75`, `3e6a`, `980c` (67-read subset) once the local judge is served; a LoCoMo judge pass on the 8 LoCoMo runs would test whether the F1 penalty on longer 32B answers hides a gain; one seed, one run per arm; the 8B server reports no cached tokens (computed column of the 8B arms is an upper bound).

## Log

- 2026-11-29: created by the integration owner of round 2026-11-29 on the user's decision of the same day (Issue #210). Worker session `w01-E022` on `task/E022-reader-scale`. D012 now depends on E022.
- 2026-11-29: config and driver `grace.cli.reader_scale` committed before the first formal run (`491a7aa`). No judge server running or reserved; LongMemEval-S kept to predictions. 8B arms rerun at the same commit instead of reused (reproduce E009/E014 within rerun noise). 28 runs completed (14 system/read, 14 score), none failed. Deviation: the LongMemEval-S rrf system runs read all 98 dev histories (config target lists none); the 67 main-text reads are the comparable subset. Status proposal: E022 active -> review.
- 2026-11-30: review fixes by s01-integration (no rerun). `compare` now asserts that the two reader arms of a system share upstream ingest, engine config content (SHA-256) and budget, reports reads dropped by pairing, and computes the difference in differences (GRACE − baseline under 32B minus under 8B) with read and cluster intervals (`36b7032`, with tests). Comparisons rerun to `compare-*-20261130/`: all input checks pass, 0 reads dropped, per-arm and paired numbers identical to the 20261129 outputs. Text: change-seq conclusion hedged with the difference in differences (−0.069 [−0.130, −0.008]); full-history invalid-call accounting corrected; Mem0 added to the answer-length comparison and the explanation qualified; Mem0's 8B memory LLM asymmetry stated in the Conclusion; the 4× compute figure attributed to the assumed weight.
- 2026-11-30: recorded done with a remark by the integration owner of round 2026-11-29 (PR #213 merged): LongMemEval-S predictions are saved but not judged (no judge server running or reserved), and LoCoMo has no judge pass.
