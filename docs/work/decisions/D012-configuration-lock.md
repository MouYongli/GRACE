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

Taken by the user on 2026-12-01, after T037 (shared date rendering) was done and the research plan was narrowed (plan section 4.4, PR #228). The frozen state is `main` at the merge commit of the PR that records this decision. The preregistration (T033) tags it and records the hash of every frozen file.

| Item | Frozen value | Files | Basis |
| --- | --- | --- | --- |
| Model settings | Two settings, run with identical analyses and reported side by side. (a) Every LLM module on Qwen3-32B: writer, planner, answering and every baseline's internal LLM. (b) Qwen3-32B writer with Qwen3-8B planning and answering; baselines' internal LLMs on Qwen3-8B. No primary setting is named before the held-out runs. Thinking disabled, temperature 0 | `configs/models/qwen3-32b.yaml`, `configs/models/qwen3-8b.yaml` | D006 with its amendment of 2026-11-28; E022; user choice of 2026-11-30 |
| Writer | Qwen3-32B, session units, prompt `44bf11d6…` with the updater ending fix, attribution guard on, vocabulary policy `local`, maintenance call off | `configs/common/writer.yaml`, `configs/common/prompts.yaml` | D009, D010, D011, E015 |
| Planner | Rules, LLM planning, one repair | `configs/common/planner.yaml` | E012 |
| Retrieval | BM25, dense and graph channels; RRF; `routing: all` | `configs/retrieval/default.yaml` | E012, E013 |
| Assembly | Greedy assembly; open items listed for planner variables only | `configs/assembly/default.yaml` | E013 |
| Views and staleness | Template serialisation of view content; staleness strategy `push_confirm` with local filters | `configs/views/default.yaml`, `configs/engines/grace.yaml` | D008, E003, E008 |
| Date rendering | One shared natural-language form in every system's context | `src/grace/context/api.py` (`render_time`, `render_times`) | T037 (PRs #225, #226, #227) |
| Baselines | Full history with and without prefix caching, hybrid retrieval (rrf), rolling summary (rewrite and reuse), fixed slot table, query-time resolution, GRACE with template views, Mem0 with the corrected JSON response format | `configs/engines/` | E014; T037 (Mem0 correction, PR #226) |
| Budgets | 256, 512, 1,024 and full | `configs/common/budgets.yaml` | E014 |
| Non-inferiority margins | None on any benchmark. Paired differences are reported with intervals and no equivalence is claimed | none | E014; plan 6.9 |
| Splits and exclusions | As configured per benchmark | `configs/benchmarks/` | D007 |
| Metrics and statistics | Registered scorers; 95% paired cluster-bootstrap intervals with 10,000 resamples | `configs/common/scorers.yaml`; `docs/research/contracts.md` | D002 |
| Judge | Blind judge config version 2: DeepSeek-V4-Flash-0731 at revision `7872f01b…`, prompt `a5407e11…`. The official LongMemEval templates are judged by Azure gpt-4.1-mini | `configs/judges/blind.yaml`, `configs/judges/longmemeval-official.yaml` | D006 |
| Hypotheses | H2a, H2b, H2c, H1a and H1b | `docs/research/plan.md`, section 4.4 | PR #228 |

Values that config comments still call placeholders are frozen at their current values. These are the values every development run used, and none was tuned further. Examples are the retrieval depth and `top_k`, the assembler's support threshold, the slot inventory of the slot table and the summary window sizes. `write.per_history_tokens` stays `null`: no writer budget cap is enforced.

Not covered by this lock:

- The scorers of the optional benchmarks (HaluMem, MemoryAgentBench) are not registered. They are fixed before E020 and recorded as an addition.
- The models of the robustness checks (phase 7) are those of D006.
- The blind judge is not calibrated against human labels yet (T035). Calibration does not change the judge config.

Three points are disclosed in the preregistration and the paper:

- No primary model setting was named before the held-out runs. The integration owner advised against this (plan 6.9), and the user kept it. The setting shown as the main table is chosen after the formal results.
- The hypotheses of plan section 4.4 were written after the development results and before any held-out run.
- No non-inferiority margin is set, so the paper claims no equivalence with a baseline.

## Consequences

No tuning after the lock; every deviation is disclosed. Preregistration (T033) records the frozen files.

## Revisit when

Never; a change after the lock is a disclosed deviation, not a revision.

## Log

- 2026-11-23: proposed as part of the full project DAG.
- 2026-11-30: dependencies D007, D009, D010, E015 and E022 resolved; evidence summarised for the user by the integration owner of round 2026-11-29. Choices taken by the user the same day (the decision is recorded under `## Decision` when T037 is done):
  - Models: two model settings are run in the formal evaluation with identical analyses and reported side by side: (a) every LLM module on Qwen3-32B (writer, planner, answering and every baseline's internal LLM); (b) Qwen3-32B writer with Qwen3-8B planning and answering, baselines' internal LLMs on Qwen3-8B (plan 7.1 with the D006 amendment). Revised by the user the same day: no setting is designated primary before the held-out runs; which one the paper presents as the main table is chosen after the formal results. The integration owner advised against this (plan 6.9: the main configuration is fixed before any held-out run) and the user kept it; the preregistration (T033) therefore lists both settings without a primary, and the paper and the deviation record state that the headline setting was chosen after the formal results. Evidence E022: with the larger reader every system gains in judge accuracy, GRACE - baseline is unchanged on LoCoMo and LongMemEval-S, and GRACE's lead over rrf on the controlled sequences shrinks from +0.088 [+0.034, +0.141] to +0.019 [-0.027, +0.065] (difference in differences -0.069 [-0.130, -0.008]). E022 is reported in the main text.
  - Date rendering: changed before the lock in one shared form for all systems (new task T037; this decision now depends on it). Evidence E013 item 5.
  - Budgets: 256, 512, 1,024 and full, as in `configs/common/budgets.yaml` (E014).
  - Non-inferiority margins: none on any benchmark; only paired differences with intervals are reported and no equivalence is claimed (E014; plan 6.9).
  - Already fixed by earlier decisions and kept: writer Qwen3-32B, session units, final prompt and updater fix (D009, D010); vocabulary `local`, maintenance call off (D011, E015); template serialisation of view content (D008); retrieval BM25 + dense + graph, RRF, `routing: all` (E012, E013); greedy assembly with open items for planner variables only (E013); staleness `push_confirm` with local filters; blind judge v2 and its prompt (D006), human calibration in T035.
- 2026-12-01: T037 done (PRs #225, #226, #227); the research plan narrowed to the staleness criterion (PR #228, reviewed by the user). The user confirmed the lock; the decision is recorded under `## Decision`.
- 2026-12-01: clarifications found by the preregistration (T033) and decided by the user the same day; none changes a frozen file. (1) E016 runs the views with `state_speaker: user`, as the development evidence for H2a and H2b did (E003, E008); `configs/views/default.yaml` keeps `null` for the other benchmarks. (2) The controlled sequences were not bound at the lock (`configs/benchmarks/change-seq.yaml` has no version or splits, and no held-out sequence exists): the held-out generation config and seed are committed before the preregistration tag, the sequences are generated after it, and the binding is recorded as a planned addition. (3) The power re-estimation promised in `docs/research/change-sequences.md` is done on development families before the tag; sizes may grow, never shrink. (4) Formal runs: one run per system, budget and setting, temperature 0, seed 0. (5) H1a compares against `configs/engines/grace-slots.yaml`, with `configs/engines/slot-table.yaml` reported alongside.
- 2026-12-01: further decisions taken by the user the same day, for the preregistration (T033); none changes a frozen file. (6) Decision rule: a hypothesis counts as supported only when the 95% paired cluster-bootstrap interval lies wholly on the predicted side; no multiplicity correction; accuracy hypotheses are tested at budget 1,024. (7) H2c is measured on the extracted graphs of E018 and E019 without manual correction, tested against one half on LongMemEval-S and read from the point estimate on LoCoMo. (8) `docs/research/plan.md` and `docs/research/contracts.md` are not hashed as frozen files: the preregistration protocol carries the registered hypotheses and analysis rules, and the two documents may be edited later. This narrows the Files column of the Decision table for the rows "Metrics and statistics" and "Hypotheses". (9) Every human audit is first done by independent Claude subagents and marked "pending human review". (10) E016 may start on the agent sequence audit before the human review; this replaces the T016 log entry of 2026-11-29. (11) The wording defect found by the sequence audit (the `past` skeleton rendered as "was in / was at", 5 of 8 mismatches in 750 messages) is not fixed: the generator stays as frozen and the defect is disclosed. (12) If an audit later flags a held-out family, the data are not changed and nothing is excluded from the registered analyses; the mismatch rate is reported as label noise, and one sensitivity analysis fixed in the protocol repeats every test on the controlled sequences without the flagged families. (13) A names-only search of the frozen prompts' example names over the benchmark files is run before the tag and disclosed as a contact with held-out data (reason: a T032 prompt draft had used the speaker names of a held-out LoCoMo history).
- 2026-12-01: three more decisions taken by the user the same day, for the preregistration (T033); none changes a frozen file. (14) The names-only search of decision (13) found that the two speaker names of the second example in `resources/prompts/extract-claims/system.txt` occur together in exactly one held-out LoCoMo conversation; the content of that conversation was not read. The prompt is not changed: the collision is disclosed, and every registered LoCoMo analysis is reported on all 8 held-out conversations (deciding) and, as a sensitivity analysis fixed in the protocol, on the 7 without that conversation. (15) H1a carries a second condition, stricter than the rule of decision (6): besides the interval, all 8 held-out LoCoMo conversations must move in the predicted direction (reason: with 8 clusters the bootstrap interval may be too narrow). (16) Registered as the T033 manager chose them: bootstrap seed 20261129; held-out generation seed 20261201; H1b on all 20 density-10 sequences of each held-out family; H2c also reported without the count family; the mixed-effects model test of plan 6.9 is reported next to the bootstrap interval, the interval decides, and a disagreement is stated. The model is specified in the protocol and its implementation is a planned addition.
- 2026-12-01: decisions taken by the user the same day after the second review of the preregistration (PR #232); none changes a frozen file. (17) The mixed-effects test of decision (16) failed on development data as first specified (default optimiser at the boundary of zero between-cluster variance: a non-optimal fit reported as converged on H2a gold, no convergence on H1b setting (a)). It is replaced by a profile restricted-likelihood estimate over a between-cluster variance of at least 0, fully specified in the protocol and re-checked on development data before the tag; the model and the rule that the interval decides are unchanged. (18) H1a gets no overall verdict across the two model settings: both per-setting verdicts are stated wherever H1a is reported. (19) Four files under `runs/T006` and `runs/T007` hold held-out content written under annotation-only overrides (LoCoMo question text and evidence IDs; per-turn records of MultiWOZ test dialogues). The protocol discloses them; the integration owner removed their read permission the same day, and it is restored only after the tag exists. Whether their held-out rows were read before is not known. (20) Decision (14) stands; the disclosure states that the provenance of the example names is unknown and may be the authoring model's knowledge of the public dataset. Two further rules of the protocol were put to the user and accepted: a run is rerun only after an infrastructure failure, every attempt is listed, the first completed run is the registered one, and a hypothesis whose run cannot be completed on all clusters is reported as not tested; the sensitivity analysis of decision (12) uses the union of the families flagged by the agent audit and by the human review.
- 2026-12-01: decision taken by the user the same day after the third review of the preregistration (PR #232). (21) The full-history baseline on LongMemEval-S is run with both long-context models selected in D006 (Qwen3.5-27B and Gemma 4 31B IT) and both are reported side by side; no hypothesis depends on it. This removes a choice that the protocol had deferred to the E019 config. The two model configs are added to the frozen-file manifest unchanged.
- 2026-12-01: the tag `preregistration` was created on merge commit `075d8a1` with the user's authorisation. (22) The user decided that the formal experiments start on the tag and that the OSF registration named in the protocol is made later. The OSF timestamp will be later than the first held-out runs; this is a disclosed deviation, and until the registration exists the evidence of precedence is the public git tag.
