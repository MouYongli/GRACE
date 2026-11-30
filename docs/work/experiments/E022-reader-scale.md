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

- [x] Every number traces to a run report: every run below has `run.json` (completed, clean code `491a7aa`) and `report.yaml`; paired comparisons and costs in `compare-locomo-20261129/summary.json` and `compare-change-seq-20261129/summary.json`, re-derived with the difference in differences and input checks in `compare-locomo-20261130/` and `compare-change-seq-20261130/` (code `36b7032`; same numbers) (not runs; they list every input run with the SHA-256 of its `run.json`). Judge accuracy (uncalibrated local judge, 2026-11-30): judge and score runs under `runs/E022/artifacts/w02-E022/E022/` (completed, clean code `11ed637`, `report.yaml` in each), paired comparisons in `runs/E022/artifacts/w02-E022/compare-*-judge-*20261130/summary.json` (code `130f1f5`).

## Runs

Run directories: `runs/E022/artifacts/w01-E022/E022/<run-id>/` under PROJECT_ROOT (`report.yaml` in each). Comparison outputs (not run stages): `runs/E022/artifacts/w01-E022/compare-locomo-20261129/` and `compare-change-seq-20261129/` (`summary.json`, code `491a7aa`), and `compare-locomo-20261130/` and `compare-change-seq-20261130/` (code `36b7032`, adds the difference in differences and the input checks), from `manifest-locomo.yaml` and `manifest-change-seq.yaml` in the same directory. Judge pass (2026-11-30, session w02-E022): judge and judge-accuracy score runs in `runs/E022/artifacts/w02-E022/E022/<run-id>/` (`report.yaml` in each); comparison outputs (not runs) `runs/E022/artifacts/w02-E022/compare-locomo-judge-20261130/`, `compare-longmemeval-s-judge-20261130/` and `compare-longmemeval-s-judge-all-20261130/` (code `130f1f5`), from `manifest-locomo-judge.yaml` and `manifest-longmemeval-s-judge.yaml` in the same directory.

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
| `E022-20261130T011954Z-c787` | 2026-11-30 | completed | `11ed637` | smoke (`--limit 1`) of `E022-20261129T230820Z-2e61`; not used in Results |
| `E022-20261130T012012Z-6aef` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230820Z-2e61` (52 answers) |
| `E022-20261130T012020Z-d15d` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T231234Z-3f75` (51 answers) |
| `E022-20261130T012029Z-b638` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230821Z-3e6a` (74 answers) |
| `E022-20261130T012037Z-ead4` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T231247Z-980c` (75 answers) |
| `E022-20261130T012038Z-1f63` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230313Z-9342` (264 answers) |
| `E022-20261130T012040Z-19e8` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230313Z-f940` (245 answers) |
| `E022-20261130T012042Z-06f9` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230313Z-afb8` (264 answers) |
| `E022-20261130T012045Z-3cb8` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230313Z-00dd` (243 answers) |
| `E022-20261130T012046Z-d7b6` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230313Z-6aa6` (258 answers) |
| `E022-20261130T012049Z-9a68` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230805Z-6943` (258 answers) |
| `E022-20261130T012051Z-2c09` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230313Z-d6c0` (246 answers) |
| `E022-20261130T012053Z-9eaf` | 2026-11-30 | completed | `11ed637` | blind judge of `E022-20261129T230313Z-7ca3` (246 answers) |
| `E022-20261130T012342Z-4a9b` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230820Z-2e61` (judge `012012Z-6aef`) |
| `E022-20261130T012350Z-2fa8` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T231234Z-3f75` (judge `012020Z-d15d`) |
| `E022-20261130T012359Z-4d93` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230821Z-3e6a` (judge `012029Z-b638`) |
| `E022-20261130T012407Z-0156` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T231247Z-980c` (judge `012037Z-ead4`) |
| `E022-20261130T012416Z-859e` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230313Z-9342` (judge `012038Z-1f63`) |
| `E022-20261130T012417Z-2751` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230313Z-f940` (judge `012040Z-19e8`) |
| `E022-20261130T012418Z-ea89` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230313Z-afb8` (judge `012042Z-06f9`) |
| `E022-20261130T012419Z-571d` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230313Z-00dd` (judge `012045Z-3cb8`) |
| `E022-20261130T012420Z-491c` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230313Z-6aa6` (judge `012046Z-d7b6`) |
| `E022-20261130T012421Z-cf68` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230805Z-6943` (judge `012049Z-9a68`) |
| `E022-20261130T012422Z-fe56` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230313Z-d6c0` (judge `012051Z-2c09`) |
| `E022-20261130T012423Z-6fb3` | 2026-11-30 | completed | `11ed637` | judge accuracy of `E022-20261129T230313Z-7ca3` (judge `012053Z-9eaf`) |

## Results

All numbers come from completed runs in Runs. F1 and set-match numbers are at code `491a7aa` (the 8B and 32B arms on the same commit, same snapshots, same servers' weights); judge-accuracy numbers come from judge and score runs at `11ed637` and comparisons at `130f1f5` (section "Judge (uncalibrated, T035 pending)"). Budget 1,024 (full history: `full`). Intervals: 95% percentile bootstrap, 10,000 resamples, seed 20261128; read-level interval primary (as E013/E014), conversation / family cluster interval as sensitivity (two LoCoMo conversations make it degenerate). "a / b" = reads where a scores above b / b above a. Invalid outputs count as 0.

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

Why the token F1 barely moves (descriptive, from the predictions): Qwen3-32B answers longer and more paraphrastic (mean answer length 5.1 → 7.6 words for GRACE, 5.2 → 8.0 rrf, 6.4 → 11.1 full history, 5.3 → 8.6 Mem0; e.g. reference "self-care is really important": 8B "self-care is really important", 32B "Melanie realized that self-care is really important and that when she looks after herself, ..."), which token F1 penalises, and it abstains more often (`unknown` +15 to +21 reads in GRACE, rrf and full history). Length alone does not explain the flat scores: Mem0's 32B answers are longer too, yet Mem0 gains +0.026 (its `unknown` count does not rise, 60 → 57, and its temporal and open-domain categories gain most). Longer answers and more abstentions are a plausible partial account for GRACE, rrf and full history, not a demonstrated cause. Full history on 8B has 23 invalid outputs, on 32B 2. Under the uncalibrated local judge the 32B arms score higher in every system (+0.033 to +0.046; "Judge (uncalibrated, T035 pending)" below).

### Controlled sequences, change-seq (5 sequences, 338 reads, 262 scored; set match)

| System | Qwen3-8B [read CI] | Qwen3-32B [read CI] | 32B − 8B [read CI] (a / b) | family CI |
| --- | --- | --- | --- | --- |
| GRACE | 0.630 [0.569, 0.687] | 0.706 [0.653, 0.760] | +0.076 [+0.027, +0.126] (32 / 12) | [+0.046, +0.106] |
| rrf | 0.542 [0.481, 0.603] | 0.687 [0.630, 0.740] | +0.145 [+0.092, +0.198] (46 / 8) | [+0.111, +0.175] |

| Pair | Qwen3-8B [read CI] (a / b), family CI | Qwen3-32B [read CI] (a / b), family CI |
| --- | --- | --- |
| GRACE − rrf | +0.088 [+0.034, +0.141] (37 / 14), [+0.046, +0.137] | +0.019 [−0.027, +0.065] (23 / 18), [−0.012, +0.044] |

By question type (accuracy 8B → 32B; n = 35 abstention, 60 changed, 27 presupposition, 140 uniform): GRACE abstention 0.971 → 0.971, changed 0.450 → 0.550, presupposition 0.000 → 0.407, uniform 0.743 → 0.764; rrf 0.886 → 0.943, 0.350 → 0.533, 0.000 → 0.333, 0.643 → 0.757. The presupposition stratum (false-premise questions) goes from 0 to about 0.4 with the larger reader in both systems; it explains about 0.04 of GRACE's and 0.03 of rrf's gain.

### Judge (uncalibrated, T035 pending)

Local primary judge DeepSeek-V4-Flash-0731 (D006; `configs/judges/blind.yaml` v2, chat mode, thinking off, temperature 0), served by the integration owner of round 2026-11-29 on GPUs 6,7 (user approval 2026-11-30); registered metric `judge-accuracy` (`grace.cli.judge_score`: answer reads take the verdict, `unknown` is correct exactly on abstention tasks, invalid predictions count as wrong, a judge-invalid verdict leaves the read out of the denominator). Not calibrated against human labels (T035): development evidence only. The official LongMemEval judge was not run. Judge and score runs at `11ed637` (session w02-E022; Runs); paired comparisons at `130f1f5` in `compare-locomo-judge-20261130/`, `compare-longmemeval-s-judge-20261130/` (every arm restricted to the 67 main-text reads, `--reads-of grace@qwen3-8b`) and `compare-longmemeval-s-judge-all-20261130/` (rrf on all 98) under `runs/E022/artifacts/w02-E022/`; intervals and seed as above. Input-token check: the local count equals the server's `prompt_tokens` on all 2,276 answered judge calls (every judge run). Judge-invalid verdicts: 5 of 2,276 (0.2%), all LoCoMo (GRACE 8B 2, rrf 8B 1, full history 8B 1, Mem0 8B 1), all replies with a leading colon (`: CORRECT` 4, `: INCORRECT` 1), which the one-word parse rule rejects, as in E014; each is left out of its arm and of the pairs that include it (n per pair below). Judge rerun noise was not measured here (E013/E014: 46 of 46 and 260 of 265 identical verdicts).

**LongMemEval-S dev (67 main-text reads).** GRACE: read runs `2e61` (8B), `3f75` (32B) on view replay `E009-20261129T063409Z-2d47`; rrf: system runs `3e6a` (8B), `980c` (32B), which read all 98 dev histories; the 67 main-text reads (the knowledge-update, multi-session and temporal-reasoning strata) are the comparison set. Full history is not run (does not fit the 32,768-token window, as E014). One question per history, so the cluster (instance) interval equals the read interval. Strata have fewer than 100 reads (descriptive).

| System | Reader | Judge run | Score run | accuracy [read CI] | unknown / invalid | knowledge-update (15) | multi-session (26) | temporal-reasoning (26) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRACE | 8B | `E022-20261130T012012Z-6aef` | `E022-20261130T012342Z-4a9b` | 0.403 [0.284, 0.522] | 15 / 0 | 0.933 | 0.231 | 0.269 |
| GRACE | 32B | `E022-20261130T012020Z-d15d` | `E022-20261130T012350Z-2fa8` | 0.522 [0.403, 0.642] | 14 / 2 | 0.800 | 0.385 | 0.500 |
| rrf (67) | 8B | `E022-20261130T012029Z-b638` | `E022-20261130T012359Z-4d93` | 0.418 [0.299, 0.537] | 19 / 0 | 0.933 | 0.231 | 0.308 |
| rrf (67) | 32B | `E022-20261130T012037Z-ead4` | `E022-20261130T012407Z-0156` | 0.507 [0.388, 0.627] | 16 / 1 | 0.733 | 0.385 | 0.500 |
| rrf (all 98, descriptive) | 8B | same | same | 0.500 [0.398, 0.602] | 24 / 0 | | | |
| rrf (all 98, descriptive) | 32B | same | same | 0.602 [0.500, 0.694] | 20 / 3 | | | |

| Pair (67 reads) | Difference [read CI] (a / b) |
| --- | --- |
| GRACE 32B − 8B | +0.119 [0.000, +0.239] (13 / 5) |
| rrf 32B − 8B | +0.090 [−0.030, +0.224] (13 / 7); all 98 reads: +0.102 [+0.010, +0.204] (17 / 7) |
| GRACE − rrf, 8B | −0.015 [−0.090, +0.060] (3 / 4) |
| GRACE − rrf, 32B | +0.015 [−0.075, +0.104] (5 / 4) |
| (GRACE − rrf) 32B − 8B, difference in differences | +0.030 [−0.090, +0.149] |

The 8B arms are close to the earlier judge numbers on the same 67 reads: rrf 0.418 has the same total accuracy as E014's RRF at 1,024 (0.418; strata differ, so this is not a per-read reproduction); GRACE 0.403 against E013's greedy main configuration at 1,024 (0.433, an older ingest), 2 reads apart. The larger reader gains on multi-session and temporal-reasoning in both systems and loses on knowledge-update (GRACE 14 → 12 of 15, rrf 14 → 11). The GRACE gain's lower interval bound is exactly 0 (13 reads up, 5 down); GRACE and rrf stay within 1 read of each other under either reader.

**LoCoMo dev (308 reads, categories 1-4).** Scored reads per arm in parentheses (308 minus judge-invalid verdicts); F1 differences from the F1 table above for comparison. Cluster interval over the two conversations (degenerate, as above).

| System | Judge runs 8B / 32B | Score runs 8B / 32B | Qwen3-8B [read CI] (scored) | Qwen3-32B [read CI] (scored) | 32B − 8B [read CI] (a / b), n | cluster CI | F1 32B − 8B |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GRACE | `1f63` / `19e8` | `859e` / `2751` | 0.359 [0.307, 0.415] (306) | 0.393 [0.338, 0.448] (308) | +0.033 [−0.013, +0.078] (32 / 22), 306 | [−0.026, +0.093] | −0.004 |
| rrf | `06f9` / `3cb8` | `ea89` / `571d` | 0.352 [0.300, 0.407] (307) | 0.399 [0.344, 0.458] (308) | +0.046 [+0.003, +0.091] (32 / 18), 307 | [−0.006, +0.099] | −0.005 |
| full history (cached) | `d7b6` / `9a68` | `491c` / `cf68` | 0.384 [0.329, 0.440] (307) | 0.422 [0.367, 0.477] (308) | +0.036 [−0.013, +0.085] (33 / 22), 307 | [+0.033, +0.038] | −0.009 |
| Mem0 | `2c09` / `9eaf` | `fe56` / `6fb3` | 0.381 [0.326, 0.436] (307) | 0.429 [0.373, 0.484] (308) | +0.046 [+0.003, +0.088] (30 / 16), 307 | [+0.045, +0.046] | +0.026 |

(Run IDs abbreviated: judge runs `E022-20261130T0120..Z-<id>`, score runs `E022-20261130T0124..Z-<id>`; full IDs in Runs.)

| Pair | Qwen3-8B [read CI] (a / b), n | Qwen3-32B [read CI] (a / b), n | difference in differences [read CI], cluster CI | F1 difference in differences [read CI] |
| --- | --- | --- | --- | --- |
| GRACE − rrf | +0.010 [−0.013, +0.033] (8 / 5), 305 | −0.006 [−0.039, +0.026] (12 / 14), 308 | −0.020 [−0.056, +0.013], [−0.032, −0.007] | +0.001 [−0.023, +0.025] |
| GRACE − full history (cached) | −0.023 [−0.075, +0.029] (31 / 38), 306 | −0.029 [−0.081, +0.023] (29 / 38), 308 | −0.003 [−0.065, +0.059], [−0.065, +0.060] | +0.005 [−0.036, +0.047] |
| GRACE − Mem0 | −0.023 [−0.079, +0.033] (33 / 40), 305 | −0.036 [−0.094, +0.023] (37 / 48), 308 | −0.007 [−0.062, +0.052], [−0.065, +0.053] | −0.030 [−0.071, +0.011] |

(F1 differences in differences from `runs/E022/artifacts/w01-E022/compare-locomo-20261130/summary.json`.) Per category (judge accuracy, 1 multi-hop / 2 temporal / 3 open-domain / 4 single-hop), 8B → 32B: GRACE 0.246 / 0.143 / 0.192 / 0.553 → 0.275 / 0.243 / 0.115 / 0.573; rrf 0.191 / 0.129 / 0.231 / 0.559 → 0.246 / 0.257 / 0.231 / 0.573; full history 0.333 / 0.100 / 0.115 / 0.599 → 0.319 / 0.129 / 0.192 / 0.657; Mem0 0.265 / 0.286 / 0.154 / 0.524 → 0.275 / 0.329 / 0.423 / 0.552 (from each score run's `metrics.json`). The multi-hop loss that F1 shows in every system is not there under the judge except a small one for full history (−0.014).

Does the judge change the F1 reading? In part. Under F1 the larger reader moves LoCoMo by −0.009 to +0.026 and only Mem0 gains; under the uncalibrated judge the point estimates rise in every system by +0.033 to +0.046, but the read intervals exclude 0 only for rrf and Mem0 (not for GRACE and full history), so "every system gains" is a point-estimate statement. F1 does not show the gain the uncalibrated judge reports. The judge does score the longer 32B answers higher: among answered reads the share judged correct rises from 110 / 262 (0.42) to 121 / 245 (0.49) for GRACE, 108 / 263 to 123 / 243 (0.41 → 0.51) for rrf, 118 / 257 to 130 / 258 (0.46 → 0.50) for full history and 117 / 245 to 132 / 246 (0.48 → 0.54) for Mem0 (verdict counts in each judge run's `run.log`; judge-invalid verdicts excluded), although the 32B readers also abstain more often in GRACE, rrf and full history (unknown counts in the F1 table), which costs them under both metrics. Whether this is answer quality or a judge preference for longer answers cannot be separated without calibration (T035). The comparison between systems does not change: GRACE stays level with rrf and below full history and Mem0 under both readers, no GRACE − baseline difference excludes 0 at read level under the judge (GRACE − Mem0 at 32B: −0.036 [−0.094, +0.023], against −0.052 [−0.095, −0.005] under F1), and the differences in differences are near 0 (GRACE − Mem0 −0.007 against −0.030 under F1); Mem0's F1-specific advantage from the larger reader is not seen under the judge, where all four systems gain about equally.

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

- The Qwen3-8B reader does not explain GRACE's LoCoMo deficit. With Qwen3-32B planning and answering for every system, LoCoMo F1 at 1,024 moves by −0.004 (GRACE), −0.005 (rrf), −0.009 (full history cached) and +0.026 (Mem0); all read-level intervals include 0. GRACE − rrf stays at −0.003 [−0.026, +0.021]; GRACE − full history at −0.012; GRACE − Mem0 widens to −0.052 [−0.095, −0.005], because under F1 Mem0 is the one system the larger reader helps (temporal 0.217 → 0.332). Mem0's memory LLM stays Qwen3-8B (E014 ingest) under both readers, so under the 32B reader GRACE − Mem0 compares GRACE with a Qwen3-32B writer against Mem0 with an 8B extractor, an asymmetry that favours GRACE; the gap widens anyway. Under token F1, the 32B reader's longer answers and extra abstentions plausibly offset part of its temporal gains in GRACE, rrf and full history, but Mem0's answers lengthen as much and it still gains, so length is not the whole account; the change in GRACE − Mem0 between readers, as a difference in differences, is −0.030 [−0.071, +0.011] (read level).
- The uncalibrated local judge (T035 pending) reads the reader effect differently from F1 but leaves the system comparison as it was. LoCoMo judge accuracy rises with Qwen3-32B in every system as a point estimate: GRACE +0.033 [−0.013, +0.078], rrf +0.046 [+0.003, +0.091], full history +0.036 [−0.013, +0.085], Mem0 +0.046 [+0.003, +0.088]; the read intervals exclude 0 only for rrf and Mem0, so the rise in every system is a point-estimate statement. F1 does not show the gain the uncalibrated judge reports, plausibly because it penalises the longer 32B answers (a judge length preference is not ruled out without calibration). GRACE − rrf (+0.010 → −0.006), GRACE − full history (−0.023 → −0.029) and GRACE − Mem0 (−0.023 → −0.036) do not exclude 0 under either reader, and the differences in differences are −0.020, −0.003 and −0.007 (all read intervals include 0). On LongMemEval-S (67 main-text reads) GRACE gains +0.119 [0.000, +0.239] (0.403 → 0.522) and rrf +0.090 [−0.030, +0.224] (0.418 → 0.507); GRACE − rrf is −0.015 under 8B and +0.015 under 32B (1 read either way), difference in differences +0.030 [−0.090, +0.149].
- On the controlled sequences the larger reader helps clearly: GRACE +0.076 [+0.027, +0.126], rrf +0.145 [+0.092, +0.198]. GRACE's lead over rrf shrinks from +0.088 [+0.034, +0.141] (8B) to +0.019 [−0.027, +0.065] (32B). The difference in differences ((GRACE − rrf) under 32B minus under 8B, paired over the 262 reads) is −0.069 [−0.130, −0.008] at read level, [−0.112, −0.034] over family clusters. This suggests that part of GRACE's change-seq advantage at 8B compensates for a weak reader, which a stronger reader supplies from raw retrieved text (changed reads 0.350 → 0.533, presupposition 0 → 0.333 for rrf); it rests on one seed per arm, and the GRACE pair also carries writer rerun noise (917 of 1,000 committed change sets identical).
- Cost: the planner is 69-75% of GRACE's read-side logical tokens under both readers; the 32B reader uses slightly fewer planner tokens (fewer repairs) but costs 4× per token compute-weighted (by the assumed ×4 weight, not measured) (GRACE LoCoMo 5,748 → 20,861 weighted tokens per read; rrf 1,509 → 6,256).
- For D012 (reading model): on development data the 32B reader buys no LoCoMo F1 for GRACE, rrf or full history, gains on change-seq for both GRACE and rrf (more for rrf), and costs about 4× compute per read token under the assumed parameter-count weight (Qwen3-32B tokens × 4, E014; not a measured GPU ratio). The evidence does not favour switching GRACE's reading model to Qwen3-32B on F1 for LoCoMo; under the uncalibrated judge the 32B reader's point estimates gain about 0.03-0.05 on LoCoMo for every system (read intervals exclude 0 for rrf and Mem0; GRACE +0.033 [−0.013, +0.078] and full history +0.036 [−0.013, +0.085] include 0) and about 0.1 on LongMemEval-S (GRACE +0.119 [0.000, +0.239], lower bound exactly 0; rrf +0.090 [−0.030, +0.224], includes 0), without changing GRACE's position against the baselines; on change-seq it would reduce GRACE's margin over rrf to non-significance. The reader choice therefore trades a judge-measured accuracy gain (point estimates, shared by all systems) against about 4× compute per read token; it does not change GRACE's standing against the baselines (on LoCoMo level with rrf and below full history and Mem0 in point estimates under both readers and both metrics; under the judge no GRACE − baseline interval excludes 0, under F1 only GRACE − Mem0 at 32B does).

Open items: judge accuracy is uncalibrated (T035), so the judge-measured 32B gain may include a judge preference for longer answers; the official LongMemEval judge was not run; judge rerun noise was not measured on these runs; 5 judge-invalid verdicts (leading colon) are left out; one seed, one run per arm; the 8B server reports no cached tokens (computed column of the 8B arms is an upper bound).

## Log

- 2026-11-29: created by the integration owner of round 2026-11-29 on the user's decision of the same day (Issue #210). Worker session `w01-E022` on `task/E022-reader-scale`. D012 now depends on E022.
- 2026-11-29: config and driver `grace.cli.reader_scale` committed before the first formal run (`491a7aa`). No judge server running or reserved; LongMemEval-S kept to predictions. 8B arms rerun at the same commit instead of reused (reproduce E009/E014 within rerun noise). 28 runs completed (14 system/read, 14 score), none failed. Deviation: the LongMemEval-S rrf system runs read all 98 dev histories (config target lists none); the 67 main-text reads are the comparable subset. Status proposal: E022 active -> review.
- 2026-11-30: review fixes by s01-integration (no rerun). `compare` now asserts that the two reader arms of a system share upstream ingest, engine config content (SHA-256) and budget, reports reads dropped by pairing, and computes the difference in differences (GRACE − baseline under 32B minus under 8B) with read and cluster intervals (`36b7032`, with tests). Comparisons rerun to `compare-*-20261130/`: all input checks pass, 0 reads dropped, per-arm and paired numbers identical to the 20261129 outputs. Text: change-seq conclusion hedged with the difference in differences (−0.069 [−0.130, −0.008]); full-history invalid-call accounting corrected; Mem0 added to the answer-length comparison and the explanation qualified; Mem0's 8B memory LLM asymmetry stated in the Conclusion; the 4× compute figure attributed to the assumed weight.
- 2026-11-30: recorded done with a remark by the integration owner of round 2026-11-29 (PR #213 merged): LongMemEval-S predictions are saved but not judged (no judge server running or reserved), and LoCoMo has no judge pass.
- 2026-11-30: judge pass (uncalibrated, T035 pending) by worker session w02-E022 on the user's approval of the same day: the local primary judge DeepSeek-V4-Flash-0731 (served by s01-integration, GPUs 6,7) judged the 4 LongMemEval-S and 8 LoCoMo runs, and `judge-accuracy` was scored (24 runs plus 1 smoke judge run, all completed, code `11ed637`). Input-token check passed on all 2,276 answered calls; 5 judge-invalid verdicts (0.2%, leading colon). `reader_scale compare` reads judge score runs, takes the `longmemeval-s` target and restricts arms with `--reads-of` (`11ed637`, invalid predictions counted as wrong from `130f1f5`, with tests); comparisons in `compare-*-judge-*20261130/` (a first comparison at `11ed637` that left invalid predictions out instead of counting them as wrong was deleted and rerun). Results: section "Judge (uncalibrated, T035 pending)" replaces "predictions only, not scored"; Conclusion and open items updated: the uncalibrated judge reports 32B point-estimate gains of +0.033 to +0.046 on LoCoMo in every system (read intervals exclude 0 only for rrf and Mem0), which F1 does not show, and leaves GRACE − baseline unchanged; the judge is not calibrated against human labels (T035), so these are not ground truth.
