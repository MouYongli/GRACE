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
| Config | `configs/experiments/E022-reader-scale.yaml` (to be created before the first formal run) |

Only the reading model changes, and it changes for every system; prompts, budgets, retrieval and scorers are those of E014.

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

- 2026-11-29: created by the integration owner of round 2026-11-29 on the user's decision of the same day (Issue #210). Worker session `w01-E022` on `task/E022-reader-scale`. D012 now depends on E022.
