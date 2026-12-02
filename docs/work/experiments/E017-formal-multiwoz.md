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

Written on 2026-12-02 before any formal run. Governed by the preregistration (`docs/research/preregistration.md` at the git tag `preregistration`, sections 3, 4, 6, 7, 8 and 11), by the Log of D012 (decisions (1) to (31), readings 23a to 32) and by `docs/research/preregistration/deviations.yaml`. Where this file and the protocol differ, the protocol holds. Values the protocol leaves open are listed under "Open points" and are `null` in the config; the driver refuses a formal cell that needs one of them.

| Item | Value |
| --- | --- |
| Benchmark and split | MultiWOZ 2.4, held-out split of the frozen binding `configs/benchmarks/multiwoz.yaml`: the official test list, 1,000 dialogues, 14,744 messages, 7,372 state reads (every user turn; protocol section 6). Manifests: 2.4 `78ca9c26…e481fc35`, 2.2 `7916a2aa…c745d49c`, 2.1 `553f662f…c3d17`. One prediction file per cell, scored against 2.4 (main annotation), 2.2 and 2.1 separately, and against the derived offer-turn annotation `2.4-current-choice` (T006 rule, T028). Excluded and counted (section 6): the user goal; slot values outside the 30-slot inventory. No later turn is read and no gold state is fed back |
| Systems (protocol section 8, E017 row) | GRACE (`configs/engines/grace.yaml`); the other seven arms of ablation B (attribution guard x representation x time: `grace-noguard`, `grace-single`, `grace-noguard-single`, `grace-slots`, `grace-slots-noguard`, `grace-slots-single`, `grace-slots-noguard-single`) and its two single arms (`rrf-tagged`, `rrf`), exactly the arms of E011; ReacTOD (`resources/prompts/reactod`, `multiwoz_reactod.py`); deterministic overwrite and the rule that never writes system values (projections `overwrite` and `user-only` of the T028 slot rows); direct state output (`full-history-cached`, budget full, as the E001 cell `full-cached` that T028 scored). The guard as a projection of the same slot rows (`guard`) is an open point (5) |
| Model settings | Both settings of protocol section 3, no primary: (a) run's model Qwen3-32B, (b) Qwen3-8B; the writer of the GRACE and slot-table arms is Qwen3-32B in both. "Run's model" = planning and answering of the GRACE arms, the answering model of every engine system, and the internal LLM of ReacTOD and of the slot-row extractor (T028 used Qwen3-8B for both on development data). Temperature 0, seed 0, thinking off |
| State readout | As frozen and as in E011: every engine system outputs the dialogue state through the shared answer step (the answering LLM states the 30 official slots from its working context; a train ID cannot be stated this way, so train paired items are always wrong for these systems, as in E011). The projection of plan 6.5 from the claim graph (`rows_from_graph`) needs a predicate-to-slot mapping that was never fixed (E011 open item) and is not used (open point 2). ReacTOD and the slot-row projections fill `metadata.current_choice` |
| Metrics (`configs/common/scorers.yaml#multiwoz`, registered) | Primary: `paired_correct` (every original constraint of the domain kept and the current choice right) and `retained` (original constraints kept after an offer), both with the T006 `values_match` rule; exact match as sensitivity. Further: `choice_correct`, `paired_correct_conflict` and the strata `conflict`, `response`, `domain` (descriptive); JGA and slot F1 against 2.4, 2.2 and 2.1 separately; invalid output counts as wrong. Reported by the E017 row as well: stale-value use and over-marking on per-turn reads, which have no registered scorer (see "Coverage of the reporting code") |
| Analysis | Micro mean over the reads or items of the population (D002); macro mean of dialogue means as sensitivity. Every comparison is a paired difference with a 95% percentile interval from a cluster bootstrap over dialogues, 10,000 resamples (protocol section 7); the seed is open point 7. No hypothesis, no test, no equivalence; the number of reads in the population and the number scored are always shown; strata with fewer than 100 items are descriptive |
| Runs and reruns | One run per system, budget and model setting (D012 decision (4)); a rerun only after an infrastructure failure: D012 Log reading 26 (a writer, extractor or embedding call of the write side that failed all its transport attempts, or a server that does not answer or serves another model) for every run that calls a model, and D012 Log reading 32 (a read-side call, that is planning, repair, answering, embedding at read or a ReacTOD call, that failed all its transport attempts) for every system run (the engine systems, direct state output, ReacTOD; no E017 run exists before that reading); the slot rows (stage `ingest`) stay under reading 26. The driver writes these counts to `formal-postrun.json` after each run and refuses a new run of a cell while a completed earlier attempt has none; every attempt is listed; the first registered run of a cell is the one that counts; invalid outputs are part of the procedure |
| Code | GRACE runs on the code of `main` at the run. That code includes the correction of D012 decision (28) (PR #264, merged before this branch was cut: a planner output with a repeated variable name is handled as a plan without usable variables, the existing fallback path). Under the reading of (28) ("later GRACE reads use the corrected code") it applies to every GRACE arm of E017 that has a planner; it is a disclosed deviation from the tagged implementation (protocol section 11), recorded here and in the PR that reports the runs. Every formal run records its `code_sha`; the paper publishes the difference to the tagged commit |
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

Seconds are wall time of one sequential process (engine systems) or of the run with its worker threads (ReacTOD, slot rows), on servers shared with E016 and E019; tokens are per dialogue from `calls.jsonl` (input / output; "cached" is the prefix-cache hit the server reports; the Qwen3-8B server on 8252 runs without `--enable-prompt-tokens-details` and reports none).

| System, setting, budget | Run | Wall per dialogue | Writer (Qwen3-32B) per dialogue | Read side per dialogue |
| --- | --- | --- | --- | --- |
| GRACE (`grace.yaml`), (b), 1,024 | `E017-20261202T184154Z-2d7c` (cost) | 29.0 s (writer latency 20 s) | 8.8 calls; 45.7K / 1.43K tokens, 93% cached | planner and repair 27.8K / 1.07K; answer 6.5K / 0.73K (Qwen3-8B) |
| GRACE, (a), 1,024 | `E017-20261202T184755Z-1665` (smoke) | 46.5 s | 9.0 calls; 46.6K / 1.49K, 96% cached | planner and repair 28.7K / 1.13K; answer 6.4K / 0.63K (Qwen3-32B) |
| `grace-slots` (slot writer), (b), 1,024 | `E017-20261202T184737Z-0334` (smoke) | 29.6 s (writer 20 s) | 8.5 calls; 7.2K / 1.43K | planner and repair 36.2K / 1.44K (they serve nothing in a slot arm, E011); answer 7.3K / 0.81K |
| `rrf-tagged`, (b), 1,024 | `E017-20261202T184736Z-a564` (smoke) | 4.3 s | none | tagging 4.7K / 0.23K; answer 6.6K / 0.77K |
| `rrf`, (b), 1,024 | `E017-20261202T184736Z-c10e` (smoke) | 3.7 s | none | answer 6.2K / 0.83K |
| direct state output (`full-history-cached`), (b), full | `E017-20261202T184736Z-7ab0` (smoke) | 3.5 s | none | answer 6.2K / 0.83K |
| ReacTOD, (b) | `T028-20261202T184155Z-49dd` (cost) | 0.6 s at 12 threads (summed latency 4.8 s) | none | 12.9K / 0.97K |
| ReacTOD, (a) | `E017-20261202T184755Z-6572` (smoke) | 1.7 s at 16 threads (14 s) | none | 11.8K / 0.87K |
| slot rows, (b) | `T028-20261202T184155Z-36ce` (cost) | 0.4 s at 12 threads (2.7 s) | none | extraction 19.4K / 0.48K (run's model) |
| slot rows, (a) | `E017-20261202T185237Z-facc` (smoke) | 1.0 s at 16 threads (8.2 s) | none | extraction 19.7K / 0.50K |
| projection; score | `…184916Z-ac30`; `…185018Z-aa7e` | about 12 s and 33 s per run (CPU; mostly loading the split) | none | none |

Two observations for the open points: at budget 1,024 the whole dev dialogue fits, so `rrf` reads the same prompt as direct state output (73,867 against 73,886 answer input tokens over the 90 reads), as E011 found for offer turns; and the planner of the slot arms makes about as many calls as GRACE's although it reads an empty claim graph.

### Run plan (estimates)

Scaled to the 1,000 test dialogues (7,372 reads; factor 0.98 x 1,000 / 12 per dialogue measured above). "Sequential" is the sum over dialogues; an engine cell runs as 20 shards in parallel, so its ideal wall time is the sequential time / 20. The latencies above were measured at low concurrency; at 20 concurrent shards per cell they grow by a factor that was not measured here (the Qwen3-32B server batches; a factor of 1.5 to 3 is assumed for the ranges). The first formal writer cell serves as the calibration.

| Cells (per budget level) | Sequential | Wall with 20 shards (ideal; assumed range) | Main server load |
| --- | --- | --- | --- |
| 4 claim-graph arms (C1-C4), setting (b) | 7.9 h each | 24 min; 35-70 min each | writer Qwen3-32B (1.4M output tokens per cell); Qwen3-8B |
| 4 slot arms (C5-C8), setting (b) | 8.1 h each | 24 min; 35-70 min each | as above |
| 4 claim-graph arms, setting (a) | 12.7 h each | 38 min; 60-115 min each | Qwen3-32B for writer, planner and answer |
| 4 slot arms, setting (a) | about 13 h each | 40 min; 60-120 min each | Qwen3-32B |
| `tagged`, `rrf` (C9, C10), both settings | 1.0-1.2 h each | 3-4 min; 5-10 min each | run's model, embeddings |
| direct state output (C11), both settings (budget full, once) | 1.0 h each | 3 min; 5-10 min each | run's model with prefix caching |
| ReacTOD (C12), (b) and (a) | 1.3 h and 3.9 h of call latency | 6-10 min and 15-30 min at 16 threads | run's model |
| slot rows (C13), (b) and (a); projections C14, C15 | 0.7 h and 2.3 h of call latency | 3-6 min and 10-15 min; projections about 2 min | run's model |
| 30 score runs (one budget level) | about 1-2 min each | CPU only | none |

- **Total for one budget level**: the 16 writer cells dominate, about 2 x 4 x (35-70 min) + 2 x 4 x (60-120 min) = 13 to 25 hours if the cells run one after another on one Qwen3-32B server; with two Qwen3-32B servers, or two cells at a time on one, about 7 to 13 hours. Everything else adds about 2 hours. Writer output: about 1.4M tokens per writer cell, 23M per budget level. Every further budget level repeats all 20 budgeted cells, writer included (a system run reads per turn and cannot reuse another run's write side; E012), so 2 levels about double and 4 levels about quadruple the writer time.
- **Order**: (1) decisions on the open points recorded and the config updated and committed; (2) the cells without a writer (C13 slot rows and C14, C15 projections, C12 ReacTOD, C9-C11) in both settings, about 2 hours, each scored at once; (3) the writer cells, setting (b) first (its run's model is the shared Qwen3-8B, so it can start while the Qwen3-32B servers have one free slot), then setting (a); (4) the reporting code for the paired differences (and the other missing items decided under the open points), dry-run on development runs first, then on the registered runs.
- **Server placement (requests to the integration owner; this session starts and stops no server)**: setting (b) needs Qwen3-8B (the shared 8252 on GPU 3 runs with a memory fraction of 0.2; 20 to 40 concurrent shards will queue on it), the writer Qwen3-32B and embeddings (8251 or 8256). The writer and setting (a) need a Qwen3-32B server: 8253 (GPU 0) after E016 ends (expected about 2026-12-03 05:00 UTC) and/or 8255 (GPU 6) after the E019 formal runs. Direct state output (`full-history-cached`) should run on a server with prefix caching and `--enable-prompt-tokens-details`, so that `calls.jsonl` records the cached tokens: 8253 and 8255 have both, 8252 has prefix caching but not the details flag (the answers are the same either way; only the cost record differs). The reservations go into `runs/compute.yaml` before the first formal run and are copied into `--compute`.

### Open points (for the integration owner and the user; not decided here)

1. **Budgets of the budgeted systems (C1-C10).** The protocol lists 256, 512, 1,024 and full and runs "each system once per benchmark, budget and model setting"; it tests no hypothesis on MultiWOZ. E011 used 256 only, because at 1,024 the whole dialogue fits at every offer turn and the memory selects nothing (confirmed above: `rrf` at 1,024 reads the same prompt as direct state output). Each level repeats every writer pass (Run plan). Options: 256 only (the development procedure); 256 and 1,024; all four. The config has `budgets: null`.
2. **State readout of the GRACE arms.** As frozen and as in E011, the answering LLM states the slots from its working context; train paired items are then always wrong (no train ID can be stated). Plan 6.5's projection of the claim graph onto the official slots (`rows_from_graph` of T028) needs a predicate-to-slot mapping that was never fixed (E011 open item; D010 names the readout as a bottleneck). Proposed: the answer readout as frozen; a projection would be a new procedure fixed after the lock and could only be an addition labelled as such. Decide whether anything beyond the frozen readout is run.
3. **Both model settings for all ten arms.** The protocol produces the accuracy tables in both settings and lists the ablation arms among E017's systems; E011 ran setting (b) only. Running all ten arms in both settings is the protocol reading (planned above); a reduction (for example the eight writer arms in setting (b) only, GRACE in both) would halve the writer time of setting (a) and must be recorded as a decision before the run.
4. **Writer-variance run.** E011 ran the main arm twice to measure writer noise (outputs of the Qwen3-32B writer differ between runs at temperature 0 under batching) and read every guard contrast against that difference. The protocol has one run per cell and reports further runs as additional. Is a second, labelled run of `grace` per setting made as a variance reference (reported as additional, never replacing the first)? The driver would take it only with `--another-attempt "<decision>"`.
5. **Guard projection on the slot rows** (`guard-projection`, C16): D010 reports it as mechanism evidence; it is not in the E017 row of protocol section 8; no model cost (one projection and one score per setting). The config marks it `open: true`.
6. **Stale-value use.** The E017 row reports it; MultiWOZ has no registered scorer for it. The only development definition is E011's descriptive `offer_overwrite|conflict=true` (on retention items whose original value conflicts with the offer, the predicted slot holds the offered value). Adopt it as is?
7. **Bootstrap of the comparisons.** Seed and routine of the paired differences (no hypothesis): the registered routine of protocol section 7 (`ratio_bootstrap`, seed 20261129, interpolated percentiles) or the development compare of E011 (`changeseq.paired_bootstrap`, seed 0). The per-system intervals that `grace.cli.multiwoz score` writes use seed 0 and an index rule; they stay as they are in the score records either way.
8. **Over-marking on per-turn reads.** Listed in the E017 row; no development run measured it on MultiWOZ and no driver exists (Coverage). Options: new reporting code that replays the change sets of the GRACE system runs (one writer unit per user turn) and re-queries every resident view after every message with the claim-pattern and predicate-level strategies (the E009 probe), dry-run on development runs first; or report it as not run.
9. **Server reservations** as in the Run plan, including whether 8252 is restarted through `scripts/serve-model.sh` (which enables prefix caching and `--enable-prompt-tokens-details`) before direct state output runs on it. The serving condition the config requires for direct state output is recorded in each run's `resolved-config.yaml` (`model.serving`), and the post-run counts flag a run whose server reported no cached tokens.

Settled operational values (not open): **shards and workers** (20 shards per engine cell, 16 threads for ReacTOD and the slot rows) were accepted by the integration owner (s01-integration, review of PR #272, 2026-12-02); they change no computed value except through server batching (the writer-noise remark of point 4), and a later change is recorded. The correction of D012 decision (28) is already in the base of this branch (Design, "Code").

**Which cells may start before the open points are decided** (once the servers are reserved and copied into `--compute`): cells that depend on none of points 1 to 8 are the slot rows (C13) in both settings, the `overwrite` and `never-write` projections (C14, C15) and their scores, ReacTOD (C12) in both settings and its score, and direct state output (C11, budget `full`) in both settings and its score. Every budgeted cell (C1-C10) waits for point 1, the setting (a) writer arms also for point 3, the guard projection (C16) for point 5, and the comparisons and the reporting code for points 6 to 8. The driver enforces points 1 and 5 (`budgets: null`, `open: true`); point 3 is not enforced by the code and is a rule of this file.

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
- 2026-12-02: manager session `m01-E017` started on `task/E017-formal-multiwoz` from base `fc0d2161cb0cd582501930f366df7b4096d9ae83`; Issue #271. Dependency T033 is done (tag `preregistration`). `uv run python -m grace.cli.preregistration check`: 0 problems in 155 frozen files. This dispatch is preparation only: no held-out run.
- 2026-12-02: design written from the protocol before any formal run (Design, cell table, coverage of the reporting code, open points). Config `configs/experiments/E017/multiwoz.yaml` and driver `src/grace/cli/formal_multiwoz.py` added (new files only; tests `tests/unit/test_formal_multiwoz.py`). The driver calls the harness system stage (`drive.run_system`, as `ablation_b system` and `pilot system` did) and `grace.cli.multiwoz` `cmd_reactod`, `cmd_rows`, `cmd_project`, `cmd_score` (T028) unchanged; for one call it sets `multiwoz.EXPERIMENT` to E017. Guards as in the E018 and E019 drivers: clean tree, committed config only, preregistration check, held-out only, `--compute`, no fake backend or subsets in a formal run, open config values refused, server check (`GET /models`) before the run directory exists, `formal-run.json` with the cell, attempts per cell with `--another-attempt`, upstream checks (first registered run of its cell; a score takes every shard of one cell once and the 1,000 dialogues), post-run counts of D012 reading (26) (`formal-postrun.json`, from `grace.cli.formal_locomo.postrun_counts`; extended to reading (32) on the same day, see below), smoke mode on the development split under `runs/scratch/`. `make test` (1,413 tests) and `make lint` pass.
- 2026-12-02: dry runs on development data (MultiWOZ dev; not formal; no result reported), servers used lightly: Qwen3-8B 8252 and embeddings 8251 (GPU 3), Qwen3-32B 8253 (GPU 0, E016 running).
  - Cost runs through the development drivers (12 dev dialogues, 90 reads; `runs/E017/artifacts/m01-E017-dev/cost/`): GRACE (b) 1,024 `E017-20261202T184154Z-2d7c` completed; ReacTOD (b) `T028-20261202T184155Z-49dd` completed; slot rows (b) `T028-20261202T184155Z-36ce` completed.
  - Smoke runs of the driver (`runs/scratch/E017-m01/smoke/E017/`, each with `SMOKE.txt`) on the same 12 dialogues while the driver was still uncommitted: `grace` (a) `…184755Z-1665`, `slots-guard-bi` (b) `…184737Z-0334`, `tagged` (b) `…184736Z-a564`, `rrf` (b) `…184736Z-c10e`, `direct-state` (b) `…184736Z-7ab0`, ReacTOD (a) `…184755Z-6572`; all read every dialogue and wrote 90 predictions, and the harness marked each `failed` with "code_dirty: uncommitted changes; not a formal run" (as it marks every run of a dirty tree). Three projections of the slot rows from the dirty tree (`…184830Z-54aa`, `…184842Z-e15c`, `…184854Z-05e2`) likewise.
  - From the committed tree (`7dee765`, then `8a3c0b1` with this file's draft): projections `overwrite` `…184916Z-ac30`, `never-write` `…184929Z-4164`, `guard-projection` `…184941Z-9523` of `T028-…-36ce`, completed; score runs of the two projections, of the ReacTOD cost run and of the GRACE cost run (`…185018Z-aa7e`, `…185051Z-a646`, `…185124Z-f9ea`, `…185157Z-87b8`), completed; `grace` (b) 256 on two dialogues `…185237Z-6cc6` completed (post-run counts: 41 write-side calls, none failed in transport, no infrastructure failure) and its score `…185501Z-696b` completed; slot rows (a) `…185237Z-facc` completed and its `never-write` projection `…185513Z-7c7a` completed. Two runs started while this file was uncommitted (`…185413Z-306f`, `…185425Z-453b`) were marked failed by the dirty-tree rule and repeated.
  - Not exercised: the formal mode beyond the unit tests with stand-ins (it needs held-out data), any held-out load, 20 concurrent shards on one server.
- 2026-12-02: proposed status `E017: planned -> active` (owner `m01-E017`, Issue #271) for `plan.yaml`.
- 2026-12-02: independent review of PR #272 at `cf8785f` by the integration owner (fix first). `origin/main` merged into the branch (D012 reading (32), PR #270; the E019 part B driver, PR #269). Changes, all in this experiment's own files: (1) the post-run counts are now stage-aware, as in `grace.cli.formal_longmemeval_b`: reading (26) for every run that calls a model, and reading (32) for every system run (engine systems, direct state output, ReacTOD), where a read-side call that failed all its transport attempts also makes the run an infrastructure failure; the slot rows (`ingest`) stay under (26). (2) New command `postrun --run <run dir>`; a new run of a cell is refused while a completed earlier attempt of a model command has no `formal-postrun.json`. (3) The writer endpoint is taken from `ClientSettings.writer_info`, the endpoint the harness calls: in setting (a) the writer is the run's model at `--base-url`, and `--writer-url` is refused, so the sidecar records the server actually used. (4) The note that the D012 (28) correction still had to reach `main` is replaced: it is in the base (PR #264) and applies to E017. Former open point 9 is removed and the open points are renumbered. (5) The config gives direct state output its serving condition (`serving`: prefix caching and cached-token reports, as `scripts/serve-model.sh` starts a server); it is recorded in `resolved-config.yaml` as `grace.cli.pilot` does. (6) Shards 20 and workers 16 are accepted as operational values, and the file now lists which cells may start before the open points are decided. The tests (28 in the E017 file) include an exhausted read-side call; `make test` and `make lint` pass. No formal command was run.
