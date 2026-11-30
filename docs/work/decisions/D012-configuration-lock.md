---
id: D012
title: Configuration lock
created: 2026-11-23
---

# D012 · Configuration lock

## Context

Before any held-out data is run, everything that can affect a result is frozen (plan section 9, phase 6). E015 is a dependency only if phase 5 runs; if D011 is rejected, E015 is dropped and does not hold the lock back.

## Options

- Main configuration: extraction granularity, routing, fusion, view templates and thresholds, vocabulary mode.
- Splits, exclusions, judge prompt and snapshot, budgets, non-inferiority margins per benchmark.

## Decision

Pending. To be taken when the nodes this decision depends on are resolved.

## Consequences

No tuning after the lock; every deviation is disclosed. Preregistration (T033) records the frozen files.

## Revisit when

Never; a change after the lock is a disclosed deviation, not a revision.

## Log

- 2026-11-23: proposed as part of the full project DAG.
- 2026-11-30: dependencies D007, D009, D010, E015 and E022 resolved; evidence summarised for the user by the integration owner of round 2026-11-29. Choices taken by the user the same day (the decision is recorded under `## Decision` when T037 is done):
  - Models: the main configuration (preregistered primary results) keeps the Qwen3-32B writer with Qwen3-8B planning and answering, as in plan 7.1 and the D006 amendment; baselines' internal LLMs (for example Mem0's memory LLM) use Qwen3-8B. A supplementary comparison runs every LLM module on Qwen3-32B (writer, planner, answering and every baseline's internal LLM) and is reported side by side (user, same day). Evidence E022: with the larger reader every system gains in judge accuracy, GRACE - baseline is unchanged on LoCoMo and LongMemEval-S, and GRACE's lead over rrf on the controlled sequences shrinks from +0.088 [+0.034, +0.141] to +0.019 [-0.027, +0.065] (difference in differences -0.069 [-0.130, -0.008]). E022 is reported in the main text.
  - Date rendering: changed before the lock in one shared form for all systems (new task T037; this decision now depends on it). Evidence E013 item 5.
  - Budgets: 256, 512, 1,024 and full, as in `configs/common/budgets.yaml` (E014).
  - Non-inferiority margins: none on any benchmark; only paired differences with intervals are reported and no equivalence is claimed (E014; plan 6.9).
  - Already fixed by earlier decisions and kept: writer Qwen3-32B, session units, final prompt and updater fix (D009, D010); vocabulary `local`, maintenance call off (D011, E015); template serialisation of view content (D008); retrieval BM25 + dense + graph, RRF, `routing: all` (E012, E013); greedy assembly with open items for planner variables only (E013); staleness `push_confirm` with local filters; blind judge v2 and its prompt (D006), human calibration in T035.

