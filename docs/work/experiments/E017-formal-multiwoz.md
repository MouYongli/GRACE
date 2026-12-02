---
id: E017
title: "Formal run: MultiWOZ"
created: 2026-11-23
---

# E017 · Formal run: MultiWOZ

## Question

On the 1,000 test dialogues, does the system keep the original constraint and report the current selection after a system offer? Primary evidence for the attribution-guard claim of RQ1, unless D007 moved it to the controlled sequences.

D007 (2026-11-28) did not move it: MultiWOZ stays the primary evidence for the attribution-guard claim and the controlled sequences are supporting evidence. D010 (2026-11-29) narrowed the claim on development data: no end-to-end effect of the attribution guard is claimed on extracted graphs; the guard as a projection on structured state is reported as mechanism evidence. The preregistration states no hypothesis for MultiWOZ (protocol section 2, "Comparisons without a hypothesis": "the attribution guard (no effect is claimed; decision D010) and every MultiWOZ comparison, including the fixed slot table on MultiWOZ"). E017 therefore reports paired differences with 95% dialogue-cluster intervals; no test decides anything and no equivalence is claimed.

## Design

Written on 2026-12-02 before any formal run. Governed by the preregistration (`docs/research/preregistration.md` at the git tag `preregistration`, sections 3, 4, 6, 7, 8 and 11), by the Log of D012 (decisions (1) to (31), readings 23a to 27) and by `docs/research/preregistration/deviations.yaml`. Where this file and the protocol differ, the protocol holds. Values the protocol leaves open are listed under "Open points" and are `null` in the config; the driver refuses a formal cell that needs one of them.

| Item | Value |
| --- | --- |
| Benchmark and split | MultiWOZ 2.4, held-out split of the frozen binding `configs/benchmarks/multiwoz.yaml`: the official test list, 1,000 dialogues, 14,744 messages, 7,372 state reads (every user turn; protocol section 6). Manifests: 2.4 `78ca9c26…e481fc35`, 2.2 `7916a2aa…c745d49c`, 2.1 `553f662f…c3d17`. One prediction file per cell, scored against 2.4 (main annotation), 2.2 and 2.1 separately, and against the derived offer-turn annotation `2.4-current-choice` (T006 rule, T028). Excluded and counted (section 6): the user goal; slot values outside the 30-slot inventory. No later turn is read and no gold state is fed back |
| Systems (protocol section 8, E017 row) | GRACE (`configs/engines/grace.yaml`); the other seven arms of ablation B (attribution guard x representation x time: `grace-noguard`, `grace-single`, `grace-noguard-single`, `grace-slots`, `grace-slots-noguard`, `grace-slots-single`, `grace-slots-noguard-single`) and its two single arms (`rrf-tagged`, `rrf`), exactly the arms of E011; ReacTOD (`resources/prompts/reactod`, `multiwoz_reactod.py`); deterministic overwrite and the rule that never writes system values (projections `overwrite` and `user-only` of the T028 slot rows); direct state output (`full-history-cached`, budget full, as the E001 cell `full-cached` that T028 scored). The guard as a projection of the same slot rows (`guard`) is an open point (5) |
| Model settings | Both settings of protocol section 3, no primary: (a) run's model Qwen3-32B, (b) Qwen3-8B; the writer of the GRACE and slot-table arms is Qwen3-32B in both. "Run's model" = planning and answering of the GRACE arms, the answering model of every engine system, and the internal LLM of ReacTOD and of the slot-row extractor (T028 used Qwen3-8B for both on development data). Temperature 0, seed 0, thinking off |
| State readout | As frozen and as in E011: every engine system outputs the dialogue state through the shared answer step (the answering LLM states the 30 official slots from its working context; a train ID cannot be stated this way, so train paired items are always wrong for these systems, as in E011). The projection of plan 6.5 from the claim graph (`rows_from_graph`) needs a predicate-to-slot mapping that was never fixed (E011 open item) and is not used (open point 2). ReacTOD and the slot-row projections fill `metadata.current_choice` |
| Metrics (`configs/common/scorers.yaml#multiwoz`, registered) | Primary: `paired_correct` (every original constraint of the domain kept and the current choice right) and `retained` (original constraints kept after an offer), both with the T006 `values_match` rule; exact match as sensitivity. Further: `choice_correct`, `paired_correct_conflict` and the strata `conflict`, `response`, `domain` (descriptive); JGA and slot F1 against 2.4, 2.2 and 2.1 separately; invalid output counts as wrong. Reported by the E017 row as well: stale-value use and over-marking on per-turn reads, which have no registered scorer (see "Coverage of the reporting code") |
| Analysis | Micro mean over the reads or items of the population (D002); macro mean of dialogue means as sensitivity. Every comparison is a paired difference with a 95% percentile interval from a cluster bootstrap over dialogues, 10,000 resamples (protocol section 7); the seed is open point 7. No hypothesis, no test, no equivalence; the number of reads in the population and the number scored are always shown; strata with fewer than 100 items are descriptive |
| Runs and reruns | One run per system, budget and model setting (D012 decision (4)); a rerun only after an infrastructure failure (D012 Log reading 26: a writer, extractor or embedding call that failed all its transport attempts, or a server that does not answer or serves another model); every attempt is listed; the first registered run of a cell is the one that counts; invalid outputs are part of the procedure |
| Code | GRACE runs on the code of `main` at the run, which must include the correction of D012 decision (28) (a repeated planner variable handled as a plan without usable variables). That correction is a disclosed deviation from the tagged implementation; it is recorded for E017 when it lands. Every formal run records its `code_sha`; the paper publishes the difference to the tagged commit |
| Config | `configs/experiments/E017/multiwoz.yaml` (new; frozen files and protocol values only) |
| Driver | `uv run python -m grace.cli.formal_multiwoz` (new; `src/grace/cli/formal_multiwoz.py`, tests `tests/unit/test_formal_multiwoz.py`) |

### What the formal run repeats, and where it differs from development

- **Engine systems** (the ablation B arms and direct state output): the harness system stage `grace.eval.runner.harness.drive.run_system`, as `grace.cli.ablation_b system` (E011; E007 final writer round) and `grace.cli.pilot system` (E001) called it. Same engine configs, run's model, writer, seed and answer step.
- **ReacTOD, slot rows, projections, score**: `grace.cli.multiwoz` (T028) `cmd_reactod`, `cmd_rows`, `cmd_project`, `cmd_score`, unchanged.
- **Differences from E011, all set by the protocol**: (i) all 1,000 test dialogues, not a seeded subset of dialogues with an offer item; (ii) every user turn is read (section 6), not only the offer turns. Reading every turn changes the GRACE write side: a read flushes the open writer unit, so the writer sees each dialogue in one unit per user turn (E011 noted that its offer-turn reading gave fewer, larger units). The development evidence for the guard therefore came from a coarser unit schedule than the formal run uses; this is disclosed with the results. (iii) Both model settings; E011 ran setting (b) only. (iv) The budget is open (open point 1); E011 used 256.

### Cell table

Commands of `grace.cli.formal_multiwoz`; every model command takes `--setting a|b`, `--base-url` (server of the setting's model) and `--compute "<reservation>"`; an engine system with a writer also `--writer-url`, one with dense retrieval `--embed-url`. Engine systems are split into the config's 20 shards (`--shard 1..20`; shard k holds the sorted dialogue IDs at positions k-1, k-1+20, ...); a cell is scored once over all its shards.

| Cell | Command | Stage | Model calls | Runs per setting and budget |
| --- | --- | --- | --- | --- |
| C1 | `system --system grace` | system | writer (Qwen3-32B), planner and answer (run's model), embeddings | 20 shards + 1 score |
| C2-C4 | `system --system graph-noguard-bi`, `graph-guard-single`, `graph-noguard-single` | system | as C1 | 20 + 1 each |
| C5-C8 | `system --system slots-guard-bi`, `slots-noguard-bi`, `slots-guard-single`, `slots-noguard-single` | system | slot writer (Qwen3-32B, `extract-slots-attributed`), planner over the empty claim graph and answer (run's model), embeddings | 20 + 1 each |
| C9 | `system --system tagged` | system | dialogue-act tagging and answer (run's model), embeddings | 20 + 1 |
| C10 | `system --system rrf` | system | answer (run's model), embeddings | 20 + 1 |
| C11 | `system --system direct-state` (budget `full` only) | system | answer (run's model); server with prefix caching | 20 + 1, per setting only |
| C12 | `reactod` | system | ReacTOD loop (run's model) | 1 + 1 score, per setting |
| C13 | `rows` | ingest | one `extract-slots` call per message (run's model) | 1, per setting |
| C14, C15 | `project --system overwrite`, `project --system never-write` on C13 of the setting | read | none | 1 + 1 score each, per setting |
| (C16) | `project --system guard-projection` | read | none | open point 5 |
| Score | `score --run <run> [--run ...]` | score | none (CPU) | one per cell |

Count with one budget (B = number of budgets of open point 1): budgeted cells C1-C10: 10 x 2 x B cells, 400 x B system runs and 20 x B score runs; C11: 2 cells, 40 runs; C12-C15: 2 x (1 + 1 + 2) runs; scores of C11-C15: 2 x 4. With B = 1: 22 + 8 cells, 440 system runs, 4 ingest or projection runs plus 2 ReacTOD runs, 30 score runs.

### Coverage of the reporting code

`grace.cli.registered_analysis` covers no E017 metric; none is needed for a hypothesis. What the E017 row of protocol section 8 reports and what produces it:

| Reported | Produced by | Status |
| --- | --- | --- |
| JGA and slot F1 per annotation (2.4, 2.2, 2.1); `retained`, `choice_correct`, `paired_correct`, `paired_correct_conflict` with exact-match sensitivity and the strata `conflict`, `response`, `domain`; derived item counts | `grace.cli.multiwoz score` (T028) per cell, called by the driver's `score`: `summary.json` (value, n, invalid, dialogue-cluster interval), `metrics.json`, `derived-gold.jsonl`, the derived summary in `resolved-config.yaml` | Covered, per system. Its interval uses seed 0 and the index rule `int(q x B)`, not the registered interpolation (open point 7) |
| Paired differences between systems (guard on - off, representation, time, tag gain, GRACE arm - never-write rule, GRACE - each baseline), per setting, on every metric above | nothing for E017: the T028 score writes no item-level values; `grace.cli.ablation_b compare` reads item rows that only `ablation_b score` writes, over the E011 population (offer turns of the seeded subset) and with JGA on 2.4 only and no slot F1 | **Missing.** Reporting code to add (protocol section 11): item-level values of each cell from its predictions with `multiwoz.score_values`, the paired cluster bootstrap over dialogues, failing on an unpaired item; macro mean, per-dialogue differences and leave-one-out as sensitivity |
| Share of the guard gain obtained by the tag (plan 4.2 narrowing rule) | `ablation_b.guard_share` | Function exists; wired only into `ablation_b compare` (E011 population). Part of the missing reporting code |
| Stale-value use | E011's descriptive `offer_overwrite\|conflict=true` (`ablation_b.mw_values`): on retention items whose original conflicts with the offer, the predicted slot holds the offered value. Not registered | **Missing** from the E017 pipeline; its definition is open point 6 |
| Over-marking on per-turn reads | no development run measured it on MultiWOZ; `grace.cli.staleness` reads ingest runs (one writer unit per session = per dialogue), not the change sets of a per-turn system run | **Missing**: no driver and no development evidence (open point 8) |
| Cost (tokens per read, cache-adjusted) | `calls.jsonl` of every run | Records exist; plan 6.5 makes no cost argument on MultiWOZ and the E017 row does not list cost |

### Dry runs on development data (2026-12-02)

Not formal runs; no result of them is reported. Development data only (MultiWOZ dev, the official validation list); servers used lightly as briefed: Qwen3-8B on 8252 and embeddings on 8251 (GPU 3, shared), Qwen3-32B on 8253 (GPU 0, E016 running).

- **Cost runs**, through the development drivers directly (harness `drive.py`; `grace.cli.multiwoz`), on 12 dev dialogues (90 user-turn reads; IDs in `runs/E017/artifacts/m01-E017-dev/cost/histories.txt`), under `runs/E017/artifacts/m01-E017-dev/cost/` (`NOTE.txt` there): GRACE setting (b) budget 1,024 `E017-20261202T184154Z-2d7c` (completed); ReacTOD (b) `T028-20261202T184155Z-49dd` and slot rows (b) `T028-20261202T184155Z-36ce` (12-dialogue seeded sample, seed 28; completed).
- **Smoke runs of the E017 driver** (`--smoke-root runs/scratch/E017-m01/smoke`, each run directory marked `SMOKE.txt`): see the Log for run IDs and outcomes.

Measured per dialogue (12 dev dialogues, 7.5 user turns each on average; test: 7.37), one sequential process per run:

COST_TABLE

### Run plan (estimates)

RUN_PLAN

### Open points (for the integration owner and the user; not decided here)

OPEN_POINTS

## Acceptance

- [ ] Design written before the first formal run; open points decided and recorded before the run.
- [ ] Every number traces to a run report (`experiment-report` skill).

## Runs

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |

## Results

Not run.

## Conclusion

Pending.

## Log

- 2026-11-23: created from the full project DAG.
LOG
