---
id: T037
title: Shared date rendering
created: 2026-11-30
---

# T037 · Shared date rendering

## Goal

Before the configuration lock (D012), render dates and times in every context sent to the answering LLM in one natural form shared by all systems, instead of the ISO timestamps the dataset adapters produce. E013 (item 5 of its diagnosis) found that every system answers LoCoMo temporal questions with ISO dates (`2023-05-08`), which share no token with gold answers such as `7 May 2023`, so token F1 on that category is near 0.08 for every system and does not separate them. User decision of 2026-11-30 (D012 log): change the shared date rendering before the lock.

## Scope

- In scope:
  - One shared formatter for dates and timestamps in contexts (for example `8 May 2023, 13:56`), used by every system: message timestamps of the raw-text sections of GRACE and all baselines, and GRACE's date values in state items and view content.
  - The answer prompt is not changed (no benchmark-specific date-format instruction); stored data, gold, scorers and the dataset adapters' normalised records stay as they are.
  - A development check in both model settings of D012 (main configuration with Qwen3-8B planning and answering; all modules on Qwen3-32B): LoCoMo dev at budget 1,024 for GRACE, rrf, full history (cached) and Mem0; controlled sequences for GRACE and rrf; LongMemEval-S dev (67 main-text reads) for GRACE and rrf with the local blind judge. Compared against E022's runs of the same arms: temporal-category F1 and judge accuracy, and whether GRACE - baseline changes.
- Out of scope: answer prompt changes, scorer changes, any other tuning.
- Candidate worker subtasks and write scopes: to be set by the integration owner of the round.

## Acceptance

- [ ] Every system's context renders dates through the shared formatter; a test checks one context per system.
- [ ] Development check runs completed with reports; results and the comparison with E022 recorded in this file.
- [ ] `make test` and `make lint` pass.

## Deliverables

Shared formatter in `src/grace/`, tests, development check runs and their comparison.

## Log

- 2026-11-30: created by the integration owner of round 2026-11-29 on the user's decision of the same day (D012: change the shared date rendering before the lock). D012 depends on this task.
