---
id: E018
title: "Formal run: LoCoMo"
created: 2026-11-23
---

# E018 · Formal run: LoCoMo

## Question

On the eight held-out histories, how do accuracy, evidence recall and cumulative cost compare with the baselines, and what do later writes cost under streaming? Serves RQ1, the amortisation part of RQ3 and natural over-marking for RQ2.

## Design

Governed by the preregistration (`docs/research/preregistration.md` at the git tag `preregistration`, sections 2, 3, 4, 5, 6, 7, 8, 10 and 11) and by the Log of D012 (decisions 1 to 25, readings 23a to 24j). Where this file and the protocol differ, the protocol holds. Configs: `configs/experiments/E018/accuracy.yaml` and `staleness.yaml`, written from frozen files only and committed with the driver before the first formal run.

| Item | Value |
| --- | --- |
| Benchmarks and splits | LoCoMo `3eb6f2c`, held-out split of the frozen binding `configs/benchmarks/locomo.yaml`: conv-30, conv-41, conv-42, conv-43, conv-44, conv-47, conv-48, conv-50; 4,954 messages; 1,232 questions of categories 1 to 4, each read at the end of its history. Category 5 (359 held-out questions) is excluded by the frozen adapter option and is reported as not evaluated (open point 4 below) |
| Systems and baselines | GRACE (`grace.yaml`) and the baselines of protocol section 4: full history without and with prefix caching, hybrid retrieval (`rrf.yaml`), rolling summary rewritten and reused, the fixed slot table standalone (`slot-table.yaml`) and inside the GRACE assembly (`grace-slots.yaml`), query-time resolution (`grace-append-only.yaml`), the template variant (`grace-template.yaml`), Mem0. Model settings (a) and (b) of protocol section 3, no primary. The channel ablation and the streaming read points are part 2 (below) |
| Metrics | Token-F1 (`configs/common/scorers.yaml#locomo`, `f1`) and blind-judge accuracy (`judge-accuracy`, judge config `configs/judges/blind.yaml`, not yet calibrated: T035); evidence recall, strict and lenient; view hit rate; cumulative tokens over reads; per category; the natural distribution of staleness on the extracted graphs. Under streaming (part 2): answer consistency between v(q) and N, over-marking and rebuild tokens |
| Hypotheses | H1a, one verdict per model setting: GRACE minus the slot table inside the same assembly, token-F1 at 1,024 tokens, end-of-history reads; supported only when the interval lies above 0 and all 8 conversations show a positive difference. H2c, LoCoMo share: read from the point estimate against one half (no test with 8 clusters). Decision rules, bootstrap routine (10,000 resamples, seed 20261129, conversation) and the mixed-model test: protocol sections 2 and 7 |
| Sensitivity versions | Every registered LoCoMo result also on the 7 conversations without conv-30 (1,151 questions; protocol section 10) and H1a also without the audited questions (list: section "Inputs of the registered analysis") |
| Seeds and budget | One run per system, budget and model setting; temperature 0, seed 0. Workers fixed in `accuracy.yaml`: 2 histories in parallel for ingest and read runs (as every development ingest and read run), 16 parallel judge calls (as the 17 judge runs of E022 and T037); no command-line option changes them. Memory budgets 256, 512, 1,024 and full; hypotheses on accuracy at 1,024. A rerun only after an infrastructure failure; every attempt is listed; the first completed run is the registered one |
| View settings | Engines as frozen. The staleness probe uses the six template families of `configs/views/default.yaml` with instantiation threshold 1 and `state_speaker: null`; the graphs are not corrected |
| Config | `configs/experiments/E018/accuracy.yaml`, `configs/experiments/E018/staleness.yaml` |

### Driver

`uv run python -m grace.cli.formal_locomo <command>` (new file). It adds no measurement: every command calls the development driver that produced the LoCoMo development evidence, so the records have the development shapes that `grace.cli.registered_analysis` reads.

| Command | Development driver it calls | Development precedent | Stage of the run |
| --- | --- | --- | --- |
| `ingest --system S [--reader R]` | `harness.stages.run_ingest` | E007, E014 | `ingest` |
| `read --system S --reader R --budget B --ingest RUN` | `grace.cli.reader_scale.run`, stage `read` | E022, T037 | `read` |
| `run --system S --reader R --budget B` | `grace.cli.reader_scale.run`, stage `system` | E022, T037 | `system` |
| `score --run RUN` | `grace.cli.locomo_score` | E014, T037 | `score` |
| `evidence-score --run RUN` | `grace.cli.evidence_score` | E013 | `score` |
| `judge --run RUN --judge-url U --gpus G` | `grace.cli.run.judge` | E014, E022 | `judge` |
| `judge-score --run RUN --judge-run RUN` | `grace.cli.judge_score` | E014, E022 | `score` |
| `staleness --ingest RUN` | `grace.cli.staleness.measure` | E009 | `probe` |

Guards of a formal command, applied before anything is created: a clean worktree; `grace.cli.preregistration check` without a problem; the held-out split of the frozen binding only; `--compute` for every command that calls a model server; no fake backend and no subset of the conversations; the run a command builds on is a completed formal E018 run of committed code on the bound data; attempts are listed (a directory with `formal-run.json` and no records counts as an attempt of the cell its sidecar names) and a further run of a cell needs `--another-attempt "<reason>"`; the run a command builds on lies in the run root of E018 and is the first completed run of its cell there, so nothing is built on an additional attempt and both settings and the staleness probe sit on the same ingest run; before a run directory is created, every server the command will use (run's model, writer, embedding, judge) must answer `GET <base_url>/models` with the expected served name. For a read: the ingest run is of the engine config the system reads from, with an identical `write_side`; an ingest that calls the run's model was made with the reader of the read; a shared ingest made no call on the run's model. After an `ingest`, `read` or `run` command the driver writes `formal-postrun.json` next to the sidecar and prints it: the write-side calls (category `W` and write-triggered embeddings) that failed all their transport attempts, the failed attempts, the invalid outputs and the units the GRACE writer gave up (`writer.json` `failures` at or above `max_unit_failures`, 2), and whether the run is an infrastructure failure under D012 reading (26): if and only if at least one write-side call (writer or embedding) failed all its transport attempts, a call cut off by the end of the ledger included (not registered, rerun with the attempt listed); a failed server check refuses the command before the run exists. Invalid outputs never ground a rerun, and units given up are information only, recorded with how many of them had a transport-failed call (attributed by history and the unit's first version). For the baselines, which keep no record of a given-up message, the transport-failed calls of the ledger are that record. A read run gives up no writer work: the harness fails a read run that commits write-side work, and every ingest ends with `finish()`. Every formal run directory gets `formal-run.json` at creation; a smoke run (`--smoke-root`, development data, outside the run directories of every node; under the runs root only `runs/scratch/`) gets `SMOKE.txt`.

### Ingest runs and model settings

The writer of GRACE is Qwen3-32B in both settings, and the write side of an engine with a writer calls only the writer and the embedding server (development ingests E007, E014: 44 to 46 extraction calls on Qwen3-32B, 928 embedding calls, no call on the run's model). Such an engine is ingested once and both settings read from that run (`ingest: shared`); the run's model recorded by the ingest is Qwen3-8B, as in development, and the driver refuses to share an ingest in which that model was called. A baseline whose write side calls the run's model (standalone slot table, rolling summaries, Mem0) is ingested once per setting (`ingest: per-reader`). Every read run of `grace`, `grace-slots` and `slot-table` sits on an ingest run of its own engine config; the template variant reads the ingest of `grace`, as in E014 (it changes the read side only).

### Cells

Every run of the experiment. "x2" means one run per model setting, (a) Qwen3-32B and (b) Qwen3-8B as the run's model. Part 1 is what the driver and config of this file cover; part 2 gets its configs and commands before it runs.

Part 1a, the runs behind H1a and H2c (run first):

| # | Cell | Command | Runs | Consumed by |
| --- | --- | --- | --- | --- |
| 1 | Ingest of `grace` (shared) | `ingest --system grace` | 1 | cells 3, 5; the reads of `grace` and `grace-template` |
| 2 | Ingest of `grace-slots` (shared) | `ingest --system grace-slots` | 1 | cell 5 |
| 3 | Natural-staleness probe on the graphs of cell 1 | `staleness --ingest <1>` | 1 | registered analysis `--h2c-locomo` (H2c, LoCoMo share; without conv-30; without the count family) |
| 4 | Ingest of `slot-table`, x2 | `ingest --system slot-table --reader R` | 2 | cell 5 |
| 5 | Reads at 1,024 of `grace`, `grace-slots`, `slot-table`, x2 | `read --system S --reader R --budget 1024 --ingest <run>` | 6 | cells 6, 7 |
| 6 | Token-F1 of the 6 read runs | `score --run <5>` | 6 | registered analysis `--h1a-a`, `--h1a-b` (GRACE, comparator), `--h1a-a-standalone`, `--h1a-b-standalone` |
| 7 | Blind judge and judge score of the reads of `grace` and `grace-slots`, x2 | `judge --run <5>`, `judge-score --run <5> --judge-run <judge>` | 4 + 4 | registered analysis `--h1a-a-judge`, `--h1a-b-judge` (accuracy alongside) |

Part 1b, the other end-of-history runs (descriptive: comparisons without a hypothesis, protocol section 2):

| # | Cell | Command | Runs | Consumed by |
| --- | --- | --- | --- | --- |
| 8 | Ingest of `grace-append-only` (shared) | `ingest` | 1 | cell 10 |
| 9 | Ingests of `summary-rewrite`, `summary-reuse`, `mem0`, x2 | `ingest --reader R` | 6 | cell 10 |
| 10 | Reads of the 8 systems with an ingest (`grace`, `grace-slots`, `slot-table`, `grace-append-only`, `grace-template`, `summary-rewrite`, `summary-reuse`, `mem0`) at 256, 512, 1,024 and full, x2, without the 6 of cell 5 | `read` | 58 | cells 12 to 14 |
| 11 | System runs: `rrf` at 256, 512, 1,024 and full, x2; `full-history` and `full-history-cached` at full, x2 | `run` | 12 | cells 12 to 14 |
| 12 | Token-F1 of the 70 runs of cells 10 and 11 | `score` | 70 | accuracy tables per system, budget and setting; paired differences to GRACE with intervals over conversations; per category |
| 13 | Evidence metrics of all 76 read and system runs | `evidence-score` | 76 | evidence recall, strict and lenient |
| 14 | Blind judge and judge score of the 72 read and system runs not judged in cell 7 | `judge`, `judge-score` | 72 + 72 | blind-judge accuracy tables |

In all: 11 ingest runs, 64 read runs, 12 system runs, 1 probe run; 76 F1 score runs, 76 evidence score runs, 76 judge runs and 76 judge score runs.

Part 2, not covered by the driver yet (second PR; nothing of it is needed by H1a or H2c):

| Cell | Development precedent | What is open |
| --- | --- | --- |
| Streaming read points: each question at v(q) and at N (1,225 held-out questions with a read point; schedule `streaming` of the frozen `configs/benchmarks/read-points/locomo.yaml`), then answer consistency, over-marking and rebuild tokens | T031 (`drive.py --schedule streaming --state-probe`, `grace.cli.streaming consistency`) | Which systems, budgets and settings (open point 7) |
| Channel ablation: GRACE with and without each retrieval channel, reads at 1,024 from the ingest of cell 1 | E012 (`grace.cli.channel_ablation`) | The arm engine configs of E012 are not frozen; the arms are rebuilt from `grace.yaml` and the frozen `configs/retrieval/no-*.yaml` (open point 6) |
| Cost: cumulative tokens over reads, break-even over the cache ratio, cost per correct answer | E014 (`grace.cli.quality_cost`) | The cost block of the E014 config is not a frozen file (open point 8) |
| View hit rate; tables of the comparisons without a hypothesis with the registered bootstrap routine | E009 supplement, E022 | Reporting code |

Streaming, as decided (D012 Log (38) (ii), (vi) to (viii)): cells `grace` (a), (b) and `rrf` (b) at 1,024, driver command `stream` (`accuracy.yaml`, section `streaming`). **What the over-marking instances are.** The instances of `grace.cli.streaming over-marking` are not the views the engine itself held during the run. They are the replay's template views: the six families of `configs/views/default.yaml` with the view settings of `configs/experiments/E018/staleness.yaml`, one view store per speaker orientation, built from the run's own change sets and the writer vocabulary of its snapshot, and repaired whenever the re-query reference finds staleness. This is the E009 natural-staleness procedure, evaluated at the run's read points (an instance is a view resident before a read point, compared with its state at the previous read point) instead of at every version. The strategies reported are `claim_pattern_filters` (the mark step of the main configuration's `push_confirm`), `filter` (the claim-pattern push without local filters, H2a's `claim_pattern`), `predicate_level` and the two citation-based strategies; the engine's own read-time decisions and stale marks are reported apart as rebuild counts (`grace.cli.streaming rebuilds`; 0 LLM tokens by construction under template rendering). Results quote this definition wherever a streaming over-marking number appears.

### Inputs of the registered analysis

- **Conversations and read counts**, from committed configs only: the 8 held-out conversations and 1,232 read tasks are the `held-out` split of `configs/benchmarks/locomo.yaml`; per conversation, the questions with a read point plus the excluded ones in `configs/benchmarks/read-points/locomo.yaml` give 81, 152, 199, 178, 123, 150, 191 and 158 (sum 1,232), so 1,151 without conv-30; with a read point 1,225, and 1,144 without conv-30.
- **Audited questions** (`--locomo-audited`): `runs/E018/artifacts/locomo-audited-20261202/locomo-audited-held-out.txt`, 70 question IDs of the form `<conversation>:<question>` (SHA-256 `9b63b9b41c54799cf95256d6fae16aa72debee6c2738f82876276edba343e013`). They are the held-out part of the 99 answer errors of the independent audit `dial481/locomo-audit` @ `9493fb4` (error types HALLUCINATION, TEMPORAL_ERROR, ATTRIBUTION_ERROR, INCOMPLETE, AMBIGUOUS; 29 are in the development conversations). Two sources agree on every question: the record of T007 (`runs/T007/artifacts/read-points-all-20261125T005549Z/read_points.jsonl`, whose loader checked each audit entry against the question at its index) and the audit files of the data directory, read again for `question_id` and `error_type` only and checked against the data manifest. The script, the provenance and the checksums are in the same directory. Without the audited questions 1,162 held-out reads remain. The 57 evidence errors of the audit (`WRONG_CITATION`) are a different list and are not removed here (open point 1).

### Run plan

Estimates are development measurements on the two development conversations (928 messages, 308 reads) scaled by 5.34 for ingests (4,954 messages) and by 4.0 for reads (1,232 reads); they are not measurements of the formal runs. The development timings were taken with 2 workers on the shared servers at whatever load they had. "32B" is the shared Qwen3-32B server (port 8253, GPU 0), "8B" the shared Qwen3-8B server (8252), "emb" the embedding server (8251), "judge" the blind-judge server (DeepSeek-V4-Flash-0731, not running; in development on port 8254 with two GPUs, started with `scripts/serve-model.sh`, serve arguments in `runs/judge-server/serve-20261130.log` and in the T037 log).

| Step | Run | Servers | Calls and tokens (scaled from) | Wall-clock |
| --- | --- | --- | --- | --- |
| 1 | Ingest `grace` | 32B, emb | about 235 extraction calls, 1.6M input (about 70% cached) and 0.2M output tokens; 4,954 embedding calls (E007 `1b02`: 44 calls, 304K and 37K tokens) | about 41 min (460 s); E006 `21cb`: 29 min |
| 2 | Ingest `grace-slots` | 32B, emb | about 235 calls, 0.42M input and 0.22M output tokens (E014 `ece7`) | about 61 min (690 s) |
| 3 | Staleness probe | none (CPU) | no model call | minutes (E009 `f155`: 34 s for 2 conversations; the replay grows faster than linearly with the length of a conversation) |
| 4b | Ingest `slot-table`, setting (b) | 8B | about 4,960 calls, 2.7M input and 0.17M output tokens (E014 `84b2`: 929 calls) | about 18 min (201 s) |
| 4a | Ingest `slot-table`, setting (a) | 32B | the same calls on Qwen3-32B; not measured in development | about 1 h (assumed 3 times the 8B time, the ratio of the Mem0 ingests) |
| 5 | Read `grace` at 1,024, (a) | 32B, emb | about 2,820 planning, repair and answer calls, 6.3M input (about 72% cached) and 0.19M output tokens (T037 `cc0e`: 706 calls) | about 29 min (431 s) |
| 5 | Read `grace` at 1,024, (b) | 8B, emb | about 2,980 calls, 6.9M input and 0.21M output tokens (T037 `8528`) | about 10 min (152 s) |
| 5 | Read `grace-slots` at 1,024, (b) | 8B, emb | about 2,650 calls, 5.2M input and 0.12M output tokens (E014 `4547`) | about 9 min (135 s) |
| 5 | Read `grace-slots` at 1,024, (a) | 32B, emb | as (b) on Qwen3-32B; not measured | about 25 min (assumed) |
| 5 | Read `slot-table` at 1,024, (b) and (a) | 8B; 32B | about 1,240 answer calls, 1.8M input tokens each (E014 `2839`) | about 3 min; about 7 min (assumed) |
| 6 | 6 F1 score runs | none (CPU) | no model call | seconds |
| 7 | 4 judge runs, 4 judge score runs | judge | about 1,060 judge calls and 0.31M input tokens per run (E014 `add0`: 265 calls) | seconds per run once the server is up |
| 8 to 14 | Part 1b | 32B, 8B, emb, judge | per budget level about 3 h of reads and system runs on 32B and about 1.3 h on 8B; ingests about 1 h for `grace-append-only`, about 1.1 h for Mem0 (a), 20 min for Mem0 (b), 2.5 h for `summary-rewrite` (b) and several hours for `summary-rewrite` (a) (2.0M output tokens; not measured on Qwen3-32B); Mem0 ingests send about 43M input tokens each | about 23 h of 32B time and 8 h of 8B time in all, if run one after another |

Order: steps 1 and 2 (in parallel), then 3, which completes the input of H2c; 4a and 4b in parallel with 1 and 2; then the six reads of step 5, their scores, and the judge stage as soon as the judge server is up. That is the input of `grace.cli.registered_analysis --scope registered` for H1a and for the LoCoMo share of H2c: about 3.7 h of Qwen3-32B time and 40 min of Qwen3-8B time at the development timings, less in wall-clock when runs go in parallel. Part 1b follows, budget 1,024 first. Nothing is chosen from a held-out result and no run depends on the numbers of an earlier one; the registered analysis is run once, when all its inputs exist, and no result is read before.

### Open points

Listed for the integration owner and the user. Points 1, 2, 4 and 12 are settled by the protocol and point 10 by the fixed worker counts (answers of the independent review of PR #256 at `0ba5655`); the others are open.

1. "Without the audited questions" is read as: without the audit's answer errors (99 in the file, 70 in the held-out conversations). The audit's evidence errors (`WRONG_CITATION`, 57; 40 held-out ones are "reported separately" under streaming) are not removed.
   Settled by the protocol: the audited list is the 99 answer errors of the independent audit, 70 of them held-out (protocol section 6: "An independent audit lists 99 wrong answers among the 1,540; results are reported on all 1,232 held-out questions and again without the audited ones"). Evidence errors are treated separately.
2. The budget level `full` is in the config for every system (protocol section 4 lists four levels; E016 plans it the same way). In development (E014) only the full-history rows ran at `full`.
   Settled by the protocol: all four budget levels and both model settings are run (protocol sections 2 and 4), in part 1b only; the hypotheses are tested at 1,024.
3. "Full history without prefix caching" (`full-history.yaml`): the shared servers cache prefixes. In development (E001) this row ran on a server without prefix caching. Either such a server is started, or the row is reported from a run on a caching server with the cached tokens counted as uncached.
4. Category 5: the frozen binding excludes it in the adapter (`exclude_categories: [5]`), so no read task exists. The protocol says "if evaluated, it is reported separately". Evaluating it needs another adapter option, which the frozen binding does not have.
   Settled by the protocol: category 5 is reported as not evaluated ("if evaluated, it is reported separately"; it is not evaluated).
5. The template variant reads the ingest run of `grace` (E014). The alternative is its own ingest run (a second writer pass, which need not produce the same graph).
6. Channel ablation: which arms. The protocol names "GRACE with and without each retrieval channel"; E012 had nine arms, among them two ways of removing the graph, a verification switch and rule routing, in engine configs that are not frozen.
7. Streaming: which systems, budgets and model settings are run on the streaming schedule.
8. Cost reporting: the cache-ratio marks, compute weights and cache imputation of E014 live in a config that is not frozen; they must be fixed for E018 before any formal cost number is read. The Qwen3-8B server reports no cached tokens.
9. Evidence recall is computed by `grace.cli.evidence_score` (E013; not a scorer of `configs/common/scorers.yaml`); E012's channel analysis has its own strict and path recall. Which of the two the paper reports as "strict and lenient".
10. Workers: fixed in `accuracy.yaml` at 2 for ingest and read runs (as every development ingest and read run) and 16 for judge runs (as the 17 judge runs of E022 and T037). A higher value would shorten the runs and can change the batching on the servers.
11. The staleness probe writes `audit-sample.tsv` with up to 500 characters of message text per sampled event into its run directory, as in E009. For the formal run this file holds held-out text; it is an output and is read by no analysis.
12. The judge accuracy of the standalone slot table is not an input of the registered analysis (it takes the judge runs of GRACE and of the comparator); it appears in the descriptive tables only.
    Settled: descriptive only.

## Acceptance

- [ ] Every number traces to a run report.
- [ ] The design and the cells are written before the first formal run; one run per system, budget and model setting.
- [ ] The runs behind H1a and the LoCoMo share of H2c are accepted by `grace.cli.registered_analysis --scope registered` without a change to the analysis code.

## Runs

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| `E018-20261202T011741Z-f164` | 2026-12-02 | completed (4954 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T011741Z-f164/report.yaml` |
| `E018-20261202T011741Z-fb7a` | 2026-12-02 | completed (4954 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T011741Z-fb7a/report.yaml` |
| `E018-20261202T011741Z-9e7e` | 2026-12-02 | completed (4954 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T011741Z-9e7e/report.yaml` |
| `E018-20261202T011741Z-1823` | 2026-12-02 | completed (4954 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T011741Z-1823/report.yaml` |
| `E018-20261202T015312Z-5f27` | 2026-12-02 | completed (4954 records; no model call) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015312Z-5f27/report.yaml` |
| `E018-20261202T015312Z-8b9d` | 2026-12-02 | completed (1232 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015312Z-8b9d/report.yaml` |
| `E018-20261202T015312Z-5a06` | 2026-12-02 | completed (1232 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015312Z-5a06/report.yaml` |
| `E018-20261202T015312Z-a979` | 2026-12-02 | completed (1232 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015312Z-a979/report.yaml` |
| `E018-20261202T015312Z-8728` | 2026-12-02 | completed (1232 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015312Z-8728/report.yaml` |
| `E018-20261202T015312Z-51d2` | 2026-12-02 | completed (1232 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015312Z-51d2/report.yaml` |
| `E018-20261202T015312Z-f52d` | 2026-12-02 | completed (1232 records; reading (26): no) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015312Z-f52d/report.yaml` |
| `E018-20261202T023220Z-297c` | 2026-12-02 | completed (1232 records; no model call) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T023220Z-297c/report.yaml` |
| `E018-20261202T021917Z-03b6` | 2026-12-02 | completed (1232 records; no model call) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T021917Z-03b6/report.yaml` |
| `E018-20261202T015854Z-0af4` | 2026-12-02 | completed (1232 records; no model call) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015854Z-0af4/report.yaml` |
| `E018-20261202T021517Z-b685` | 2026-12-02 | completed (1232 records; no model call) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T021517Z-b685/report.yaml` |
| `E018-20261202T020756Z-2e4e` | 2026-12-02 | completed (1232 records; no model call) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T020756Z-2e4e/report.yaml` |
| `E018-20261202T015617Z-945b` | 2026-12-02 | completed (1232 records; no model call) | `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T015617Z-945b/report.yaml` |
| `E018-20261202T100239Z-fd7b` | 2026-12-02 | completed (949 judgements; 0 invalid; 0 transport-failed) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100239Z-fd7b/report.yaml` |
| `E018-20261202T100251Z-b141` | 2026-12-02 | completed (1232 records; no model call) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100251Z-b141/report.yaml` |
| `E018-20261202T100255Z-c19b` | 2026-12-02 | completed (550 judgements; 2 invalid; 0 transport-failed) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100255Z-c19b/report.yaml` |
| `E018-20261202T100302Z-790d` | 2026-12-02 | completed (1232 records; no model call) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100302Z-790d/report.yaml` |
| `E018-20261202T100306Z-a347` | 2026-12-02 | completed (1033 judgements; 1 invalid; 0 transport-failed) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100306Z-a347/report.yaml` |
| `E018-20261202T100318Z-34b7` | 2026-12-02 | completed (1232 records; no model call) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100318Z-34b7/report.yaml` |
| `E018-20261202T100321Z-da99` | 2026-12-02 | completed (635 judgements; 2 invalid; 0 transport-failed) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100321Z-da99/report.yaml` |
| `E018-20261202T100328Z-9415` | 2026-12-02 | completed (1232 records; no model call) | `25e3bbe95f05f0fb82eb1c390cf7194921532668` | `runs/E018/artifacts/m01-E018/E018/E018-20261202T100328Z-9415/report.yaml` |
| `E018-20261204T012818Z-b195` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012818Z-b195/report.yaml` |
| `E018-20261204T012819Z-14bb` | 2026-12-04 | completed (4954 records; D012 (26): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012819Z-14bb/report.yaml` |
| `E018-20261204T012819Z-30d8` | 2026-12-04 | completed (4954 records; D012 (26): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012819Z-30d8/report.yaml` |
| `E018-20261204T012819Z-7be3` | 2026-12-04 | completed (4954 records; D012 (26): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012819Z-7be3/report.yaml` |
| `E018-20261204T012819Z-8a94` | 2026-12-04 | completed (4954 records; D012 (26): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012819Z-8a94/report.yaml` |
| `E018-20261204T012820Z-a9d1` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012820Z-a9d1/report.yaml` |
| `E018-20261204T012822Z-9d0e` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012822Z-9d0e/report.yaml` |
| `E018-20261204T012824Z-8544` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012824Z-8544/report.yaml` |
| `E018-20261204T012825Z-0576` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012825Z-0576/report.yaml` |
| `E018-20261204T012827Z-8f63` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T012827Z-8f63/report.yaml` |
| `E018-20261204T015124Z-6f74` | 2026-12-04 | completed (4954 records; D012 (26): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T015124Z-6f74/report.yaml` |
| `E018-20261204T020422Z-50ff` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T020422Z-50ff/report.yaml` |
| `E018-20261204T021743Z-fc27` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T021743Z-fc27/report.yaml` |
| `E018-20261204T021746Z-ddd9` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T021746Z-ddd9/report.yaml` |
| `E018-20261204T021749Z-ecbd` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T021749Z-ecbd/report.yaml` |
| `E018-20261204T022354Z-9ebf` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T022354Z-9ebf/report.yaml` |
| `E018-20261204T022356Z-6557` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T022356Z-6557/report.yaml` |
| `E018-20261204T022359Z-2cc2` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T022359Z-2cc2/report.yaml` |
| `E018-20261204T023825Z-258c` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T023825Z-258c/report.yaml` |
| `E018-20261204T023827Z-c74e` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T023827Z-c74e/report.yaml` |
| `E018-20261204T023830Z-e0f6` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T023830Z-e0f6/report.yaml` |
| `E018-20261204T024148Z-53f3` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T024148Z-53f3/report.yaml` |
| `E018-20261204T024150Z-b49e` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T024150Z-b49e/report.yaml` |
| `E018-20261204T024624Z-7d44` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T024624Z-7d44/report.yaml` |
| `E018-20261204T024744Z-2bd2` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T024744Z-2bd2/report.yaml` |
| `E018-20261204T024746Z-5784` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T024746Z-5784/report.yaml` |
| `E018-20261204T024749Z-6789` | 2026-12-04 | completed (4954 records; D012 (26): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T024749Z-6789/report.yaml` |
| `E018-20261204T025305Z-2062` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T025305Z-2062/report.yaml` |
| `E018-20261204T025447Z-f929` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T025447Z-f929/report.yaml` |
| `E018-20261204T025449Z-b385` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T025449Z-b385/report.yaml` |
| `E018-20261204T025451Z-f820` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T025451Z-f820/report.yaml` |
| `E018-20261204T030601Z-f361` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T030601Z-f361/report.yaml` |
| `E018-20261204T030954Z-a3d6` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T030954Z-a3d6/report.yaml` |
| `E018-20261204T030956Z-b6b8` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T030956Z-b6b8/report.yaml` |
| `E018-20261204T033139Z-1a67` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T033139Z-1a67/report.yaml` |
| `E018-20261204T033141Z-b42e` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T033141Z-b42e/report.yaml` |
| `E018-20261204T033144Z-01c8` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T033144Z-01c8/report.yaml` |
| `E018-20261204T035637Z-ad0a` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T035637Z-ad0a/report.yaml` |
| `E018-20261204T035640Z-d95b` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T035640Z-d95b/report.yaml` |
| `E018-20261204T035642Z-bb69` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T035642Z-bb69/report.yaml` |
| `E018-20261204T040406Z-b78a` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T040406Z-b78a/report.yaml` |
| `E018-20261204T040409Z-3525` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T040409Z-3525/report.yaml` |
| `E018-20261204T040411Z-2e07` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T040411Z-2e07/report.yaml` |
| `E018-20261204T041640Z-944d` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T041640Z-944d/report.yaml` |
| `E018-20261204T041642Z-8719` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T041642Z-8719/report.yaml` |
| `E018-20261204T041703Z-6310` | 2026-12-04 | completed (4954 records; D012 (26): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T041703Z-6310/report.yaml` |
| `E018-20261204T042709Z-bd93` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T042709Z-bd93/report.yaml` |
| `E018-20261204T043011Z-d730` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T043011Z-d730/report.yaml` |
| `E018-20261204T043015Z-67d5` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T043015Z-67d5/report.yaml` |
| `E018-20261204T043513Z-a7ac` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T043513Z-a7ac/report.yaml` |
| `E018-20261204T045044Z-b582` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T045044Z-b582/report.yaml` |
| `E018-20261204T045053Z-124e` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T045053Z-124e/report.yaml` |
| `E018-20261204T064406Z-080c` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T064406Z-080c/report.yaml` |
| `E018-20261204T064650Z-719c` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T064650Z-719c/report.yaml` |
| `E018-20261204T064652Z-6655` | 2026-12-04 | completed (1232 records; no model call) | `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T064652Z-6655/report.yaml` |
| `E018-20261204T130422Z-e337` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T130422Z-e337/report.yaml` |
| `E018-20261204T130422Z-e85b` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T130422Z-e85b/report.yaml` |
| `E018-20261204T132328Z-3953` | 2026-12-04 | completed (2412 records; D012 (26) and (32): no) | `a8979938ed451443142bcb0f9645f3e207fad73c` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T132328Z-3953/report.yaml` |
| `E018-20261204T132834Z-2284` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T132834Z-2284/report.yaml` |
| `E018-20261204T132836Z-d8b8` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T132836Z-d8b8/report.yaml` |
| `E018-20261204T132839Z-f2f5` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T132839Z-f2f5/report.yaml` |
| `E018-20261204T132929Z-a189` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T132929Z-a189/report.yaml` |
| `E018-20261204T132932Z-e5cb` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T132932Z-e5cb/report.yaml` |
| `E018-20261204T132935Z-a615` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T132935Z-a615/report.yaml` |
| `E018-20261204T135312Z-802a` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T135312Z-802a/report.yaml` |
| `E018-20261204T135315Z-5a50` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T135315Z-5a50/report.yaml` |
| `E018-20261204T135318Z-0631` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T135318Z-0631/report.yaml` |
| `E018-20261204T135409Z-2fa5` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T135409Z-2fa5/report.yaml` |
| `E018-20261204T135411Z-bd42` | 2026-12-04 | completed (1232 records; no model call) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T135411Z-bd42/report.yaml` |
| `E018-20261204T135414Z-0c4e` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `7e9e2d1853ab7856c501af0c4581623d4588f8cf` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T135414Z-0c4e/report.yaml` |
| `E018-20261204T141755Z-6ccd` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T141755Z-6ccd/report.yaml` |
| `E018-20261204T141757Z-6c9b` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T141757Z-6c9b/report.yaml` |
| `E018-20261204T141800Z-001c` | 2026-12-04 | completed (2412 records; D012 (26) and (32): no) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T141800Z-001c/report.yaml` |
| `E018-20261204T141955Z-7028` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T141955Z-7028/report.yaml` |
| `E018-20261204T141957Z-8593` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T141957Z-8593/report.yaml` |
| `E018-20261204T142000Z-fb34` | 2026-12-04 | completed (2412 records; D012 (26) and (32): no) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T142000Z-fb34/report.yaml` |
| `E018-20261204T160723Z-bcf1` | 2026-12-04 | completed (1035 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160723Z-bcf1/report.yaml` |
| `E018-20261204T160731Z-c482` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160731Z-c482/report.yaml` |
| `E018-20261204T160736Z-2ada` | 2026-12-04 | completed (1045 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160736Z-2ada/report.yaml` |
| `E018-20261204T160745Z-4aec` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160745Z-4aec/report.yaml` |
| `E018-20261204T160748Z-0109` | 2026-12-04 | completed (1005 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160748Z-0109/report.yaml` |
| `E018-20261204T160757Z-e5ef` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160757Z-e5ef/report.yaml` |
| `E018-20261204T160801Z-eae7` | 2026-12-04 | completed (129 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160801Z-eae7/report.yaml` |
| `E018-20261204T160802Z-c6f0` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160802Z-c6f0/report.yaml` |
| `E018-20261204T160806Z-22c6` | 2026-12-04 | completed (264 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160806Z-22c6/report.yaml` |
| `E018-20261204T160809Z-f797` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160809Z-f797/report.yaml` |
| `E018-20261204T160813Z-bfe7` | 2026-12-04 | completed (944 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160813Z-bfe7/report.yaml` |
| `E018-20261204T160820Z-d0cc` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160820Z-d0cc/report.yaml` |
| `E018-20261204T160824Z-7688` | 2026-12-04 | completed (948 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160824Z-7688/report.yaml` |
| `E018-20261204T160832Z-28d2` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160832Z-28d2/report.yaml` |
| `E018-20261204T160836Z-5bd0` | 2026-12-04 | completed (969 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160836Z-5bd0/report.yaml` |
| `E018-20261204T160843Z-b353` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160843Z-b353/report.yaml` |
| `E018-20261204T160847Z-5fae` | 2026-12-04 | completed (210 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160847Z-5fae/report.yaml` |
| `E018-20261204T160850Z-67e9` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160850Z-67e9/report.yaml` |
| `E018-20261204T160853Z-8fe4` | 2026-12-04 | completed (91 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160853Z-8fe4/report.yaml` |
| `E018-20261204T160855Z-3c53` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160855Z-3c53/report.yaml` |
| `E018-20261204T160859Z-bbe0` | 2026-12-04 | completed (1050 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160859Z-bbe0/report.yaml` |
| `E018-20261204T160907Z-5d2b` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160907Z-5d2b/report.yaml` |
| `E018-20261204T160911Z-0bfd` | 2026-12-04 | completed (1023 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160911Z-0bfd/report.yaml` |
| `E018-20261204T160920Z-6aa3` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160920Z-6aa3/report.yaml` |
| `E018-20261204T160924Z-ae64` | 2026-12-04 | completed (957 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160924Z-ae64/report.yaml` |
| `E018-20261204T160931Z-4ef3` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160931Z-4ef3/report.yaml` |
| `E018-20261204T160934Z-77fd` | 2026-12-04 | completed (970 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160934Z-77fd/report.yaml` |
| `E018-20261204T160942Z-ac67` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160942Z-ac67/report.yaml` |
| `E018-20261204T160946Z-672f` | 2026-12-04 | completed (73 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160946Z-672f/report.yaml` |
| `E018-20261204T160948Z-8970` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160948Z-8970/report.yaml` |
| `E018-20261204T160951Z-1977` | 2026-12-04 | completed (78 records) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160951Z-1977/report.yaml` |
| `E018-20261204T160953Z-292e` | 2026-12-04 | completed (1232 records; no model call) | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T160953Z-292e/report.yaml` |
| `E018-20261204T165237Z-e79d` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T165237Z-e79d/report.yaml` |
| `E018-20261204T165513Z-a086` | 2026-12-04 | completed (1232 records; D012 (26) and (32): no) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T165513Z-a086/report.yaml` |
| `E018-20261204T171754Z-9df7` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T171754Z-9df7/report.yaml` |
| `E018-20261204T171757Z-952d` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T171757Z-952d/report.yaml` |
| `E018-20261204T171944Z-e429` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T171944Z-e429/report.yaml` |
| `E018-20261204T171946Z-053e` | 2026-12-04 | completed (1232 records; no model call) | `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` | `runs/E018/artifacts/m01-E018/E018/E018-20261204T171946Z-053e/report.yaml` |

### Attempts

Every attempt of every formal run is listed, completed or failed. An ingest or system run that `formal-postrun.json` marks as an infrastructure failure under D012 reading (26) is listed here as such and is not registered, even when its status is `completed`. A cell is run again only after an infrastructure failure (protocol section 7); the first completed run is the registered one. The driver lists the earlier attempts of a cell before it starts and records them in `formal-run.json` of the new run directory.

| Run ID | Cell | Started to finished (UTC) | Status | Reason, if not the first attempt |
| --- | --- | --- | --- | --- |
| `E018-20261202T011741Z-f164` | 1 (grace ingest) | 2026-12-02T01:17:41Z to 2026-12-02T01:50:00Z | completed | first attempt |
| `E018-20261202T011741Z-fb7a` | 2 (grace-slots ingest) | 2026-12-02T01:17:41Z to 2026-12-02T01:51:33Z | completed | first attempt |
| `E018-20261202T011741Z-9e7e` | 4 (slot-table ingest, a) | 2026-12-02T01:17:41Z to 2026-12-02T01:48:36Z | completed | first attempt |
| `E018-20261202T011741Z-1823` | 4 (slot-table ingest, b) | 2026-12-02T01:17:41Z to 2026-12-02T01:32:00Z | completed | first attempt |
| `E018-20261202T015312Z-5f27` | 3 (staleness probe on f164) | 2026-12-02T01:53:12Z to 2026-12-02T01:54:49Z | completed | first attempt |
| `E018-20261202T015312Z-8b9d` | 5 (read grace, a, 1,024, ingest f164) | 2026-12-02T01:53:12Z to 2026-12-02T02:32:06Z | completed | first attempt |
| `E018-20261202T015312Z-5a06` | 5 (read grace-slots, a, 1,024, ingest fb7a) | 2026-12-02T01:53:12Z to 2026-12-02T02:19:05Z | completed | first attempt |
| `E018-20261202T015312Z-a979` | 5 (read slot-table, a, 1,024, ingest 9e7e) | 2026-12-02T01:53:12Z to 2026-12-02T01:58:39Z | completed | first attempt |
| `E018-20261202T015312Z-8728` | 5 (read grace, b, 1,024, ingest f164) | 2026-12-02T01:53:12Z to 2026-12-02T02:14:55Z | completed | first attempt |
| `E018-20261202T015312Z-51d2` | 5 (read grace-slots, b, 1,024, ingest fb7a) | 2026-12-02T01:53:13Z to 2026-12-02T02:07:49Z | completed | first attempt |
| `E018-20261202T015312Z-f52d` | 5 (read slot-table, b, 1,024, ingest 1823) | 2026-12-02T01:53:12Z to 2026-12-02T01:56:01Z | completed | first attempt |
| `E018-20261202T023220Z-297c` | 6 (F1 of 8b9d) | 2026-12-02T02:32:20Z to 2026-12-02T02:32:22Z | completed | first attempt |
| `E018-20261202T021917Z-03b6` | 6 (F1 of 5a06) | 2026-12-02T02:19:17Z to 2026-12-02T02:19:19Z | completed | first attempt |
| `E018-20261202T015854Z-0af4` | 6 (F1 of a979) | 2026-12-02T01:58:54Z to 2026-12-02T01:58:56Z | completed | first attempt |
| `E018-20261202T021517Z-b685` | 6 (F1 of 8728) | 2026-12-02T02:15:17Z to 2026-12-02T02:15:19Z | completed | first attempt |
| `E018-20261202T020756Z-2e4e` | 6 (F1 of 51d2) | 2026-12-02T02:07:56Z to 2026-12-02T02:07:58Z | completed | first attempt |
| `E018-20261202T015617Z-945b` | 6 (F1 of f52d) | 2026-12-02T01:56:17Z to 2026-12-02T01:56:19Z | completed | first attempt |
| `E018-20261202T100239Z-fd7b` | 7 (judge of 8b9d: grace, a) | 2026-12-02T10:02:39Z to 2026-12-02T10:02:50Z | completed | first attempt |
| `E018-20261202T100251Z-b141` | 7 (judge score of 8b9d with fd7b) | 2026-12-02T10:02:51Z to 2026-12-02T10:02:54Z | completed | first attempt |
| `E018-20261202T100255Z-c19b` | 7 (judge of 5a06: grace-slots, a) | 2026-12-02T10:02:55Z to 2026-12-02T10:03:02Z | completed | first attempt |
| `E018-20261202T100302Z-790d` | 7 (judge score of 5a06 with c19b) | 2026-12-02T10:03:02Z to 2026-12-02T10:03:04Z | completed | first attempt |
| `E018-20261202T100306Z-a347` | 7 (judge of 8728: grace, b) | 2026-12-02T10:03:06Z to 2026-12-02T10:03:17Z | completed | first attempt |
| `E018-20261202T100318Z-34b7` | 7 (judge score of 8728 with a347) | 2026-12-02T10:03:18Z to 2026-12-02T10:03:19Z | completed | first attempt |
| `E018-20261202T100321Z-da99` | 7 (judge of 51d2: grace-slots, b) | 2026-12-02T10:03:21Z to 2026-12-02T10:03:28Z | completed | first attempt |
| `E018-20261202T100328Z-9415` | 7 (judge score of 51d2 with da99) | 2026-12-02T10:03:28Z to 2026-12-02T10:03:30Z | completed | first attempt |
| `E018-20261204T012818Z-b195` | 13 (evidence of 8b9d: grace, a, 1024) | 2026-12-04T01:28:18Z to 2026-12-04T01:28:20Z | completed | first attempt |
| `E018-20261204T012819Z-14bb` | 9 (ingest mem0, b) | 2026-12-04T01:28:19Z to 2026-12-04T02:04:20Z | completed | first attempt |
| `E018-20261204T012819Z-30d8` | 9 (ingest summary-rewrite, a) | 2026-12-04T01:28:19Z to 2026-12-04T06:43:36Z | completed | first attempt |
| `E018-20261204T012819Z-7be3` | 9 (ingest summary-rewrite, b) | 2026-12-04T01:28:20Z to 2026-12-04T02:46:23Z | completed | first attempt |
| `E018-20261204T012819Z-8a94` | 8 (ingest grace-append-only) | 2026-12-04T01:28:20Z to 2026-12-04T01:51:23Z | completed | first attempt |
| `E018-20261204T012820Z-a9d1` | 13 (evidence of 5a06: grace-slots, a, 1024) | 2026-12-04T01:28:20Z to 2026-12-04T01:28:22Z | completed | first attempt |
| `E018-20261204T012822Z-9d0e` | 13 (evidence of a979: slot-table, a, 1024) | 2026-12-04T01:28:22Z to 2026-12-04T01:28:23Z | completed | first attempt |
| `E018-20261204T012824Z-8544` | 13 (evidence of 8728: grace, b, 1024) | 2026-12-04T01:28:24Z to 2026-12-04T01:28:25Z | completed | first attempt |
| `E018-20261204T012825Z-0576` | 13 (evidence of 51d2: grace-slots, b, 1024) | 2026-12-04T01:28:25Z to 2026-12-04T01:28:27Z | completed | first attempt |
| `E018-20261204T012827Z-8f63` | 13 (evidence of f52d: slot-table, b, 1024) | 2026-12-04T01:28:27Z to 2026-12-04T01:28:28Z | completed | first attempt |
| `E018-20261204T015124Z-6f74` | 9 (ingest mem0, a) | 2026-12-04T01:51:25Z to 2026-12-04T03:05:59Z | completed | first attempt |
| `E018-20261204T020422Z-50ff` | 10 (read grace-template, b, 1024) | 2026-12-04T02:04:22Z to 2026-12-04T02:17:42Z | completed | first attempt |
| `E018-20261204T021743Z-fc27` | 12 (F1 of 50ff: grace-template, b, 1024) | 2026-12-04T02:17:43Z to 2026-12-04T02:17:45Z | completed | first attempt |
| `E018-20261204T021746Z-ddd9` | 13 (evidence of 50ff: grace-template, b, 1024) | 2026-12-04T02:17:46Z to 2026-12-04T02:17:47Z | completed | first attempt |
| `E018-20261204T021749Z-ecbd` | 11 (run rrf, b, 1024) | 2026-12-04T02:17:49Z to 2026-12-04T02:23:53Z | completed | first attempt |
| `E018-20261204T022354Z-9ebf` | 12 (F1 of ecbd: rrf, b, 1024) | 2026-12-04T02:23:54Z to 2026-12-04T02:23:56Z | completed | first attempt |
| `E018-20261204T022356Z-6557` | 13 (evidence of ecbd: rrf, b, 1024) | 2026-12-04T02:23:56Z to 2026-12-04T02:23:58Z | completed | first attempt |
| `E018-20261204T022359Z-2cc2` | 10 (read grace-append-only, b, 1024) | 2026-12-04T02:23:59Z to 2026-12-04T02:38:24Z | completed | first attempt |
| `E018-20261204T023825Z-258c` | 12 (F1 of 2cc2: grace-append-only, b, 1024) | 2026-12-04T02:38:25Z to 2026-12-04T02:38:26Z | completed | first attempt |
| `E018-20261204T023827Z-c74e` | 13 (evidence of 2cc2: grace-append-only, b, 1024) | 2026-12-04T02:38:27Z to 2026-12-04T02:38:28Z | completed | first attempt |
| `E018-20261204T023830Z-e0f6` | 10 (read mem0, b, 1024) | 2026-12-04T02:38:30Z to 2026-12-04T02:41:47Z | completed | first attempt |
| `E018-20261204T024148Z-53f3` | 12 (F1 of e0f6: mem0, b, 1024) | 2026-12-04T02:41:48Z to 2026-12-04T02:41:49Z | completed | first attempt |
| `E018-20261204T024150Z-b49e` | 13 (evidence of e0f6: mem0, b, 1024) | 2026-12-04T02:41:50Z to 2026-12-04T02:41:51Z | completed | first attempt |
| `E018-20261204T024624Z-7d44` | 10 (read summary-rewrite, b, 1024) | 2026-12-04T02:46:24Z to 2026-12-04T02:47:44Z | completed | first attempt |
| `E018-20261204T024744Z-2bd2` | 12 (F1 of 7d44: summary-rewrite, b, 1024) | 2026-12-04T02:47:44Z to 2026-12-04T02:47:46Z | completed | first attempt |
| `E018-20261204T024746Z-5784` | 13 (evidence of 7d44: summary-rewrite, b, 1024) | 2026-12-04T02:47:46Z to 2026-12-04T02:47:48Z | completed | first attempt |
| `E018-20261204T024749Z-6789` | 9 (ingest summary-reuse, b) | 2026-12-04T02:47:49Z to 2026-12-04T02:53:03Z | completed | first attempt |
| `E018-20261204T025305Z-2062` | 10 (read summary-reuse, b, 1024) | 2026-12-04T02:53:05Z to 2026-12-04T02:54:46Z | completed | first attempt |
| `E018-20261204T025447Z-f929` | 12 (F1 of 2062: summary-reuse, b, 1024) | 2026-12-04T02:54:47Z to 2026-12-04T02:54:48Z | completed | first attempt |
| `E018-20261204T025449Z-b385` | 13 (evidence of 2062: summary-reuse, b, 1024) | 2026-12-04T02:54:49Z to 2026-12-04T02:54:50Z | completed | first attempt |
| `E018-20261204T025451Z-f820` | 11 (run full-history-cached, b, full) | 2026-12-04T02:54:51Z to 2026-12-04T03:09:53Z | completed | first attempt |
| `E018-20261204T030601Z-f361` | 10 (read grace-append-only, a, 1024) | 2026-12-04T03:06:01Z to 2026-12-04T03:31:39Z | completed | first attempt |
| `E018-20261204T030954Z-a3d6` | 12 (F1 of f820: full-history-cached, b, full) | 2026-12-04T03:09:54Z to 2026-12-04T03:09:56Z | completed | first attempt |
| `E018-20261204T030956Z-b6b8` | 13 (evidence of f820: full-history-cached, b, full) | 2026-12-04T03:09:56Z to 2026-12-04T03:10:01Z | completed | first attempt |
| `E018-20261204T033139Z-1a67` | 12 (F1 of f361: grace-append-only, a, 1024) | 2026-12-04T03:31:39Z to 2026-12-04T03:31:41Z | completed | first attempt |
| `E018-20261204T033141Z-b42e` | 13 (evidence of f361: grace-append-only, a, 1024) | 2026-12-04T03:31:41Z to 2026-12-04T03:31:43Z | completed | first attempt |
| `E018-20261204T033144Z-01c8` | 10 (read grace-template, a, 1024) | 2026-12-04T03:31:44Z to 2026-12-04T03:56:37Z | completed | first attempt |
| `E018-20261204T035637Z-ad0a` | 12 (F1 of 01c8: grace-template, a, 1024) | 2026-12-04T03:56:37Z to 2026-12-04T03:56:39Z | completed | first attempt |
| `E018-20261204T035640Z-d95b` | 13 (evidence of 01c8: grace-template, a, 1024) | 2026-12-04T03:56:40Z to 2026-12-04T03:56:41Z | completed | first attempt |
| `E018-20261204T035642Z-bb69` | 10 (read mem0, a, 1024) | 2026-12-04T03:56:42Z to 2026-12-04T04:04:06Z | completed | first attempt |
| `E018-20261204T040406Z-b78a` | 12 (F1 of bb69: mem0, a, 1024) | 2026-12-04T04:04:06Z to 2026-12-04T04:04:08Z | completed | first attempt |
| `E018-20261204T040409Z-3525` | 13 (evidence of bb69: mem0, a, 1024) | 2026-12-04T04:04:09Z to 2026-12-04T04:04:10Z | completed | first attempt |
| `E018-20261204T040411Z-2e07` | 11 (run rrf, a, 1024) | 2026-12-04T04:04:11Z to 2026-12-04T04:16:39Z | completed | first attempt |
| `E018-20261204T041640Z-944d` | 12 (F1 of 2e07: rrf, a, 1024) | 2026-12-04T04:16:40Z to 2026-12-04T04:16:41Z | completed | first attempt |
| `E018-20261204T041642Z-8719` | 13 (evidence of 2e07: rrf, a, 1024) | 2026-12-04T04:16:42Z to 2026-12-04T04:16:43Z | completed | first attempt |
| `E018-20261204T041703Z-6310` | 9 (ingest summary-reuse, a) | 2026-12-04T04:17:03Z to 2026-12-04T04:27:08Z | completed | first attempt |
| `E018-20261204T042709Z-bd93` | 10 (read summary-reuse, a, 1024) | 2026-12-04T04:27:09Z to 2026-12-04T04:30:10Z | completed | first attempt |
| `E018-20261204T043011Z-d730` | 12 (F1 of bd93: summary-reuse, a, 1024) | 2026-12-04T04:30:11Z to 2026-12-04T04:30:13Z | completed | first attempt |
| `E018-20261204T043015Z-67d5` | 11 (run full-history-cached, a, full) | 2026-12-04T04:30:15Z to 2026-12-04T04:50:44Z | completed | first attempt |
| `E018-20261204T043513Z-a7ac` | 13 (evidence of bd93: summary-reuse, a, 1024) | 2026-12-04T04:35:13Z to 2026-12-04T04:35:14Z | completed | first attempt |
| `E018-20261204T045044Z-b582` | 12 (F1 of 67d5: full-history-cached, a, full) | 2026-12-04T04:50:44Z to 2026-12-04T04:50:46Z | completed | first attempt |
| `E018-20261204T045053Z-124e` | 13 (evidence of 67d5: full-history-cached, a, full) | 2026-12-04T04:50:53Z to 2026-12-04T04:50:57Z | completed | first attempt |
| `E018-20261204T064406Z-080c` | 10 (read summary-rewrite, a, 1024) | 2026-12-04T06:44:06Z to 2026-12-04T06:46:49Z | completed | first attempt |
| `E018-20261204T064650Z-719c` | 12 (F1 of 080c: summary-rewrite, a, 1024) | 2026-12-04T06:46:50Z to 2026-12-04T06:46:51Z | completed | first attempt |
| `E018-20261204T064652Z-6655` | 13 (evidence of 080c: summary-rewrite, a, 1024) | 2026-12-04T06:46:52Z to 2026-12-04T06:46:53Z | completed | first attempt |
| `E018-20261204T130422Z-e337` | part 2, channel ablation (read grace-no-bm25, b, 1024) | 2026-12-04T13:04:22Z to 2026-12-04T13:28:33Z | completed | first attempt |
| `E018-20261204T130422Z-e85b` | part 2, channel ablation (read grace-no-bm25, a, 1024) | 2026-12-04T13:04:22Z to 2026-12-04T13:29:29Z | completed | first attempt |
| `E018-20261204T132328Z-3953` | part 2, streaming (stream rrf, b, 1024) | 2026-12-04T13:23:28Z to 2026-12-04T13:59:42Z | completed | first attempt |
| `E018-20261204T132834Z-2284` | part 2, channel ablation (F1 of e337: grace-no-bm25, b, 1024) | 2026-12-04T13:28:34Z to 2026-12-04T13:28:36Z | completed | first attempt |
| `E018-20261204T132836Z-d8b8` | part 2, channel ablation (evidence of e337: grace-no-bm25, b, 1024) | 2026-12-04T13:28:36Z to 2026-12-04T13:28:38Z | completed | first attempt |
| `E018-20261204T132839Z-f2f5` | part 2, channel ablation (read grace-no-dense, b, 1024) | 2026-12-04T13:28:39Z to 2026-12-04T13:53:12Z | completed | first attempt |
| `E018-20261204T132929Z-a189` | part 2, channel ablation (F1 of e85b: grace-no-bm25, a, 1024) | 2026-12-04T13:29:29Z to 2026-12-04T13:29:31Z | completed | first attempt |
| `E018-20261204T132932Z-e5cb` | part 2, channel ablation (evidence of e85b: grace-no-bm25, a, 1024) | 2026-12-04T13:29:32Z to 2026-12-04T13:29:33Z | completed | first attempt |
| `E018-20261204T132935Z-a615` | part 2, channel ablation (read grace-no-dense, a, 1024) | 2026-12-04T13:29:35Z to 2026-12-04T13:54:08Z | completed | first attempt |
| `E018-20261204T135312Z-802a` | part 2, channel ablation (F1 of f2f5: grace-no-dense, b, 1024) | 2026-12-04T13:53:13Z to 2026-12-04T13:53:14Z | completed | first attempt |
| `E018-20261204T135315Z-5a50` | part 2, channel ablation (evidence of f2f5: grace-no-dense, b, 1024) | 2026-12-04T13:53:15Z to 2026-12-04T13:53:16Z | completed | first attempt |
| `E018-20261204T135318Z-0631` | part 2, channel ablation (read grace-no-graph-channel, b, 1024) | 2026-12-04T13:53:18Z to 2026-12-04T14:17:35Z | completed | first attempt |
| `E018-20261204T135409Z-2fa5` | part 2, channel ablation (F1 of a615: grace-no-dense, a, 1024) | 2026-12-04T13:54:09Z to 2026-12-04T13:54:10Z | completed | first attempt |
| `E018-20261204T135411Z-bd42` | part 2, channel ablation (evidence of a615: grace-no-dense, a, 1024) | 2026-12-04T13:54:11Z to 2026-12-04T13:54:12Z | completed | first attempt |
| `E018-20261204T135414Z-0c4e` | part 2, channel ablation (read grace-no-graph-channel, a, 1024) | 2026-12-04T13:54:14Z to 2026-12-04T14:19:36Z | completed | first attempt |
| `E018-20261204T141755Z-6ccd` | part 2, channel ablation (F1 of 0631: grace-no-graph-channel, b, 1024) | 2026-12-04T14:17:55Z to 2026-12-04T14:17:56Z | completed | first attempt |
| `E018-20261204T141757Z-6c9b` | part 2, channel ablation (evidence of 0631: grace-no-graph-channel, b, 1024) | 2026-12-04T14:17:57Z to 2026-12-04T14:17:58Z | completed | first attempt |
| `E018-20261204T141800Z-001c` | part 2, streaming (stream grace, b, 1024) | 2026-12-04T14:18:00Z to 2026-12-04T16:55:11Z | completed | first attempt |
| `E018-20261204T141955Z-7028` | part 2, channel ablation (F1 of 0c4e: grace-no-graph-channel, a, 1024) | 2026-12-04T14:19:55Z to 2026-12-04T14:19:56Z | completed | first attempt |
| `E018-20261204T141957Z-8593` | part 2, channel ablation (evidence of 0c4e: grace-no-graph-channel, a, 1024) | 2026-12-04T14:19:57Z to 2026-12-04T14:19:58Z | completed | first attempt |
| `E018-20261204T142000Z-fb34` | part 2, streaming (stream grace, a, 1024) | 2026-12-04T14:20:00Z to 2026-12-04T16:52:35Z | completed | first attempt |
| `E018-20261204T160723Z-bcf1` | 14 (judge of 50ff: grace-template, b, 1024) | 2026-12-04T16:07:23Z to 2026-12-04T16:07:31Z | completed | first attempt |
| `E018-20261204T160731Z-c482` | 14 (judge score of 50ff: grace-template, b, 1024) | 2026-12-04T16:07:31Z to 2026-12-04T16:07:34Z | completed | first attempt |
| `E018-20261204T160736Z-2ada` | 14 (judge of 2cc2: grace-append-only, b, 1024) | 2026-12-04T16:07:36Z to 2026-12-04T16:07:44Z | completed | first attempt |
| `E018-20261204T160745Z-4aec` | 14 (judge score of 2cc2: grace-append-only, b, 1024) | 2026-12-04T16:07:45Z to 2026-12-04T16:07:46Z | completed | first attempt |
| `E018-20261204T160748Z-0109` | 14 (judge of e0f6: mem0, b, 1024) | 2026-12-04T16:07:48Z to 2026-12-04T16:07:56Z | completed | first attempt |
| `E018-20261204T160757Z-e5ef` | 14 (judge score of e0f6: mem0, b, 1024) | 2026-12-04T16:07:57Z to 2026-12-04T16:07:58Z | completed | first attempt |
| `E018-20261204T160801Z-eae7` | 14 (judge of 7d44: summary-rewrite, b, 1024) | 2026-12-04T16:08:01Z to 2026-12-04T16:08:01Z | completed | first attempt |
| `E018-20261204T160802Z-c6f0` | 14 (judge score of 7d44: summary-rewrite, b, 1024) | 2026-12-04T16:08:02Z to 2026-12-04T16:08:04Z | completed | first attempt |
| `E018-20261204T160806Z-22c6` | 14 (judge of 2062: summary-reuse, b, 1024) | 2026-12-04T16:08:06Z to 2026-12-04T16:08:08Z | completed | first attempt |
| `E018-20261204T160809Z-f797` | 14 (judge score of 2062: summary-reuse, b, 1024) | 2026-12-04T16:08:09Z to 2026-12-04T16:08:10Z | completed | first attempt |
| `E018-20261204T160813Z-bfe7` | 14 (judge of f361: grace-append-only, a, 1024) | 2026-12-04T16:08:13Z to 2026-12-04T16:08:19Z | completed | first attempt |
| `E018-20261204T160820Z-d0cc` | 14 (judge score of f361: grace-append-only, a, 1024) | 2026-12-04T16:08:20Z to 2026-12-04T16:08:22Z | completed | first attempt |
| `E018-20261204T160824Z-7688` | 14 (judge of 01c8: grace-template, a, 1024) | 2026-12-04T16:08:24Z to 2026-12-04T16:08:31Z | completed | first attempt |
| `E018-20261204T160832Z-28d2` | 14 (judge score of 01c8: grace-template, a, 1024) | 2026-12-04T16:08:32Z to 2026-12-04T16:08:33Z | completed | first attempt |
| `E018-20261204T160836Z-5bd0` | 14 (judge of bb69: mem0, a, 1024) | 2026-12-04T16:08:36Z to 2026-12-04T16:08:42Z | completed | first attempt |
| `E018-20261204T160843Z-b353` | 14 (judge score of bb69: mem0, a, 1024) | 2026-12-04T16:08:43Z to 2026-12-04T16:08:45Z | completed | first attempt |
| `E018-20261204T160847Z-5fae` | 14 (judge of bd93: summary-reuse, a, 1024) | 2026-12-04T16:08:47Z to 2026-12-04T16:08:49Z | completed | first attempt |
| `E018-20261204T160850Z-67e9` | 14 (judge score of bd93: summary-reuse, a, 1024) | 2026-12-04T16:08:50Z to 2026-12-04T16:08:51Z | completed | first attempt |
| `E018-20261204T160853Z-8fe4` | 14 (judge of 080c: summary-rewrite, a, 1024) | 2026-12-04T16:08:53Z to 2026-12-04T16:08:54Z | completed | first attempt |
| `E018-20261204T160855Z-3c53` | 14 (judge score of 080c: summary-rewrite, a, 1024) | 2026-12-04T16:08:55Z to 2026-12-04T16:08:57Z | completed | first attempt |
| `E018-20261204T160859Z-bbe0` | 14 (judge of ecbd: rrf, b, 1024) | 2026-12-04T16:08:59Z to 2026-12-04T16:09:06Z | completed | first attempt |
| `E018-20261204T160907Z-5d2b` | 14 (judge score of ecbd: rrf, b, 1024) | 2026-12-04T16:09:07Z to 2026-12-04T16:09:09Z | completed | first attempt |
| `E018-20261204T160911Z-0bfd` | 14 (judge of f820: full-history-cached, b, full) | 2026-12-04T16:09:11Z to 2026-12-04T16:09:19Z | completed | first attempt |
| `E018-20261204T160920Z-6aa3` | 14 (judge score of f820: full-history-cached, b, full) | 2026-12-04T16:09:20Z to 2026-12-04T16:09:21Z | completed | first attempt |
| `E018-20261204T160924Z-ae64` | 14 (judge of 2e07: rrf, a, 1024) | 2026-12-04T16:09:24Z to 2026-12-04T16:09:30Z | completed | first attempt |
| `E018-20261204T160931Z-4ef3` | 14 (judge score of 2e07: rrf, a, 1024) | 2026-12-04T16:09:31Z to 2026-12-04T16:09:32Z | completed | first attempt |
| `E018-20261204T160934Z-77fd` | 14 (judge of 67d5: full-history-cached, a, full) | 2026-12-04T16:09:34Z to 2026-12-04T16:09:42Z | completed | first attempt |
| `E018-20261204T160942Z-ac67` | 14 (judge score of 67d5: full-history-cached, a, full) | 2026-12-04T16:09:42Z to 2026-12-04T16:09:44Z | completed | first attempt |
| `E018-20261204T160946Z-672f` | 14 (judge of a979: slot-table, a, 1024) | 2026-12-04T16:09:46Z to 2026-12-04T16:09:47Z | completed | first attempt |
| `E018-20261204T160948Z-8970` | 14 (judge score of a979: slot-table, a, 1024) | 2026-12-04T16:09:48Z to 2026-12-04T16:09:49Z | completed | first attempt |
| `E018-20261204T160951Z-1977` | 14 (judge of f52d: slot-table, b, 1024) | 2026-12-04T16:09:51Z to 2026-12-04T16:09:52Z | completed | first attempt |
| `E018-20261204T160953Z-292e` | 14 (judge score of f52d: slot-table, b, 1024) | 2026-12-04T16:09:53Z to 2026-12-04T16:09:55Z | completed | first attempt |
| `E018-20261204T165237Z-e79d` | part 2, channel ablation (read grace-no-graph, a, 1024) | 2026-12-04T16:52:37Z to 2026-12-04T17:17:53Z | completed | first attempt |
| `E018-20261204T165513Z-a086` | part 2, channel ablation (read grace-no-graph, b, 1024) | 2026-12-04T16:55:13Z to 2026-12-04T17:19:43Z | completed | first attempt |
| `E018-20261204T171754Z-9df7` | part 2, channel ablation (F1 of e79d: grace-no-graph, a, 1024) | 2026-12-04T17:17:54Z to 2026-12-04T17:17:56Z | completed | first attempt |
| `E018-20261204T171757Z-952d` | part 2, channel ablation (evidence of e79d: grace-no-graph, a, 1024) | 2026-12-04T17:17:57Z to 2026-12-04T17:17:58Z | completed | first attempt |
| `E018-20261204T171944Z-e429` | part 2, channel ablation (F1 of a086: grace-no-graph, b, 1024) | 2026-12-04T17:19:44Z to 2026-12-04T17:19:45Z | completed | first attempt |
| `E018-20261204T171946Z-053e` | part 2, channel ablation (evidence of a086: grace-no-graph, b, 1024) | 2026-12-04T17:19:46Z to 2026-12-04T17:19:47Z | completed | first attempt |

## Results

Cells 1 to 7 are complete (part 1a). The registered analysis of H1a ran once on 2026-12-02 (`grace.cli.registered_analysis --scope registered`, code `b93d1079d802fa73d09131edc989ffa4316ec9c3`, clean detached worktree; exit 0, `complete: true`, no error; output `runs/E018/artifacts/registered-analysis-h1a-20261202/`, `table.md` SHA-256 prefix `56e01ef47ccf959e`, `result.json` `0b382053eefdc9f8`; log `runs/E018/artifacts/logs/registered-analysis-h1a-20261202.log`). Inputs: F1 score runs `297c`/`03b6` (a) and `b685`/`2e4e` (b), standalone slot table `0af4` (a) and `945b` (b), judge scores `b141`/`790d` (a) and `34b7`/`9415` (b), audited list SHA-256 `9b63b9b4...e013`.

**H1a: supported in both settings.** Paired difference of per-question token-F1, `grace` minus `grace-slots`, budget 1,024, 1,232 reads, 8 conversations:

| Analysis | (a) Qwen3-32B | (b) Qwen3-8B |
| --- | --- | --- |
| Ratio of sums [95% bootstrap] | +0.2408 [+0.2296, +0.2537] | +0.2588 [+0.2376, +0.2812] |
| Co-requirement (conversations with a positive difference) | 8 of 8 | 8 of 8 |
| Mixed model | agrees, p = 4.6e-80 | agrees, p = 2.5e-92 |
| Without conv-30 (sensitivity, 1,151 reads) | +0.2388 [+0.2273, +0.2514] | +0.2558 [+0.2342, +0.2782] |
| Without the 70 audited questions (1,162 reads; co-requirement 8 of 8) | +0.2501 [+0.2374, +0.2643] | +0.2643 [+0.2475, +0.2831] |
| Standalone slot table, `grace` minus `slot-table` (alongside, no verdict; slot-table mean F1 0.015) | +0.4407 [+0.4172, +0.4662] | +0.4540 [+0.4271, +0.4762] |
| Blind-judge accuracy, `grace` / `grace-slots` (alongside) | 0.434 (1,232) / 0.180 (1,230) | 0.406 (1,231) / 0.179 (1,230) |

The paired judge-accuracy difference is not computed in either setting: the judgements left out as invalid differ between the two systems (2 reads in (a), 3 in (b)), D012 reading (24e). The judge server ran with `--gpu-memory-utilization 0.56` instead of 0.80 (Log). The standalone slot table's near-zero F1 needs an explanation in the paper.

### Part 1b (cells 8 to 13; descriptive, no hypothesis)

End-of-history reads, 1,232 per run, 8 held-out conversations; budget 1,024 for the budgeted systems, `full` for `full-history-cached` (D012 Log (36), (37)). Every value is copied from `metrics.json` of the score run named in the row (overall stratum; per-category values are in the same file); the cell-5 rows (part 1a reads) are listed for comparison, their F1 runs are those of cell 6. Token-F1: `n` scored reads and invalid predictions (counted as wrong, `count_as_wrong`). Evidence (`grace.cli.evidence_score`, E013): `full_evidence_hit` (strict), `full_evidence_lenient` (lenient) and `evidence_recall`, with the reads scored and the invalid ones left out (`exclude_and_report`); which pair the paper calls "strict and lenient" is open point 9. Means only here; the paired differences with intervals over conversations and the blind-judge accuracy of cell 14 are in "Part 2 and cell 14" below.

| System | Setting | Budget | Run | Token-F1 (n, invalid) | Evidence strict / lenient / recall (n scored, invalid) | F1 run | Evidence run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `grace` | (a) | 1024 | `8b9d` | 0.4559 (1232, 30) | 0.6856 / 0.6939 / 0.7428 (1199, 30) | `297c` | `b195` |
| `grace` | (b) | 1024 | `8728` | 0.4693 (1232, 2) | 0.6781 / 0.6862 / 0.7373 (1227, 2) | `b685` | `8544` |
| `grace-slots` | (a) | 1024 | `5a06` | 0.2151 (1232, 26) | 0.1255 / 0.4988 / 0.1367 (1203, 26) | `03b6` | `a9d1` |
| `grace-slots` | (b) | 1024 | `51d2` | 0.2105 (1232, 9) | 0.0959 / 0.4926 / 0.1038 (1220, 9) | `2e4e` | `0576` |
| `slot-table` | (a) | 1024 | `a979` | 0.0152 (1232, 2) | 0.0000 / 0.0179 / 0.0000 (1227, 2) | `0af4` | `9d0e` |
| `slot-table` | (b) | 1024 | `f52d` | 0.0153 (1232, 1) | 0.0000 / 0.0261 / 0.0000 (1228, 1) | `945b` | `8f63` |
| `grace-append-only` | (a) | 1024 | `f361` | 0.4551 (1232, 30) | 0.6783 / 0.6900 / 0.7366 (1200, 29) | `1a67` | `b42e` |
| `grace-append-only` | (b) | 1024 | `2cc2` | 0.4693 (1232, 2) | 0.6683 / 0.6830 / 0.7300 (1227, 2) | `258c` | `c74e` |
| `grace-template` | (a) | 1024 | `01c8` | 0.4535 (1232, 33) | 0.6867 / 0.6959 / 0.7434 (1197, 32) | `ad0a` | `d95b` |
| `grace-template` | (b) | 1024 | `50ff` | 0.4682 (1232, 2) | 0.6781 / 0.6862 / 0.7376 (1227, 2) | `fc27` | `ddd9` |
| `rrf` | (a) | 1024 | `2e07` | 0.4665 (1232, 32) | 0.6820 / 0.6820 / 0.7400 (1198, 31) | `944d` | `8719` |
| `rrf` | (b) | 1024 | `ecbd` | 0.4813 (1232, 2) | 0.6724 / 0.6724 / 0.7332 (1227, 2) | `9ebf` | `6557` |
| `summary-rewrite` | (a) | 1024 | `080c` | 0.0236 (1232, 1) | 0.0057 / 1.0000 / 0.0067 (1228, 1) | `719c` | `6655` |
| `summary-rewrite` | (b) | 1024 | `7d44` | 0.0294 (1232, 0) | 0.0057 / 1.0000 / 0.0067 (1229, 0) | `2bd2` | `5784` |
| `summary-reuse` | (a) | 1024 | `bd93` | 0.0761 (1232, 2) | 0.0000 / 0.0986 / 0.0000 (1227, 2) | `d730` | `a7ac` |
| `summary-reuse` | (b) | 1024 | `2062` | 0.0692 (1232, 0) | 0.0000 / 0.0895 / 0.0000 (1229, 0) | `f929` | `b385` |
| `mem0` | (a) | 1024 | `bb69` | 0.4636 (1232, 27) | 0.7257 / 0.7257 / 0.7772 (1203, 26) | `b78a` | `3525` |
| `mem0` | (b) | 1024 | `e0f6` | 0.4591 (1232, 3) | 0.6917 / 0.6917 / 0.7495 (1226, 3) | `53f3` | `b49e` |
| `full-history-cached` | (a) | full | `67d5` | 0.3870 (1232, 16) | 0.8541 / 0.8541 / 0.8894 (1213, 16) | `b582` | `124e` |
| `full-history-cached` | (b) | full | `f820` | 0.4488 (1232, 56) | 0.8629 / 0.8629 / 0.8963 (1174, 55) | `a3d6` | `b6b8` |

Not run, reported as not run: budgets 256, 512 and `full` of the budgeted systems (D012 Log (36) (i)); `full-history` without prefix caching (D012 Log (37); its uncached cost is to be derived from the call records of the two `full-history-cached` runs).

Notes on the rows, from the run records:

- `full-history-cached` uses the frozen window of 32,768 tokens (`configs/engines/full-history-cached.yaml`, prompt reserve 1,024). In 7 of the 8 held-out conversations the history at the end is longer than the window, and the context keeps the newest messages that fit (run `f820`, `contexts.jsonl`: at most 540 to 612 message fragments for conversations of 568 to 689 messages; conv-30, 369 messages, fits whole; largest answer input 31,692 and 31,693 tokens in `f820` and `67d5`). The row is therefore "full history truncated to the window of the run's model", not the whole conversation, in both settings. As the baseline of the cost analysis (`configs/experiments/E018/cost.yaml`, `baseline_for_break_even`), its cost per read is therefore a lower bound of the cost of reading the full history, and so is every break-even point and crossing against it (user decision (A) of 2026-12-04, D012 Log (38)).
- `summary-rewrite` and `summary-reuse`: near-zero token-F1, as in development (E014: 0.017 and 0.097 at 1,024 with Qwen3-8B). A summary fragment carries as evidence IDs every message it summarises (`contexts.jsonl`: the one rolling summary of `summary-rewrite` lists all earlier messages), so the lenient evidence value of `summary-rewrite` (1.0 in both settings) reflects that definition and not retrieval; the strict value and the recall are near zero.
- `mem0`: both ingests ran on the adapter corrected under D012 Log (34) and (35); no history has a `malformed_writes` entry (writes affected by (34): 0 in `14bb` and `6f74`); invalid extraction outputs 24 (b) and 61 (a), retried by the port as for every engine.
- Write sides (`formal-postrun.json`): no write-side call failed all its transport attempts in any ingest; no read or system run had a read-side call that failed all its transport attempts (D012 readings 26 and 32: no infrastructure failure, no rerun).

### Part 2 and cell 14 (descriptive, no hypothesis)

Part 2 under D012 Log (38): the channel ablation (four arms x2 at 1,024 from the ingest `f164` of cell 1), the streaming cells (`grace` x2 and `rrf` (b) at 1,024), the reporting tables and the cost analysis. Cell 14: blind judge and judge score of the 14 runs of cells 10 and 11 and of the two `slot-table` reads of cell 5. Every read, system, score and judge run of this section completed on its first attempt, with no infrastructure failure under D012 readings (26) and (32) (Runs, Attempts).

**Tables** (`grace.cli.formal_locomo_report tables`, code `de7b0575cdcc284b22cfb07d2d34c19f554d96d2`, clean detached worktree; output `runs/E018/analysis/tables-20261204T200613Z/`, `table.md` and `result.json`; log `runs/E018/artifacts/logs/report-tables-m03.log`). Kind `formal`: 96 runs, none missing. The tables below are copied from `table.md` unchanged. Token-F1 and judge accuracy count invalid predictions and invalid judgements as wrong; the view hit rate is the share of reads with at least one view in the included context (reads in parentheses), "no views" for engines without views. Paired differences: per-question difference, ratio of sums over the 1,232 reads, 95% interval of the registered cluster bootstrap over the 8 conversations (`grace.eval.analysis.registered.bootstrap`, seed 20261129, 10,000 resamples). "Paired difference not computed" is D012 reading (24e): the judgements left out as invalid differ between the two runs. "Not planned": the arms have no judge cell.

#### Token-F1 and blind-judge accuracy per system (H1a population)

| Setting | System | Budget | Reads | F1 | category=1 | category=2 | category=3 | category=4 | Judge | View hit rate |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| (a) | grace | 1024 | 1232 | 0.4559 | 0.3330 | 0.3681 | 0.1078 | 0.5599 | 0.4343 | 0.177 (218) |
| (a) | grace-slots | 1024 | 1232 | 0.2151 | 0.1855 | 0.1560 | 0.0738 | 0.2596 | 0.1797 | no views |
| (a) | slot-table | 1024 | 1232 | 0.0152 | 0.0347 | 0.0027 | 0.0000 | 0.0153 | 0.0130 | no views |
| (a) | grace-append-only | 1024 | 1232 | 0.4551 | 0.3212 | 0.3667 | 0.1085 | 0.5625 | 0.4273 | no views |
| (a) | grace-template | 1024 | 1232 | 0.4535 | 0.3293 | 0.3609 | 0.1078 | 0.5594 | 0.4318 | 0.177 (218) |
| (a) | grace-no-bm25 | 1024 | 1232 | 0.4367 | 0.3479 | 0.3654 | 0.1092 | 0.5223 | not planned | 0.175 (216) |
| (a) | grace-no-dense | 1024 | 1232 | 0.3871 | 0.2460 | 0.3087 | 0.0269 | 0.4946 | not planned | 0.176 (217) |
| (a) | grace-no-graph-channel | 1024 | 1232 | 0.4552 | 0.3123 | 0.3612 | 0.1135 | 0.5669 | not planned | 0.175 (216) |
| (a) | grace-no-graph | 1024 | 1232 | 0.4493 | 0.2819 | 0.3602 | 0.1148 | 0.5659 | not planned | 0.000 (0) |
| (a) | rrf | 1024 | 1232 | 0.4665 | 0.3228 | 0.3668 | 0.1411 | 0.5788 | 0.4367 | no views |
| (a) | summary-rewrite | 1024 | 1232 | 0.0236 | 0.0339 | 0.0139 | 0.0000 | 0.0263 | 0.0195 | no views |
| (a) | summary-reuse | 1024 | 1232 | 0.0761 | 0.0992 | 0.0882 | 0.0573 | 0.0666 | 0.0682 | no views |
| (a) | mem0 | 1024 | 1232 | 0.4636 | 0.3728 | 0.4398 | 0.1705 | 0.5292 | 0.4642 | no views |
| (a) | full-history-cached | full | 1232 | 0.3870 | 0.2782 | 0.2952 | 0.1103 | 0.4809 | 0.4415 | no views |
| (b) | grace | 1024 | 1232 | 0.4693 | 0.3218 | 0.4060 | 0.0714 | 0.5769 | 0.4062 | 0.168 (207) |
| (b) | grace-slots | 1024 | 1232 | 0.2105 | 0.1571 | 0.1830 | 0.0612 | 0.2517 | 0.1789 | no views |
| (b) | slot-table | 1024 | 1232 | 0.0153 | 0.0254 | 0.0080 | 0.0019 | 0.0162 | 0.0106 | no views |
| (b) | grace-append-only | 1024 | 1232 | 0.4693 | 0.3365 | 0.4049 | 0.0589 | 0.5742 | 0.4058 | no views |
| (b) | grace-template | 1024 | 1232 | 0.4682 | 0.3207 | 0.4060 | 0.0884 | 0.5736 | 0.4091 | 0.172 (212) |
| (b) | grace-no-bm25 | 1024 | 1232 | 0.4442 | 0.3516 | 0.4008 | 0.0720 | 0.5254 | not planned | 0.169 (208) |
| (b) | grace-no-dense | 1024 | 1232 | 0.4084 | 0.2582 | 0.3550 | 0.0444 | 0.5100 | not planned | 0.169 (208) |
| (b) | grace-no-graph-channel | 1024 | 1232 | 0.4712 | 0.3256 | 0.4013 | 0.0759 | 0.5804 | not planned | 0.169 (208) |
| (b) | grace-no-graph | 1024 | 1232 | 0.4751 | 0.3202 | 0.4021 | 0.0630 | 0.5899 | not planned | 0.000 (0) |
| (b) | rrf | 1024 | 1232 | 0.4813 | 0.3378 | 0.4071 | 0.0826 | 0.5917 | 0.4200 | no views |
| (b) | summary-rewrite | 1024 | 1232 | 0.0294 | 0.0333 | 0.0141 | 0.0036 | 0.0364 | 0.0235 | no views |
| (b) | summary-reuse | 1024 | 1232 | 0.0692 | 0.0905 | 0.0793 | 0.0230 | 0.0638 | 0.0528 | no views |
| (b) | mem0 | 1024 | 1232 | 0.4591 | 0.3917 | 0.4370 | 0.1185 | 0.5218 | 0.3879 | no views |
| (b) | full-history-cached | full | 1232 | 0.4488 | 0.3177 | 0.3830 | 0.0960 | 0.5479 | 0.4148 | no views |

#### Paired differences grace minus system, same setting (95% cluster bootstrap over conversations; descriptive, no verdict)

| Setting | Contrast | Reads | F1 difference | 95% interval | Judge difference | 95% interval |
| --- | --- | ---: | ---: | --- | ---: | --- |
| (a) | grace@1024 - grace-slots@1024 | 1232 | 0.2408 | [0.2296, 0.2537] | paired difference not computed |  |
| (a) | grace@1024 - slot-table@1024 | 1232 | 0.4407 | [0.4172, 0.4662] | 0.4213 | [0.3972, 0.4469] |
| (a) | grace@1024 - grace-append-only@1024 | 1232 | 0.0008 | [-0.0069, 0.0098] | paired difference not computed |  |
| (a) | grace@1024 - grace-template@1024 | 1232 | 0.0024 | [-0.0014, 0.0060] | 0.0024 | [-0.0054, 0.0100] |
| (a) | grace@1024 - grace-no-bm25@1024 | 1232 | 0.0192 | [0.0033, 0.0351] | not planned |  |
| (a) | grace@1024 - grace-no-dense@1024 | 1232 | 0.0688 | [0.0511, 0.0881] | not planned |  |
| (a) | grace@1024 - grace-no-graph-channel@1024 | 1232 | 0.0007 | [-0.0038, 0.0069] | not planned |  |
| (a) | grace@1024 - grace-no-graph@1024 | 1232 | 0.0067 | [-0.0044, 0.0177] | not planned |  |
| (a) | grace@1024 - rrf@1024 | 1232 | -0.0106 | [-0.0188, -0.0004] | -0.0024 | [-0.0108, 0.0076] |
| (a) | grace@1024 - summary-rewrite@1024 | 1232 | 0.4323 | [0.4109, 0.4531] | paired difference not computed |  |
| (a) | grace@1024 - summary-reuse@1024 | 1232 | 0.3798 | [0.3515, 0.4062] | 0.3661 | [0.3315, 0.3963] |
| (a) | grace@1024 - mem0@1024 | 1232 | -0.0076 | [-0.0202, 0.0045] | paired difference not computed |  |
| (a) | grace@1024 - full-history-cached@full | 1232 | 0.0689 | [0.0378, 0.0993] | paired difference not computed |  |
| (b) | grace@1024 - grace-slots@1024 | 1232 | 0.2588 | [0.2376, 0.2812] | paired difference not computed |  |
| (b) | grace@1024 - slot-table@1024 | 1232 | 0.4540 | [0.4271, 0.4762] | paired difference not computed |  |
| (b) | grace@1024 - grace-append-only@1024 | 1232 | -0.0000 | [-0.0077, 0.0088] | paired difference not computed |  |
| (b) | grace@1024 - grace-template@1024 | 1232 | 0.0011 | [-0.0002, 0.0031] | paired difference not computed |  |
| (b) | grace@1024 - grace-no-bm25@1024 | 1232 | 0.0251 | [0.0093, 0.0421] | not planned |  |
| (b) | grace@1024 - grace-no-dense@1024 | 1232 | 0.0609 | [0.0439, 0.0755] | not planned |  |
| (b) | grace@1024 - grace-no-graph-channel@1024 | 1232 | -0.0019 | [-0.0092, 0.0049] | not planned |  |
| (b) | grace@1024 - grace-no-graph@1024 | 1232 | -0.0058 | [-0.0120, 0.0005] | not planned |  |
| (b) | grace@1024 - rrf@1024 | 1232 | -0.0120 | [-0.0230, 0.0011] | -0.0138 | [-0.0307, 0.0019] |
| (b) | grace@1024 - summary-rewrite@1024 | 1232 | 0.4398 | [0.4021, 0.4705] | paired difference not computed |  |
| (b) | grace@1024 - summary-reuse@1024 | 1232 | 0.4001 | [0.3743, 0.4252] | paired difference not computed |  |
| (b) | grace@1024 - mem0@1024 | 1232 | 0.0102 | [-0.0148, 0.0364] | paired difference not computed |  |
| (b) | grace@1024 - full-history-cached@full | 1232 | 0.0205 | [-0.0029, 0.0406] | paired difference not computed |  |

Not run: budgets 256, 512 and full of the budgeted systems (D012 Log (36) (i)); full-history without prefix caching (D012 Log (37); its uncached cost is the logical ledger (c = 1) of full-history-cached)

Channel-ablation arms, the rows of the F1 and evidence runs (copied from `metrics.json`, as in part 1b):

| System | Setting | Budget | Run | Token-F1 (n, invalid) | Evidence strict / lenient / recall (n scored, invalid) | F1 run | Evidence run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `grace-no-bm25` | (a) | 1024 | `e85b` | 0.4367 (1232, 30) | 0.6733 / 0.6833 / 0.7261 (1200, 29) | `a189` | `e5cb` |
| `grace-no-bm25` | (b) | 1024 | `e337` | 0.4442 (1232, 4) | 0.6620 / 0.6710 / 0.7206 (1225, 4) | `2284` | `d8b8` |
| `grace-no-dense` | (a) | 1024 | `a615` | 0.3871 (1232, 35) | 0.5540 / 0.5632 / 0.6045 (1195, 34) | `2fa5` | `bd42` |
| `grace-no-dense` | (b) | 1024 | `f2f5` | 0.4084 (1232, 2) | 0.5534 / 0.5623 / 0.6056 (1227, 2) | `802a` | `5a50` |
| `grace-no-graph-channel` | (a) | 1024 | `0c4e` | 0.4552 (1232, 34) | 0.6778 / 0.7029 / 0.7337 (1195, 34) | `7028` | `8593` |
| `grace-no-graph-channel` | (b) | 1024 | `0631` | 0.4712 (1232, 3) | 0.6697 / 0.6917 / 0.7298 (1226, 3) | `6ccd` | `6c9b` |
| `grace-no-graph` | (a) | 1024 | `e79d` | 0.4493 (1232, 31) | 0.6845 / 0.6845 / 0.7421 (1198, 31) | `9df7` | `952d` |
| `grace-no-graph` | (b) | 1024 | `a086` | 0.4751 (1232, 0) | 0.6737 / 0.6737 / 0.7350 (1229, 0) | `e429` | `053e` |

Cell 14, blind judge (judge run / judge-score run; accuracy from `metrics.json` of the judge-score run, overall stratum, 1,232 reads per run; "Judged" is the number of judge calls, `judgements.jsonl`; predictions answered "unknown" and invalid predictions are not sent to the judge and count as wrong, so judged + unknown + invalid predictions = 1,232; invalid judgements count as wrong):

| System | Setting | Read | Judge / score run | Accuracy | Judged | Unknown | Invalid judgements |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `grace-append-only` | (a) | `f361` | `bfe7` / `d0cc` | 0.4273 | 944 | 258 | 1 |
| `grace-append-only` | (b) | `2cc2` | `2ada` / `4aec` | 0.4058 | 1045 | 185 | 0 |
| `grace-template` | (a) | `01c8` | `7688` / `28d2` | 0.4318 | 948 | 251 | 0 |
| `grace-template` | (b) | `50ff` | `bcf1` / `c482` | 0.4091 | 1035 | 195 | 0 |
| `rrf` | (a) | `2e07` | `ae64` / `4ef3` | 0.4367 | 957 | 243 | 0 |
| `rrf` | (b) | `ecbd` | `bbe0` / `5d2b` | 0.4200 | 1050 | 180 | 1 |
| `summary-rewrite` | (a) | `080c` | `8fe4` / `3c53` | 0.0195 | 91 | 1140 | 1 |
| `summary-rewrite` | (b) | `7d44` | `eae7` / `c6f0` | 0.0235 | 129 | 1103 | 0 |
| `summary-reuse` | (a) | `bd93` | `5fae` / `67e9` | 0.0682 | 210 | 1020 | 0 |
| `summary-reuse` | (b) | `2062` | `22c6` / `f797` | 0.0528 | 264 | 968 | 1 |
| `mem0` | (a) | `bb69` | `5bd0` / `b353` | 0.4642 | 969 | 236 | 2 |
| `mem0` | (b) | `e0f6` | `0109` / `e5ef` | 0.3879 | 1005 | 224 | 5 |
| `full-history-cached` | (a) | `67d5` | `77fd` / `ac67` | 0.4415 | 970 | 246 | 2 |
| `full-history-cached` | (b) | `f820` | `0bfd` / `6aa3` | 0.4148 | 1023 | 153 | 0 |
| `slot-table` | (a) | `a979` | `672f` / `8970` | 0.0130 | 73 | 1157 | 0 |
| `slot-table` | (b) | `f52d` | `1977` / `292e` | 0.0106 | 78 | 1153 | 0 |

**Deviation of cell 14 from the frozen judge config.** Cell 14 used the E019 B-12 judge server (GPUs 6 and 7, port 8254; compute reservation `m04-E019-partB`, later renamed `s01-integration-judge`), shared with E019's blind-judge pass. It served DeepSeek-V4-Flash-0731 at the frozen revision `7872f01b1d1fe23eabc4c98b48bffcef5a386062` with `--gpu-memory-utilization 0.57 --max-num-seqs 16`, instead of the frozen serve block of `configs/models/deepseek-v4-flash-0731.yaml` (`--gpu-memory-utilization 0.80`, no `--max-num-seqs`). Reason: the GPUs are shared with other users' jobs; these are the settings of the user decision of 2026-12-02 (T037), recorded as the same deviation in E019 (`docs/work/experiments/E019-formal-longmemeval.md`, deviation "Blind judge served with `--gpu-memory-utilization 0.57 --max-num-seqs 16`"). Scheduling and memory settings only: model, revision, judge config, prompt and decoding (temperature 0, max_tokens 10, seed 0) are unchanged. Evidence: the server log `runs/E019/artifacts/logs/B12-serve-deepseek-8254-20261204T151159Z.log` (vLLM "non-default args": `gpu_memory_utilization` 0.57, `max_num_seqs` 16); every cell 14 judge run records `--gpus 6,7` and these server arguments in its `formal-run.json`. Cell 7 also deviated from the frozen 0.80: GPUs 7 and 2, port 8257, `--gpu-memory-utilization 0.56`, no `--max-num-seqs` (cell 7 Log entry). Neither server is the frozen serve block.

**Streaming** (`grace.cli.streaming`, code `de7b057`, outputs under `runs/E018/analysis/streaming-*`; logs `runs/E018/artifacts/logs/analysis-streaming-*-m03.log`). Answer consistency: each question with a read point is answered at its read point v(q) and again at the end N; of the 1,225 questions with a read point, 1,187 are paired (read at v(q) < N and at N) and 38 have v(q) = N and are counted but not paired; the mean token-F1 at v(q), the mean at N and their mean difference are all taken over the 1,187 paired questions (`summary.all` of `consistency.json`; `grace.eval.analysis.metrics.streaming`); the 40 questions reported separately (the audit's evidence errors) are in `consistency.json`.

| Run | System | Setting | Mean F1 at v(q) | Mean F1 at N | Mean difference | Answer changed | Worse at N / better at N |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| `fb34` | `grace` | (a) | 0.4886 | 0.4565 | -0.0321 | 507 (0.427) | 234 / 173 |
| `001c` | `grace` | (b) | 0.4974 | 0.4657 | -0.0317 | 462 (0.389) | 196 / 144 |
| `3953` | `rrf` | (b) | 0.5100 | 0.4835 | -0.0265 | 413 (0.348) | 175 / 130 |

Over-marking at the read points (`over-marking`; the instances are the replay's template views, not the views the engine held, see "What the over-marking instances are" in Design): over-marked instances among the fresh ones.

| Run | Setting | Fresh instances | `used_claims` | `used_claims_patterns` | `claim_pattern_filters` | `filter` | `predicate_level` |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `fb34` | (a) | 19,463 | 0 | 0 | 0 | 0 | 2,754 |
| `001c` | (b) | 19,847 | 0 | 0 | 0 | 0 | 2,517 |

View maintenance at read time (`rebuilds`; the engine's own read-time decisions and stale marks): `fb34` 2,386 rebuilds and 516 patches over 2,412 reads (stale marks: 3,372 answer, 218 citation); `001c` 1,998 rebuilds and 496 patches (3,420 and 141); `3953` (`rrf`, no views) none. Rebuild LLM tokens: 0 by construction (template rendering, `render_calls` 0 in both GRACE runs). The `rrf` consistency and rebuild outputs were first written at `a897993` (14:00Z) and written again at `de7b057` (`streaming-*-rrf-b-3953-de7b057`), after the reader fix of D012 Log (40); summaries and `pairs.jsonl` are identical.

**Cost** (`grace.cli.formal_locomo_report cost`, code `de7b057`, clean worktree; `grace.cli.quality_cost` once per setting on the registered runs; config `configs/experiments/E018/cost.yaml`, SHA-256 `aaa07a66...b9cbdc`; probes `plan,repair,answer` from `grace` (a) `8b9d` and `external` from the `mem0` (a) ingest; output `runs/E018/analysis/cost-20261204T200705Z/`, `result.json` and per setting `a/`, `b/` with `quality.csv`, `ledgers.csv`, `similar-quality.csv`, `success.csv`, `cumulative.csv`, `crossings.json`, `break-even.csv`, `c-star.json`, `cache.json`, `inputs.json`; log `runs/E018/artifacts/logs/report-cost-m03.log`). Kind `formal`: 96 runs, none missing; 20:07:04Z to 20:25:05Z, exit 0. Totals over the 1,232 reads at the budget of the row, reported accounting, token weighting (`ledgers.csv`; W write side including the ingest, U planning, verification and repair, A answering, plan section 8), logical ledger (every input token counted) and computed ledger (cached input tokens left out):

| System | Budget | (a) logical | (a) computed | (b) logical | (b) computed |
| --- | --- | ---: | ---: | ---: | ---: |
| `grace` | 1024 | 8,443,781 | 2,748,293 | 8,963,169 | 7,869,089 |
| `grace-slots` | 1024 | 5,821,403 | 1,963,995 | 6,178,661 | 6,018,853 |
| `slot-table` | 1024 | 4,710,413 | 702,285 | 4,658,959 | 4,658,959 |
| `grace-append-only` | 1024 | 8,459,845 | 2,674,629 | 9,086,525 | 7,976,765 |
| `grace-template` | 1024 | 8,429,112 | 2,669,368 | 8,958,143 | 7,864,063 |
| `grace-no-bm25` | 1024 | 8,496,639 | 2,645,759 | 9,030,320 | 7,936,240 |
| `grace-no-dense` | 1024 | 8,527,403 | 2,680,235 | 8,996,065 | 7,901,985 |
| `grace-no-graph-channel` | 1024 | 8,438,193 | 2,670,577 | 8,964,149 | 7,870,069 |
| `grace-no-graph` | 1024 | 8,552,736 | 2,677,152 | 9,116,997 | 8,022,917 |
| `rrf` | 1024 | 1,987,334 | 1,306,502 | 1,849,443 | 1,849,443 |
| `summary-rewrite` | 1024 | 8,121,062 | 3,228,710 | 5,332,691 | 5,332,691 |
| `summary-reuse` | 1024 | 2,378,426 | 452,026 | 2,358,352 | 2,358,352 |
| `mem0` | 1024 | 45,946,012 | 5,581,404 | 45,273,271 | 45,273,271 |
| `full-history-cached` | full | 39,440,860 | 360,092 | 40,107,876 | 40,107,876 |

In setting (b) the computed ledger equals the logical one for every token the Qwen3-8B server served, because that server reports no cached tokens (open point 8); the writer passes of `grace` and `grace-slots` ran on Qwen3-32B in both settings, so their W is the same in (a) and (b). `full-history-cached` is truncated to the 32,768-token window in 7 of 8 conversations (part 1b notes), so its cost, and every break-even point and crossing against it, is a lower bound. Logical tokens per read at the cheapest budget within 0.03 of the `grace` F1 (`similar-quality.csv`): `grace` 6,853.7 (a) and 7,275.3 (b), `rrf` 1,613.1 and 1,501.2, `mem0` 37,293.8 and 36,747.8, `full-history-cached` 32,555.1 in (b) and below the margin in (a). The break-even analysis (M*(c) per history, `c-star.json`, crossings) is in the output directory and is not summarised here.


## Conclusion

H1a is supported in both model settings, and every sensitivity version agrees in direction. Cells 8 to 14 and the part 2 cells under D012 Log (38) are run and reported descriptively (Results); no hypothesis is tested on them.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-12-02: manager session `m01-E018` started on `task/E018-formal-locomo` from base `fde2b93fc96b57512e3e5b7767bc76a6590dad55`; Issue #254. Dependencies T033 (tag `preregistration` on `075d8a1`) and T031 are done. `uv run python -m grace.cli.preregistration check`: 0 problems in 155 frozen files. This dispatch is preparation only: no model call, no server, no formal run, no held-out result.
- 2026-12-02: Design, cells, run plan and open points written before any run. Driver and configs of part 1 as new files only: `src/grace/cli/formal_locomo.py`, `configs/experiments/E018/accuracy.yaml` and `staleness.yaml`, `tests/unit/test_formal_locomo.py`. The configs name frozen files only (engine, model, judge and benchmark configs; readers, servers and seed of `configs/experiments/T037-date-rendering.yaml`; `staleness.yaml` equals the frozen `configs/experiments/E009-natural-staleness-distribution.yaml` except experiment, run directory, split, benchmark list and the empty upstream table). No existing file is changed.
- 2026-12-02: inputs of the registered analysis. Held-out conversations and read counts confirmed from committed configs (8 conversations; 1,232 reads; 1,151 without conv-30). Audited questions: `runs/E018/artifacts/locomo-audited-20261202/locomo-audited-held-out.txt`, 70 IDs (SHA-256 `9b63b9b4…a343e013`), the held-out part of the audit's 99 answer errors; the T007 record and the audit files of the data directory agree on all 156 audit entries (57 evidence errors, 99 answer errors, all on questions of categories 1 to 4). Read for this: `question_id` and `error_type` of the audit entries, `sample_id` of the source file, and task ID, split, category and audit label of the T007 record; no question, answer or message text was printed or written, and no held-out conversation was opened.
- 2026-12-02: dry run on development data (smoke mode of the driver at `1caf6582391f1efb0d4692b331cf71dae93bee6d`, clean; written under `runs/scratch/E018-smoke-1caf658`, every run directory marked `SMOKE.txt`; not a formal run, no result reported; record `runs/E018/artifacts/dry-run-1caf658/`). Run for real (CPU stages): the natural-staleness probe on the development ingest `E007-20261128T174115Z-1b02` (`events.jsonl` identical to the E009 run `f155` after sorting; the resolved config differs in config path, experiment and label only); F1 scores of five development read runs (`scores.jsonl` byte-identical to the T037 score runs `461a` and `481a`); the evidence score of one; the judge score of the development read `E014 5f08` with its judge run `add0` (byte-identical to E014 `31e1`). Run on the harness's fake backend (no model, record shapes only): ingests of `grace`, `grace-slots` and `slot-table`; reads of `grace` (1,024 with both readers, and full), `grace-template`, `grace-slots`, `slot-table`; system runs of `rrf` and `full-history-cached`; their F1 scores; the probe on the fake ingest. Checks of the registered analysis: (1) its verification of runs and upstream graphs in registered scope with the split relabelled to `dev` accepts all seven real chains (score -> read -> ingest; judge score -> read, judge -> ingest; probe -> ingest) and refuses a GRACE run given as the comparator; (2) on the fake chains the same verification, in development scope, lists only what a fake backend cannot record (`model.model_config`, `model.writer.model_config`); (3) the `model` block the driver's client settings give for ingest, read and system runs is identical to that of eight development runs of the same engine, stage and reader; (4) `grace.cli.registered_analysis --scope development` on the smoke records runs H1a in setting (b) (with the standalone slot table and the version without the 29 audited development questions) and the LoCoMo share of H2c without an error. Not exercised: any model call; the judge stage itself (it needs the judge server); a held-out load; the registered scope end to end (it needs held-out runs); `mem0`, the summaries, `grace-append-only` and `full-history` through the driver; H1a in setting (a) and the blind-judge pair in the analysis (development has no `grace-slots` run with Qwen3-32B and no judge run of `grace-slots`).
- 2026-12-02: after the dry run one guard was added to the driver (`99f0292`: a formal run reads a config inside the repository); nothing else of the code path changed. One smoke command (`score`) was repeated at that commit and completed.
- 2026-12-02: manager session resumed after a usage-limit stop. Review of PR #256 at `0ba5655` (approved with changes) addressed: a formal run builds only on the first completed run of its cell in the E018 run root; a directory with only `formal-run.json` counts as an attempt; every server a command uses is checked with `GET /models` before a run directory is created; worker counts fixed in `accuracy.yaml` (2; judge 16); smoke roots under the runs root only in `runs/scratch/`; config keys read only by tests removed (`hypothesis_budget`, `settings`), `benchmark.expected` now checked by the driver against the binding. Open points 1, 2, 4 and 12 recorded as settled by the protocol, point 10 by the fixed worker counts.
- 2026-12-02: D012 reading (26) implemented in the driver: post-run counts of transport-failed write-side calls, invalid outputs and units given up in `formal-postrun.json` after every `ingest`, `read` and `run`, with the verdict on an infrastructure failure printed; attempts of the same second ordered by `started_at` and the sidecar's creation time. Checked on development ingests only (E007 `1b02`, E014 `ece7` and `84b2`: no transport failure, 0 units given up, 2 invalid outputs in `84b2`).
- 2026-12-02: correction from the integration owner before merge: the reading-(26) verdict rests only on write-side calls that failed all their transport attempts (and the pre-flight server check, which refuses before a run exists); units given up are kept in `formal-postrun.json` as information, with the number of them that had a transport-failed call, attributed by history and unit (extraction calls not attributable are counted as such). A unit given up after invalid outputs alone gives no infrastructure failure.
- 2026-12-02: formal runs of cells 1 to 6, from `task/E018-runs` at `63f8fb6369b1d28c70ee1cc7925f0a62ff5a6fdc` (merge of PR #256; clean tree at every launch; `grace.cli.preregistration check`: 0 problems in 155 frozen files). Every command was started detached (`setsid nohup runs/E018/artifacts/logs/run.sh`), logs in `runs/E018/artifacts/logs/`. Servers, checked read-only before the first model call (`runs/E018/artifacts/logs/servers-20261202T0120Z.txt`: process command lines, `CUDA_VISIBLE_DEVICES`, `GET /v1/models`, tokenizer hashes): Qwen3-32B on port 8255 (GPU 6, reservation s01-integration; arguments identical to the shared 8253: `--revision 9216db5781bf21249d130ec9da846c4624c16137 --enable-prefix-caching --enable-prompt-tokens-details --reasoning-parser qwen3`; restarted at 00:30:32 UTC today after a session interruption), writer of every GRACE ingest and run's model of setting (a); Qwen3-Embedding-0.6B on port 8256 (GPU 7, s01-integration; revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`, same arguments as the shared 8251 except that the launcher adds `--enable-prompt-tokens-details`, which 8251 lacks), embeddings of the ingests and reads; Qwen3-8B on the shared port 8252 (GPU 3, s00-super; revision `b968826d9c46dd6066d109eabc6255188de91218`, no `--enable-prompt-tokens-details`; other load on that GPU), run's model of setting (b). The four tokenizer files of `configs/models/qwen3-32b.yaml` and `qwen3-8b.yaml` match the snapshots of the registered revisions; the embedding model has no model config with hashes (its `tokenizer.json` SHA-256 `def76fb0…b4b50a` is recorded in the server check). The driver's pre-flight check (`GET /models`) passed for every endpoint of every model command (servers in each `formal-run.json`). The E019 ingest used 8255 and 8256 at the same time.
- 2026-12-02: ingests (cells 1, 2, 4), started 01:17:41Z, all completed, 4,954 messages, the 8 held-out conversations (history IDs of each snapshot manifest; `runs/E018/artifacts/logs/ingests-check-20261202T0153Z.txt`); reading (26) verdict "no" for all four: `f164` (grace) 5,182 write-side calls, 0 transport-failed, 0 invalid outputs, 0 units given up, finished 01:50:00Z; `fb7a` (grace-slots) 5,182, 0, 0, 0, 01:51:33Z; `9e7e` (slot-table, Qwen3-32B) 5,039 calls, 0 transport-failed, 162 invalid outputs, 01:48:36Z; `1823` (slot-table, Qwen3-8B) 4,975, 0, 39, 01:32:00Z. Probe (cell 3) `5f27` on `f164`: completed 01:53:12Z to 01:54:49Z (no model call; `distribution.json` and `audit-sample.tsv` not opened). Reads (cell 5), started 01:53:12Z, all completed with 1,232 records, 0 write-side calls and no read-side call failed in transport: `f52d` 01:56:01Z, `a979` 01:58:39Z, `51d2` 02:07:49Z, `8728` 02:14:55Z, `5a06` 02:19:05Z, `8b9d` 02:32:06Z. F1 score runs (cell 6), each started when its read ended, all completed with 1,232 records: `945b`, `0af4`, `2e4e`, `b685`, `03b6`, `297c`. One attempt per cell; none repeated. Reports (`report.yaml` of the experiment-report skill) in every run directory, written from `run.json`, `formal-run.json` and `formal-postrun.json` only; metrics not copied (no result is read before the registered analysis). Cell 7 (blind judge) waits for a judge server.
- 2026-12-02: formal runs of cell 7 (blind judge and judge score of the four reads of `grace` and `grace-slots` at 1,024), session `m02-E018`, from `task/E018-judge` at `25e3bbe95f05f0fb82eb1c390cf7194921532668` (`origin/main`; clean tree; `grace.cli.preregistration check`: 0 problems in 155 frozen files). Between `63f8fb6` (cells 1 to 6) and this SHA only E019 files and `src/grace/context/pipeline/query/planner.py` (D012 decision 28) changed; neither the judge nor the judge-score path uses them. Judge server: DeepSeek-V4-Flash-0731 on port 8257, GPUs 7 and 2 (TP 2), started and reserved in `runs/compute.yaml` by `s01-integration`; `--compute "s01-integration judge server (runs/compute.yaml): DeepSeek-V4-Flash-0731 GPUs 7,2 port 8257, --gpu-memory-utilization 0.56"`. Disclosure: the server runs with `--gpu-memory-utilization 0.56` instead of the frozen 0.80 of `configs/models/deepseek-v4-flash-0731.yaml`, because GPU 2 is shared; only the KV-cache capacity differs. The vLLM non-default arguments are otherwise identical to those of the development judge server (`runs/judge-server/serve-20261130.log`, port aside): revision `7872f01b1d1fe23eabc4c98b48bffcef5a386062`, tokenizer mode `deepseek_v4`, tensor parallel 2, fp8 KV cache, block size 256, max-model-len 16384, prefix caching, prompt-token details; process environment `NCCL_NVLS_ENABLE=0`, `HF_HUB_OFFLINE=1`; decoding (temperature 0, seed 0, at most 10 tokens) comes from `configs/judges/blind.yaml`. The deviation is recorded in every judge run (`--server-args "--gpu-memory-utilization 0.56"`: `server_args` in `run.json` device and `resolved-config.yaml`); server log `runs/E018/artifacts/logs/judge-server-8257.log`. The driver's pre-flight `GET /models` passed. The four judge runs were run one after another (16 parallel judge calls each, as fixed in `accuracy.yaml`), each followed by its judge score, from one detached script (`setsid nohup runs/E018/artifacts/logs/cell7-m02.sh`, logs `cell7-*.log` there). Commands: `formal_locomo judge --run <read> --judge-url http://localhost:8257/v1 --gpus 7,2 --server-args "--gpu-memory-utilization 0.56" --compute "<above>"` and `formal_locomo judge-score --run <read> --judge-run <judge run>`. All eight completed on their first attempt, 10:02:39Z to 10:03:30Z: judge `fd7b` of `8b9d` (grace, a) 949 judgements, 0 invalid; `c19b` of `5a06` (grace-slots, a) 550, 2 invalid; `a347` of `8728` (grace, b) 1,033, 1 invalid; `da99` of `51d2` (grace-slots, b) 635, 2 invalid. One call attempt per judgement, no call failed in transport, every finish reason `stop`, input-token counts checked against the server on every call. The rest of the 1,232 reads are `unknown` or invalid predictions, scored by rule and not judged. Judge scores, 1,232 records each: `b141` (of `8b9d` with `fd7b`), `790d` (`5a06`, `c19b`), `34b7` (`8728`, `a347`), `9415` (`51d2`, `da99`). The judgements left out as invalid differ between the paired runs (0 against 2 in setting (a), 1 against 2 in (b)); D012 reading (24e) governs whether the paired judge-accuracy difference is computed, and the registered analysis applies it. Reports in every run directory; judge accuracies not opened or copied.
- 2026-12-02: registered analysis of H1a run once by the integration owner `s01-integration` (Results): supported in settings (a) and (b). The judge server on GPUs 7 and 2 (port 8257) was stopped after cell 7 and its `runs/compute.yaml` entry removed.
- 2026-12-04: user decision (D012 Log (36) (i)): the remaining cells (part 1b, cells 8 to 14, and part 2) run the budgeted systems at 1,024 only; 256, 512 and `full` of the budgeted systems are not run and are reported as not run; the full-history rows of cell 11 stay at `full`.
- 2026-12-04: manager session `m03-E018` (part 1b), branch `task/E018-part1b` from `7f67ac8`, before any run of cells 8 to 14. Scope under D012 Log (36) (i): cell 8, 1 ingest (`grace-append-only`, shared); cell 9, 6 ingests (`summary-rewrite`, `summary-reuse`, `mem0`, x2; `summary-rewrite` in both settings, as this file's cell table has it: D012 (31) restricted it to setting (b) for E019 only); cell 10, 10 reads at 1,024 (`grace-append-only`, `grace-template` on the ingest `f164` of cell 1, `summary-rewrite`, `summary-reuse`, `mem0`, x2); cell 11, `rrf` at 1,024 x2 and the full-history rows at `full` x2; cell 12, token-F1 of the runs of cells 10 and 11; cell 13, evidence metrics of those runs and of the 6 reads of cell 5; cell 14, blind judge and judge score of the runs of cells 10 and 11 and of the two `slot-table` reads of cell 5. Not run and reported as not run: 256, 512 and `full` of the budgeted systems (48 read and system runs of cells 10 and 11 and their score, evidence and judge runs). `mem0` runs on the adapter corrected under D012 (34) and (35) (on `main` since PRs #278, #279). Driver changes, made before any part 1b run: (1) D012 reading (32) applies to every read and system run of part 1b (`postrun_verdict`: a read-side call that failed all its transport attempts makes the run an infrastructure failure); the counts of reading (26) (`postrun_counts`, also used by the E019 part B and E017 drivers) are unchanged, and the part 1a runs keep the `formal-postrun.json` written when they ended (none had a read-side transport failure); (2) the registered run of a cell is its first completed run without an infrastructure failure, and only that run is built on; a new run of a cell is refused while a completed earlier ingest, read or system attempt has no post-run counts (`postrun --run` writes them for a completed formal E018 run, never replaces existing ones and refuses a read or system run started before reading (32), 2026-12-02T18:38:35Z); a command whose run is an infrastructure failure exits with 1; (3) `accuracy.yaml` lists 1,024 as the only budget of each budgeted system and `full` of the full-history rows, so the driver refuses the levels not run. Smoke run of the part 1b commands at `a228c1d` on the development conversation conv-26 with the harness's fake backend (no model call; `runs/scratch/E018-smoke-m03-a228c1d`, every run directory marked `SMOKE.txt`; no result reported): the 7 ingests of cells 8 and 9 and one of `grace` for the template reads, the 10 reads, the 6 system runs (including both full-history rows), and their F1 and evidence scores, 56 commands, all exit 0.
- 2026-12-04: user decisions relayed in writing by the integration owner `s01-integration`, before any part 1b run. (1) Open point 3 settled (D012 Log (37), disclosed deviation): `full-history` without prefix caching is not run; its uncached cost is derived from the call records of `full-history-cached` and the row is reported as not run. Cell 11 is `rrf` at 1,024 and `full-history-cached` at `full`, x2 (4 runs); `accuracy.yaml` gives `full-history` no budget, so the driver refuses it. Cells 12 to 14 shrink accordingly: F1 of 14 runs, evidence metrics of 20, judge and judge score of 16. (2) `summary-rewrite` runs in both settings, as the cell table of this file says (D012 (31) restricted it to setting (b) for E019 only); no deviation.
- 2026-12-04: formal runs of part 1b, cells 8 to 13 (session `m03-E018`), from a clean worktree detached at `0c130e0ff529614f756c3bb1dbd0cb690d09b9c3` (merge of PR #283; `make setup`; `grace.cli.preregistration check`: 0 problems in 155 frozen files). Servers: the shared Qwen3-32B (8253, GPU 0), Qwen3-8B (8252, GPU 3) and Qwen3-Embedding-0.6B (8251, GPU 3) of `s00-super`, the config's defaults; checked read-only before the first call (`runs/E018/artifacts/logs/servers-m03-20261204T0127Z.txt`: the same processes, arguments and revisions as recorded for part 1a, whose reads and GRACE ingests used the private 8255 and 8256 with the same model revisions), and by the driver's `GET /models` before every model command. E016 (session `m03-E016`) used the same servers. At most two runs of this session per server at a time, and at most two on the embedding server: chains P and Q (`summary-rewrite`, `summary-reuse`, `full-history-cached`; no embedding), R and S (`grace-append-only`, `mem0`, `grace-template`, `rrf`), E (evidence scores of the six cell-5 reads); every command detached (`setsid nohup runs/E018/artifacts/logs/part1b-m03.sh`), logs `runs/E018/artifacts/logs/m03-*.log` and `chain-m03-*.log`. When chain R ended, the bash process of chain P was stopped while its `summary-rewrite` (a) ingest continued, and the rest of P ran in two chains (`part1b-m03-p2.sh` X, Y) to keep two runs on Qwen3-32B. Script defect, no effect on a run: in chains X and Y the evidence-score step was first given the score run instead of the read; the driver refused it before a run directory existed (no attempt), and the two evidence scores concerned (`bd93`, `67d5`) were run by hand (`chain-m03-PX-manual.log`). All 55 runs completed on their first attempt, 01:28:18Z to 06:46:53Z: 7 ingests (cells 8, 9), 10 reads at 1,024 (cell 10), 4 system runs (cell 11: `rrf` at 1,024 and `full-history-cached` at `full`, x2), 14 F1 score runs (cell 12) and 20 evidence score runs (cell 13: the 14 runs of cells 10 and 11 and the 6 reads of cell 5). Post-run counts: no write-side call failed all its transport attempts in any ingest (reading 26), and no read or system run had a read-side call that failed all its transport attempts (reading 32); no infrastructure failure, no rerun. `mem0` ingests on the corrected adapter: no `malformed_writes` entry in any history (D012 (34)); 24 (b) and 61 (a) invalid extraction outputs, part of the procedure. Reports (`report.yaml`, experiment-report skill) in every run directory, written from `run.json`, `formal-run.json`, `formal-postrun.json` and `metrics.json` by `runs/E018/artifacts/logs/m03-reports.py`; the rows of Runs, Attempts and Results were generated from the run records by `m03-table.py` in the same directory. Cell 14 (blind judge) waits for the judge server. Found while reporting: the frozen 32,768-token window of `full-history-cached` holds the whole history at the end of only 1 of the 8 held-out conversations (Results).
- 2026-12-04: part 2 design (session `m03-E018`, branch `task/E018-part2` from `9eb3c27`), on the user decisions recorded as D012 Log (38), before any part 2 run. (1) Channel ablation: `accuracy.yaml` gets the systems `grace-no-bm25`, `grace-no-dense`, `grace-no-graph-channel` and `grace-no-graph` (stage `read`, `ingest: {of: grace}`, budget 1,024), engine configs under `configs/experiments/E018/arms/` (`configs/engines/grace.yaml` with the frozen retrieval and assembly configs of the E012 arms swapped in; the harness accepts each on the ingest of `grace`: same write side or a read-side-only difference). (2) Reporting: `grace.cli.formal_locomo_report tables` (token-F1 per system and category, blind-judge accuracy where judged, paired differences GRACE minus every other system per setting with the registered interval, judge pairs under reading (24e), view hit rate from the read traces) and `cost` (one `grace.cli.quality_cost` analysis per setting on the registered runs; probe runs named in the cost config). (3) The E018 cost config is not committed until the user has reviewed its text. (4) Streaming: not run; what blocks over-marking and rebuild tokens is reported to the coordinator first.
- 2026-12-04: further user decisions on part 2, relayed in writing by the integration owner `s01-integration`, before any part 2 run and before any formal cost number was read (D012 Log (38), (v) to (vii)). (A) The cost config is approved as drafted and committed as `configs/experiments/E018/cost.yaml`: the E014 cost block unchanged, with the models of the two settings, no exempt run, and the cache probe taken from registered runs of setting (a) (`plan,repair,answer` from the `grace` read, `external` from the ingest of the `mem0` read); it notes that the `full-history-cached` baseline is truncated to the 32,768-token window in 7 of 8 conversations, so its cost is a lower bound (also in Results). (B) Streaming over-marking: analysis code only in `grace.cli.streaming`, replaying each streaming run's change sets through the E009 natural-staleness probe at the read-point versions; no engine change. (C) Rebuild tokens are reported as 0 LLM tokens by construction (template rendering, `configs/views/default.yaml`), with the rebuild counts. Streaming scope: `grace` in settings (a) and (b) and `rrf` in setting (b), the 1,225 held-out questions with a read point at v(q) and at N; answer consistency, over-marking and rebuild counts. Review of PR #285 at `c3eaa98` (approve, nothing blocking) addressed in the same PR: missing judge and judge score runs count as missing (`formal-partial`, judge column "pending"; the channel-ablation arms have no judge planned); the view hit rate is reported only for engines whose config has views ("no views" otherwise); the cost output is written to `<out>.partial` and renamed only when both settings succeed; the report checks the judge run and the read's ingest upstream as the driver does, reads the formal run root only and stops on a completed attempt without post-run counts.
- 2026-12-04: streaming code (session `m03-E018`, branch `task/E018-streaming`, on the decisions of D012 Log (38) (ii), (vi), (vii)), before any streaming run. (1) Driver command `stream --system S --reader R`: `drive.run_system` on the streaming schedule of the binding with the state probe, budget 1,024; `accuracy.yaml` section `streaming` names the cells (`grace` x2, `rrf` (b)); the cell of a streaming run is that of a system run plus `schedule: streaming` (`cell_of` reads it from `read_tasks`), so it is never an attempt of an end-of-history cell. (2) `drive.run_system(snapshot=True)` saves each history's engine state after its last read into `snapshot/<history>/` with a manifest, as an ingest does (off by default; harness code, no engine change): a streaming run records no writer vocabulary otherwise, and the replay needs it (which predicates are exclusive decides which views exist). (3) `grace.cli.streaming over-marking`: the run's change sets (an empty change set at every version without a flush) replayed with the E009 probe procedure; instances are (read point, view) at the run's read versions, marks accumulate between read points, every view is re-queried at a read point; over-marking rate per strategy (`claim_pattern_filters` is the mark step of the main configuration) with the registered interval over conversations; soundness violations of the candidate filter counted (expected 0). With read points at every version the counts equal those of `measure_history` (unit test on the scripted histories of the probe tests). (4) `grace.cli.streaming rebuilds`: read-time decisions by action, write-time marks by trigger, render calls and their tokens (0 by construction with template rendering).
- 2026-12-04: formal runs of part 2 (session `m03-E018`), on the decisions of D012 Log (38), every command detached (`setsid nohup`), logs and chain scripts in `runs/E018/artifacts/logs/` (`part2-arms-m03.sh`, `stream-m03.sh`, `part2-cont-m03.sh`, `launch-cont-m03.sh`; chain logs `chain-m03-arms-{A,B}.log`, `chain-m03-stream-rrf-qwen3-8b.log`, `chain-m03-cont-{A,B}.log`). Servers: the shared Qwen3-32B (8253), Qwen3-8B (8252) and Qwen3-Embedding-0.6B (8251) of `s00-super`, checked by the driver's `GET /models` before every model command; load as set by the integration owner (at most two runs of this session on each of 8253 and 8252, three on 8251). (1) Channel ablation, chains A (setting (a)) and B (setting (b)), from a clean worktree detached at `7e9e2d1853ab7856c501af0c4581623d4588f8cf` (merge of PR #285; `make setup`; `grace.cli.preregistration check`: 0 problems in 155 frozen files): the reads of `grace-no-bm25`, `grace-no-dense` and `grace-no-graph-channel` with their F1 and evidence scores, 13:04:21Z to 14:19:37Z. (2) Streaming `rrf` (b), from a clean worktree detached at `a8979938ed451443142bcb0f9645f3e207fad73c` (merge of PR #286), 13:23:26Z to 13:59:42Z, run `3953`. (3) To run the two GRACE streaming cells between two arms without editing a running script, chains A and B were stopped at a step boundary (a `STOP` file read between steps; 14:17:35Z and 14:19:37Z, after the `grace-no-graph-channel` reads) and continued by `part2-cont-m03.sh` from a clean worktree detached at `f2cfe2718fac1e21ce3444d9e732f7fc1cfa31d7` (`main` at the integration owner's go-ahead; the reads already running stayed on `7e9e2d1`): the scores of the `grace-no-graph-channel` reads, the streaming cells `grace` (b) `001c` (14:18:00Z to 16:55:11Z) and `grace` (a) `fb34` (14:20:00Z to 16:52:35Z), then the reads of `grace-no-graph` (`e79d` (a), `a086` (b)) and their scores, until 17:19:48Z. All 27 runs of part 2 completed on their first attempt; post-run counts: no write-side or read-side call failed all its transport attempts in any read or system run (D012 readings 26 and 32: no infrastructure failure, no rerun). The two GRACE streaming runs saved their engine state (`snapshot/`, 8 histories each; D012 Log (38) (viii)); write side 5,186 calls in `fb34` and 5,184 in `001c`, 0 failed attempts. No embedding call failed or was retried during the period of three runs on 8251.
- 2026-12-04: cell 14 (session `m03-E018`), on the integration owner's go-ahead, from a clean worktree detached at `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` (merge of PR #289, the reader fix of D012 Log (40); `make setup`; `grace.cli.preregistration check`: 0 problems in 155 frozen files). Judge server: the reservation `s01-integration-judge` of `runs/compute.yaml`, DeepSeek-V4-Flash-0731 (`deepseek-ai/DeepSeek-V4-Flash-0731`, max_model_len 16,384) on GPUs 6 and 7, port 8254, started by the integration owner with the arguments of the frozen serve block (revision `7872f01b1d1fe23eabc4c98b48bffcef5a386062`, `--tokenizer-mode deepseek_v4`, tensor parallel 2, `--kv-cache-dtype fp8`, `--block-size 256`, `--max-model-len 16384`) except `--gpu-memory-utilization 0.57 --max-num-seqs 16` in place of the frozen 0.80; `scripts/serve-model.sh` adds prefix caching and prompt-token details. Deviation from the frozen judge config (`configs/models/deepseek-v4-flash-0731.yaml`: `--gpu-memory-utilization 0.80`, no `--max-num-seqs`), recorded here and in Results: the server is the E019 B-12 judge server (compute reservation `m04-E019-partB`, later renamed `s01-integration-judge`), shared with E019's blind-judge pass, with 0.57 and `--max-num-seqs 16`, the settings of the user decision of 2026-12-02 (T037) for GPUs shared with other users' jobs, as in E019; scheduling and memory settings only (model, revision, judge config, prompt and decoding unchanged); evidence `runs/E019/artifacts/logs/B12-serve-deepseek-8254-20261204T151159Z.log` and `formal-run.json` of every judge run. Cell 7 (GPUs 7 and 2, port 8257, 0.56, no `--max-num-seqs`) was itself a deviation from 0.80; neither is the frozen serve block. Each judge run was given `--gpus 6,7 --server-args "--gpu-memory-utilization 0.57 --max-num-seqs 16"`, recorded in its `formal-run.json`. Script `runs/E018/artifacts/logs/cell14-m03.sh`, one run after another with 16 parallel judge calls (as fixed in `accuracy.yaml`), 16:07:21Z to 16:09:55Z; 16 judge runs and 16 judge-score runs, all completed on their first attempt; every judge call completed on its first transport attempt; 13 invalid judgements in 7 runs, counted as wrong. The server was left running for the integration owner, who stops it and frees the reservation.
- 2026-12-04: reporting of part 2 and cell 14 (session `m03-E018`), from the clean worktree at `de7b057` (D012 Log (40): every formal report and new analysis at that commit or later). Streaming analyses of `fb34` and `001c` (consistency, over-marking, rebuilds) and the `rrf` analyses written again (Results); `formal_locomo_report tables`, kind `formal`, 96 runs, none missing; `formal_locomo_report cost` (Results). Read-only scan of every text file under `runs/E018/` for the separators `str.splitlines()` splits on (U+2028, U+2029, U+0085, U+001C to U+001E, U+000B, U+000C): 1,273 files at 14:25Z and 1,752 files after the last run, none with any of them, so no record of E018 is affected by the reader defect of D012 Log (40). Reports (`report.yaml`, experiment-report skill) in all 59 run directories of part 2 and cell 14, written by `runs/E018/artifacts/logs/m03-reports-p2.py`; the rows of Runs and Attempts by `m03-table-p2.py` in the same directory, both copies of the part 1b scripts. Idle gap, no effect on any run: the session's watcher for the end of chains A and B matched `cont .* done`, which the chain line `continuation A done` does not contain, so the end at 17:19:48Z went unnoticed until the integration owner asked at 20:05Z; nothing was started or changed in between, and the reporting began then (about 2 h 45 min later than possible).
