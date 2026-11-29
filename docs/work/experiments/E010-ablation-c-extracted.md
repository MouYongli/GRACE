---
id: E010
title: Ablation C on extracted graphs
created: 2026-11-23
---

# E010 · Ablation C on extracted graphs

## Question

With extracted graphs, which source of view content serves the answering LLM best, and how often do standing views serve a read at all? Serves RQ3 and RQ2. A low hit rate means maintenance conclusions rest on the controlled sequences alone.

## Design

Written on 2026-11-28 before the first formal run (worker session `w01-E010`, Issue #170). Config: `configs/experiments/E010-ablation-c-extracted.yaml`; driver: `uv run python -m grace.cli.ablation_c_extracted` (subcommands `read`, `system`, `score`, `compare`); LoCoMo scoring with `grace.cli.locomo_score`. Plan sections 4.2 (RQ3 premise), 5.4 and 7.3 (ablation C).

| Item | Value |
| --- | --- |
| Benchmarks and splits | (1) LoCoMo development histories (conv-26, conv-49; 308 end-of-history reads), read from the snapshot of the shared ingest run of the main configuration `E006-20261128T082608Z-21cb` (writer Qwen3-32B, session units). (2) Controlled sequences: the model-rendered development set of `T015-devmodel-20261125T192037Z` (inline benchmark config as E005), one sequence per family at density 10 (`*-rho10-L200-000`, primary schedule A20d1): 5 sequences, 338 reads, per-turn reading as `system` runs with the main configuration's writer. No held-out data |
| Systems | GRACE's main configuration with one component replaced: the view slot is a read-time content source (`src/grace/context/views/readtime.py`, registry name `read-time-views`). It presents the plan's query answers, from a resident-equivalent view hit or a temporary view, by one of three sources: **template** (template serialisation: the family's sentence pattern on a hit, `name = value` otherwise; no model call), **llm** (LLM rendering of the same rows: frozen `render-view` prompt, rendering check with the binding subject, template fallback), **rewrite** (LLM rewriting from raw text: new `rewrite-view` prompt; the model sees the view title and the raw text of the messages the rows cite, never the rows, and labels each sentence with its source messages; sources outside the given messages are dropped and counted, a chunk that keeps no sentence falls back to the template). Each with source annotation (state lines prefixed by their message IDs, main configuration) and without (`configs/assembly/no-state-citations.yaml`, `state_citations: false`; selection costs follow the shown lines). Reference: **raw**, the raw-text engine `configs/engines/full-history.yaml` (newest messages that fit). Further LoCoMo reference row: the main configuration's read run on the same snapshot (`E006-20261128T083248Z-24b4`, E006), scored here |
| Why read-time sources | Resident views maintained at write time with LLM rendering would change the write side, so each such arm would need its own 32B ingest (stages.py write-side rule). A resident view of a binding holds, at the read version, the rows of its bound query; the read-time source evaluates the same query at the same version and applies the same hit rule (`engine.Views.hit`: the plan's query text equals the binding's bound query, the binding reaches the instantiation threshold), so hits and content equal those of a resident store that is maintained exactly (read-time re-query). What the read-time arms do not measure is the staleness of cached rendered text; rendering is paid per read |
| Equal display budget | 1024 tokens (answering model's tokenizer), the primary level of E005 and the level of the E013 LoCoMo reference. Every arm uses the same evidence-driven assembly; only the state lines differ |
| Answering | The shared harness step (prompt `answer`), Qwen3-8B, thinking off, temperature 0, seed 0; planner, rendering and rewriting on the same Qwen3-8B server (plan 5.6); embeddings Qwen3-Embedding-0.6B. Shared servers of s00-super (8252, 8251, 8253) |
| Metrics | Answer accuracy (LoCoMo registered token F1, categories 1-4, invalid as 0; change-seq set match on the four state question types as E005, historical types descriptive). Correctness after rebuild: change-seq accuracy on `changed` questions (a read-time view is rebuilt at every read). Rendering-check failures (failed LLM sentences / checked; fallback units / units). Wrong citations (rewrite sources outside the given messages / sources named; answer citations of messages not in the working context / answer citations). Rendering cost (render calls, input and output tokens; ledger W, trigger `read`). View hit rate (plan 5.4: reads with a view hit shown in the context; reads served entirely by views) and, per presentation, why there was no hit: the nearest binding (its subject and predicate occur in the plan's query) and how its bound query differs (`variable_names` only, also `attribution`, or `other`). Share of reads with any presented state line in the context |
| Statistics (D002) | Micro means; 95% percentile intervals from a cluster bootstrap (10,000 resamples, seed 20261128) over LoCoMo conversations (2) and change-seq families (5), paired for differences; read-level intervals beside them as sensitivity (the cluster intervals are coarse with 2 and 5 clusters). Primary readout: llm-src − template-src. Secondary: rewrite-src against template-src and llm-src, each source with − without annotation, template-src − raw. Descriptive stratum: reads where either arm showed a presented state line (the only reads where the source can matter) |
| Runs | LoCoMo: six `read` runs (one per view arm) and one `system` run (raw), each scored by `locomo_score`, plus a score run of the E006 reference read. Change-seq: seven `system` runs, each scored by `score`. `compare` (not a run) writes `summary.json` per benchmark with the checksum of every input `run.json`. View runs also write `views/presentations.jsonl` |
| Noise | On LoCoMo the arms share one snapshot; rerun noise of a full read is about 0.003 F1 (E013). On the controlled sequences the 32B writer runs once per arm and output varies between runs at temperature 0 (server batching); reported as the agreement of the arms' change sets |
| Judging | None (no local judge yet; T035) |
| Frozen before the first run | Read-time view code, `rewrite-view` prompt and schema, arm configs, budget, population, scorer and this design |

## Acceptance

- [x] Every number traces to a run report: 23 formal runs (6 read, 8 system, 9 score; plus a score run of the E006 reference read), each with `report.yaml`; paired statistics in `runs/E010/artifacts/w01-E010/E010-summary/locomo-1024/summary.json` and `.../change-seq-1024/summary.json` (checksums of every input `run.json` inside).

## Runs

Reports are under `$PROJECT_ROOT/runs/E010/artifacts/w01-E010/E010/<run-id>/report.yaml` (addendum runs of 2026-11-29: `.../w02-E010/E010/<run-id>/report.yaml`); arm and benchmark in brackets. Qwen3-8B (8252), Qwen3-32B writer (8253) and Qwen3-Embedding-0.6B (8251) shared servers of s00-super. Code `d42c721` for the change-seq system runs and the LoCoMo template-src read; `91640c6` for the other LoCoMo runs (differs from `d42c721` only in `compare`, which no run executes); score runs at `91640c6`, except the score run of the E006 reference read (`4b40`), which ran at `d42c721`.

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| `E010-20261128T092533Z-8465` | 2026-11-28 | completed | `d42c721` | read, template-src, LoCoMo |
| `E010-20261128T092929Z-c38e` | 2026-11-28 | failed | `d42c721` (dirty) | read, template-nosrc, LoCoMo: started with uncommitted code, not formal |
| `E010-20261128T093207Z-c406` | 2026-11-28 | failed | `d42c721` (dirty) | read, llm-src, LoCoMo: started with uncommitted code, killed, not formal |
| `E010-20261128T093322Z-6b75` | 2026-11-28 | completed | `91640c6` | read, template-nosrc, LoCoMo |
| `E010-20261128T093601Z-3fea` | 2026-11-28 | completed | `91640c6` | read, llm-src, LoCoMo |
| `E010-20261128T093925Z-07cc` | 2026-11-28 | completed | `91640c6` | read, llm-nosrc, LoCoMo |
| `E010-20261128T094246Z-4c16` | 2026-11-28 | completed | `91640c6` | read, rewrite-src, LoCoMo |
| `E010-20261128T094548Z-5bb1` | 2026-11-28 | completed | `91640c6` | read, rewrite-nosrc, LoCoMo |
| `E010-20261128T094900Z-428b` | 2026-11-28 | completed | `91640c6` | system, raw, LoCoMo |
| `E010-20261128T092535Z-0b6e` | 2026-11-28 | completed | `d42c721` | system, template-src, change-seq |
| `E010-20261128T092535Z-c1cd` | 2026-11-28 | completed | `d42c721` | system, template-nosrc, change-seq |
| `E010-20261128T092535Z-404a` | 2026-11-28 | completed | `d42c721` | system, llm-src, change-seq |
| `E010-20261128T092535Z-841f` | 2026-11-28 | completed | `d42c721` | system, llm-nosrc, change-seq |
| `E010-20261128T092535Z-c5c9` | 2026-11-28 | completed | `d42c721` | system, rewrite-src, change-seq |
| `E010-20261128T092535Z-a1fa` | 2026-11-28 | completed | `d42c721` | system, rewrite-nosrc, change-seq |
| `E010-20261128T092535Z-c20e` | 2026-11-28 | completed | `d42c721` | system, raw, change-seq |
| `E010-20261128T093335Z-9a60` | 2026-11-28 | completed | `91640c6` | score of 8465 |
| `E010-20261128T095007Z-8e25` | 2026-11-28 | completed | `91640c6` | score of 6b75 |
| `E010-20261128T095008Z-a5dc` | 2026-11-28 | completed | `91640c6` | score of 3fea |
| `E010-20261128T095008Z-44ac` | 2026-11-28 | completed | `91640c6` | score of 07cc |
| `E010-20261128T095009Z-9af8` | 2026-11-28 | completed | `91640c6` | score of 4c16 |
| `E010-20261128T095010Z-07b9` | 2026-11-28 | completed | `91640c6` | score of 5bb1 |
| `E010-20261128T095010Z-f1e7` | 2026-11-28 | completed | `91640c6` | score of 428b |
| `E010-20261128T092540Z-4b40` | 2026-11-28 | completed | `d42c721` | score of the E006 reference read `E006-20261128T083248Z-24b4` (main configuration, code `bd232a9`) |
| `E010-20261128T094246Z-9309` | 2026-11-28 | completed | `91640c6` | score of 0b6e |
| `E010-20261128T094258Z-3a12` | 2026-11-28 | completed | `91640c6` | score of c1cd |
| `E010-20261128T094249Z-5c7b` | 2026-11-28 | completed | `91640c6` | score of 404a |
| `E010-20261128T094252Z-07d0` | 2026-11-28 | completed | `91640c6` | score of 841f |
| `E010-20261128T094301Z-34de` | 2026-11-28 | completed | `91640c6` | score of c5c9 |
| `E010-20261128T094255Z-0e19` | 2026-11-28 | completed | `91640c6` | score of a1fa |
| `E010-20261128T093336Z-eca0` | 2026-11-28 | completed | `91640c6` | score of c20e |
| `E010-20261128T111050Z-f0fe` | 2026-11-28 | completed | `b209e4c` | follow-up, hit rule modulo variable renaming: read, template-src, LoCoMo (reports under `w01-hitrule/artifacts/E010/`) |
| `E010-20261128T111052Z-8b84` | 2026-11-28 | completed | `b209e4c` | follow-up: read, main configuration (resident views, push_confirm), LoCoMo |
| `E010-20261128T111555Z-2ea5` | 2026-11-28 | completed | `b209e4c` | follow-up: score of f0fe |
| `E010-20261128T111556Z-9725` | 2026-11-28 | completed | `b209e4c` | follow-up: score of 8b84 |
| `E010-20261128T111658Z-ce33` | 2026-11-28 | completed | `b209e4c` | follow-up: rescoring of 8465 at the current scorer (identical per read to 9a60) |
| `E010-20261128T111659Z-4117` | 2026-11-28 | completed | `b209e4c` | follow-up: rescoring of the E006 reference read 24b4 (identical per read to 4b40) |
| `E010-20261129T190031Z-e4f7` | 2026-11-29 | completed | `264b821` | addendum v2: read, template-src, LoCoMo, view replay `1e53` |
| `E010-20261129T190033Z-3043` | 2026-11-29 | completed | `264b821` | addendum v2: read, template-nosrc, LoCoMo, `1e53` |
| `E010-20261129T190035Z-0425` | 2026-11-29 | completed | `264b821` | addendum v2: read, llm-src, LoCoMo, `1e53` |
| `E010-20261129T190143Z-fbfc` | 2026-11-29 | completed | `264b821` | addendum v2: read, llm-nosrc, LoCoMo, `1e53` |
| `E010-20261129T190145Z-35cd` | 2026-11-29 | completed | `264b821` | addendum v2: read, rewrite-src, LoCoMo, `1e53` |
| `E010-20261129T190147Z-32f5` | 2026-11-29 | completed | `264b821` | addendum v2: read, rewrite-nosrc, LoCoMo, `1e53` |
| `E010-20261129T190149Z-d336` | 2026-11-29 | completed | `264b821` | addendum, supplementary: read, template-src, LoCoMo, v1 ingest `21cb`, current code |
| `E010-20261129T190908Z-39f3` | 2026-11-29 | completed | `7a31044` | addendum, supplementary: read, llm-src, LoCoMo, v1 ingest `21cb`, current code |
| `E010-20261129T190429Z-466e` | 2026-11-29 | failed | `264b821` (dirty) | addendum: score of e4f7, started with an uncommitted doc edit, not formal; replaced by aff5 |
| `E010-20261129T190432Z-a89d` | 2026-11-29 | failed | `264b821` (dirty) | addendum: score of 3043, not formal (dirty); replaced by 3c76 |
| `E010-20261129T190433Z-2c6d` | 2026-11-29 | failed | `264b821` (dirty) | addendum: score of d336, not formal (dirty); replaced by c706 |
| `E010-20261129T190434Z-efc2` | 2026-11-29 | failed | `264b821` (dirty) | addendum: score of the E009 reference read 58b6, not formal (dirty); replaced by 3fb0 |
| `E010-20261129T190444Z-aff5` | 2026-11-29 | completed | `7a31044` | addendum: score of e4f7 |
| `E010-20261129T190445Z-3c76` | 2026-11-29 | completed | `7a31044` | addendum: score of 3043 |
| `E010-20261129T190802Z-9dbd` | 2026-11-29 | completed | `7a31044` | addendum: score of 0425 |
| `E010-20261129T190803Z-0bda` | 2026-11-29 | completed | `7a31044` | addendum: score of fbfc |
| `E010-20261129T190804Z-14a3` | 2026-11-29 | completed | `7a31044` | addendum: score of 35cd |
| `E010-20261129T190805Z-9977` | 2026-11-29 | completed | `7a31044` | addendum: score of 32f5 |
| `E010-20261129T190447Z-3fb0` | 2026-11-29 | completed | `7a31044` | addendum: score of the E009 reference read `E009-20261129T063957Z-58b6` (main configuration on `1e53`, code `655059b`) |
| `E010-20261129T190446Z-c706` | 2026-11-29 | completed | `7a31044` | addendum: score of d336 |
| `E010-20261129T191210Z-26f0` | 2026-11-29 | completed | `7a31044` | addendum: score of 39f3 |
| `E010-20261129T192900Z-11d6` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: system, template-src, change-seq |
| `E010-20261129T192901Z-e800` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: system, template-nosrc, change-seq |
| `E010-20261129T192902Z-b411` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: system, llm-src, change-seq |
| `E010-20261129T192903Z-b2de` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: system, llm-nosrc, change-seq |
| `E010-20261129T192904Z-e7b3` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: system, rewrite-src, change-seq |
| `E010-20261129T192905Z-497e` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: system, rewrite-nosrc, change-seq |
| `E010-20261129T192906Z-9407` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: system, raw, change-seq |
| `E010-20261129T194111Z-0690` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: score of 11d6 |
| `E010-20261129T194113Z-d9bb` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: score of e800 |
| `E010-20261129T194116Z-48e5` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: score of b411 |
| `E010-20261129T194118Z-d778` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: score of b2de |
| `E010-20261129T194120Z-d1fe` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: score of e7b3 |
| `E010-20261129T194122Z-908c` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: score of 497e |
| `E010-20261129T194125Z-4f05` | 2026-11-29 | completed | `af64e0e` | addendum v2-changeseq: score of 9407 |

## Results

**Superseded on LoCoMo by the addendum of 2026-11-29** (fixed view vocabulary, alpha-equivalent hit rule, final-writer ingest; section "Addendum 2026-11-29" below). The LoCoMo numbers in this section are kept as measured on `21cb` at `d42c721`/`91640c6`; the change-seq numbers are superseded by the change-seq addendum of 2026-11-29 (section "Addendum 2026-11-29: change-seq" below) and kept as measured at `d42c721`.

From completed runs only; budget 1024; numbers from the score runs' `metrics.json` and the two `summary.json` files. Intervals: 95% percentile bootstrap, 10,000 resamples, seed 20261128. With two LoCoMo conversations the conversation-cluster interval is degenerate, so the read-level interval is the one to read; on change-seq the family-cluster interval (5 families) is primary.

**Answer accuracy.** No invalid outputs except 1 (LoCoMo llm-src) and 0 elsewhere.

| Arm | LoCoMo F1 (308 reads) [read CI] | change-seq set match (262 reads) [family CI] | change-seq `changed` (60) | change-seq historical (76, descriptive) |
| --- | --- | --- | --- | --- |
| template-src | 0.338 [0.294, 0.383] | 0.584 [0.525, 0.630] | 0.417 | 0.724 |
| template-nosrc | 0.348 [0.304, 0.392] | 0.576 [0.523, 0.621] | 0.367 | 0.684 |
| llm-src | 0.335 [0.291, 0.380] | 0.595 [0.531, 0.640] | 0.450 | 0.618 |
| llm-nosrc | 0.344 [0.300, 0.389] | 0.573 [0.510, 0.626] | 0.383 | 0.671 |
| rewrite-src | 0.349 [0.305, 0.394] | 0.603 [0.527, 0.664] | 0.467 | 0.724 |
| rewrite-nosrc | 0.356 [0.311, 0.401] | 0.595 [0.533, 0.641] | 0.433 | 0.697 |
| raw (newest messages; LoCoMo: see note) | 0.014 [0.006, 0.025] | 0.603 [0.577, 0.629] | 0.450 | 0.211 |
| main configuration (E006 read, reference) | 0.342 [0.298, 0.387] | n/a | n/a | n/a |

**Paired differences** (a − b; discordant reads a only / b only):

| Pair | LoCoMo, read CI | change-seq, family CI | change-seq, read CI |
| --- | --- | --- | --- |
| llm-src − template-src (primary) | −0.004 [−0.020, +0.012], 17 / 12 | +0.011 [−0.007, +0.028], 8 / 5 | [−0.015, +0.038] |
| rewrite-src − template-src | +0.011 [−0.005, +0.026], 25 / 11 | +0.019 [−0.004, +0.049], 14 / 9 | [−0.015, +0.053] |
| rewrite-src − llm-src | +0.014 [−0.005, +0.034], 24 / 18 | +0.008 [−0.024, +0.038], 10 / 8 | [−0.023, +0.038] |
| template-src − template-nosrc | −0.009 [−0.021, +0.001], 10 / 14 | +0.008 [0.000, +0.015], 6 / 4 | [−0.015, +0.031] |
| llm-src − llm-nosrc | −0.009 [−0.019, −0.000], 7 / 12 | +0.023 [−0.019, +0.061], 11 / 5 | [−0.008, +0.053] |
| rewrite-src − rewrite-nosrc | −0.006 [−0.019, +0.005], 11 / 10 | +0.008 [−0.012, +0.027], 7 / 5 | [−0.019, +0.034] |
| template-src − raw | not a result on LoCoMo (see note); +0.324 [+0.279, +0.369], 156 / 7 | −0.019 [−0.082, +0.030], 23 / 28 | [−0.073, +0.034] |

**Note on the LoCoMo raw arm (diagnosis of 2026-11-28, requested by s00-super).** The 0.014 F1 is a real effect of how the arm is defined, not a defect. Run files of `E010-20261128T094900Z-428b`: every read is at the end of the history (versions 419 and 509), and each context is the newest messages that fit 1,024 tokens (about 1,006 tokens; for conv-26, D18:23 to D19:15 out of 419 messages). All gold evidence messages are inside that window for only 5 of the 302 reads that have evidence. On those 5 reads the arm answers 4 and scores F1 0.257. On the other 297 it answers `unknown` 269 times and scores F1 0.008. Outputs are 274 `unknown`, 34 `answer` and 0 invalid, so parsing and the answer prompt behave correctly. The arm is the E005 reference, a recency window (`full-history.yaml` truncated to the budget, newest first). It is neither raw-text retrieval (rrf, 0.347) nor the unbounded full history (0.359). At end-of-history reading it holds almost no evidence. template-src − raw on LoCoMo therefore measures recency against retrieval plus graph, not views against raw text, and is not stated as a result of E010. On the controlled sequences the window is informative, because reads are interleaved and recent: raw 0.603. The E014 near-zero rows for last-k are plausibly the same recency effect; the summary-rewrite and slot-table rows were not diagnosed here.

The content source can only matter on reads whose context holds a presented state line: 77 to 82 of 308 LoCoMo reads and 198 to 202 of 338 change-seq reads. Within that stratum (descriptive) LoCoMo llm-src − template-src is −0.016 (80 reads) and rewrite-src − template-src +0.044 (81); change-seq +0.011 (175) and +0.023 (176).

**View hit rate: 0 on both benchmarks, in every arm** (0 of 308 LoCoMo reads, 0 of 338 change-seq reads; hence also 0 reads served entirely by views). Why (presentations of the template-src runs; the other arms agree within a few reads): the hit rule compares the plan's query text with the binding's bound query text. On change-seq 304 of 337 presentations were view-eligible; 209 of them had a binding whose bound query differs from the plan's query **only in variable names** (e.g. the planner's `SELECT ?q ?v WHERE { (users_apartment_viewing_A, ?q, ?v) [user, request] }` against the `constraints` binding's `SELECT ?constraint ?value ...`; families pending 63, list 49, constraints 44, count 35, current 18), 4 also in attribution constraints, 86 in more (an `AS ?c` alias, a missing exclusivity filter, a different subject), 5 had no near binding. With variable names ignored, 183 of 338 change-seq reads (54%) would have been hits. On LoCoMo 245 of 249 presentations were eligible: 54 differ only in variable names, 33 also in the attribution (the planner names the speaker, `[Caroline, inform]`, where the families use `[_, inform]`), 101 in more (typically subject and object swapped, `(LGBTQ_support_group, visited, ?t)` against `(Caroline, visited, ?value)`), 57 had no near binding; 54 reads (18%) would hit with variable names ignored, 84 (27%) with attribution ignored too. 169 of 249 LoCoMo presentations and 138 of 337 change-seq presentations had empty results.

**Rendering check, wrong citations, cost** (`views/presentations.jsonl`, `calls.jsonl`):

| Arm | Benchmark | Check: failed / checked LLM sentences | Fallback units / units | Rewrite sources outside the given messages | Answer citations outside the context | Render calls (invalid output) | Render input / output tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| llm-src | LoCoMo | 12 / 376 (0.032) | 120 / 561 (0.214) | n/a | 1 / 555 | 94 (6) | 46,505 / 16,891 |
| llm-nosrc | LoCoMo | 15 / 345 (0.043) | 143 / 538 (0.266) | n/a | 8 / 542 | 95 (7) | 46,348 / 16,331 |
| rewrite-src | LoCoMo | n/a | 78 / 512 (0.152) | 1 / 436 | 3 / 534 | 91 (7) | 65,170 / 14,230 |
| rewrite-nosrc | LoCoMo | n/a | 46 / 505 (0.091) | 5 / 478 | 1 / 530 | 92 (5) | 65,207 / 13,979 |
| llm-src | change-seq | 36 / 356 (0.101) | 36 / 376 (0.096) | n/a | 0 / 493 | 201 (0) | 84,907 / 14,070 |
| llm-nosrc | change-seq | 32 / 344 (0.093) | 32 / 362 (0.088) | n/a | 0 / 667 | 203 (0) | 85,264 / 13,587 |
| rewrite-src | change-seq | n/a | 7 / 360 (0.019) | 1 / 728 | 0 / 474 | 202 (1) | 96,916 / 17,798 |
| rewrite-nosrc | change-seq | n/a | 9 / 359 (0.025) | 1 / 716 | 0 / 543 | 200 (1) | 95,848 / 17,207 |

Template arms make no render call. On LoCoMo most fallbacks come from render calls whose output the schema rejected (6 to 7 of about 94 calls, each failing a whole chunk of up to 16 rows), not from the sentence check. The rewrite arms stated every value of 166 of 512 (LoCoMo) and 267 of 360 (change-seq) rendered units somewhere in their sentences (descriptive). Template, llm and rewrite contexts use the budget alike (LoCoMo mean 1,000 to 1,002 tokens; change-seq 668 to 692).

**Writer noise on change-seq.** Against template-src, 92% to 95% of the committed change sets of the other view arms are identical (1,000 per run).

## Conclusion

This conclusion is superseded by the two addenda of 2026-11-29 (below); on change-seq, LLM rendering is better than rewriting, the template is nominally better than rewriting (the interval includes zero), and views and the raw window do not differ measurably. LoCoMo: on the fixed engine and the final-writer ingest, LLM rendering is worse than the template on LoCoMo. The view hit rate is 54 of 308 reads (template-src), not 0. Most of that rise comes from the hit-rule change (alpha-equivalence, `b209e4c`, user decision 2026-11-28), not from the new engine or input. The v1 rate of 0 was measured under the exact-text rule. The alpha rule alone gives 47 hit reads on `21cb` (`f0fe`), the view-vocabulary fix adds 2 (49, `d336`), and the final-writer replay gives 54 (decomposition under "Code change or input change" in the addendum).

As measured on development data at budget 1024, with extracted graphs and the main configuration's planner, the view content source made no measurable difference to the answering LLM. On LoCoMo, LLM rendering − template was −0.004 F1 [−0.020, +0.012], and on the controlled sequences +0.011 [−0.007, +0.028]. LLM rewriting from raw text was nominally best on both benchmarks (+0.011 and +0.019 against the template), but every interval includes zero. Source annotation did not help either: removing the message IDs from the state lines changed accuracy by less than one point in each source, with signs that differ between benchmarks. The LLM sources cost about 0.3 render calls per LoCoMo read (about 205 tokens per read for llm, 260 for rewrite) and 0.6 per change-seq read (about 290 and 340 tokens), against none for the template. This is consistent with E005's conclusion on gold graphs: template serialisation is not worse.

Why the source barely matters here: standing views never served a read (hit rate 0 on both benchmarks), and the state lines that the sources rewrite are ad hoc query answers. They reach the context on only a quarter (LoCoMo) to three fifths (change-seq) of the reads, and about half of the presented queries return no rows. On the controlled sequences the extracted-graph views no longer beat the raw-text window (template − raw −0.019 [−0.082, +0.030]; E005 on gold graphs: +0.289). On LoCoMo the raw arm is a recency window that holds the gold evidence for only 5 of 302 reads at end of history (note under Results), so template-src − raw is not a comparison of views with raw text and is not stated as a result.

The zero hit rate is largely an artefact of the hit rule, not a lack of views. On the controlled sequences, for 54% of reads the planner wrote a family's query with other variable names. A hit test modulo variable renaming would have matched them. On LoCoMo the corresponding figure is 18%, or 27% when the speaker in the attribution is also ignored. On this evidence the maintenance conclusions cannot yet rest on natural data. The hit rule is a design decision outside E010 and is listed under open items. Limits: one seed, one budget, development data; 5 of 25 controlled sequences; writer output differs between the change-seq arms in 5 to 8% of change sets; no judge; LoCoMo has only two conversations.

## Addendum 2026-11-29: rerun on the fixed engine

Approved by the user on 2026-11-29 before decision D009 (worker session `w02-E010`, branch `task/E010-fixed-engine`, Issue #170). PR #195 fixed the view store (it bound with the seed vocabulary instead of the writer's, so writer-added exclusive predicates got list/count views; vocabulary changes now invalidate per predicate), and the alpha-equivalent hit rule (`b209e4c`) had landed after E010. The v1 runs used the old view code and the pre-final-writer ingest `21cb`.

**Design.** Config `configs/experiments/E010-ablation-c-extracted-v2.yaml` (committed at `264b821` before the runs): v1 with only the LoCoMo input changed. Arms, budget 1024, seed 0, prompts, answering model (Qwen3-8B, 8252), embeddings (8251), scorer and comparison are those of v1. LoCoMo input: the view replay `E009-20261129T063359Z-1e53` (code `ca46551`) of the final-writer shared ingest `E007-20261128T174115Z-1b02` (Qwen3-32B, session units, prompt `44bf11d6`). The read-time sources bind at read time with the vocabulary in force, so they depend on the code, not on the replayed `views/`. Reference row: the E009 main-configuration read on the same replay, `E009-20261129T063957Z-58b6` (resident views, code `655059b`). No writer call was made.

**Deviations from v1.** (1) The change-seq target was not rerun here; it was rerun afterwards (section "Addendum 2026-11-29: change-seq"). Each change-seq arm is a `system` run with per-turn reading, which needs the Qwen3-32B writer for every arm (no ingest snapshot exists for per-turn reading, so `replay_views` does not apply). The addendum assignment excluded writer calls. The v1 change-seq results stand as measured on the old engine and are not evidence for the fixed engine. (2) The LoCoMo raw arm was not rerun. It reads no snapshot and no view code (`full-history.yaml`), so the v1 run `428b` (score `f1e7`) is reused in the v2 comparison. It is still not a result (note under Results). (3) Two supplementary read runs on the v1 ingest `21cb` with current code (template-src `d336`, llm-src `39f3`) separate the code change from the input change. (4) Four score runs failed as not formal: they started while a documentation edit was uncommitted. They were rerun at `7a31044`, which differs from `264b821` only in this file.

**Evidence.** Reports are under `$PROJECT_ROOT/runs/E010/artifacts/w02-E010/E010/<run-id>/report.yaml`. The paired statistics are in `.../w02-E010/E010-summary/locomo-1024-v2/summary.json`. The supplementary comparisons are in `.../E010-summary/locomo-1024-21cb-current-code/` and `.../locomo-1024-21cb-current-code-pair/`. Intervals are read-level (95% percentile, 10,000 resamples, seed 20261128), as in v1.

**Answer accuracy, LoCoMo dev (308 reads), F1 [read CI]; invalid outputs in brackets.**

| Arm | v1 (`21cb`, old code) | v2 (`1e53`, current code) | Score run (v2) |
| --- | --- | --- | --- |
| template-src | 0.338 [0.294, 0.383] | 0.343 [0.298, 0.387] (1) | `aff5` |
| template-nosrc | 0.348 [0.304, 0.392] | 0.340 [0.296, 0.384] (0) | `3c76` |
| llm-src | 0.335 [0.291, 0.380] | 0.324 [0.281, 0.368] (2) | `9dbd` |
| llm-nosrc | 0.344 [0.300, 0.389] | 0.330 [0.286, 0.374] (0) | `0bda` |
| rewrite-src | 0.349 [0.305, 0.394] | 0.354 [0.310, 0.399] (0) | `14a3` |
| rewrite-nosrc | 0.356 [0.311, 0.401] | 0.357 [0.313, 0.402] (3) | `9977` |
| main configuration (reference) | 0.342 (E006 `24b4`) | 0.339 [0.296, 0.383] (1) (E009 `58b6`) | `3fb0` |

**Paired differences, old against new** (a − b, read CI; discordant reads a only / b only):

| Pair | v1 LoCoMo | v2 LoCoMo | Stratum with state lines, v2 (reads) |
| --- | --- | --- | --- |
| llm-src − template-src (primary) | −0.004 [−0.020, +0.012], 17 / 12 | **−0.018 [−0.033, −0.006]**, 7 / 15 | −0.055 (101) |
| rewrite-src − template-src | +0.011 [−0.005, +0.026], 25 / 11 | +0.012 [−0.007, +0.031], 29 / 14 | +0.035 (103) |
| rewrite-src − llm-src | +0.014 [−0.005, +0.034], 24 / 18 | **+0.030 [+0.015, +0.046]**, 33 / 8 | +0.089 (104) |
| template-src − template-nosrc | −0.009 [−0.021, +0.001], 10 / 14 | +0.003 [−0.007, +0.014], 12 / 9 | +0.007 (102) |
| llm-src − llm-nosrc | −0.009 [−0.019, −0.000], 7 / 12 | −0.006 [−0.017, +0.004], 8 / 12 | −0.015 (104) |
| rewrite-src − rewrite-nosrc | −0.006 [−0.019, +0.005], 11 / 10 | −0.003 [−0.012, +0.005], 14 / 13 | −0.010 (102) |

**View hit rate, LoCoMo.** v1: 0 of 308 reads in every arm, under the exact-text hit rule. v2: 53 to 55 of 308 reads (17% to 18%) across the view arms; template-src 54 (17.5%). Most of the rise is the hit-rule change (alpha-equivalence, `b209e4c`), not the fix or the input. For template-src: the alpha rule alone gives 47 on `21cb` (`f0fe`); with the view-vocabulary fix it is 49 (`d336`); on the final-writer replay it is 54 (decomposition under "Code change or input change" below). The main configuration with resident views had 53. No read was served entirely by views. Hit presentations in template-src: 56 (`list` 53, `count` 2, `current` 1). Of the 242 view-eligible presentations, 186 had no hit: 36 had a near binding that differs also in attribution, 92 differed in more, and 58 had no near binding. Reads with a presented state line: 97 to 101 per arm (v1: 77 to 82). Empty query results: 144 to 152 of about 248 presentations.

**Rendering check, wrong citations, cost, v2 LoCoMo** (`views/presentations.jsonl`, `calls.jsonl`):

| Arm | Check: failed / checked LLM sentences | Fallback units / units | Rewrite sources outside the given messages | Answer citations outside the context | Render calls (invalid output) | Render input / output tokens |
| --- | --- | --- | --- | --- | --- | --- |
| llm-src | 30 / 563 (0.053) | 713 / 1,549 (0.460) | n/a | 2 / 491 | 167 (25) | 97,650 / 40,556 |
| llm-nosrc | 74 / 669 (0.111) | 1,270 / 2,455 (0.517) | n/a | 2 / 505 | 224 (45) | 141,308 / 62,898 |
| rewrite-src | n/a | 138 / 1,519 (0.091) | 9 / 993 | 2 / 462 | 166 (12) | 137,342 / 29,209 |
| rewrite-nosrc | n/a | 185 / 1,546 (0.120) | 8 / 948 | 1 / 458 | 164 (15) | 138,737 / 29,513 |

The units presented per arm roughly tripled against v1 (llm-src 561 → 1,549; template-nosrc and llm-nosrc present about 2,450). The final-writer graph returns more rows per query, and list-view hits present whole lists.

**Code change or input change.** On the v1 ingest `21cb` with current code, template-src scores 0.348 with 49 hit reads. Against v1 `8465` that is +0.010 [+0.004, +0.018], 15 / 5. Against the hit-rule follow-up `f0fe` (alpha rule only, 47 hit reads) it is +0.004 [+0.001, +0.010], 6 / 2. On the same ingest, llm-src − template-src is 0.000 [−0.012, +0.013], 7 / 12, with 121 / 559 fallback units and 7 invalid of 97 render calls, close to v1. The view-vocabulary fix itself adds 2 hit reads on LoCoMo and no `current` view (hits stay `list`). The larger deficit of LLM rendering in v2 comes with the final-writer input: three times the rendered units, 15% of render calls rejected by the schema (v1: 6%), and 46% of units falling back to the template.

**Addendum conclusion.** On the fixed engine with the final-writer ingest, on LoCoMo dev at budget 1024: LLM rendering − template is −0.018 F1 [−0.033, −0.006]. This has the same sign as v1, but the interval now excludes zero, so the template is better. LLM rewriting from raw text is still nominally best (+0.012 [−0.007, +0.031] against the template) and is now clearly better than LLM rendering (+0.030 [+0.015, +0.046]). Source annotation still makes no measurable difference in any source. Standing views now serve 17% to 18% of reads, almost all through list views. The v1 rate of 0 was measured under the exact-text rule, and most of the rise is the alpha hit rule (47 on `21cb`); the vocabulary fix adds 2 and the final-writer input 5. The change in the primary contrast is explained by the input, not the code: on the old ingest with current code it is 0.000. The change-seq evidence for the fixed engine is in the next section. Limits: one seed, one budget, development data, two LoCoMo conversations, no judge.

## Addendum 2026-11-29: change-seq

Approved by the integration owner s01-integration on 2026-11-29, within the user's approval to re-read E010 before D009 (worker session `w02-E010`, branch `task/E010-changeseq-fixed`). The seven change-seq arms were rerun on the current code.

**Design.** Config `configs/experiments/E010-ablation-c-extracted-v2-changeseq.yaml` (committed at `af64e0e` before the runs). Its change-seq target is v1's: 5 sequences at rho10, schedule A20d1, 338 reads, the same population and set-match scorer. Arms, budget 1024, seed 0, prompts of the read side and the comparison are those of v1. Each arm is a `system` run with per-turn reading. Writer: Qwen3-32B on the shared 8253. Planner, rendering and answering: Qwen3-8B on 8252. Embeddings on 8251. Only the code differs from v1 (`d42c721` → `af64e0e`), and the differences go beyond the view fix:
- the view vocabulary follows the writer and invalidates per predicate (PR #195);
- the alpha-equivalent hit rule (`b209e4c`);
- the final writer round, which changes the writer prompt `extract-claims` and the updater (E007).

So the contrasts below compare the arms on the current engine; they do not isolate the view fix. Writer output differs between arms: against template-src, 91% to 96% of change sets have identical `entries` (1,000 per run; v1: 92% to 95%). Compared as whole records, including `vocabulary_version`, 84% to 96% are identical. Reports are under `$PROJECT_ROOT/runs/E010/artifacts/w02-E010/E010/<run-id>/report.yaml`. The paired statistics are in `.../w02-E010/E010-summary/change-seq-1024-v2/summary.json`. Intervals are family-cluster (5 families, primary) as in v1, with read-level intervals beside them.

**Answer accuracy, change-seq dev** (set match on 262 state reads [family CI]; `changed` 60 reads; historical 76 reads, descriptive):

| Arm | v1 set match | v2 set match | v1 / v2 `changed` | v1 / v2 historical | Score run (v2) |
| --- | --- | --- | --- | --- | --- |
| template-src | 0.584 [0.525, 0.630] | 0.626 [0.575, 0.664] | 0.417 / 0.467 | 0.724 / 0.711 | `0690` |
| template-nosrc | 0.576 [0.523, 0.621] | 0.622 [0.569, 0.667] | 0.367 / 0.483 | 0.684 / 0.645 | `d9bb` |
| llm-src | 0.595 [0.531, 0.640] | 0.649 [0.604, 0.685] | 0.450 / 0.517 | 0.618 / 0.592 | `48e5` |
| llm-nosrc | 0.573 [0.510, 0.626] | 0.641 [0.594, 0.673] | 0.383 / 0.450 | 0.671 / 0.632 | `d778` |
| rewrite-src | 0.603 [0.527, 0.664] | 0.592 [0.515, 0.658] | 0.467 / 0.450 | 0.724 / 0.658 | `d1fe` |
| rewrite-nosrc | 0.595 [0.533, 0.641] | 0.580 [0.525, 0.622] | 0.433 / 0.417 | 0.697 / 0.671 | `908c` |
| raw (newest messages) | 0.603 [0.577, 0.629] | 0.599 [0.570, 0.629] | 0.450 / 0.450 | 0.211 / 0.211 | `4f05` |

The raw arm makes no writer or view call. Its 0.603 → 0.599 is one read and shows the rerun noise of the answering model.

**Paired differences, old against new** (a − b; family CI, discordant reads a only / b only; read CI):

| Pair | v1 | v2 | v2 read CI |
| --- | --- | --- | --- |
| llm-src − template-src (primary) | +0.011 [−0.007, +0.028], 8 / 5 | +0.023 [0.000, +0.043], 10 / 4 | [−0.004, +0.050] |
| rewrite-src − template-src | +0.019 [−0.004, +0.049], 14 / 9 | **−0.034 [−0.073, +0.004]**, 7 / 16 | [−0.069, 0.000] |
| rewrite-src − llm-src | +0.008 [−0.024, +0.038], 10 / 8 | **−0.057 [−0.108, −0.008]**, 8 / 23 | [−0.099, −0.019] |
| template-src − template-nosrc | +0.008 [0.000, +0.015], 6 / 4 | +0.004 [−0.031, +0.034], 10 / 9 | [−0.027, +0.038] |
| llm-src − llm-nosrc | +0.023 [−0.019, +0.061], 11 / 5 | +0.008 [−0.015, +0.027], 5 / 3 | [−0.011, +0.031] |
| rewrite-src − rewrite-nosrc | +0.008 [−0.012, +0.027], 7 / 5 | +0.011 [−0.012, +0.034], 11 / 8 | [−0.023, +0.042] |
| template-src − raw (views vs raw window) | −0.019 [−0.082, +0.030], 23 / 28 | +0.027 [−0.039, +0.086], 35 / 28 | [−0.034, +0.088] |

E005 on gold graphs gave +0.289 for views against the raw window. On extracted graphs the difference is +0.027 on the current engine (v1: −0.019); both intervals include zero.

**View hit rate, change-seq, under the alpha hit rule:** template-src 164 of 338 reads (48.5%), across arms 158 to 166. v1, under the exact-text rule, had 0. The offline replay of v1's presentations had estimated 183 (54%) as an upper bound. No read was served entirely by views. Hit presentations in template-src: 166 of 337 (`list` 42, `constraints` 43, `count` 35, `current` 27, `pending` 19; v1 replay: `current` 18). Of the 136 view-eligible presentations without a hit, 82 had a near binding that differs in more than variable names or attribution, and 54 had no near binding. Reads with a presented state line: 208 to 218 per arm (v1: 198 to 202).

**Rendering check, wrong citations, cost, v2 change-seq:**

| Arm | Check: failed / checked LLM sentences | Fallback units / units | Rewrite sources outside the given messages | Answer citations outside the context | Render calls (invalid output) | Render input / output tokens |
| --- | --- | --- | --- | --- | --- | --- |
| llm-src | 17 / 318 (0.053) | 17 / 326 (0.052) | n/a | 0 / 469 | 217 (0) | 89,929 / 13,062 |
| llm-nosrc | 21 / 310 (0.068) | 21 / 317 (0.066) | n/a | 0 / 688 | 212 (0) | 88,016 / 12,880 |
| rewrite-src | n/a | 15 / 324 (0.046) | 1 / 507 | 0 / 468 | 219 (7) | 95,218 / 12,540 |
| rewrite-nosrc | n/a | 13 / 333 (0.039) | 1 / 549 | 0 / 557 | 214 (7) | 94,826 / 13,458 |

**Change of direction for the rewrite source, and its likely cause.** Against the template, rewrite-src went from +0.019 in v1 to −0.034 in v2, and against LLM rendering from +0.008 to −0.057 (interval excludes zero). The template and LLM-rendering arms gained 0.04 to 0.07 from v1 to v2, while the rewrite arms stayed level (0.603 → 0.592, 0.595 → 0.580). The deficit sits on the reads where the template arm had a view hit. There rewrite-src − template-src is −0.043 (164 reads) and −0.020 on the other 98; rewrite-src − llm-src is −0.079 on hit reads (−13 / 164) and −0.020 elsewhere. llm-src − template-src is +0.037 on hit reads and 0.000 elsewhere. By question type the deficit is in `uniform` (−0.057, 140 reads) and `changed` (−0.017, 60); abstention and presupposition are level. A likely cause: on a hit, the template and LLM sources state the view's rows with the family's sentence pattern. The rewrite source paraphrases the raw messages and states every value in only 231 of 324 units (71%; v1: 267 of 360, 74%). With hits now on about half the reads, the row-based sources gain and the rewrite source does not. The supporting evidence is the stratification only; no run isolates the hit rule on change-seq. Writer differences between arms (4% to 9% of change sets by `entries`, 4% to 16% as whole records) add noise of about the same size as the contrasts.

**Addendum conclusion (change-seq).** On the current engine (fixed view vocabulary, alpha hit rule, final writer), at budget 1024 on 5 development sequences:
- LLM rendering is better than LLM rewriting from raw text: llm-src − rewrite-src is +0.057 [+0.008, +0.108]. The template is nominally better than rewriting: template-src − rewrite-src is +0.034 [−0.004, +0.073], and the interval includes zero.
- LLM rendering against the template is +0.023 [0.000, +0.043]. This is the same sign as v1 and at the edge of the interval.
- Source annotation makes no measurable difference.
- Views against the raw window is +0.027 [−0.039, +0.086], far from E005's +0.289 on gold graphs.
- Standing views serve 48% of reads under the alpha rule.

This reverses the LoCoMo ordering of the rewrite source, which was nominally best on LoCoMo v2 (+0.012 against the template). The two benchmarks disagree on rewriting, so no single content source is supported for both. Limits: one seed, one budget, 5 of 25 sequences, development data, writer output differs between arms, no judge.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-28: worker session `w01-E010` (Issue #170) on `task/E010-ablation-c-extracted` from `bc8fdc5`. Design and config written before the first formal run; smoke read run on conv-26 (llm-src, dirty code, not formal) showed 0 view hits in 124 presentations, 86 of them with a near binding.
- 2026-11-28: formal runs at `d42c721`/`91640c6`: 6 LoCoMo read runs and 1 LoCoMo system run (raw), 7 change-seq system runs, 9 score runs and a score run of the E006 reference read, all completed, each with a report; two LoCoMo read runs (`c38e`, `c406`) failed as not formal (started with uncommitted code by mistake) and were rerun. Comparisons in `E010-summary/locomo-1024` and `E010-summary/change-seq-1024`. Result: no measurable difference between the content sources or with and without source annotation; view hit rate 0 on both benchmarks, mainly because the hit rule compares query text (54% of change-seq reads would hit modulo variable names). No judge run; shared servers not touched.
- 2026-11-28: after the runs, the read count in a comment of the E010 config corrected from 334 to 338 (5 sequences: 69, 71, 65, 66, 67 reads); nothing else in the config changed.
- 2026-11-28: diagnosis of the LoCoMo raw arm (F1 0.014), requested by s00-super: a real effect of the recency window at end-of-history reading (all gold evidence in the window for 5 of 302 reads; no parsing or prompt defect). The LoCoMo template-src − raw comparison is marked as not a result.
- 2026-11-28: recorded done with a remark by the integration owner (s00-super): PR #177 merged. Remark: budget 1,024 only and 5 of 25 controlled sequences; the view hit rule (exact query text) is an open design question put to the user; the LoCoMo raw-window arm is a recency window and not a comparator.
- 2026-11-28: user decision on the view hit rule: a plan query hits a view when it equals the bound query modulo consistent variable renaming (alpha-equivalence); speaker, constants and structure must match. Implemented on `task/view-hit-rule`.
- 2026-11-28: follow-up of the open hit-rule item (user decision 2026-11-28; worker session `w01-hitrule`, branch `task/view-hit-rule`): a plan's query now hits a view when it equals the bound query modulo a consistent, bijective renaming of variables (`src/grace/context/views/hitrule.py`, used by the resident store, the template-serialisation variant and the read-time sources). Read runs on the same ingest snapshot at `b209e4c` (reports under `$PROJECT_ROOT/runs/E010/artifacts/w01-hitrule/artifacts/E010/`): LoCoMo template-src view hit rate 0 -> 47 of 308 reads (15%; `list` 44, `count` 2, `current` 1), F1 0.338 -> 0.344 (paired +0.006, read CI [-0.001, +0.013], 14 better / 6 worse; on the 47 hit reads 0.342 -> 0.391); main configuration (resident views) 0 -> 49 of 308 reads, F1 0.342 -> 0.346 (paired +0.003 [-0.006, +0.014], 9 / 9), no read served entirely by views. Staleness on hits: of the 49 resident hits, 1 view was answer-stale and rebuilt at the read, 48 carried no stale mark; on all 47 reads that hit in both runs the resident view's state lines equal, as a set, the read-time lines from executing the plan's query at the read version (no stale view served). Before-runs are E010 `8465` and the E006 reference read `24b4`; rerun noise is about 0.003 F1 (E013). The change-seq template-src system run was not repeated: it needs a Qwen3-32B rewrite per run (156 extraction calls, about 670k tokens, about 15 min in E010); an offline replay of E010's presentations with the new rule gives 209 hit presentations on 183 of 338 change-seq reads (54%) and 54 LoCoMo reads, matching the variable-names class counted above (an upper bound: the replay does not recheck the instantiation threshold, and in the LoCoMo rerun 50 reads had a hit presentation and 47 a hit line in the context, the trace's count; 21 of about 245 plan queries differ from E010's run, as the planner's output varies slightly between runs).
- 2026-11-29: result check correction: score run `4b40` ran at `d42c721` (its run.json), not `91640c6` as listed; LoCoMo rewrite-src − rewrite-nosrc is −0.006 (summary −0.00647), not −0.007. Runs table, Runs note and paired table corrected; no other number changed.
- 2026-11-29: addendum before D009 (user approval 2026-11-29; worker session `w02-E010`, branch `task/E010-fixed-engine`): v2 config committed at `264b821`; six LoCoMo read runs on the view replay `1e53` of the final-writer ingest, two supplementary reads on `21cb` with current code, nine score runs (four further score runs failed as not formal, dirty tree, rerun). LoCoMo view hit rate (template-src) 0 under the exact-text rule -> 47 with the alpha rule alone on `21cb` (`f0fe`) -> 49 with the vocabulary fix (`d336`) -> 54 of 308 on the final-writer replay, so mostly the hit-rule change; primary llm-src − template-src −0.004 -> −0.018 [−0.033, −0.006] (same sign, explained by the input change: 0.000 on `21cb` with current code). Change-seq not rerun (needs the Qwen3-32B writer per arm, excluded by the assignment); the LoCoMo results and conclusion of v1 are marked superseded.
- 2026-11-29: change-seq addendum (approved by s01-integration within the user's approval; branch `task/E010-changeseq-fixed`): config `E010-ablation-c-extracted-v2-changeseq.yaml` committed at `af64e0e`; seven change-seq system runs (Qwen3-32B writer on 8253) and seven score runs, all completed. View hit rate 0 (exact rule) -> 164 of 338 reads (alpha rule). Primary llm-src − template-src +0.011 -> +0.023 [0.000, +0.043]; rewrite-src − template-src +0.019 -> −0.034 and rewrite-src − llm-src +0.008 -> −0.057 [−0.108, −0.008] (direction change, concentrated on view-hit reads; see the section); template-src − raw −0.019 -> +0.027 [−0.039, +0.086]. v1 change-seq results and the conclusion are marked superseded.
- 2026-11-29: review corrections of the change-seq addendum (s01-integration): the template is only nominally better than rewriting (interval includes zero); rewrite-src − llm-src on template-hit reads is −0.079; the change-set agreement says what it compares (entries 91-96%, whole records 84-96%); the comment header of the v2-changeseq config now names the final writer round (comment only, no value changed).
