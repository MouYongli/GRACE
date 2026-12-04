---
id: E019
title: "Formal run: LongMemEval-S"
created: 2026-11-23
---

# E019 · Formal run: LongMemEval-S

## Question

With one question per history, where amortisation is least favourable, how do quality and use of the answering LLM's context window compare? Serves RQ1 and the adverse case of RQ3. Required for the paper, not for the preprint; it is the most compute-heavy item and runs after the core.

## Design

Governed by the preregistration (`docs/research/preregistration.md` at the git tag `preregistration`, sections 2, 3, 4, 5, 6, 7, 8 and 11), by the Log of D012 (decisions 1 to 25, readings 23a to 24j, 26 and 27, decisions 28 to 31) and by `docs/research/preregistration/deviations.yaml`. Where this file and the protocol differ, the protocol holds. The experiment has two parts. Part A is what the one hypothesis of E019 needs: H2c on LongMemEval-S uses only the change sets of the frozen writer and a CPU-only replay; no question is answered and no judge is called. Part B is the accuracy comparison, which carries no hypothesis.

| Item | Value |
| --- | --- |
| Benchmarks and splits | LongMemEval-S (cleaned), version `98d7416`, manifest `235a008a…ff547d`; the 277 held-out histories of the strata knowledge-update (63), temporal-reasoning (107) and multi-session (107), one question per history, read at the end of the history. ID list: `configs/experiments/E019/main-strata-histories.txt` (planned addition, see below). The other held-out strata (125 histories) are not run in this plan and are reported as not run |
| Systems and baselines | Part A: GRACE's write side (`configs/engines/grace.yaml`, writer Qwen3-32B). Part B: GRACE; the baselines of protocol section 4 (`rrf`, `summary-rewrite`, `summary-reuse`, `slot-table`, `grace-slots`, `grace-append-only`, `grace-template`, `mem0`) in the model settings (a) and (b), no primary; full history answered by each of the two long-context models (Qwen3.5-27B, Gemma 4 31B IT; D012 decision 21) |
| Metrics | Part A: the natural distribution of staleness on the extracted graphs; share of answer-stale events of the types C2, C3 and C4 (H2c). Part B: accuracy by the official per-type judge (Azure OpenAI `gpt-4.1-mini`) and blind-judge accuracy (DeepSeek-V4-Flash-0731); session-level and turn-level evidence recall; per question type; the knowledge-update stratum (63) is descriptive only; cumulative tokens and cost per correct answer |
| Hypothesis | H2c, LongMemEval-S component: the pooled share against one half, 95% interval over the 277 histories (10,000 resamples, seed 20261129), mixed-model test next to it, share without the count family, session-cluster sensitivity analysis (protocol sections 2 and 7). Computed by `grace.cli.registered_analysis --scope registered --h2c-longmemeval <probe run> --longmemeval-histories <list> --longmemeval-sessions <mapping>`. H2c as a whole also needs the LoCoMo component of E018 (reading 23a) |
| Seeds and budget | One run per system, budget and model setting; temperature 0, seed 0, thinking off. Memory budgets 256, 512, 1,024 and full (`configs/common/budgets.yaml`). A rerun only after an infrastructure failure; every attempt is listed; the first completed run is the registered one |
| View settings | As frozen: `configs/views/default.yaml`, instantiation threshold 1, `state_speaker: null`; the task families bound to (user, assistant) |
| Config | Part A: `configs/experiments/E019/natural-staleness.yaml` (shape and values of the frozen procedure config of E009). Part B: `configs/experiments/E019/accuracy.yaml` (shape of `configs/experiments/E018/accuracy.yaml`, readers and servers of `configs/experiments/T037-date-rendering.yaml`; scope of D012 Log decisions 29 to 31), added with the part B driver before its first run |

### Planned additions made from the data after the tag

Both were made on 2026-12-02 by `uv run python -m grace.cli.formal_longmemeval lists --write`, which loads the held-out split through `load_split` and uses question IDs, question types (gold label `question_type`) and session IDs only. No question text, answer or message text was read, printed or stored. Neither file is a frozen file and neither changes one, so no entry in `deviations.yaml` is needed; they are recorded here and in the PR.

| File | Content | SHA-256 |
| --- | --- | --- |
| `configs/experiments/E019/main-strata-histories.txt` | The 277 history IDs, one per line, sorted. Per stratum, counted from the data: knowledge-update 63, temporal-reasoning 107, multi-session 107, equal to the protocol (section 6) and the benchmark card. All 277 are held-out IDs of the frozen `configs/benchmarks/longmemeval-s.yaml`; 20 of them are abstention questions (`_abs`) | `fa23af82c936dc4eec6ac307b67bdd4d874a1b60716b8ef4fb5779f983a31f33` |
| `configs/experiments/E019/sessions.json` | JSON object, history ID -> the session IDs of the source (`haystack_session_ids`) in the order of the file. 13,104 entries, 11,611 distinct session IDs. A session that the source repeats inside one history (3 of the 277 histories, one repeat each; the adapter keeps the copy as `<id>#<n>`) is listed once, under the ID of the source | `ae28558bf705d78f7730aa29e6e4adee10df772af45a0b78a754b1af047e555a` |

- The config records both checksums. The driver refuses a formal run when a file differs, checks the list against the held-out IDs and the mapping against the list, and copies both files into every formal run directory (`longmemeval-histories.txt`, `longmemeval-sessions.json`); `formal-run.json` records their paths and checksums. The copies in the probe run directory are the files given to the registered analysis.
- An independent count from the source file (IDs and question types only) gives the same list and the same mapping. `lists --check` repeats the comparison at any time.
- Structure of the overlap, from the session IDs alone (protocol section 6 leaves this to be measured after the tag): joined transitively by shared sessions, the 277 histories form **one cluster** (the 402 held-out histories also form one). The session-cluster sensitivity analysis of section 7 therefore has a single cluster and cannot give an interval; the protocol's rule for this case applies ("the paper says so and labels the interval by instance as a lower bound on the uncertainty"). 273 of the 277 histories share at least one session ID with a development history (956 session IDs occur both in a development history and in one of the 277; 1,346 for all 402). Published with the results.

### Cell table

Part A (completes the LongMemEval-S component of H2c). Driver: `uv run python -m grace.cli.formal_longmemeval` (new file; it calls the `ingest` stage of the harness and the measurement of E009 unchanged).

| Cell | Run (command of the driver) | Stage | Servers | Histories |
| --- | --- | --- | --- | --- |
| A-1 | `ingest --shard 1 --base-url <Qwen3-8B> --embed-url <embeddings> --writer-url <Qwen3-32B> --compute "<reservation>"` | `ingest`, engine `grace.yaml` | Qwen3-32B (writer), embeddings; the run's model Qwen3-8B is named and receives no call | 277 |
| A-2 | `probe --ingest <A-1>` | `probe`, natural staleness | none (CPU) | 277 |
| A-3 | `grace.cli.registered_analysis --scope registered --h2c-longmemeval <A-2> --longmemeval-histories <A-2>/longmemeval-histories.txt --longmemeval-sessions <A-2>/longmemeval-sessions.json` | not a run | none | 277 |

Part B (no hypothesis), in the scope of D012 Log decision (31). Driver: `uv run python -m grace.cli.formal_longmemeval_b` (new file), config `configs/experiments/E019/accuracy.yaml`. "W" is a write side (command `ingest`), "R" a read run on it (command `read`), "S" a system run (command `run`). One ingest serves every budget. Budgets 256, 512 and 1,024 for the budgeted systems; budget `full` is not run for them and is reported as "exceeds the window of the run's model, not run". Settings: (a) reader Qwen3-32B, (b) reader Qwen3-8B. Every run covers the 277 histories of the list.

| Cell | System (engine config) | Write side | Runs |
| --- | --- | --- | --- |
| B-1 | `grace.yaml` | the ingest A-1 (part A) | 6 R (2 settings x 3 budgets) |
| B-2 | `grace-slots.yaml` | 1 W, shared (writer Qwen3-32B, embeddings; Qwen3-8B named, no call) | 1 W + 6 R |
| B-3 | `grace-append-only.yaml` | 1 W, shared | 1 W + 6 R |
| B-4 | `grace-template.yaml` | the ingest A-1 (read-side variant, as in E014 and E018; decision 31) | 6 R |
| B-5 | `rrf.yaml` | inside each system run (embeddings) | 6 S |
| B-6 | `slot-table.yaml` | 1 W per setting (the run's model) | 2 W + 6 R |
| B-7 | `summary-rewrite.yaml` | 1 W, setting (b) only (decision 31) | 1 W + 3 R |
| B-8 | `summary-reuse.yaml` | 1 W per setting | 2 W + 6 R |
| B-9 | `mem0.yaml` | 1 W per setting (Mem0's internal calls on the run's model) | 2 W + 6 R |
| B-10 | `full-history-cached.yaml` on Qwen3.5-27B, window 262,144 (decision 29) | none | 1 S, budget full |
| B-11 | the same on Gemma 4 31B IT | none | 1 S, budget full |
| B-12 | Blind judge (`configs/judges/blind.yaml`, DeepSeek-V4-Flash-0731, local vLLM): command `judge`, then `judge-score` | | 1 judge + 1 score per answer-producing run |
| B-13 | Official LongMemEval judge (`configs/judges/longmemeval-official.yaml`, Azure OpenAI `gpt-4.1-mini`; decision 30): command `official-judge`, then `judge-score` (metric `official-judge-accuracy`) | | 1 judge + 1 score per answer-producing run |
| B-14 | Evidence recall (`grace.cli.evidence_score`, CPU): command `evidence-score` | | 1 per answer-producing run |

Totals: 9 write-side runs besides A-1 (B-2, B-3: 2; B-6, B-8, B-9: 6; B-7: 1); 53 answer-producing runs (45 read runs, 6 `rrf` system runs, 2 full-history system runs); per answer-producing run one blind judge run, one official judge run, two judge-score runs and one evidence-score run (265 runs, all small). Not run (reported as not run): budget `full` of the nine budgeted systems (27 cells), `summary-rewrite` in setting (a) (3 cells), `full-history.yaml` (no prefix caching; its cost is derived from the call records of B-10 and B-11, decision 29), and the 125 histories of the other strata.

### The part B driver

`grace.cli.formal_longmemeval_b` (new file; nothing existing is changed) has the commands and guards of the E018 driver `grace.cli.formal_locomo` and reuses its post-run counts (`postrun_counts`, D012 Log reading 26) unchanged:

- Post-run counts (D012 Log readings 26 and 32): an ingest, read or system run is an infrastructure failure if a write-side call failed all its transport attempts (reading 26) or, in a read or system run, a read-side call (plan, repair, answer, embedding at read) did (reading 32; no part B run predates it, so it applies to all). Invalid outputs are part of the procedure. Why the rule is needed: in the harness a planner or answer call that fails all its attempts does not stop the read (`ClientModel.generate` catches `LLMCallFailed`; the planner takes its fallback demand, an answer becomes an `invalid` prediction, scored as wrong), so without it such a read would complete and be registered; an embedding call at read that fails all its attempts raises and fails the run. The E018 driver keeps reading (26) only. A new run of a cell is refused while a completed earlier attempt has no `formal-postrun.json` (`formal_longmemeval_b postrun --run <dir>` writes it).
- `ingest`, `read`, `run` call `stages.run_ingest` and `reader_scale.run` (stages `read` and `system`) as in E018; `judge` calls `grace.cli.run.judge` (blind judge); `judge-score` calls `grace.cli.judge_score` for either judge (the metric follows the judge of the judge run); `evidence-score` calls `grace.cli.evidence_score`.
- `official-judge` is new reporting code (protocol section 11; decision 30): `grace.cli.run.judge.run_judge` with `grace.eval.analysis.judging.official.longmemeval_judge`, the five templates loaded through the prompt registry and checked against the pins of the judge config, the Azure endpoint of the judge config's `model` block (`remote_endpoint`), the server's usage kept in `judge-usage.jsonl`, and a `SpendGuard`. The price is given on the command line (`--price`, `--price-source`; finite, not negative), because it must be read again before the run. Model check: before the run directory exists one pre-flight call (through `grace.llm`) must report the configured model (`gpt-4.1-mini-2025-04-14`, model and version of the judge config, matched as a prefix, as Azure reports it); the reply's model is recorded (`judge-preflight.json`, `resolved-config.yaml`); every reply of the run must report it too, otherwise the run stops and fails; `judge-score` refuses an official judge run whose pre-flight or any answered attempt reported another model. Spend: `--max-usd` is the cap in USD of all official judge runs of E019 together (user decision: USD 10); the driver sums every earlier official judge run of E019 in the formal root, `runs/scratch/<run_worker>` and the development areas `runs/E019/artifacts/*-dev`, from `judge-attempts.jsonl` (every attempt, appended as it happens, so a killed run is counted: answered attempts at the server's usage, unanswered ones at their proxy input tokens) or, if that file is missing, from `calls.jsonl` with proxy counts, plus the pre-flight call; the new run is capped at the rest, and every answered attempt (retries included) is added to the spend guard. The project's earlier spend (E001 comparison judge) is accounted separately against D006. An interrupted judge run (Ctrl-C) cancels the calls not yet started and writes its records before it stops (`grace.cli.run.judge.run_judge`). The three environment variables are tested for presence only; the key is read by the client at call time and never printed or recorded (unit test: no file of the run directory contains it).
- Guards: committed tree, the committed `configs/experiments/E019/accuracy.yaml` only (no other `--config` in formal mode), preregistration check clean, the list file against its SHA-256 and the held-out IDs, `--compute` for every command that calls a local server, no `--fake-backend`, `--history` or `--limit` in formal mode, server pre-flight (`GET /models`: exactly the expected name; the writer's window at least 32,768; a long-context reader's window at least the `window_tokens` the run uses), earlier attempts listed and `--another-attempt "<reason>"` required when one exists, upstream = the first registered run of its cell (completed and, for a run that writes or reads with a model, not an infrastructure failure by its post-run counts), the 277 histories exactly, held-out data with the bound manifest. A read of `grace` or `grace-template` must name the run of `part_a.run` and passes the checks of part A (`formal_longmemeval.check_ingest_runs`). Every formal run directory gets `formal-run.json` (command, cell, compute, config and its SHA-256, population, workers, servers, engine parameters, the official judge's price, source and spend, earlier attempts) and a copy of the list.
- Workers: 8 histories in parallel for an ingest (the value of A-1), 2 for a read (every development read run), 16 parallel blind-judge calls (E018), 8 parallel official-judge calls. Fixed in the config; no command-line option.
- Smoke mode (`--smoke-root`): development split `dev`, written under `runs/scratch/` or `runs/E019/artifacts/<name>-dev/` (or outside `runs/`), marked `SMOKE.txt`.

**Deviation (D012 Log decision 29).** The frozen `full-history-cached.yaml` sets `window_tokens: 32768` (the window of Qwen3-8B) and `prompt_reserve_tokens: 1024`; with it a long-context run would cut each history to 31,744 tokens, while the protocol defines the row as answered by long-context models over the whole history. For the two full-history runs the config sets `engine_params: {window_tokens: 262144, prompt_reserve_tokens: 1024}`: the driver loads the frozen engine config with these two keys of `params` replaced, for the duration of the call; the frozen file is unchanged, and the values used are in `resolved-config.yaml` (`engine`) and `formal-run.json` (`engine_params`) of each run. 262,144 is the default window of both servers (`config_max_position_embeddings` of both model configs); the driver refuses a server with a smaller `max_model_len`. `prompt_reserve_tokens` stays 1,024: with each model's own tokenizer, on the 98 development reads of LongMemEval-S, the largest fixed prompt part is 544 tokens (Qwen3.5-27B) and 546 (Gemma 4 31B IT) against 525 (Qwen3-8B); the E001 rule (output reserve 256 + largest fixed part + 64, rounded up to 128) gives 896 for all three, and the frozen 1,024 (the rule over the development reads of every benchmark, largest fixed part 592) covers it. Largest development answer prompt: 128,108 tokens (Qwen3.5-27B), 127,689 (Gemma), 125,259 (Qwen3-8B); the window is not reached. Disclosed here, in the PR that adds the config and with the results.

### Budget

Scaled from development runs; estimates, not measurements of the formal runs. Scale: the 277 histories have 13,107 sessions and 135,805 messages; the 67 development histories of the same three strata have 3,186 sessions and 32,957 messages (factor 4.11 by sessions, 4.12 by messages).

Part A.

| Quantity | Development run | Development value | 277 histories | All 402 held-out histories |
| --- | --- | --- | --- | --- |
| Histories, sessions, messages | `E007-20261128T174321Z-ac51` (the 67 development histories of the three strata; the other 31 are in `-8bf2`) | 67; 3,186; 32,957 | 277; 13,107; 135,805 | 402; 19,161; 197,957 |
| Writer calls (Qwen3-32B) | the same, `calls.jsonl` | 3,266 (40 with invalid output, repeated) | about 13,400 | about 19,600 |
| Writer input tokens (cached) | the same | 26.87M (16.21M) | about 110.5M (66.7M) | about 161.6M |
| Writer output tokens | the same | 1.109M | about 4.56M | about 6.67M |
| Embedding calls (tokens) | the same | 32,957 (7.07M) | 135,805 (about 29.2M) | 197,957 |
| Sum of writer call latency | the same | 26,120 s = 7.3 worker-hours | about 29.8 worker-hours | about 43.6 worker-hours |
| Wall-clock of the ingest | the same: 59 min at 8 workers, next to `-8bf2` (6 workers) on the shared Qwen3-32B server | 59 min | about 3.7 h at 8 workers (the value of the config), if the server is otherwise idle and keeps the development latency | about 5.4 h at 8 workers |
| Probe | smoke run of 2026-12-02 on the two development ingests (98 histories): 25 s at 32 processes, 5.6 CPU-minutes | 25 s | about 16 CPU-minutes, 1 to 2 minutes | about 23 CPU-minutes |

Saving of ingesting the 277 instead of all 402 histories: 6,054 sessions (31.6%), that is about 6,200 writer calls, 51M input and 2.1M output tokens, 62,152 embedding calls and about 13.8 worker-hours on the writer server. The other strata are then not run and are reported as not run.

Part B, write sides (per run; "worker-hours" is the sum of call latency, to be divided by the workers the server carries).

| Write side | Scaled from | Calls | Input tokens | Output tokens | Worker-hours |
| --- | --- | --- | --- | --- | --- |
| `grace-slots`, `grace-append-only` (Qwen3-32B writer; one run each; `grace-template` reads A-1, decision 31) | not measured on LongMemEval-S; assumed equal to A-1 (13,377 calls, 110.1M input, 4.33M output; 3.3 h at 8 workers next to the E018 ingests) | about 13,400 each | about 110M each | about 4.3M each | about 30 each |
| `slot-table`, setting (b) | `E001-20261125T182216Z-feaf` (1 history, Qwen3-8B, a GPU shared with another job): 473 calls, 443,690 input, 12,865 output, 481 s | about 131,000 | about 123M | about 3.6M | about 37 |
| `summary-rewrite`, setting (b) | **measured** (decision 31): development run `E019-20261202T180300Z-4b35` (10 development histories of the three strata, 4,852 messages; below): 4,772 calls, 3.68M input, 1.39M output, 5,662 worker-seconds | about 132,200 | about 102M | about 38.5M | about 43.6 (about 5.5 to 7.7 h at 8 workers) |
| `summary-reuse`, setting (b) | `E001-20261125T182220Z-e5f7` (3 histories): 186 calls, 404,217 input, 42,650 output, 1,040 s | about 17,200 | about 37M | about 3.9M | about 27 |
| `mem0`, setting (b) | LoCoMo only, `T037-20261130T162434Z-6b32` (928 messages, Qwen3-8B): 934 calls, 8.12M input, 80K output, 1,849 embeddings, 436 worker-seconds | about 136,700 | about 1.19G | about 11.7M | about 18 |
| `mem0`, setting (a) | LoCoMo only, `T037-20261130T162434Z-eff4` (Qwen3-32B): 8.15M input (7.41M cached), 91K output, 1,468 worker-seconds | about 136,700 | about 1.19G (mostly cached prefix) | about 13.3M | about 60 |
| `slot-table`, `summary-reuse`, setting (a) | no development run on Qwen3-32B | as setting (b) | as setting (b) | as setting (b) | not measured; Mem0 took 3.4 times as long on Qwen3-32B (about 125 and 92) |
| `rrf` | `E014-20261128T092109Z-3e0b` (67 histories, `system`): 33,024 embedding calls, 523 s | 136,082 embedding calls per `system` run | 29.2M (embedding) | 0 | about 36 min per run, sequential |

The Mem0 numbers are extrapolated from LoCoMo by the number of messages; Mem0's cost per message grows with the size of its memory, and a LongMemEval-S history has about 490 messages against 464 per LoCoMo conversation, so the order of magnitude should hold, but it is not a measurement on this benchmark. `grace-slots`, `grace-append-only`, `grace-template` and `mem0` have no development run on LongMemEval-S at all; the summary baselines and the slot table have runs on 1 to 3 histories with Qwen3-8B only.

Part B, reads (per run of 277 reads).

| Read | Scaled from (67 or 98 development reads) | Calls | Input tokens | Output tokens | Wall-clock |
| --- | --- | --- | --- | --- | --- |
| `grace`, Qwen3-8B, 1,024 | `T037-20261130T151734Z-d7e5`: plan 68, repair 47, answer 67; 449,624 input, 14,573 output; 53 s at 2 workers | about 750 | about 1.86M | about 60K | about 4 min |
| `grace`, Qwen3-32B, 1,024 | `T037-20261130T151532Z-cf3d`: plan 74, repair 18, answer 75; 387,053 input, 10,801 output; 114 s | about 690 | about 1.60M | about 45K | about 8 min |
| `grace`, Qwen3-8B, 256 / 512 / 1,024 | `E013-20261128T094210Z-8d78`, `-d012`, `-746d`: 407K / 434K / 468K input; only the answer input changes (731 / 985 / 1,500 tokens per read) | about 770 | 1.68M / 1.79M / 1.93M | about 74K | about 5 min |
| `rrf`, Qwen3-8B, 256 / 512 / 1,024 | `E014-20261128T092109Z-af74`, `-3d3f`, `-3e0b`: 48,759 / 65,691 / 99,981 answer input | 277 answers | 0.20M / 0.27M / 0.41M | about 9K | in the 36 min above |
| `rrf`, Qwen3-32B, 1,024 | `T037-20261130T151836Z-cc2a` (98 reads): 115 answer calls, 171,861 input | about 325 | about 0.49M | about 11K | in the 36 min above |
| The other budgeted systems | one answer call of about 1,490 input tokens per read (slot table, summaries; `E001`); `grace-slots`, `grace-append-only`, `grace-template` assumed as `grace` | 277 to 750 | 0.4M to 1.9M | below 75K | minutes |
| Full history, each long-context model | no development run with either model. Tokens from the probe `E001-20261125T180821Z-b7d9` (98 development histories, Qwen3-8B tokenizer): 121,375 tokens per answering prompt on average, at most 125,876 | 277 | about 33.6M per run | at most 71K | not measured; about 2 h per run at 5,000 prompt tokens per second |

Cost of `summary-rewrite` per history (D012 decision 31; development run `E019-20261202T180300Z-4b35`, `python -m grace.eval.runner.harness.drive --stage ingest --engine configs/engines/summary-rewrite.yaml --benchmark longmemeval-s --split dev --experiment E019`, Qwen3-8B on 8252, 8 workers, code `50fb72a`, clean tree; run root `runs/E019/artifacts/m02-E019-dev/`; completed, 4,852 messages, all 4,772 calls `ok`). The 10 histories: per stratum (knowledge-update 2, temporal-reasoning 4, multi-session 4, proportional to 63/107/107) the first IDs of the 67 development histories of the stratum sorted by SHA-256 of `E019-summary-rewrite-cost:<id>` (no length or content was looked at): `c4ea545c`, `42ec0761`, `4dfccbf8`, `gpt4_76048e76`, `gpt4_21adecb5`, `gpt4_c27434e8_abs`, `10d9b85a`, `8cf4d046`, `f0e564bc`, `7405e8b1`; 485 messages per history on average (492 over the 67). Per history: 477 calls, 368,494 input and 139,078 output tokens (95,092 to 246,205), 566 worker-seconds of call latency (383 to 993); largest single input 4,908 tokens; 291 output tokens per call. Wall-clock 16 min 37 s for the 10 histories (18:03:00 to 18:19:37 UTC; the server otherwise idle except three small smoke runs of this session at the start). Extrapolated to the 277 histories: about 132,200 calls, 102M input and 38.5M output tokens, 43.6 worker-hours, that is about 5.5 h at 8 workers if the latency holds (7.7 h at the rate of this run, which ended with a tail of fewer than 8 histories). The earlier estimate (24M to 52M output, 33 to 262 worker-hours) is replaced by this measurement.

The reads are small next to the write sides: one question per history.

Judges (53 answer-producing runs in the scope of decision 31; at most 277 judged reads per run, and outputs `unknown` or `invalid` are scored by rule and not sent: in development 69% to 78% of the reads were judged).

| Judge | Scaled from | Calls | Input tokens | Output tokens |
| --- | --- | --- | --- | --- |
| Blind judge | E022 and T037 judge runs (for example `T037-20261130T221305Z-2400`): 295 input and 3.4 output tokens per call, under 1 s per run | at most 14,681 | at most 4.3M | at most 50K |
| Official judge, Azure OpenAI | never run with the official templates. Nearest evidence: the blind prompt on `gpt-4.1-mini`, `E001-20261126T024744Z-dd91` and five more runs: 313 prompt and 2.2 completion tokens per call. The official templates hold the same three texts; replies are capped at 10 tokens | at most 14,681 | about 4.6M | at most 0.15M |

Cost of the official judge: the repository records one price, USD 0.484 per million input tokens and USD 1.936 per million output tokens (Azure retail price of `gpt-4.1-mini`, Sweden Central, read on 2026-11-25; `docs/work/tasks/T034-optional-adapters.md` and the E001 file). At that price the calls above cost about USD 2.5 (53 runs). The price must be read again before the run (the driver takes it with `--price` and `--price-source`, and `--max-usd` as the cap of all official judge runs of E019); D006 sets a project budget of EUR 50 and expected USD 4 to 8 for this judge.

### Servers

Shared servers now (`runs/compute.yaml`, session `s00-super`): embeddings on port 8251 and Qwen3-8B on 8252 (GPU 3), Qwen3-32B on 8253 (GPU 0). The model configs of Qwen3-32B, Qwen3-8B, Qwen3.5-27B and Gemma 4 31B IT record no serving arguments; only `configs/models/deepseek-v4-flash-0731.yaml` has a `serve:` block. `scripts/serve-model.sh` reads no config: it runs `vllm serve <repo> --port $PORT --enable-prefix-caching --enable-prompt-tokens-details "$@"` on the GPUs of `$GPUS`.

| What | Needs | Server |
| --- | --- | --- |
| A-1 and the writer passes B-2 to B-4 | Qwen3-32B, embeddings | 8253 (GPU 0; taken by E016 until about 2026-12-02 16:30 UTC) and 8251. A second writer server on GPU 6 would let A-1 start at once: `GPUS=6 PORT=<free port> scripts/serve-model.sh Qwen/Qwen3-32B --revision 9216db5781bf21249d130ec9da846c4624c16137 --reasoning-parser qwen3`, the arguments of the running 8253 server (`runs/compute-logs/qwen3-32b-8253.log`: 61 GiB of weights, the rest of the GPU as cache, window 40,960) |
| Setting (a) of B-1 to B-9 | Qwen3-32B | 8253 or the second server |
| Setting (b) of B-1 to B-9 | Qwen3-8B, embeddings | 8252 and 8251 (GPU 3). The 8252 server runs with `--gpu-memory-utilization 0.2` and does not report cached tokens; the write sides B-6 to B-9 in setting (b) are about 115 to 345 worker-hours on it |
| B-10 | Qwen3.5-27B | new: `GPUS=6 PORT=<free port> scripts/serve-model.sh Qwen/Qwen3.5-27B --revision 81a287ca484a5e71148f5beb7f367bb5286d70f9`; default window 262,144 (`config_max_position_embeddings`). Never served in this project. Estimate: 52 GiB of weights, 16 GiB of cache per sequence at the full window (8 GiB at 131,072), about 73 to 90 GiB |
| B-11 | Gemma 4 31B IT | new: `GPUS=6 PORT=<free port> scripts/serve-model.sh google/gemma-4-31B-it --revision 842da3794eaa0b77d5f08bae87a17459d91ff475`; default window 262,144. Never served. Estimate: 58 GiB of weights, about 85 to 96 GiB in all at the full window if vLLM keeps only the window of the sliding-attention layers, far more if not |
| B-12 | DeepSeek-V4-Flash-0731 | new, two GPUs: `NCCL_NVLS_ENABLE=0 HF_HUB_OFFLINE=1 GPUS=<a,b> PORT=8254 scripts/serve-model.sh deepseek-ai/DeepSeek-V4-Flash-0731 --revision 7872f01b1d1fe23eabc4c98b48bffcef5a386062 --tokenizer-mode deepseek_v4 --tensor-parallel-size 2 --kv-cache-dtype fp8 --block-size 256 --max-model-len 16384 --gpu-memory-utilization 0.80` (the frozen `serve:` block; `runs/judge-server/serve-20261130.log`: 73.8 GiB of weights and 64.3 GiB of cache per GPU, about 143 GiB per GPU). T037 served it with `--gpu-memory-utilization 0.57 --max-num-seqs 16` (about 102 GiB per GPU) on two shared GPUs |
| B-13 | Azure OpenAI | no server; three environment variables (below) |

Proposed placement (nothing is started by this session; every server is reserved in `runs/compute.yaml` first). GPU 6 is free (182 GiB); GPUs 1, 2, 4 and 5 have 104 to 112 GiB free, GPU 3 has 131 GiB free next to the two shared servers, GPU 7 has 60 GiB free; all of these except GPU 6 are in use by other people at high utilisation.

1. Part A: a second Qwen3-32B server on GPU 6 for A-1 (about 2 to 4 hours), or 8253 once E016 has left it. The probe is CPU only.
2. Part B, write sides: B-2 to B-4 on the two Qwen3-32B servers (8253 and GPU 6); the setting (b) write sides on 8252; the setting (a) write sides of B-6 to B-9 on Qwen3-32B after the writer passes.
3. Part B, full history: Qwen3.5-27B, then Gemma 4 31B IT, one after the other on GPU 6 (each run is 277 calls), after the second writer server has stopped.
4. Part B, judge: DeepSeek on GPU 6 and one of the GPUs 2, 3, 4 or 5 with the T037 arguments (0.57), after the long-context servers have stopped. With the frozen 0.80 it needs two GPUs with about 147 GiB free each, and only GPU 6 has that today.

### Credentials of the official judge

From code and configs only (no `.env` file was read). `configs/judges/longmemeval-official.yaml` names three environment variables in its `model` block: `base_url_env: AZURE_OPENAI_ENDPOINT` (the `/openai/v1` form of the resource URL), `deployment_env: AZURE_OPENAI_DEPLOYMENT` (sent as `model`) and `api_key_env: AZURE_OPENAI_API_KEY` (sent in the header `api-key`, read by the client at every call, never written to a record). `remote_endpoint()` of `src/grace/cli/run/judge.py` reads them and fails when one is unset; the code reads no file, and there is no API-version key. In development this path was used only with the blind prompt on `gpt-4.1-mini` (comparison judge of E001, runs `E001-20261126T024744Z-dd91` and five more, started by `grace.cli.pilot judge` with `--price 0.484,0.121,1.936 --max-usd 1.99`, a spend guard). The official judge itself was never run on any answer of a system.

### Run plan of part B (proposed; nothing started)

Estimates from the Budget section; "wall" assumes the development latency and the given servers otherwise idle. Every server is placed and reserved in `runs/compute.yaml` by the integration owner; this session starts and stops none. Current servers: Qwen3-32B 8253 (GPU 0, E016 until about 2026-12-03 05:00 UTC), Qwen3-32B 8255 (GPU 6, `s01-integration`), Qwen3-8B 8252 and embeddings 8251 (GPU 3), embeddings 8256 (GPU 7). Every command of the driver starts detached (`setsid nohup`), with its log under `runs/E019/artifacts/logs/`.

| Step | Runs | Server | Wall (estimate) | Can start |
| --- | --- | --- | --- | --- |
| 1 | B-1 and B-4 reads in setting (b): 12 R on A-1 | 8252, 8251 | about 5 min each, about 1 h | now |
| 2 | B-1 and B-4 reads in setting (a): 12 R on A-1 | 8255 (or 8253), 8251 | about 8 min each, about 1.6 h | now (8255) |
| 3 | B-2 and B-3 write sides (writer Qwen3-32B, embeddings) | 8255 and 8256; the second on 8253 after E016 | about 3.3 h each (A-1: 3.3 h at 8 workers) | now (one), after E016 (the other) |
| 4 | Setting (b) write sides: B-7 `summary-rewrite`, B-6 `slot-table`, B-8 `summary-reuse`, B-9 `mem0` | 8252 (Qwen3-8B; 0.2 memory fraction, no cached-token report), 8251 for Mem0's embeddings | 5.5 to 7.7 h, about 4.6 h, about 3.4 h, about 2.3 h (one after the other about 16 to 18 h; two side by side shorten it if the server keeps its latency) | now |
| 5 | Setting (a) write sides: B-6, B-8, B-9 on Qwen3-32B | the Qwen3-32B server free after step 3 | `mem0` about 7.5 h (60 worker-hours); `slot-table` and `summary-reuse` not measured on Qwen3-32B, about 16 h and 11.5 h if they scale as Mem0 did (3.4x) | after step 3 |
| 6 | Reads of B-2, B-3, B-6 to B-9 (33 R) as their write side completes; B-5 `rrf` (6 S) | readers 8252 / Qwen3-32B, embeddings | reads minutes each; `rrf` about 36 min per system run (sequential embeddings) | per write side |
| 7 | B-10, B-11 full history (2 S, 277 calls of about 123K tokens each) | a Qwen3.5-27B server, then a Gemma 4 31B IT server, default window 262,144 (`--max-model-len` not lowered); GPU 6, one after the other (user decision 2026-12-02), once 8255 is stopped (182 GiB), each about 73 to 96 GiB by the earlier estimate | about 2 h each at 5,000 prompt tokens per second (not measured; neither model was served here) | after step 3 frees GPU 6, or on another GPU with about 100 GiB free |
| 8 | B-12 blind judge (53 judge runs) and judge-score | DeepSeek-V4-Flash-0731 on two GPUs (open point 5) | under 1 min of judging per run, about 1 h with scoring | after all answer-producing runs (or in batches) |
| 9 | B-13 official judge (53 runs) and judge-score; B-14 evidence-score (53 runs, CPU) | Azure OpenAI (credentials loaded into the run's environment by the launcher from a file the user keeps outside the repository; price read again; cap USD 10) | minutes per run; about USD 2.5 in all at the recorded price | any time after a run completes; Azure variables not set in this session on 2026-12-02 |

Critical path: steps 3 and 5 on the Qwen3-32B servers (about 3.3 + 35 h of setting (a) write sides on one server, or about half on two) and step 4 on 8252 (about 16 to 18 h). With two Qwen3-32B servers and 8252 in parallel, part B is about 1.5 to 2 days of wall-clock, judges included.

### Open points (resolved ones marked; D012 Log decisions 29 to 31)

1. **Full history and `window_tokens`.** The frozen `full-history.yaml` and `full-history-cached.yaml` set `window_tokens: 32768` and `prompt_reserve_tokens: 1024`. A run on a long-context model with these files cuts the history to 31,744 tokens. **Resolved by decision 29**: the experiment config sets the window of the long-context model (262,144) and keeps `prompt_reserve_tokens` 1,024; disclosed deviation (section "The part B driver").
2. **Which full-history rows.** Section 4 lists full history "without and with prefix caching"; section 3 says each long-context model is "its own full-history row". Two runs (one per model) or four (each model without and with caching)? The two engine configs give the same answers at temperature 0 and differ in the cost accounting. **Resolved by decision 29**: two runs, one per model, with `full-history-cached.yaml`; the cost without caching is derived from the call records.
3. **Budget `full` for the budgeted systems.** "One run per system, budget and setting" with the levels 256, 512, 1,024 and full: for GRACE, `rrf` and the others, `full` means the whole visible history as memory (about 115K tokens), which does not fit the window of Qwen3-8B or Qwen3-32B. Development ran `full` only for full history. **Resolved by decision 31**: not run, reported as "exceeds the window of the run's model, not run".
4. **Serving arguments of the long-context models and of the writer.** The frozen model configs record none. The window (`--max-model-len`), the memory fraction and the number of concurrent sequences are chosen at start-up; neither model was ever served here, and the token count of the held-out histories under their tokenizers is not known (development histories: at most 125,876 tokens with the Qwen3 tokenizer). The default window 262,144 is the safe choice. The shared Qwen3-32B server runs with window 40,960 and `--reasoning-parser qwen3`; an earlier one ran with 32,768 and a memory fraction of 0.5; which one served the development ingest `ac51` is not recorded in that run. Partly settled by decision 29 (servers at the default window 262,144; the driver refuses a smaller `max_model_len`). Token counts of the development histories with the long-context tokenizers (2026-12-02): largest answer prompt 128,108 (Qwen3.5-27B) and 127,689 (Gemma 4 31B IT). Memory fraction and concurrent sequences of the long-context servers remain the integration owner's choice; they do not change the answers at temperature 0 beyond server batching.
5. **Judge memory fraction.** The frozen `serve:` block of the judge says `--gpu-memory-utilization 0.80`; that does not fit beside other jobs today, and T037 used 0.57. Is the fraction part of what is frozen? **Resolved by the user (2026-12-02)**: below 0.80 as in E018, disclosed with the results.
6. **One writer pass or four.** `grace-template` reads the same write side as `grace` at harness level; the registered provenance rule (written for H1a and H1b) requires an ingest per engine config. LongMemEval-S accuracy carries no hypothesis. Re-using A-1 for `grace-template` would save one writer pass (about 30 worker-hours); `grace-slots` and `grace-append-only` need their own pass in any case. **Resolved by decision 31**: `grace-template` reads A-1.
7. **Cost of the baselines' write sides.** `summary-rewrite` alone is estimated at 24M to 52M output tokens per setting, and the four baselines with an LLM write side are run in two settings. **Resolved by decision 31**: `summary-rewrite` in setting (b) only, after its cost was measured on 10 development histories (Budget: about 38.5M output tokens and 43.6 worker-hours for the 277); the other baselines in both settings.
8. **A failed extraction call does not fail the ingest.** The writer returns `failed` for a session whose call failed after its attempts, and the ingest goes on and completes; the session then has no claims. In `ac51` no call failed (40 invalid outputs, each repaired by the second attempt). Resolved by D012 Log reading 26 (2026-12-02): a writer or embedding call that fails all its transport attempts, or a server that does not answer or serves another model, makes the ingest an infrastructure failure (not registered; rerun with the attempt listed); invalid outputs are part of the procedure. The driver checks the servers before the run directory exists and writes the post-run counts after the ingest (see the Log).
9. **One cluster.** The session-cluster sensitivity analysis has one cluster (above); the registered analysis will report it as such.
10. **Sessions shared with development histories.** 273 of the 277 histories share a session with a development history. The writer prompt and every frozen value were fixed on development histories; this is disclosed with the results.
11. **`audit-sample.tsv`.** The probe writes a sample of typed events with up to 500 characters of message text for a later human audit (E009 procedure). In the formal run this file holds held-out text; it stays in the run directory and is not copied into the repository.
12. **Run plan of E018.** The LoCoMo component of H2c comes from E018; H2c has a verdict only with both (reading 23a).
13. **The other strata.** With the 277 only, the 125 histories of the other three strata are "not run" (protocol section 6: "run as capacity allows"). If they are ingested later, it is a second ingest run and a second probe run, reported separately and never pooled (section 7).

## Acceptance

- [ ] Every number traces to a run report.
- [ ] The list of the 277 histories and the session mapping exist, with checksums, before any run of E019.
- [ ] The registered analysis of the LongMemEval-S component of H2c is reported in full (interval, mixed-model test, share without the count family, session clusters, other strata).

## Runs

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| `E019-20261202T012058Z-66b4` (A-1, ingest, 277 held-out histories) | 2026-12-02 | completed; no infrastructure failure (reading 26) | `71e2171a5b60c0651ff9f4ecf647712597705adc` | `runs/E019/artifacts/m01-E019/E019/E019-20261202T012058Z-66b4/report.yaml` |
| `E019-20261202T043836Z-9163` (A-2, natural-staleness probe on A-1) | 2026-12-02 | completed | `71e2171a5b60c0651ff9f4ecf647712597705adc` | `runs/E019/artifacts/m01-E019/E019/E019-20261202T043836Z-9163/report.yaml` |
| `E019-20261202T192101Z-3563` (B-1 R `grace` setting (a), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T192101Z-3563/report.yaml` |
| `E019-20261202T192101Z-ca99` (B-1 R `grace` setting (b), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T192101Z-ca99/report.yaml` |
| `E019-20261202T192156Z-a87f` (B-3 W `grace-append-only` (shared)) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T192156Z-a87f/report.yaml` |
| `E019-20261202T192156Z-d10f` (B-2 W `grace-slots` (shared)) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T192156Z-d10f/report.yaml` |
| `E019-20261202T192330Z-d947` (B-6 W `slot-table` setting (b)) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T192330Z-d947/report.yaml` |
| `E019-20261202T192331Z-8e0b` (B-7 W `summary-rewrite` setting (b)) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T192331Z-8e0b/report.yaml` |
| `E019-20261202T192930Z-27cd` (B-1 R `grace` setting (a), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T192930Z-27cd/report.yaml` |
| `E019-20261202T193221Z-7daf` (B-13 official judge of `3563` (USD 0.0131)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T193221Z-7daf/report.yaml` |
| `E019-20261202T193234Z-3e03` (B-13 judge-score of `3563`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T193234Z-3e03/report.yaml` |
| `E019-20261202T193300Z-12b9` (B-14 evidence-score of `3563`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T193300Z-12b9/report.yaml` |
| `E019-20261202T193833Z-286c` (B-1 R `grace` setting (a), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T193833Z-286c/report.yaml` |
| `E019-20261202T193842Z-5811` (B-13 official judge of `27cd` (USD 0.0158)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T193842Z-5811/report.yaml` |
| `E019-20261202T193854Z-4979` (B-13 judge-score of `27cd`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T193854Z-4979/report.yaml` |
| `E019-20261202T193920Z-c21c` (B-14 evidence-score of `27cd`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T193920Z-c21c/report.yaml` |
| `E019-20261202T194153Z-534c` (B-5 S `rrf` setting (b), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T194153Z-534c/report.yaml` |
| `E019-20261202T194153Z-fd0e` (B-5 S `rrf` setting (a), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T194153Z-fd0e/report.yaml` |
| `E019-20261202T194841Z-56e9` (B-4 R `grace-template` setting (a), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T194841Z-56e9/report.yaml` |
| `E019-20261202T195013Z-ad89` (B-13 official judge of `286c` (USD 0.0151)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T195013Z-ad89/report.yaml` |
| `E019-20261202T195026Z-f468` (B-13 judge-score of `286c`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T195026Z-f468/report.yaml` |
| `E019-20261202T195052Z-4644` (B-14 evidence-score of `286c`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T195052Z-4644/report.yaml` |
| `E019-20261202T195715Z-2f19` (B-4 R `grace-template` setting (a), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T195715Z-2f19/report.yaml` |
| `E019-20261202T195746Z-6409` (B-13 official judge of `56e9` (USD 0.0132)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T195746Z-6409/report.yaml` |
| `E019-20261202T195757Z-9b74` (B-13 judge-score of `56e9`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T195757Z-9b74/report.yaml` |
| `E019-20261202T195823Z-912e` (B-14 evidence-score of `56e9`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T195823Z-912e/report.yaml` |
| `E019-20261202T200624Z-0110` (B-4 R `grace-template` setting (a), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T200624Z-0110/report.yaml` |
| `E019-20261202T200716Z-4f28` (B-13 official judge of `2f19` (USD 0.0159)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T200716Z-4f28/report.yaml` |
| `E019-20261202T200728Z-b6c2` (B-13 judge-score of `2f19`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T200728Z-b6c2/report.yaml` |
| `E019-20261202T200755Z-41b4` (B-14 evidence-score of `2f19`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T200755Z-41b4/report.yaml` |
| `E019-20261202T200801Z-2823` (B-5 S `rrf` setting (b), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T200801Z-2823/report.yaml` |
| `E019-20261202T201049Z-409e` (B-13 official judge of `534c` (USD 0.0160)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201049Z-409e/report.yaml` |
| `E019-20261202T201102Z-5c42` (B-13 judge-score of `534c`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201102Z-5c42/report.yaml` |
| `E019-20261202T201129Z-afe8` (B-14 evidence-score of `534c`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201129Z-afe8/report.yaml` |
| `E019-20261202T201131Z-79c3` (B-5 S `rrf` setting (a), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201131Z-79c3/report.yaml` |
| `E019-20261202T201339Z-3e3b` (B-8 W `summary-reuse` setting (b)) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201339Z-3e3b/report.yaml` |
| `E019-20261202T201354Z-e57f` (B-6 R `slot-table` setting (b), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201354Z-e57f/report.yaml` |
| `E019-20261202T201424Z-85d4` (B-13 official judge of `fd0e` (USD 0.0141)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201424Z-85d4/report.yaml` |
| `E019-20261202T201436Z-163a` (B-13 judge-score of `fd0e`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201436Z-163a/report.yaml` |
| `E019-20261202T201501Z-046e` (B-6 R `slot-table` setting (b), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201501Z-046e/report.yaml` |
| `E019-20261202T201502Z-88d9` (B-14 evidence-score of `fd0e`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201502Z-88d9/report.yaml` |
| `E019-20261202T201610Z-245b` (B-6 R `slot-table` setting (b), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201610Z-245b/report.yaml` |
| `E019-20261202T201756Z-42e8` (B-13 official judge of `0110` (USD 0.0150)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201756Z-42e8/report.yaml` |
| `E019-20261202T201808Z-4136` (B-13 judge-score of `0110`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201808Z-4136/report.yaml` |
| `E019-20261202T201834Z-6001` (B-14 evidence-score of `0110`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201834Z-6001/report.yaml` |
| `E019-20261202T201927Z-1475` (B-13 official judge of `e57f` (USD 0.0004)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201927Z-1475/report.yaml` |
| `E019-20261202T201929Z-a659` (B-13 judge-score of `e57f`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201929Z-a659/report.yaml` |
| `E019-20261202T201955Z-b884` (B-14 evidence-score of `e57f`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T201955Z-b884/report.yaml` |
| `E019-20261202T202047Z-b66b` (B-13 official judge of `046e` (USD 0.0005)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T202047Z-b66b/report.yaml` |
| `E019-20261202T202049Z-b597` (B-13 judge-score of `046e`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T202049Z-b597/report.yaml` |
| `E019-20261202T202115Z-2955` (B-14 evidence-score of `046e`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T202115Z-2955/report.yaml` |
| `E019-20261202T202209Z-1679` (B-13 official judge of `245b` (USD 0.0010)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T202209Z-1679/report.yaml` |
| `E019-20261202T202211Z-3e19` (B-13 judge-score of `245b`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T202211Z-3e19/report.yaml` |
| `E019-20261202T202237Z-5c2b` (B-14 evidence-score of `245b`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T202237Z-5c2b/report.yaml` |
| `E019-20261202T203333Z-f47e` (B-5 S `rrf` setting (b), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T203333Z-f47e/report.yaml` |
| `E019-20261202T203530Z-2d78` (B-13 official judge of `2823` (USD 0.0173)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T203530Z-2d78/report.yaml` |
| `E019-20261202T203544Z-1bae` (B-13 judge-score of `2823`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T203544Z-1bae/report.yaml` |
| `E019-20261202T203610Z-febb` (B-14 evidence-score of `2823`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T203610Z-febb/report.yaml` |
| `E019-20261202T204124Z-1a67` (B-5 S `rrf` setting (a), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T204124Z-1a67/report.yaml` |
| `E019-20261202T204304Z-6e7e` (B-13 official judge of `79c3` (USD 0.0161)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T204304Z-6e7e/report.yaml` |
| `E019-20261202T204317Z-cb3a` (B-13 judge-score of `79c3`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T204317Z-cb3a/report.yaml` |
| `E019-20261202T204343Z-4281` (B-14 evidence-score of `79c3`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T204343Z-4281/report.yaml` |
| `E019-20261202T205837Z-699a` (B-13 official judge of `f47e` (USD 0.0173)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T205837Z-699a/report.yaml` |
| `E019-20261202T205935Z-86ed` (B-13 judge-score of `f47e`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T205935Z-86ed/report.yaml` |
| `E019-20261202T210001Z-e480` (B-14 evidence-score of `f47e`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210001Z-e480/report.yaml` |
| `E019-20261202T210434Z-6a99` (B-9 W `mem0` setting (b)) | 2026-12-02 | failed: AttributeError: 'str' object has no attribute 'get' | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210434Z-6a99/report.yaml` |
| `E019-20261202T210454Z-65d7` (B-8 R `summary-reuse` setting (b), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210454Z-65d7/report.yaml` |
| `E019-20261202T210558Z-8cda` (B-8 R `summary-reuse` setting (b), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210558Z-8cda/report.yaml` |
| `E019-20261202T210656Z-b5ab` (B-13 official judge of `65d7` (USD 0.0004)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210656Z-b5ab/report.yaml` |
| `E019-20261202T210658Z-bd75` (B-13 judge-score of `65d7`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210658Z-bd75/report.yaml` |
| `E019-20261202T210704Z-af4c` (B-8 R `summary-reuse` setting (b), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210704Z-af4c/report.yaml` |
| `E019-20261202T210724Z-2081` (B-14 evidence-score of `65d7`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T210724Z-2081/report.yaml` |
| `E019-20261202T211018Z-4e52` (B-13 official judge of `8cda` (USD 0.0010)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211018Z-4e52/report.yaml` |
| `E019-20261202T211020Z-3cfb` (B-13 judge-score of `8cda`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211020Z-3cfb/report.yaml` |
| `E019-20261202T211047Z-2f30` (B-14 evidence-score of `8cda`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211047Z-2f30/report.yaml` |
| `E019-20261202T211144Z-afa7` (B-13 official judge of `af4c` (USD 0.0007)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211144Z-afa7/report.yaml` |
| `E019-20261202T211147Z-c52b` (B-13 judge-score of `af4c`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211147Z-c52b/report.yaml` |
| `E019-20261202T211214Z-9d77` (B-14 evidence-score of `af4c`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211214Z-9d77/report.yaml` |
| `E019-20261202T211506Z-9d04` (B-13 official judge of `1a67` (USD 0.0157)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211506Z-9d04/report.yaml` |
| `E019-20261202T211521Z-ae65` (B-13 judge-score of `1a67`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211521Z-ae65/report.yaml` |
| `E019-20261202T211547Z-1b6c` (B-14 evidence-score of `1a67`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T211547Z-1b6c/report.yaml` |
| `E019-20261202T214654Z-ebb2` (B-2 R `grace-slots` setting (b), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T214654Z-ebb2/report.yaml` |
| `E019-20261202T214655Z-db25` (B-2 R `grace-slots` setting (a), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T214655Z-db25/report.yaml` |
| `E019-20261202T214942Z-9113` (B-2 R `grace-slots` setting (b), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T214942Z-9113/report.yaml` |
| `E019-20261202T215044Z-a5f8` (B-13 official judge of `ebb2` (USD 0.0084)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215044Z-a5f8/report.yaml` |
| `E019-20261202T215052Z-f034` (B-13 judge-score of `ebb2`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215052Z-f034/report.yaml` |
| `E019-20261202T215120Z-3aab` (B-14 evidence-score of `ebb2`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215120Z-3aab/report.yaml` |
| `E019-20261202T215125Z-d3bb` (B-2 R `grace-slots` setting (a), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215125Z-d3bb/report.yaml` |
| `E019-20261202T215232Z-7818` (B-2 R `grace-slots` setting (b), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215232Z-7818/report.yaml` |
| `E019-20261202T215418Z-f3f7` (B-13 official judge of `db25` (USD 0.0076)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215418Z-f3f7/report.yaml` |
| `E019-20261202T215426Z-a8a2` (B-13 judge-score of `db25`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215426Z-a8a2/report.yaml` |
| `E019-20261202T215455Z-b3a6` (B-14 evidence-score of `db25`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215455Z-b3a6/report.yaml` |
| `E019-20261202T215550Z-f86c` (B-13 official judge of `9113` (USD 0.0095)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215550Z-f86c/report.yaml` |
| `E019-20261202T215600Z-fa3f` (B-13 judge-score of `9113`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215600Z-fa3f/report.yaml` |
| `E019-20261202T215605Z-209b` (B-2 R `grace-slots` setting (a), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215605Z-209b/report.yaml` |
| `E019-20261202T215626Z-4c8b` (B-14 evidence-score of `9113`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215626Z-4c8b/report.yaml` |
| `E019-20261202T215920Z-f734` (B-13 official judge of `d3bb` (USD 0.0088)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T215920Z-f734/report.yaml` |
| `E019-20261202T220026Z-f588` (B-13 judge-score of `d3bb`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220026Z-f588/report.yaml` |
| `E019-20261202T220053Z-52a7` (B-14 evidence-score of `d3bb`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220053Z-52a7/report.yaml` |
| `E019-20261202T220058Z-cdb5` (B-6 W `slot-table` setting (a)) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220058Z-cdb5/report.yaml` |
| `E019-20261202T220146Z-3910` (B-13 official judge of `7818` (USD 0.0100)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220146Z-3910/report.yaml` |
| `E019-20261202T220156Z-e090` (B-13 judge-score of `7818`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220156Z-e090/report.yaml` |
| `E019-20261202T220223Z-c2d7` (B-14 evidence-score of `7818`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220223Z-c2d7/report.yaml` |
| `E019-20261202T220517Z-df01` (B-13 official judge of `209b` (USD 0.0089)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220517Z-df01/report.yaml` |
| `E019-20261202T220526Z-d6c1` (B-13 judge-score of `209b`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220526Z-d6c1/report.yaml` |
| `E019-20261202T220552Z-2fc4` (B-14 evidence-score of `209b`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T220552Z-2fc4/report.yaml` |
| `E019-20261202T225554Z-878e` (B-9 W `mem0` setting (a)) | 2026-12-02 | failed: AttributeError: 'str' object has no attribute 'get' | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T225554Z-878e/report.yaml` |
| `E019-20261202T225555Z-aec0` (B-3 R `grace-append-only` setting (a), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T225555Z-aec0/report.yaml` |
| `E019-20261202T225555Z-beed` (B-3 R `grace-append-only` setting (b), budget 256) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T225555Z-beed/report.yaml` |
| `E019-20261202T230434Z-c5ee` (B-3 R `grace-append-only` setting (a), budget 512) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T230434Z-c5ee/report.yaml` |
| `E019-20261202T230446Z-d93f` (B-13 official judge of `aec0` (USD 0.0125)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T230446Z-d93f/report.yaml` |
| `E019-20261202T230457Z-b0eb` (B-13 judge-score of `aec0`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T230457Z-b0eb/report.yaml` |
| `E019-20261202T230524Z-d6c8` (B-14 evidence-score of `aec0`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T230524Z-d6c8/report.yaml` |
| `E019-20261202T231358Z-03ca` (B-3 R `grace-append-only` setting (a), budget 1024) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T231358Z-03ca/report.yaml` |
| `E019-20261202T231419Z-f642` (B-13 official judge of `c5ee` (USD 0.0159)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T231419Z-f642/report.yaml` |
| `E019-20261202T231433Z-e3a0` (B-13 judge-score of `c5ee`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T231433Z-e3a0/report.yaml` |
| `E019-20261202T231500Z-ac9c` (B-14 evidence-score of `c5ee`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T231500Z-ac9c/report.yaml` |
| `E019-20261202T232358Z-e575` (B-8 W `summary-reuse` setting (a)) | 2026-12-02 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T232358Z-e575/report.yaml` |
| `E019-20261202T232555Z-a05b` (B-13 official judge of `03ca` (USD 0.0152)) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T232555Z-a05b/report.yaml` |
| `E019-20261202T232608Z-6baa` (B-13 judge-score of `03ca`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T232608Z-6baa/report.yaml` |
| `E019-20261202T232635Z-d34c` (B-14 evidence-score of `03ca`) | 2026-12-02 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261202T232635Z-d34c/report.yaml` |
| `E019-20261203T001856Z-4870` (B-6 R `slot-table` setting (a), budget 256) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T001856Z-4870/report.yaml` |
| `E019-20261203T002016Z-d6d5` (B-6 R `slot-table` setting (a), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002016Z-d6d5/report.yaml` |
| `E019-20261203T002130Z-84a0` (B-13 official judge of `4870` (USD 0.0005)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002130Z-84a0/report.yaml` |
| `E019-20261203T002132Z-fa7d` (B-13 judge-score of `4870`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002132Z-fa7d/report.yaml` |
| `E019-20261203T002142Z-fbd9` (B-6 R `slot-table` setting (a), budget 1024) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002142Z-fbd9/report.yaml` |
| `E019-20261203T002200Z-e54a` (B-14 evidence-score of `4870`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002200Z-e54a/report.yaml` |
| `E019-20261203T002455Z-2a54` (B-13 official judge of `d6d5` (USD 0.0007)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002455Z-2a54/report.yaml` |
| `E019-20261203T002457Z-f5b8` (B-13 judge-score of `d6d5`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002457Z-f5b8/report.yaml` |
| `E019-20261203T002524Z-cc83` (B-14 evidence-score of `d6d5`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002524Z-cc83/report.yaml` |
| `E019-20261203T002619Z-8fe5` (B-13 official judge of `fbd9` (USD 0.0012)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002619Z-8fe5/report.yaml` |
| `E019-20261203T002622Z-a095` (B-13 judge-score of `fbd9`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002622Z-a095/report.yaml` |
| `E019-20261203T002650Z-a2fc` (B-14 evidence-score of `fbd9`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T002650Z-a2fc/report.yaml` |
| `E019-20261203T021623Z-d9c4` (B-1 R `grace` setting (b), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T021623Z-d9c4/report.yaml` |
| `E019-20261203T021744Z-6b65` (B-13 official judge of `ca99` (USD 0.0147)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T021744Z-6b65/report.yaml` |
| `E019-20261203T021758Z-0c30` (B-13 judge-score of `ca99`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T021758Z-0c30/report.yaml` |
| `E019-20261203T021824Z-ddc7` (B-14 evidence-score of `ca99`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T021824Z-ddc7/report.yaml` |
| `E019-20261203T022055Z-8995` (B-8 R `summary-reuse` setting (a), budget 256) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022055Z-8995/report.yaml` |
| `E019-20261203T022212Z-6cd8` (B-8 R `summary-reuse` setting (a), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022212Z-6cd8/report.yaml` |
| `E019-20261203T022318Z-60d3` (B-13 official judge of `8995` (USD 0.0005)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022318Z-60d3/report.yaml` |
| `E019-20261203T022320Z-d6ff` (B-13 judge-score of `8995`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022320Z-d6ff/report.yaml` |
| `E019-20261203T022331Z-2489` (B-8 R `summary-reuse` setting (a), budget 1024) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022331Z-2489/report.yaml` |
| `E019-20261203T022347Z-7a6a` (B-14 evidence-score of `8995`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022347Z-7a6a/report.yaml` |
| `E019-20261203T022639Z-c60a` (B-13 official judge of `6cd8` (USD 0.0007)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022639Z-c60a/report.yaml` |
| `E019-20261203T022642Z-df05` (B-13 judge-score of `6cd8`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022642Z-df05/report.yaml` |
| `E019-20261203T022708Z-7bcb` (B-14 evidence-score of `6cd8`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022708Z-7bcb/report.yaml` |
| `E019-20261203T022801Z-cdc8` (B-13 official judge of `2489` (USD 0.0012)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022801Z-cdc8/report.yaml` |
| `E019-20261203T022804Z-613b` (B-13 judge-score of `2489`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022804Z-613b/report.yaml` |
| `E019-20261203T022830Z-5059` (B-14 evidence-score of `2489`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T022830Z-5059/report.yaml` |
| `E019-20261203T031456Z-701f` (B-7 R `summary-rewrite` setting (b), budget 256) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031456Z-701f/report.yaml` |
| `E019-20261203T031555Z-8cdd` (B-7 R `summary-rewrite` setting (b), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031555Z-8cdd/report.yaml` |
| `E019-20261203T031655Z-eccd` (B-7 R `summary-rewrite` setting (b), budget 1024) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031655Z-eccd/report.yaml` |
| `E019-20261203T031724Z-7910` (B-13 official judge of `701f` (USD 0.0003)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031724Z-7910/report.yaml` |
| `E019-20261203T031726Z-fb68` (B-13 judge-score of `701f`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031726Z-fb68/report.yaml` |
| `E019-20261203T031752Z-ee3b` (B-14 evidence-score of `701f`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031752Z-ee3b/report.yaml` |
| `E019-20261203T031846Z-4a97` (B-13 official judge of `8cdd` (USD 0.0004)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031846Z-4a97/report.yaml` |
| `E019-20261203T031848Z-c339` (B-13 judge-score of `8cdd`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031848Z-c339/report.yaml` |
| `E019-20261203T031914Z-85c2` (B-14 evidence-score of `8cdd`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T031914Z-85c2/report.yaml` |
| `E019-20261203T032207Z-4372` (B-13 official judge of `eccd` (USD 0.0004)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T032207Z-4372/report.yaml` |
| `E019-20261203T032210Z-5438` (B-13 judge-score of `eccd`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T032210Z-5438/report.yaml` |
| `E019-20261203T032236Z-e7bf` (B-14 evidence-score of `eccd`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T032236Z-e7bf/report.yaml` |
| `E019-20261203T081028Z-1a10` (B-9 W `mem0` setting (a)) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T081028Z-1a10/report.yaml` |
| `E019-20261203T081028Z-3936` (B-9 W `mem0` setting (b)) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T081028Z-3936/report.yaml` |
| `E019-20261203T091517Z-ecad` (B-1 R `grace` setting (b), budget 1024) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T091517Z-ecad/report.yaml` |
| `E019-20261203T091534Z-c54a` (B-13 official judge of `d9c4` (USD 0.0164)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T091534Z-c54a/report.yaml` |
| `E019-20261203T091550Z-705e` (B-13 judge-score of `d9c4`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T091550Z-705e/report.yaml` |
| `E019-20261203T091617Z-44a9` (B-14 evidence-score of `d9c4`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T091617Z-44a9/report.yaml` |
| `E019-20261203T112708Z-1d23` (B-3 R `grace-append-only` setting (b), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T112708Z-1d23/report.yaml` |
| `E019-20261203T112714Z-3f06` (B-13 official judge of `beed` (USD 0.0148)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T112714Z-3f06/report.yaml` |
| `E019-20261203T112734Z-e298` (B-13 judge-score of `beed`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T112734Z-e298/report.yaml` |
| `E019-20261203T112803Z-23b2` (B-14 evidence-score of `beed`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T112803Z-23b2/report.yaml` |
| `E019-20261203T164438Z-cc97` (B-9 R `mem0` setting (b), budget 256) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T164438Z-cc97/report.yaml` |
| `E019-20261203T164808Z-d656` (B-9 R `mem0` setting (b), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T164808Z-d656/report.yaml` |
| `E019-20261203T164901Z-1ff7` (B-13 official judge of `cc97` (USD 0.0157)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T164901Z-1ff7/report.yaml` |
| `E019-20261203T164916Z-50d0` (B-13 judge-score of `cc97`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T164916Z-50d0/report.yaml` |
| `E019-20261203T164944Z-f698` (B-14 evidence-score of `cc97`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T164944Z-f698/report.yaml` |
| `E019-20261203T164946Z-2051` (B-4 R `grace-template` setting (b), budget 256) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T164946Z-2051/report.yaml` |
| `E019-20261203T165152Z-efb0` (B-9 R `mem0` setting (b), budget 1024) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165152Z-efb0/report.yaml` |
| `E019-20261203T165241Z-8bbd` (B-13 official judge of `ecad` (USD 0.0175)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165241Z-8bbd/report.yaml` |
| `E019-20261203T165257Z-e704` (B-13 judge-score of `ecad`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165257Z-e704/report.yaml` |
| `E019-20261203T165325Z-dff6` (B-14 evidence-score of `ecad`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165325Z-dff6/report.yaml` |
| `E019-20261203T165423Z-05d8` (B-13 official judge of `d656` (USD 0.0184)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165423Z-05d8/report.yaml` |
| `E019-20261203T165440Z-1627` (B-13 judge-score of `d656`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165440Z-1627/report.yaml` |
| `E019-20261203T165508Z-7824` (B-14 evidence-score of `d656`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165508Z-7824/report.yaml` |
| `E019-20261203T165803Z-7528` (B-13 official judge of `efb0` (USD 0.0180)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165803Z-7528/report.yaml` |
| `E019-20261203T165820Z-9517` (B-13 judge-score of `efb0`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165820Z-9517/report.yaml` |
| `E019-20261203T165847Z-0835` (B-14 evidence-score of `efb0`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T165847Z-0835/report.yaml` |
| `E019-20261203T230611Z-27fb` (B-3 R `grace-append-only` setting (b), budget 1024) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T230611Z-27fb/report.yaml` |
| `E019-20261203T230744Z-8f74` (B-13 official judge of `1d23` (USD 0.0164)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T230744Z-8f74/report.yaml` |
| `E019-20261203T230759Z-5cb5` (B-13 judge-score of `1d23`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T230759Z-5cb5/report.yaml` |
| `E019-20261203T230826Z-ca40` (B-14 evidence-score of `1d23`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T230826Z-ca40/report.yaml` |
| `E019-20261203T234334Z-7cc2` (B-4 R `grace-template` setting (b), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T234334Z-7cc2/report.yaml` |
| `E019-20261203T234521Z-a5fc` (B-13 official judge of `2051` (USD 0.0146)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T234521Z-a5fc/report.yaml` |
| `E019-20261203T234535Z-7ed5` (B-13 judge-score of `2051`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T234535Z-7ed5/report.yaml` |
| `E019-20261203T234603Z-287e` (B-14 evidence-score of `2051`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T234603Z-287e/report.yaml` |
| `E019-20261203T235025Z-8ec6` (B-9 R `mem0` setting (a), budget 256) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235025Z-8ec6/report.yaml` |
| `E019-20261203T235407Z-8030` (B-9 R `mem0` setting (a), budget 512) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235407Z-8030/report.yaml` |
| `E019-20261203T235458Z-889c` (B-13 official judge of `8ec6` (USD 0.0147)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235458Z-889c/report.yaml` |
| `E019-20261203T235511Z-1a95` (B-13 judge-score of `8ec6`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235511Z-1a95/report.yaml` |
| `E019-20261203T235539Z-9b9c` (B-14 evidence-score of `8ec6`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235539Z-9b9c/report.yaml` |
| `E019-20261203T235804Z-e288` (B-9 R `mem0` setting (a), budget 1024) | 2026-12-03 | completed; post-run: no infrastructure failure | `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235804Z-e288/report.yaml` |
| `E019-20261203T235835Z-1c45` (B-13 official judge of `8030` (USD 0.0170)) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235835Z-1c45/report.yaml` |
| `E019-20261203T235849Z-9762` (B-13 judge-score of `8030`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235849Z-9762/report.yaml` |
| `E019-20261203T235916Z-bc66` (B-14 evidence-score of `8030`) | 2026-12-03 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261203T235916Z-bc66/report.yaml` |
| `E019-20261204T000409Z-b7f5` (B-13 official judge of `e288` (USD 0.0174)) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T000409Z-b7f5/report.yaml` |
| `E019-20261204T000424Z-d52e` (B-13 judge-score of `e288`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T000424Z-d52e/report.yaml` |
| `E019-20261204T000450Z-0a62` (B-14 evidence-score of `e288`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T000450Z-0a62/report.yaml` |
| `E019-20261204T002553Z-01be` (B-10 S `full-history-cached` qwen3.5-27b, budget full) | 2026-12-04 | completed; post-run: no infrastructure failure | `321c0c39c41dbc432968073a80cc60d70e3d7ba5` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T002553Z-01be/report.yaml` |
| `E019-20261204T010544Z-a1e6` (B-13 official judge of `01be` (USD 0.0105)) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T010544Z-a1e6/report.yaml` |
| `E019-20261204T010555Z-d965` (B-13 judge-score of `01be`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T010555Z-d965/report.yaml` |
| `E019-20261204T010621Z-2ceb` (B-14 evidence-score of `01be`) | 2026-12-04 | failed: EvaluationError: unparsable_line: 71 | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T010621Z-2ceb/report.yaml` |
| `E019-20261204T063527Z-f4ab` (B-4 R `grace-template` setting (b), budget 1024) | 2026-12-04 | completed; post-run: no infrastructure failure | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T063527Z-f4ab/report.yaml` |
| `E019-20261204T063720Z-3a4f` (B-13 official judge of `7cc2` (USD 0.0167)) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T063720Z-3a4f/report.yaml` |
| `E019-20261204T063737Z-06a0` (B-13 judge-score of `7cc2`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T063737Z-06a0/report.yaml` |
| `E019-20261204T063805Z-9ec4` (B-14 evidence-score of `7cc2`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T063805Z-9ec4/report.yaml` |
| `E019-20261204T103701Z-1ca8` (B-13 official judge of `27fb` (USD 0.0176)) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T103701Z-1ca8/report.yaml` |
| `E019-20261204T103719Z-6b74` (B-13 judge-score of `27fb`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T103719Z-6b74/report.yaml` |
| `E019-20261204T103745Z-d528` (B-14 evidence-score of `27fb`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T103745Z-d528/report.yaml` |
| `E019-20261204T132841Z-f704` (B-13 official judge of `f4ab` (USD 0.0177)) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T132841Z-f704/report.yaml` |
| `E019-20261204T132910Z-5133` (B-13 judge-score of `f4ab`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T132910Z-5133/report.yaml` |
| `E019-20261204T132937Z-8c9c` (B-14 evidence-score of `f4ab`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T132937Z-8c9c/report.yaml` |
| `E019-20261204T140440Z-37cc` (B-11 S `full-history-cached` gemma-4-31b-it, budget full) | 2026-12-04 | completed; post-run: no infrastructure failure | `321c0c39c41dbc432968073a80cc60d70e3d7ba5` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T140440Z-37cc/report.yaml` |
| `E019-20261204T145733Z-5d34` (B-14 evidence-score of `01be`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T145733Z-5d34/report.yaml` |
| `E019-20261204T151033Z-cfef` (B-13 official judge of `37cc` (USD 0.0204)) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151033Z-cfef/report.yaml` |
| `E019-20261204T151101Z-a931` (B-13 judge-score of `37cc`) | 2026-12-04 | completed | `f8f7255e3421a078501bf090a1cad53884c60b47` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151101Z-a931/report.yaml` |
| `E019-20261204T151128Z-03ba` (B-14 evidence-score of `37cc`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151128Z-03ba/report.yaml` |
| `E019-20261204T151556Z-a3bb` (B-12 blind judge of `3563`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151556Z-a3bb/report.yaml` |
| `E019-20261204T151559Z-d0d0` (B-12 judge-score of `3563`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151559Z-d0d0/report.yaml` |
| `E019-20261204T151652Z-232b` (B-12 blind judge of `ca99`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151652Z-232b/report.yaml` |
| `E019-20261204T151655Z-c9b5` (B-12 judge-score of `ca99`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151655Z-c9b5/report.yaml` |
| `E019-20261204T151747Z-5256` (B-12 blind judge of `27cd`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151747Z-5256/report.yaml` |
| `E019-20261204T151751Z-88a1` (B-12 judge-score of `27cd`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151751Z-88a1/report.yaml` |
| `E019-20261204T151843Z-3769` (B-12 blind judge of `286c`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151843Z-3769/report.yaml` |
| `E019-20261204T151847Z-6ef1` (B-12 judge-score of `286c`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151847Z-6ef1/report.yaml` |
| `E019-20261204T151939Z-fcbf` (B-12 blind judge of `534c`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151939Z-fcbf/report.yaml` |
| `E019-20261204T151943Z-8b79` (B-12 judge-score of `534c`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T151943Z-8b79/report.yaml` |
| `E019-20261204T152035Z-f490` (B-12 blind judge of `fd0e`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152035Z-f490/report.yaml` |
| `E019-20261204T152038Z-22e9` (B-12 judge-score of `fd0e`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152038Z-22e9/report.yaml` |
| `E019-20261204T152130Z-57f3` (B-12 blind judge of `56e9`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152130Z-57f3/report.yaml` |
| `E019-20261204T152134Z-5639` (B-12 judge-score of `56e9`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152134Z-5639/report.yaml` |
| `E019-20261204T152227Z-6d96` (B-12 blind judge of `2f19`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152227Z-6d96/report.yaml` |
| `E019-20261204T152231Z-4731` (B-12 judge-score of `2f19`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152231Z-4731/report.yaml` |
| `E019-20261204T152324Z-d132` (B-12 blind judge of `0110`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152324Z-d132/report.yaml` |
| `E019-20261204T152327Z-4937` (B-12 judge-score of `0110`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152327Z-4937/report.yaml` |
| `E019-20261204T152419Z-07dd` (B-12 blind judge of `2823`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152419Z-07dd/report.yaml` |
| `E019-20261204T152423Z-8e5f` (B-12 judge-score of `2823`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152423Z-8e5f/report.yaml` |
| `E019-20261204T152516Z-175c` (B-12 blind judge of `79c3`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152516Z-175c/report.yaml` |
| `E019-20261204T152520Z-bec4` (B-12 judge-score of `79c3`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152520Z-bec4/report.yaml` |
| `E019-20261204T152613Z-c10f` (B-12 blind judge of `e57f`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152613Z-c10f/report.yaml` |
| `E019-20261204T152615Z-09a7` (B-12 judge-score of `e57f`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152615Z-09a7/report.yaml` |
| `E019-20261204T152708Z-e006` (B-12 blind judge of `046e`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152708Z-e006/report.yaml` |
| `E019-20261204T152710Z-dd01` (B-12 judge-score of `046e`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152710Z-dd01/report.yaml` |
| `E019-20261204T152802Z-2feb` (B-12 blind judge of `245b`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152802Z-2feb/report.yaml` |
| `E019-20261204T152804Z-043c` (B-12 judge-score of `245b`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152804Z-043c/report.yaml` |
| `E019-20261204T152858Z-e6d8` (B-12 blind judge of `f47e`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152858Z-e6d8/report.yaml` |
| `E019-20261204T152901Z-fc79` (B-12 judge-score of `f47e`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152901Z-fc79/report.yaml` |
| `E019-20261204T152954Z-d545` (B-12 blind judge of `1a67`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152954Z-d545/report.yaml` |
| `E019-20261204T152957Z-717c` (B-12 judge-score of `1a67`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T152957Z-717c/report.yaml` |
| `E019-20261204T153049Z-3601` (B-12 blind judge of `65d7`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153049Z-3601/report.yaml` |
| `E019-20261204T153052Z-06bf` (B-12 judge-score of `65d7`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153052Z-06bf/report.yaml` |
| `E019-20261204T153143Z-e828` (B-12 blind judge of `8cda`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153143Z-e828/report.yaml` |
| `E019-20261204T153146Z-e6fc` (B-12 judge-score of `8cda`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153146Z-e6fc/report.yaml` |
| `E019-20261204T153237Z-15f5` (B-12 blind judge of `af4c`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153237Z-15f5/report.yaml` |
| `E019-20261204T153239Z-1d16` (B-12 judge-score of `af4c`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153239Z-1d16/report.yaml` |
| `E019-20261204T153331Z-7d88` (B-12 blind judge of `ebb2`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153331Z-7d88/report.yaml` |
| `E019-20261204T153334Z-44ff` (B-12 judge-score of `ebb2`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153334Z-44ff/report.yaml` |
| `E019-20261204T153426Z-bde9` (B-12 blind judge of `db25`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153426Z-bde9/report.yaml` |
| `E019-20261204T153429Z-d460` (B-12 judge-score of `db25`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153429Z-d460/report.yaml` |
| `E019-20261204T153521Z-2048` (B-12 blind judge of `9113`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153521Z-2048/report.yaml` |
| `E019-20261204T153524Z-2444` (B-12 judge-score of `9113`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153524Z-2444/report.yaml` |
| `E019-20261204T153616Z-2ec8` (B-12 blind judge of `d3bb`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153616Z-2ec8/report.yaml` |
| `E019-20261204T153619Z-ff71` (B-12 judge-score of `d3bb`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153619Z-ff71/report.yaml` |
| `E019-20261204T153710Z-5341` (B-12 blind judge of `7818`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153710Z-5341/report.yaml` |
| `E019-20261204T153713Z-09b9` (B-12 judge-score of `7818`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153713Z-09b9/report.yaml` |
| `E019-20261204T153805Z-5351` (B-12 blind judge of `209b`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153805Z-5351/report.yaml` |
| `E019-20261204T153808Z-43a3` (B-12 judge-score of `209b`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153808Z-43a3/report.yaml` |
| `E019-20261204T153901Z-d232` (B-12 blind judge of `aec0`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153901Z-d232/report.yaml` |
| `E019-20261204T153904Z-d315` (B-12 judge-score of `aec0`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153904Z-d315/report.yaml` |
| `E019-20261204T153957Z-04d9` (B-12 blind judge of `beed`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T153957Z-04d9/report.yaml` |
| `E019-20261204T154001Z-b60f` (B-12 judge-score of `beed`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154001Z-b60f/report.yaml` |
| `E019-20261204T154053Z-b9f6` (B-12 blind judge of `c5ee`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154053Z-b9f6/report.yaml` |
| `E019-20261204T154057Z-e016` (B-12 judge-score of `c5ee`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154057Z-e016/report.yaml` |
| `E019-20261204T154149Z-0fc2` (B-12 blind judge of `03ca`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154149Z-0fc2/report.yaml` |
| `E019-20261204T154153Z-4079` (B-12 judge-score of `03ca`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154153Z-4079/report.yaml` |
| `E019-20261204T154245Z-6236` (B-12 blind judge of `4870`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154245Z-6236/report.yaml` |
| `E019-20261204T154248Z-33ea` (B-12 judge-score of `4870`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154248Z-33ea/report.yaml` |
| `E019-20261204T154340Z-ce54` (B-12 blind judge of `d6d5`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154340Z-ce54/report.yaml` |
| `E019-20261204T154343Z-2772` (B-12 judge-score of `d6d5`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154343Z-2772/report.yaml` |
| `E019-20261204T154435Z-68b8` (B-12 blind judge of `fbd9`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154435Z-68b8/report.yaml` |
| `E019-20261204T154437Z-45cc` (B-12 judge-score of `fbd9`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154437Z-45cc/report.yaml` |
| `E019-20261204T154530Z-b0a9` (B-12 blind judge of `d9c4`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154530Z-b0a9/report.yaml` |
| `E019-20261204T154534Z-c136` (B-12 judge-score of `d9c4`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154534Z-c136/report.yaml` |
| `E019-20261204T154627Z-ce69` (B-12 blind judge of `8995`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154627Z-ce69/report.yaml` |
| `E019-20261204T154630Z-110a` (B-12 judge-score of `8995`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154630Z-110a/report.yaml` |
| `E019-20261204T154723Z-e298` (B-12 blind judge of `6cd8`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154723Z-e298/report.yaml` |
| `E019-20261204T154726Z-7813` (B-12 judge-score of `6cd8`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154726Z-7813/report.yaml` |
| `E019-20261204T154818Z-32f8` (B-12 blind judge of `2489`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154818Z-32f8/report.yaml` |
| `E019-20261204T154821Z-4d3c` (B-12 judge-score of `2489`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154821Z-4d3c/report.yaml` |
| `E019-20261204T154912Z-cfd8` (B-12 blind judge of `701f`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154912Z-cfd8/report.yaml` |
| `E019-20261204T154915Z-3410` (B-12 judge-score of `701f`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T154915Z-3410/report.yaml` |
| `E019-20261204T155008Z-18f0` (B-12 blind judge of `8cdd`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155008Z-18f0/report.yaml` |
| `E019-20261204T155011Z-6345` (B-12 judge-score of `8cdd`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155011Z-6345/report.yaml` |
| `E019-20261204T155103Z-edb4` (B-12 blind judge of `eccd`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155103Z-edb4/report.yaml` |
| `E019-20261204T155106Z-dbd9` (B-12 judge-score of `eccd`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155106Z-dbd9/report.yaml` |
| `E019-20261204T155157Z-a0f0` (B-12 blind judge of `ecad`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155157Z-a0f0/report.yaml` |
| `E019-20261204T155201Z-b5da` (B-12 judge-score of `ecad`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155201Z-b5da/report.yaml` |
| `E019-20261204T155253Z-e35d` (B-12 blind judge of `1d23`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155253Z-e35d/report.yaml` |
| `E019-20261204T155256Z-6ac7` (B-12 judge-score of `1d23`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155256Z-6ac7/report.yaml` |
| `E019-20261204T155348Z-1f33` (B-12 blind judge of `cc97`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155348Z-1f33/report.yaml` |
| `E019-20261204T155352Z-8d5f` (B-12 judge-score of `cc97`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155352Z-8d5f/report.yaml` |
| `E019-20261204T155443Z-3c3c` (B-12 blind judge of `d656`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155443Z-3c3c/report.yaml` |
| `E019-20261204T155447Z-d9bb` (B-12 judge-score of `d656`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155447Z-d9bb/report.yaml` |
| `E019-20261204T155540Z-c8b5` (B-12 blind judge of `2051`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155540Z-c8b5/report.yaml` |
| `E019-20261204T155543Z-d715` (B-12 judge-score of `2051`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155543Z-d715/report.yaml` |
| `E019-20261204T155635Z-4288` (B-12 blind judge of `efb0`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155635Z-4288/report.yaml` |
| `E019-20261204T155639Z-f709` (B-12 judge-score of `efb0`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155639Z-f709/report.yaml` |
| `E019-20261204T155730Z-80f3` (B-12 blind judge of `27fb`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155730Z-80f3/report.yaml` |
| `E019-20261204T155734Z-8970` (B-12 judge-score of `27fb`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155734Z-8970/report.yaml` |
| `E019-20261204T155826Z-bba1` (B-12 blind judge of `7cc2`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155826Z-bba1/report.yaml` |
| `E019-20261204T155830Z-9eec` (B-12 judge-score of `7cc2`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155830Z-9eec/report.yaml` |
| `E019-20261204T155922Z-2341` (B-12 blind judge of `8ec6`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155922Z-2341/report.yaml` |
| `E019-20261204T155926Z-0e66` (B-12 judge-score of `8ec6`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T155926Z-0e66/report.yaml` |
| `E019-20261204T160018Z-13ab` (B-12 blind judge of `8030`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160018Z-13ab/report.yaml` |
| `E019-20261204T160022Z-7d66` (B-12 judge-score of `8030`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160022Z-7d66/report.yaml` |
| `E019-20261204T160115Z-d177` (B-12 blind judge of `e288`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160115Z-d177/report.yaml` |
| `E019-20261204T160119Z-528c` (B-12 judge-score of `e288`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160119Z-528c/report.yaml` |
| `E019-20261204T160211Z-55e9` (B-12 blind judge of `01be`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160211Z-55e9/report.yaml` |
| `E019-20261204T160215Z-deef` (B-12 judge-score of `01be`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160215Z-deef/report.yaml` |
| `E019-20261204T160307Z-0f16` (B-12 blind judge of `f4ab`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160307Z-0f16/report.yaml` |
| `E019-20261204T160311Z-ccbd` (B-12 judge-score of `f4ab`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160311Z-ccbd/report.yaml` |
| `E019-20261204T160405Z-653e` (B-12 blind judge of `37cc`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160405Z-653e/report.yaml` |
| `E019-20261204T160409Z-79bc` (B-12 judge-score of `37cc`) | 2026-12-04 | completed | `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` | `runs/E019/artifacts/m02-E019/E019/E019-20261204T160409Z-79bc/report.yaml` |

### Attempts

Every attempt of every formal run is listed here, completed or failed. A cell is run again only after an infrastructure failure (protocol section 7); the first completed run is the registered one. The driver lists the earlier attempts of a cell before it starts and records them in `formal-run.json` of the new run directory.

| Run ID | Cell | Started (UTC) | Status | Reason, if not the first attempt |
| --- | --- | --- | --- | --- |
| `E019-20261202T012058Z-66b4` | A-1 (ingest, shard 1/1) | 2026-12-02 01:20:58 | completed, registered | first attempt |
| `E019-20261202T043836Z-9163` | A-2 (probe) | 2026-12-02 04:38:36 | completed | first attempt |

Part B (formal root `runs/E019/artifacts/m02-E019/E019/`; all 330 run directories, final state 2026-12-04, generated from `run.json`, `formal-run.json` and `formal-postrun.json` of each run). Code: `f8f7255e3421a078501bf090a1cad53884c60b47` for every run up to the B-9 write sides and their official judges; `06f18624ec5d073db8f3510dcfe4dd47b5d589f8` for the `mem0` reruns and their reads (D012 (34), (35)); `321c0c39c41dbc432968073a80cc60d70e3d7ba5` for B-10 and B-11; `de7b0575cdcc284b22cfb07d2d34c19f554d96d2` for the B-12 blind judge and judge-score runs and the evidence-scores of B-10 and B-11 (D012 (40)); the Runs table gives the SHA of each run. "Post-run" is the verdict of `formal-postrun.json` (D012 Log readings 26 and 32). Short IDs (the last four characters) name runs of this root.

| Run ID | Cell | Started (UTC) | Status | Reason, if not the first attempt |
| --- | --- | --- | --- | --- |
| `E019-20261202T192101Z-3563` | B-1 R `grace` setting (a), budget 256 | 2026-12-02 19:21:01 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T192101Z-ca99` | B-1 R `grace` setting (b), budget 256 | 2026-12-02 19:21:01 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T192156Z-a87f` | B-3 W `grace-append-only` (shared) | 2026-12-02 19:21:56 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T192156Z-d10f` | B-2 W `grace-slots` (shared) | 2026-12-02 19:21:56 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T192330Z-d947` | B-6 W `slot-table` setting (b) | 2026-12-02 19:23:30 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T192331Z-8e0b` | B-7 W `summary-rewrite` setting (b) | 2026-12-02 19:23:31 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T192930Z-27cd` | B-1 R `grace` setting (a), budget 512 | 2026-12-02 19:29:30 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T193221Z-7daf` | B-13 official judge of `3563` (USD 0.0131) | 2026-12-02 19:32:22 | completed | first attempt |
| `E019-20261202T193234Z-3e03` | B-13 judge-score of `3563` | 2026-12-02 19:32:34 | completed | first attempt |
| `E019-20261202T193300Z-12b9` | B-14 evidence-score of `3563` | 2026-12-02 19:33:00 | completed | first attempt |
| `E019-20261202T193833Z-286c` | B-1 R `grace` setting (a), budget 1024 | 2026-12-02 19:38:33 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T193842Z-5811` | B-13 official judge of `27cd` (USD 0.0158) | 2026-12-02 19:38:42 | completed | first attempt |
| `E019-20261202T193854Z-4979` | B-13 judge-score of `27cd` | 2026-12-02 19:38:54 | completed | first attempt |
| `E019-20261202T193920Z-c21c` | B-14 evidence-score of `27cd` | 2026-12-02 19:39:20 | completed | first attempt |
| `E019-20261202T194153Z-534c` | B-5 S `rrf` setting (b), budget 256 | 2026-12-02 19:41:53 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T194153Z-fd0e` | B-5 S `rrf` setting (a), budget 256 | 2026-12-02 19:41:53 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T194841Z-56e9` | B-4 R `grace-template` setting (a), budget 256 | 2026-12-02 19:48:41 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T195013Z-ad89` | B-13 official judge of `286c` (USD 0.0151) | 2026-12-02 19:50:13 | completed | first attempt |
| `E019-20261202T195026Z-f468` | B-13 judge-score of `286c` | 2026-12-02 19:50:26 | completed | first attempt |
| `E019-20261202T195052Z-4644` | B-14 evidence-score of `286c` | 2026-12-02 19:50:52 | completed | first attempt |
| `E019-20261202T195715Z-2f19` | B-4 R `grace-template` setting (a), budget 512 | 2026-12-02 19:57:15 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T195746Z-6409` | B-13 official judge of `56e9` (USD 0.0132) | 2026-12-02 19:57:46 | completed | first attempt |
| `E019-20261202T195757Z-9b74` | B-13 judge-score of `56e9` | 2026-12-02 19:57:57 | completed | first attempt |
| `E019-20261202T195823Z-912e` | B-14 evidence-score of `56e9` | 2026-12-02 19:58:23 | completed | first attempt |
| `E019-20261202T200624Z-0110` | B-4 R `grace-template` setting (a), budget 1024 | 2026-12-02 20:06:25 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T200716Z-4f28` | B-13 official judge of `2f19` (USD 0.0159) | 2026-12-02 20:07:16 | completed | first attempt |
| `E019-20261202T200728Z-b6c2` | B-13 judge-score of `2f19` | 2026-12-02 20:07:28 | completed | first attempt |
| `E019-20261202T200755Z-41b4` | B-14 evidence-score of `2f19` | 2026-12-02 20:07:55 | completed | first attempt |
| `E019-20261202T200801Z-2823` | B-5 S `rrf` setting (b), budget 512 | 2026-12-02 20:08:01 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T201049Z-409e` | B-13 official judge of `534c` (USD 0.0160) | 2026-12-02 20:10:49 | completed | first attempt |
| `E019-20261202T201102Z-5c42` | B-13 judge-score of `534c` | 2026-12-02 20:11:03 | completed | first attempt |
| `E019-20261202T201129Z-afe8` | B-14 evidence-score of `534c` | 2026-12-02 20:11:29 | completed | first attempt |
| `E019-20261202T201131Z-79c3` | B-5 S `rrf` setting (a), budget 512 | 2026-12-02 20:11:31 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T201339Z-3e3b` | B-8 W `summary-reuse` setting (b) | 2026-12-02 20:13:39 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T201354Z-e57f` | B-6 R `slot-table` setting (b), budget 256 | 2026-12-02 20:13:54 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T201424Z-85d4` | B-13 official judge of `fd0e` (USD 0.0141) | 2026-12-02 20:14:24 | completed | first attempt |
| `E019-20261202T201436Z-163a` | B-13 judge-score of `fd0e` | 2026-12-02 20:14:36 | completed | first attempt |
| `E019-20261202T201501Z-046e` | B-6 R `slot-table` setting (b), budget 512 | 2026-12-02 20:15:01 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T201502Z-88d9` | B-14 evidence-score of `fd0e` | 2026-12-02 20:15:02 | completed | first attempt |
| `E019-20261202T201610Z-245b` | B-6 R `slot-table` setting (b), budget 1024 | 2026-12-02 20:16:10 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T201756Z-42e8` | B-13 official judge of `0110` (USD 0.0150) | 2026-12-02 20:17:56 | completed | first attempt |
| `E019-20261202T201808Z-4136` | B-13 judge-score of `0110` | 2026-12-02 20:18:08 | completed | first attempt |
| `E019-20261202T201834Z-6001` | B-14 evidence-score of `0110` | 2026-12-02 20:18:34 | completed | first attempt |
| `E019-20261202T201927Z-1475` | B-13 official judge of `e57f` (USD 0.0004) | 2026-12-02 20:19:27 | completed | first attempt |
| `E019-20261202T201929Z-a659` | B-13 judge-score of `e57f` | 2026-12-02 20:19:29 | completed | first attempt |
| `E019-20261202T201955Z-b884` | B-14 evidence-score of `e57f` | 2026-12-02 20:19:55 | completed | first attempt |
| `E019-20261202T202047Z-b66b` | B-13 official judge of `046e` (USD 0.0005) | 2026-12-02 20:20:47 | completed | first attempt |
| `E019-20261202T202049Z-b597` | B-13 judge-score of `046e` | 2026-12-02 20:20:49 | completed | first attempt |
| `E019-20261202T202115Z-2955` | B-14 evidence-score of `046e` | 2026-12-02 20:21:15 | completed | first attempt |
| `E019-20261202T202209Z-1679` | B-13 official judge of `245b` (USD 0.0010) | 2026-12-02 20:22:09 | completed | first attempt |
| `E019-20261202T202211Z-3e19` | B-13 judge-score of `245b` | 2026-12-02 20:22:11 | completed | first attempt |
| `E019-20261202T202237Z-5c2b` | B-14 evidence-score of `245b` | 2026-12-02 20:22:37 | completed | first attempt |
| `E019-20261202T203333Z-f47e` | B-5 S `rrf` setting (b), budget 1024 | 2026-12-02 20:33:33 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T203530Z-2d78` | B-13 official judge of `2823` (USD 0.0173) | 2026-12-02 20:35:30 | completed | first attempt |
| `E019-20261202T203544Z-1bae` | B-13 judge-score of `2823` | 2026-12-02 20:35:44 | completed | first attempt |
| `E019-20261202T203610Z-febb` | B-14 evidence-score of `2823` | 2026-12-02 20:36:10 | completed | first attempt |
| `E019-20261202T204124Z-1a67` | B-5 S `rrf` setting (a), budget 1024 | 2026-12-02 20:41:24 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T204304Z-6e7e` | B-13 official judge of `79c3` (USD 0.0161) | 2026-12-02 20:43:04 | completed | first attempt |
| `E019-20261202T204317Z-cb3a` | B-13 judge-score of `79c3` | 2026-12-02 20:43:17 | completed | first attempt |
| `E019-20261202T204343Z-4281` | B-14 evidence-score of `79c3` | 2026-12-02 20:43:43 | completed | first attempt |
| `E019-20261202T205837Z-699a` | B-13 official judge of `f47e` (USD 0.0173) | 2026-12-02 20:58:37 | completed | first attempt |
| `E019-20261202T205935Z-86ed` | B-13 judge-score of `f47e` | 2026-12-02 20:59:35 | completed | first attempt |
| `E019-20261202T210001Z-e480` | B-14 evidence-score of `f47e` | 2026-12-02 21:00:02 | completed | first attempt |
| `E019-20261202T210434Z-6a99` | B-9 W `mem0` setting (b) | 2026-12-02 21:04:34 | failed: AttributeError: 'str' object has no attribute 'get' | first attempt |
| `E019-20261202T210454Z-65d7` | B-8 R `summary-reuse` setting (b), budget 256 | 2026-12-02 21:04:54 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T210558Z-8cda` | B-8 R `summary-reuse` setting (b), budget 512 | 2026-12-02 21:05:58 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T210656Z-b5ab` | B-13 official judge of `65d7` (USD 0.0004) | 2026-12-02 21:06:56 | completed | first attempt |
| `E019-20261202T210658Z-bd75` | B-13 judge-score of `65d7` | 2026-12-02 21:06:58 | completed | first attempt |
| `E019-20261202T210704Z-af4c` | B-8 R `summary-reuse` setting (b), budget 1024 | 2026-12-02 21:07:04 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T210724Z-2081` | B-14 evidence-score of `65d7` | 2026-12-02 21:07:24 | completed | first attempt |
| `E019-20261202T211018Z-4e52` | B-13 official judge of `8cda` (USD 0.0010) | 2026-12-02 21:10:18 | completed | first attempt |
| `E019-20261202T211020Z-3cfb` | B-13 judge-score of `8cda` | 2026-12-02 21:10:20 | completed | first attempt |
| `E019-20261202T211047Z-2f30` | B-14 evidence-score of `8cda` | 2026-12-02 21:10:47 | completed | first attempt |
| `E019-20261202T211144Z-afa7` | B-13 official judge of `af4c` (USD 0.0007) | 2026-12-02 21:11:44 | completed | first attempt |
| `E019-20261202T211147Z-c52b` | B-13 judge-score of `af4c` | 2026-12-02 21:11:47 | completed | first attempt |
| `E019-20261202T211214Z-9d77` | B-14 evidence-score of `af4c` | 2026-12-02 21:12:14 | completed | first attempt |
| `E019-20261202T211506Z-9d04` | B-13 official judge of `1a67` (USD 0.0157) | 2026-12-02 21:15:06 | completed | first attempt |
| `E019-20261202T211521Z-ae65` | B-13 judge-score of `1a67` | 2026-12-02 21:15:21 | completed | first attempt |
| `E019-20261202T211547Z-1b6c` | B-14 evidence-score of `1a67` | 2026-12-02 21:15:47 | completed | first attempt |
| `E019-20261202T214654Z-ebb2` | B-2 R `grace-slots` setting (b), budget 256 | 2026-12-02 21:46:55 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T214655Z-db25` | B-2 R `grace-slots` setting (a), budget 256 | 2026-12-02 21:46:55 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T214942Z-9113` | B-2 R `grace-slots` setting (b), budget 512 | 2026-12-02 21:49:42 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T215044Z-a5f8` | B-13 official judge of `ebb2` (USD 0.0084) | 2026-12-02 21:50:44 | completed | first attempt |
| `E019-20261202T215052Z-f034` | B-13 judge-score of `ebb2` | 2026-12-02 21:50:52 | completed | first attempt |
| `E019-20261202T215120Z-3aab` | B-14 evidence-score of `ebb2` | 2026-12-02 21:51:20 | completed | first attempt |
| `E019-20261202T215125Z-d3bb` | B-2 R `grace-slots` setting (a), budget 512 | 2026-12-02 21:51:25 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T215232Z-7818` | B-2 R `grace-slots` setting (b), budget 1024 | 2026-12-02 21:52:32 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T215418Z-f3f7` | B-13 official judge of `db25` (USD 0.0076) | 2026-12-02 21:54:18 | completed | first attempt |
| `E019-20261202T215426Z-a8a2` | B-13 judge-score of `db25` | 2026-12-02 21:54:26 | completed | first attempt |
| `E019-20261202T215455Z-b3a6` | B-14 evidence-score of `db25` | 2026-12-02 21:54:55 | completed | first attempt |
| `E019-20261202T215550Z-f86c` | B-13 official judge of `9113` (USD 0.0095) | 2026-12-02 21:55:50 | completed | first attempt |
| `E019-20261202T215600Z-fa3f` | B-13 judge-score of `9113` | 2026-12-02 21:56:00 | completed | first attempt |
| `E019-20261202T215605Z-209b` | B-2 R `grace-slots` setting (a), budget 1024 | 2026-12-02 21:56:05 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T215626Z-4c8b` | B-14 evidence-score of `9113` | 2026-12-02 21:56:26 | completed | first attempt |
| `E019-20261202T215920Z-f734` | B-13 official judge of `d3bb` (USD 0.0088) | 2026-12-02 21:59:20 | completed | first attempt |
| `E019-20261202T220026Z-f588` | B-13 judge-score of `d3bb` | 2026-12-02 22:00:26 | completed | first attempt |
| `E019-20261202T220053Z-52a7` | B-14 evidence-score of `d3bb` | 2026-12-02 22:00:53 | completed | first attempt |
| `E019-20261202T220058Z-cdb5` | B-6 W `slot-table` setting (a) | 2026-12-02 22:00:58 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T220146Z-3910` | B-13 official judge of `7818` (USD 0.0100) | 2026-12-02 22:01:46 | completed | first attempt |
| `E019-20261202T220156Z-e090` | B-13 judge-score of `7818` | 2026-12-02 22:01:56 | completed | first attempt |
| `E019-20261202T220223Z-c2d7` | B-14 evidence-score of `7818` | 2026-12-02 22:02:23 | completed | first attempt |
| `E019-20261202T220517Z-df01` | B-13 official judge of `209b` (USD 0.0089) | 2026-12-02 22:05:17 | completed | first attempt |
| `E019-20261202T220526Z-d6c1` | B-13 judge-score of `209b` | 2026-12-02 22:05:26 | completed | first attempt |
| `E019-20261202T220552Z-2fc4` | B-14 evidence-score of `209b` | 2026-12-02 22:05:52 | completed | first attempt |
| `E019-20261202T225554Z-878e` | B-9 W `mem0` setting (a) | 2026-12-02 22:55:54 | failed: AttributeError: 'str' object has no attribute 'get' | first attempt |
| `E019-20261202T225555Z-aec0` | B-3 R `grace-append-only` setting (a), budget 256 | 2026-12-02 22:55:55 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T225555Z-beed` | B-3 R `grace-append-only` setting (b), budget 256 | 2026-12-02 22:55:55 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T230434Z-c5ee` | B-3 R `grace-append-only` setting (a), budget 512 | 2026-12-02 23:04:34 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T230446Z-d93f` | B-13 official judge of `aec0` (USD 0.0125) | 2026-12-02 23:04:46 | completed | first attempt |
| `E019-20261202T230457Z-b0eb` | B-13 judge-score of `aec0` | 2026-12-02 23:04:57 | completed | first attempt |
| `E019-20261202T230524Z-d6c8` | B-14 evidence-score of `aec0` | 2026-12-02 23:05:24 | completed | first attempt |
| `E019-20261202T231358Z-03ca` | B-3 R `grace-append-only` setting (a), budget 1024 | 2026-12-02 23:13:59 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T231419Z-f642` | B-13 official judge of `c5ee` (USD 0.0159) | 2026-12-02 23:14:19 | completed | first attempt |
| `E019-20261202T231433Z-e3a0` | B-13 judge-score of `c5ee` | 2026-12-02 23:14:33 | completed | first attempt |
| `E019-20261202T231500Z-ac9c` | B-14 evidence-score of `c5ee` | 2026-12-02 23:15:00 | completed | first attempt |
| `E019-20261202T232358Z-e575` | B-8 W `summary-reuse` setting (a) | 2026-12-02 23:23:58 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261202T232555Z-a05b` | B-13 official judge of `03ca` (USD 0.0152) | 2026-12-02 23:25:55 | completed | first attempt |
| `E019-20261202T232608Z-6baa` | B-13 judge-score of `03ca` | 2026-12-02 23:26:08 | completed | first attempt |
| `E019-20261202T232635Z-d34c` | B-14 evidence-score of `03ca` | 2026-12-02 23:26:35 | completed | first attempt |
| `E019-20261203T001856Z-4870` | B-6 R `slot-table` setting (a), budget 256 | 2026-12-03 00:18:56 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T002016Z-d6d5` | B-6 R `slot-table` setting (a), budget 512 | 2026-12-03 00:20:16 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T002130Z-84a0` | B-13 official judge of `4870` (USD 0.0005) | 2026-12-03 00:21:30 | completed | first attempt |
| `E019-20261203T002132Z-fa7d` | B-13 judge-score of `4870` | 2026-12-03 00:21:32 | completed | first attempt |
| `E019-20261203T002142Z-fbd9` | B-6 R `slot-table` setting (a), budget 1024 | 2026-12-03 00:21:42 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T002200Z-e54a` | B-14 evidence-score of `4870` | 2026-12-03 00:22:00 | completed | first attempt |
| `E019-20261203T002455Z-2a54` | B-13 official judge of `d6d5` (USD 0.0007) | 2026-12-03 00:24:55 | completed | first attempt |
| `E019-20261203T002457Z-f5b8` | B-13 judge-score of `d6d5` | 2026-12-03 00:24:57 | completed | first attempt |
| `E019-20261203T002524Z-cc83` | B-14 evidence-score of `d6d5` | 2026-12-03 00:25:24 | completed | first attempt |
| `E019-20261203T002619Z-8fe5` | B-13 official judge of `fbd9` (USD 0.0012) | 2026-12-03 00:26:19 | completed | first attempt |
| `E019-20261203T002622Z-a095` | B-13 judge-score of `fbd9` | 2026-12-03 00:26:22 | completed | first attempt |
| `E019-20261203T002650Z-a2fc` | B-14 evidence-score of `fbd9` | 2026-12-03 00:26:50 | completed | first attempt |
| `E019-20261203T021623Z-d9c4` | B-1 R `grace` setting (b), budget 512 | 2026-12-03 02:16:24 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T021744Z-6b65` | B-13 official judge of `ca99` (USD 0.0147) | 2026-12-03 02:17:44 | completed | first attempt |
| `E019-20261203T021758Z-0c30` | B-13 judge-score of `ca99` | 2026-12-03 02:17:58 | completed | first attempt |
| `E019-20261203T021824Z-ddc7` | B-14 evidence-score of `ca99` | 2026-12-03 02:18:24 | completed | first attempt |
| `E019-20261203T022055Z-8995` | B-8 R `summary-reuse` setting (a), budget 256 | 2026-12-03 02:20:55 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T022212Z-6cd8` | B-8 R `summary-reuse` setting (a), budget 512 | 2026-12-03 02:22:12 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T022318Z-60d3` | B-13 official judge of `8995` (USD 0.0005) | 2026-12-03 02:23:18 | completed | first attempt |
| `E019-20261203T022320Z-d6ff` | B-13 judge-score of `8995` | 2026-12-03 02:23:20 | completed | first attempt |
| `E019-20261203T022331Z-2489` | B-8 R `summary-reuse` setting (a), budget 1024 | 2026-12-03 02:23:31 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T022347Z-7a6a` | B-14 evidence-score of `8995` | 2026-12-03 02:23:47 | completed | first attempt |
| `E019-20261203T022639Z-c60a` | B-13 official judge of `6cd8` (USD 0.0007) | 2026-12-03 02:26:39 | completed | first attempt |
| `E019-20261203T022642Z-df05` | B-13 judge-score of `6cd8` | 2026-12-03 02:26:42 | completed | first attempt |
| `E019-20261203T022708Z-7bcb` | B-14 evidence-score of `6cd8` | 2026-12-03 02:27:08 | completed | first attempt |
| `E019-20261203T022801Z-cdc8` | B-13 official judge of `2489` (USD 0.0012) | 2026-12-03 02:28:01 | completed | first attempt |
| `E019-20261203T022804Z-613b` | B-13 judge-score of `2489` | 2026-12-03 02:28:04 | completed | first attempt |
| `E019-20261203T022830Z-5059` | B-14 evidence-score of `2489` | 2026-12-03 02:28:30 | completed | first attempt |
| `E019-20261203T031456Z-701f` | B-7 R `summary-rewrite` setting (b), budget 256 | 2026-12-03 03:14:56 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T031555Z-8cdd` | B-7 R `summary-rewrite` setting (b), budget 512 | 2026-12-03 03:15:55 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T031655Z-eccd` | B-7 R `summary-rewrite` setting (b), budget 1024 | 2026-12-03 03:16:55 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T031724Z-7910` | B-13 official judge of `701f` (USD 0.0003) | 2026-12-03 03:17:24 | completed | first attempt |
| `E019-20261203T031726Z-fb68` | B-13 judge-score of `701f` | 2026-12-03 03:17:26 | completed | first attempt |
| `E019-20261203T031752Z-ee3b` | B-14 evidence-score of `701f` | 2026-12-03 03:17:52 | completed | first attempt |
| `E019-20261203T031846Z-4a97` | B-13 official judge of `8cdd` (USD 0.0004) | 2026-12-03 03:18:46 | completed | first attempt |
| `E019-20261203T031848Z-c339` | B-13 judge-score of `8cdd` | 2026-12-03 03:18:48 | completed | first attempt |
| `E019-20261203T031914Z-85c2` | B-14 evidence-score of `8cdd` | 2026-12-03 03:19:14 | completed | first attempt |
| `E019-20261203T032207Z-4372` | B-13 official judge of `eccd` (USD 0.0004) | 2026-12-03 03:22:07 | completed | first attempt |
| `E019-20261203T032210Z-5438` | B-13 judge-score of `eccd` | 2026-12-03 03:22:10 | completed | first attempt |
| `E019-20261203T032236Z-e7bf` | B-14 evidence-score of `eccd` | 2026-12-03 03:22:36 | completed | first attempt |
| `E019-20261203T081028Z-1a10` | B-9 W `mem0` setting (a) | 2026-12-03 08:10:28 | completed; post-run: no infrastructure failure | attempt 2; earlier: `878e` failed; reason: D012 Log decisions 34 and 35: rerun after code defects in E019-20261202T225554Z-878e (mem0 extraction entries that are not objects; adapter not thread-safe), corrected code |
| `E019-20261203T081028Z-3936` | B-9 W `mem0` setting (b) | 2026-12-03 08:10:28 | completed; post-run: no infrastructure failure | attempt 2; earlier: `6a99` failed; reason: D012 Log decisions 34 and 35: rerun after code defects in E019-20261202T210434Z-6a99 (mem0 extraction entries that are not objects; adapter not thread-safe), corrected code |
| `E019-20261203T091517Z-ecad` | B-1 R `grace` setting (b), budget 1024 | 2026-12-03 09:15:17 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T091534Z-c54a` | B-13 official judge of `d9c4` (USD 0.0164) | 2026-12-03 09:15:34 | completed | first attempt |
| `E019-20261203T091550Z-705e` | B-13 judge-score of `d9c4` | 2026-12-03 09:15:50 | completed | first attempt |
| `E019-20261203T091617Z-44a9` | B-14 evidence-score of `d9c4` | 2026-12-03 09:16:17 | completed | first attempt |
| `E019-20261203T112708Z-1d23` | B-3 R `grace-append-only` setting (b), budget 512 | 2026-12-03 11:27:08 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T112714Z-3f06` | B-13 official judge of `beed` (USD 0.0148) | 2026-12-03 11:27:14 | completed | first attempt |
| `E019-20261203T112734Z-e298` | B-13 judge-score of `beed` | 2026-12-03 11:27:34 | completed | first attempt |
| `E019-20261203T112803Z-23b2` | B-14 evidence-score of `beed` | 2026-12-03 11:28:03 | completed | first attempt |
| `E019-20261203T164438Z-cc97` | B-9 R `mem0` setting (b), budget 256 | 2026-12-03 16:44:38 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T164808Z-d656` | B-9 R `mem0` setting (b), budget 512 | 2026-12-03 16:48:08 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T164901Z-1ff7` | B-13 official judge of `cc97` (USD 0.0157) | 2026-12-03 16:49:01 | completed | first attempt |
| `E019-20261203T164916Z-50d0` | B-13 judge-score of `cc97` | 2026-12-03 16:49:16 | completed | first attempt |
| `E019-20261203T164944Z-f698` | B-14 evidence-score of `cc97` | 2026-12-03 16:49:44 | completed | first attempt |
| `E019-20261203T164946Z-2051` | B-4 R `grace-template` setting (b), budget 256 | 2026-12-03 16:49:46 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T165152Z-efb0` | B-9 R `mem0` setting (b), budget 1024 | 2026-12-03 16:51:52 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T165241Z-8bbd` | B-13 official judge of `ecad` (USD 0.0175) | 2026-12-03 16:52:41 | completed | first attempt |
| `E019-20261203T165257Z-e704` | B-13 judge-score of `ecad` | 2026-12-03 16:52:57 | completed | first attempt |
| `E019-20261203T165325Z-dff6` | B-14 evidence-score of `ecad` | 2026-12-03 16:53:25 | completed | first attempt |
| `E019-20261203T165423Z-05d8` | B-13 official judge of `d656` (USD 0.0184) | 2026-12-03 16:54:23 | completed | first attempt |
| `E019-20261203T165440Z-1627` | B-13 judge-score of `d656` | 2026-12-03 16:54:40 | completed | first attempt |
| `E019-20261203T165508Z-7824` | B-14 evidence-score of `d656` | 2026-12-03 16:55:08 | completed | first attempt |
| `E019-20261203T165803Z-7528` | B-13 official judge of `efb0` (USD 0.0180) | 2026-12-03 16:58:03 | completed | first attempt |
| `E019-20261203T165820Z-9517` | B-13 judge-score of `efb0` | 2026-12-03 16:58:20 | completed | first attempt |
| `E019-20261203T165847Z-0835` | B-14 evidence-score of `efb0` | 2026-12-03 16:58:47 | completed | first attempt |
| `E019-20261203T230611Z-27fb` | B-3 R `grace-append-only` setting (b), budget 1024 | 2026-12-03 23:06:11 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T230744Z-8f74` | B-13 official judge of `1d23` (USD 0.0164) | 2026-12-03 23:07:45 | completed | first attempt |
| `E019-20261203T230759Z-5cb5` | B-13 judge-score of `1d23` | 2026-12-03 23:07:59 | completed | first attempt |
| `E019-20261203T230826Z-ca40` | B-14 evidence-score of `1d23` | 2026-12-03 23:08:26 | completed | first attempt |
| `E019-20261203T234334Z-7cc2` | B-4 R `grace-template` setting (b), budget 512 | 2026-12-03 23:43:34 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T234521Z-a5fc` | B-13 official judge of `2051` (USD 0.0146) | 2026-12-03 23:45:21 | completed | first attempt |
| `E019-20261203T234535Z-7ed5` | B-13 judge-score of `2051` | 2026-12-03 23:45:35 | completed | first attempt |
| `E019-20261203T234603Z-287e` | B-14 evidence-score of `2051` | 2026-12-03 23:46:03 | completed | first attempt |
| `E019-20261203T235025Z-8ec6` | B-9 R `mem0` setting (a), budget 256 | 2026-12-03 23:50:25 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T235407Z-8030` | B-9 R `mem0` setting (a), budget 512 | 2026-12-03 23:54:07 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T235458Z-889c` | B-13 official judge of `8ec6` (USD 0.0147) | 2026-12-03 23:54:58 | completed | first attempt |
| `E019-20261203T235511Z-1a95` | B-13 judge-score of `8ec6` | 2026-12-03 23:55:11 | completed | first attempt |
| `E019-20261203T235539Z-9b9c` | B-14 evidence-score of `8ec6` | 2026-12-03 23:55:39 | completed | first attempt |
| `E019-20261203T235804Z-e288` | B-9 R `mem0` setting (a), budget 1024 | 2026-12-03 23:58:04 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261203T235835Z-1c45` | B-13 official judge of `8030` (USD 0.0170) | 2026-12-03 23:58:35 | completed | first attempt |
| `E019-20261203T235849Z-9762` | B-13 judge-score of `8030` | 2026-12-03 23:58:49 | completed | first attempt |
| `E019-20261203T235916Z-bc66` | B-14 evidence-score of `8030` | 2026-12-03 23:59:16 | completed | first attempt |
| `E019-20261204T000409Z-b7f5` | B-13 official judge of `e288` (USD 0.0174) | 2026-12-04 00:04:09 | completed | first attempt |
| `E019-20261204T000424Z-d52e` | B-13 judge-score of `e288` | 2026-12-04 00:04:24 | completed | first attempt |
| `E019-20261204T000450Z-0a62` | B-14 evidence-score of `e288` | 2026-12-04 00:04:50 | completed | first attempt |
| `E019-20261204T002553Z-01be` | B-10 S `full-history-cached` qwen3.5-27b, budget full | 2026-12-04 00:25:53 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261204T010544Z-a1e6` | B-13 official judge of `01be` (USD 0.0105) | 2026-12-04 01:05:44 | completed | first attempt |
| `E019-20261204T010555Z-d965` | B-13 judge-score of `01be` | 2026-12-04 01:05:55 | completed | first attempt |
| `E019-20261204T010621Z-2ceb` | B-14 evidence-score of `01be` | 2026-12-04 01:06:21 | failed: EvaluationError: unparsable_line: 71 | first attempt |
| `E019-20261204T063527Z-f4ab` | B-4 R `grace-template` setting (b), budget 1024 | 2026-12-04 06:35:27 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261204T063720Z-3a4f` | B-13 official judge of `7cc2` (USD 0.0167) | 2026-12-04 06:37:20 | completed | first attempt |
| `E019-20261204T063737Z-06a0` | B-13 judge-score of `7cc2` | 2026-12-04 06:37:37 | completed | first attempt |
| `E019-20261204T063805Z-9ec4` | B-14 evidence-score of `7cc2` | 2026-12-04 06:38:05 | completed | first attempt |
| `E019-20261204T103701Z-1ca8` | B-13 official judge of `27fb` (USD 0.0176) | 2026-12-04 10:37:01 | completed | first attempt |
| `E019-20261204T103719Z-6b74` | B-13 judge-score of `27fb` | 2026-12-04 10:37:19 | completed | first attempt |
| `E019-20261204T103745Z-d528` | B-14 evidence-score of `27fb` | 2026-12-04 10:37:45 | completed | first attempt |
| `E019-20261204T132841Z-f704` | B-13 official judge of `f4ab` (USD 0.0177) | 2026-12-04 13:28:41 | completed | first attempt |
| `E019-20261204T132910Z-5133` | B-13 judge-score of `f4ab` | 2026-12-04 13:29:10 | completed | first attempt |
| `E019-20261204T132937Z-8c9c` | B-14 evidence-score of `f4ab` | 2026-12-04 13:29:37 | completed | first attempt |
| `E019-20261204T140440Z-37cc` | B-11 S `full-history-cached` gemma-4-31b-it, budget full | 2026-12-04 14:04:40 | completed; post-run: no infrastructure failure | first attempt |
| `E019-20261204T145733Z-5d34` | B-14 evidence-score of `01be` | 2026-12-04 14:57:33 | completed | attempt 2; earlier: `2ceb` failed; reason: the earlier attempt E019-20261204T010621Z-2ceb failed on a code defect: read_jsonl split contexts.jsonl on Unicode line separators (str.splitlines); fixed by PR #289 (main de7b057), rerun as the integration owner decided, D012 Log (40) |
| `E019-20261204T151033Z-cfef` | B-13 official judge of `37cc` (USD 0.0204) | 2026-12-04 15:10:33 | completed | first attempt |
| `E019-20261204T151101Z-a931` | B-13 judge-score of `37cc` | 2026-12-04 15:11:01 | completed | first attempt |
| `E019-20261204T151128Z-03ba` | B-14 evidence-score of `37cc` | 2026-12-04 15:11:28 | completed | first attempt |
| `E019-20261204T151556Z-a3bb` | B-12 blind judge of `3563` | 2026-12-04 15:15:56 | completed | first attempt |
| `E019-20261204T151559Z-d0d0` | B-12 judge-score of `3563` | 2026-12-04 15:15:59 | completed | first attempt |
| `E019-20261204T151652Z-232b` | B-12 blind judge of `ca99` | 2026-12-04 15:16:52 | completed | first attempt |
| `E019-20261204T151655Z-c9b5` | B-12 judge-score of `ca99` | 2026-12-04 15:16:55 | completed | first attempt |
| `E019-20261204T151747Z-5256` | B-12 blind judge of `27cd` | 2026-12-04 15:17:47 | completed | first attempt |
| `E019-20261204T151751Z-88a1` | B-12 judge-score of `27cd` | 2026-12-04 15:17:51 | completed | first attempt |
| `E019-20261204T151843Z-3769` | B-12 blind judge of `286c` | 2026-12-04 15:18:43 | completed | first attempt |
| `E019-20261204T151847Z-6ef1` | B-12 judge-score of `286c` | 2026-12-04 15:18:47 | completed | first attempt |
| `E019-20261204T151939Z-fcbf` | B-12 blind judge of `534c` | 2026-12-04 15:19:39 | completed | first attempt |
| `E019-20261204T151943Z-8b79` | B-12 judge-score of `534c` | 2026-12-04 15:19:43 | completed | first attempt |
| `E019-20261204T152035Z-f490` | B-12 blind judge of `fd0e` | 2026-12-04 15:20:35 | completed | first attempt |
| `E019-20261204T152038Z-22e9` | B-12 judge-score of `fd0e` | 2026-12-04 15:20:38 | completed | first attempt |
| `E019-20261204T152130Z-57f3` | B-12 blind judge of `56e9` | 2026-12-04 15:21:30 | completed | first attempt |
| `E019-20261204T152134Z-5639` | B-12 judge-score of `56e9` | 2026-12-04 15:21:34 | completed | first attempt |
| `E019-20261204T152227Z-6d96` | B-12 blind judge of `2f19` | 2026-12-04 15:22:27 | completed | first attempt |
| `E019-20261204T152231Z-4731` | B-12 judge-score of `2f19` | 2026-12-04 15:22:31 | completed | first attempt |
| `E019-20261204T152324Z-d132` | B-12 blind judge of `0110` | 2026-12-04 15:23:24 | completed | first attempt |
| `E019-20261204T152327Z-4937` | B-12 judge-score of `0110` | 2026-12-04 15:23:27 | completed | first attempt |
| `E019-20261204T152419Z-07dd` | B-12 blind judge of `2823` | 2026-12-04 15:24:19 | completed | first attempt |
| `E019-20261204T152423Z-8e5f` | B-12 judge-score of `2823` | 2026-12-04 15:24:23 | completed | first attempt |
| `E019-20261204T152516Z-175c` | B-12 blind judge of `79c3` | 2026-12-04 15:25:16 | completed | first attempt |
| `E019-20261204T152520Z-bec4` | B-12 judge-score of `79c3` | 2026-12-04 15:25:20 | completed | first attempt |
| `E019-20261204T152613Z-c10f` | B-12 blind judge of `e57f` | 2026-12-04 15:26:13 | completed | first attempt |
| `E019-20261204T152615Z-09a7` | B-12 judge-score of `e57f` | 2026-12-04 15:26:15 | completed | first attempt |
| `E019-20261204T152708Z-e006` | B-12 blind judge of `046e` | 2026-12-04 15:27:08 | completed | first attempt |
| `E019-20261204T152710Z-dd01` | B-12 judge-score of `046e` | 2026-12-04 15:27:10 | completed | first attempt |
| `E019-20261204T152802Z-2feb` | B-12 blind judge of `245b` | 2026-12-04 15:28:02 | completed | first attempt |
| `E019-20261204T152804Z-043c` | B-12 judge-score of `245b` | 2026-12-04 15:28:04 | completed | first attempt |
| `E019-20261204T152858Z-e6d8` | B-12 blind judge of `f47e` | 2026-12-04 15:28:58 | completed | first attempt |
| `E019-20261204T152901Z-fc79` | B-12 judge-score of `f47e` | 2026-12-04 15:29:01 | completed | first attempt |
| `E019-20261204T152954Z-d545` | B-12 blind judge of `1a67` | 2026-12-04 15:29:54 | completed | first attempt |
| `E019-20261204T152957Z-717c` | B-12 judge-score of `1a67` | 2026-12-04 15:29:57 | completed | first attempt |
| `E019-20261204T153049Z-3601` | B-12 blind judge of `65d7` | 2026-12-04 15:30:49 | completed | first attempt |
| `E019-20261204T153052Z-06bf` | B-12 judge-score of `65d7` | 2026-12-04 15:30:52 | completed | first attempt |
| `E019-20261204T153143Z-e828` | B-12 blind judge of `8cda` | 2026-12-04 15:31:43 | completed | first attempt |
| `E019-20261204T153146Z-e6fc` | B-12 judge-score of `8cda` | 2026-12-04 15:31:46 | completed | first attempt |
| `E019-20261204T153237Z-15f5` | B-12 blind judge of `af4c` | 2026-12-04 15:32:37 | completed | first attempt |
| `E019-20261204T153239Z-1d16` | B-12 judge-score of `af4c` | 2026-12-04 15:32:39 | completed | first attempt |
| `E019-20261204T153331Z-7d88` | B-12 blind judge of `ebb2` | 2026-12-04 15:33:31 | completed | first attempt |
| `E019-20261204T153334Z-44ff` | B-12 judge-score of `ebb2` | 2026-12-04 15:33:34 | completed | first attempt |
| `E019-20261204T153426Z-bde9` | B-12 blind judge of `db25` | 2026-12-04 15:34:26 | completed | first attempt |
| `E019-20261204T153429Z-d460` | B-12 judge-score of `db25` | 2026-12-04 15:34:29 | completed | first attempt |
| `E019-20261204T153521Z-2048` | B-12 blind judge of `9113` | 2026-12-04 15:35:21 | completed | first attempt |
| `E019-20261204T153524Z-2444` | B-12 judge-score of `9113` | 2026-12-04 15:35:24 | completed | first attempt |
| `E019-20261204T153616Z-2ec8` | B-12 blind judge of `d3bb` | 2026-12-04 15:36:16 | completed | first attempt |
| `E019-20261204T153619Z-ff71` | B-12 judge-score of `d3bb` | 2026-12-04 15:36:19 | completed | first attempt |
| `E019-20261204T153710Z-5341` | B-12 blind judge of `7818` | 2026-12-04 15:37:10 | completed | first attempt |
| `E019-20261204T153713Z-09b9` | B-12 judge-score of `7818` | 2026-12-04 15:37:13 | completed | first attempt |
| `E019-20261204T153805Z-5351` | B-12 blind judge of `209b` | 2026-12-04 15:38:05 | completed | first attempt |
| `E019-20261204T153808Z-43a3` | B-12 judge-score of `209b` | 2026-12-04 15:38:08 | completed | first attempt |
| `E019-20261204T153901Z-d232` | B-12 blind judge of `aec0` | 2026-12-04 15:39:01 | completed | first attempt |
| `E019-20261204T153904Z-d315` | B-12 judge-score of `aec0` | 2026-12-04 15:39:04 | completed | first attempt |
| `E019-20261204T153957Z-04d9` | B-12 blind judge of `beed` | 2026-12-04 15:39:57 | completed | first attempt |
| `E019-20261204T154001Z-b60f` | B-12 judge-score of `beed` | 2026-12-04 15:40:01 | completed | first attempt |
| `E019-20261204T154053Z-b9f6` | B-12 blind judge of `c5ee` | 2026-12-04 15:40:53 | completed | first attempt |
| `E019-20261204T154057Z-e016` | B-12 judge-score of `c5ee` | 2026-12-04 15:40:57 | completed | first attempt |
| `E019-20261204T154149Z-0fc2` | B-12 blind judge of `03ca` | 2026-12-04 15:41:49 | completed | first attempt |
| `E019-20261204T154153Z-4079` | B-12 judge-score of `03ca` | 2026-12-04 15:41:53 | completed | first attempt |
| `E019-20261204T154245Z-6236` | B-12 blind judge of `4870` | 2026-12-04 15:42:45 | completed | first attempt |
| `E019-20261204T154248Z-33ea` | B-12 judge-score of `4870` | 2026-12-04 15:42:48 | completed | first attempt |
| `E019-20261204T154340Z-ce54` | B-12 blind judge of `d6d5` | 2026-12-04 15:43:40 | completed | first attempt |
| `E019-20261204T154343Z-2772` | B-12 judge-score of `d6d5` | 2026-12-04 15:43:43 | completed | first attempt |
| `E019-20261204T154435Z-68b8` | B-12 blind judge of `fbd9` | 2026-12-04 15:44:35 | completed | first attempt |
| `E019-20261204T154437Z-45cc` | B-12 judge-score of `fbd9` | 2026-12-04 15:44:37 | completed | first attempt |
| `E019-20261204T154530Z-b0a9` | B-12 blind judge of `d9c4` | 2026-12-04 15:45:30 | completed | first attempt |
| `E019-20261204T154534Z-c136` | B-12 judge-score of `d9c4` | 2026-12-04 15:45:34 | completed | first attempt |
| `E019-20261204T154627Z-ce69` | B-12 blind judge of `8995` | 2026-12-04 15:46:27 | completed | first attempt |
| `E019-20261204T154630Z-110a` | B-12 judge-score of `8995` | 2026-12-04 15:46:30 | completed | first attempt |
| `E019-20261204T154723Z-e298` | B-12 blind judge of `6cd8` | 2026-12-04 15:47:23 | completed | first attempt |
| `E019-20261204T154726Z-7813` | B-12 judge-score of `6cd8` | 2026-12-04 15:47:26 | completed | first attempt |
| `E019-20261204T154818Z-32f8` | B-12 blind judge of `2489` | 2026-12-04 15:48:18 | completed | first attempt |
| `E019-20261204T154821Z-4d3c` | B-12 judge-score of `2489` | 2026-12-04 15:48:21 | completed | first attempt |
| `E019-20261204T154912Z-cfd8` | B-12 blind judge of `701f` | 2026-12-04 15:49:12 | completed | first attempt |
| `E019-20261204T154915Z-3410` | B-12 judge-score of `701f` | 2026-12-04 15:49:15 | completed | first attempt |
| `E019-20261204T155008Z-18f0` | B-12 blind judge of `8cdd` | 2026-12-04 15:50:08 | completed | first attempt |
| `E019-20261204T155011Z-6345` | B-12 judge-score of `8cdd` | 2026-12-04 15:50:11 | completed | first attempt |
| `E019-20261204T155103Z-edb4` | B-12 blind judge of `eccd` | 2026-12-04 15:51:03 | completed | first attempt |
| `E019-20261204T155106Z-dbd9` | B-12 judge-score of `eccd` | 2026-12-04 15:51:06 | completed | first attempt |
| `E019-20261204T155157Z-a0f0` | B-12 blind judge of `ecad` | 2026-12-04 15:51:57 | completed | first attempt |
| `E019-20261204T155201Z-b5da` | B-12 judge-score of `ecad` | 2026-12-04 15:52:01 | completed | first attempt |
| `E019-20261204T155253Z-e35d` | B-12 blind judge of `1d23` | 2026-12-04 15:52:53 | completed | first attempt |
| `E019-20261204T155256Z-6ac7` | B-12 judge-score of `1d23` | 2026-12-04 15:52:56 | completed | first attempt |
| `E019-20261204T155348Z-1f33` | B-12 blind judge of `cc97` | 2026-12-04 15:53:48 | completed | first attempt |
| `E019-20261204T155352Z-8d5f` | B-12 judge-score of `cc97` | 2026-12-04 15:53:52 | completed | first attempt |
| `E019-20261204T155443Z-3c3c` | B-12 blind judge of `d656` | 2026-12-04 15:54:43 | completed | first attempt |
| `E019-20261204T155447Z-d9bb` | B-12 judge-score of `d656` | 2026-12-04 15:54:47 | completed | first attempt |
| `E019-20261204T155540Z-c8b5` | B-12 blind judge of `2051` | 2026-12-04 15:55:40 | completed | first attempt |
| `E019-20261204T155543Z-d715` | B-12 judge-score of `2051` | 2026-12-04 15:55:43 | completed | first attempt |
| `E019-20261204T155635Z-4288` | B-12 blind judge of `efb0` | 2026-12-04 15:56:35 | completed | first attempt |
| `E019-20261204T155639Z-f709` | B-12 judge-score of `efb0` | 2026-12-04 15:56:39 | completed | first attempt |
| `E019-20261204T155730Z-80f3` | B-12 blind judge of `27fb` | 2026-12-04 15:57:30 | completed | first attempt |
| `E019-20261204T155734Z-8970` | B-12 judge-score of `27fb` | 2026-12-04 15:57:34 | completed | first attempt |
| `E019-20261204T155826Z-bba1` | B-12 blind judge of `7cc2` | 2026-12-04 15:58:26 | completed | first attempt |
| `E019-20261204T155830Z-9eec` | B-12 judge-score of `7cc2` | 2026-12-04 15:58:30 | completed | first attempt |
| `E019-20261204T155922Z-2341` | B-12 blind judge of `8ec6` | 2026-12-04 15:59:22 | completed | first attempt |
| `E019-20261204T155926Z-0e66` | B-12 judge-score of `8ec6` | 2026-12-04 15:59:26 | completed | first attempt |
| `E019-20261204T160018Z-13ab` | B-12 blind judge of `8030` | 2026-12-04 16:00:18 | completed | first attempt |
| `E019-20261204T160022Z-7d66` | B-12 judge-score of `8030` | 2026-12-04 16:00:22 | completed | first attempt |
| `E019-20261204T160115Z-d177` | B-12 blind judge of `e288` | 2026-12-04 16:01:15 | completed | first attempt |
| `E019-20261204T160119Z-528c` | B-12 judge-score of `e288` | 2026-12-04 16:01:19 | completed | first attempt |
| `E019-20261204T160211Z-55e9` | B-12 blind judge of `01be` | 2026-12-04 16:02:11 | completed | first attempt |
| `E019-20261204T160215Z-deef` | B-12 judge-score of `01be` | 2026-12-04 16:02:15 | completed | first attempt |
| `E019-20261204T160307Z-0f16` | B-12 blind judge of `f4ab` | 2026-12-04 16:03:07 | completed | first attempt |
| `E019-20261204T160311Z-ccbd` | B-12 judge-score of `f4ab` | 2026-12-04 16:03:11 | completed | first attempt |
| `E019-20261204T160405Z-653e` | B-12 blind judge of `37cc` | 2026-12-04 16:04:05 | completed | first attempt |
| `E019-20261204T160409Z-79bc` | B-12 judge-score of `37cc` | 2026-12-04 16:04:09 | completed | first attempt |

## Results

Part A: runs A-1 and A-2 completed. Cell A-3, the registered analysis of H2c, ran once on 2026-12-02 (`grace.cli.registered_analysis --scope registered` with `--h2c-locomo` E018 `5f27` and `--h2c-longmemeval` A-2 `9163`, code `31522f71b4096f2cc6a646e309b13cf4356f9933`, clean detached worktree; exit 0, `complete: true`, no error; output `runs/E019/artifacts/registered-analysis-h2c-20261202/`, `table.md` SHA-256 prefix `4194c2be`, `result.json` `bea36ee1`).

**H2c: supported.** Share of answer invalidations caused by changes of classes C2-C4:

| Analysis | Rows | Share [95% interval] | Rule |
| --- | --- | --- | --- |
| LongMemEval-S, 277 histories | 45,276 | 0.9963 [0.9955, 0.9970] | interval above 0.5: supported; mixed model agrees |
| LoCoMo, 8 conversations | 2,811 | 0.9932 [0.9862, 0.9977] | point estimate above 0.5 |
| LoCoMo without conv-30 (sensitivity) | 2,733 | 0.9952 [0.9917, 0.9985] | no verdict |
| Without the count family | | LongMemEval-S 0.9941 [0.9928, 0.9953]; LoCoMo 0.9873 [0.9739, 0.9956] | no verdict |

Session clusters are not available: the 277 histories form one cluster through shared sessions (D012 reading (27)), so the instance interval is labelled a lower bound of the uncertainty. 273 of the 277 held-out histories share sessions with development histories (disclosure). Part B: below.


### Part B (descriptive; no hypothesis)

All 53 answer-producing runs of the scope of D012 decision (31) completed with no infrastructure failure (45 read runs, 6 `rrf` system runs, 2 full-history system runs), and each has one registered official judge, blind judge, two judge-score and one evidence-score run (Attempts). Values below are copied from the `metrics.json` of the registered score runs (and their `report.yaml`); every run read the 277 held-out histories (277 questions). An invalid output and an answer `unknown` on an answerable question count as wrong (protocol section 2); "unknown" is the number of such answers. Judges: official, Azure OpenAI `gpt-4.1-mini-2025-04-14` with the five official templates (decision 30; total spend of E019 USD 0.5712, cap USD 10); blind, DeepSeek-V4-Flash-0731 (config version 2). Evidence recall and full-evidence hit are the `evidence_recall` and `full_evidence_hit` metrics of the evidence-score run (strict; `full_evidence_lenient` and per-type values are in its `metrics.json`); their population is the 264 questions with gold evidence (13 of the 277 have none), and reads with an invalid output are excluded and counted (policy `exclude_and_report`).

**Registered reporting (D012 decision (41)).** The paired differences below come from one formal run of `grace.cli.formal_longmemeval_b_report tables` at code `f25e1796af87e95721240c51b18784cd1f0f7728` (clean worktree; 318 input runs, none missing), output `runs/E019/analysis/tables-20261204T170702Z/` (`result.json` sha256 `a53bde08784145d2670b859b339ca809e97c5c8cad0d8b8c0dc08440e94b8a3e`, `table.md` sha256 `6339fb0f2b27ff4c7a81a7700e34a88b958098b30fa6702b7d09624a4d8369e2`). Its accuracy, evidence and per-type tables agree with the copied tables below. Difference = GRACE minus the other system, same reader and budget, per read (`unknown` on an answerable question and invalid outputs count as wrong); 95% interval from the registered cluster bootstrap over instances (histories), 10,000 resamples, seed 20261129; a pair is computed only on reads judged in both runs, and when a judgement was left out (judge-invalid) the blind pair is "not computed" (D012 reading (24e)): `grace-append-only@256` (Qwen3-8B), `mem0@512` and `mem0@1024` (Qwen3-8B) each have one blind judgement left out. The full-history rows have no pair: no registered GRACE run uses Qwen3.5-27B or Gemma 4 31B IT. Descriptive; no verdict.

| Reader | Contrast | Official difference | 95% interval | Blind difference | 95% interval |
| --- | --- | ---: | --- | ---: | --- |
| qwen3-8b | grace@256 - grace-slots@256 | 0.1516 | [0.0975, 0.2058] | 0.1444 | [0.0939, 0.1949] |
| qwen3-8b | grace@512 - grace-slots@512 | 0.1625 | [0.1083, 0.2166] | 0.1588 | [0.1083, 0.2095] |
| qwen3-8b | grace@1024 - grace-slots@1024 | 0.1986 | [0.1408, 0.2563] | 0.1841 | [0.1300, 0.2383] |
| qwen3-32b | grace@256 - grace-slots@256 | 0.1733 | [0.1155, 0.2310] | 0.1661 | [0.1119, 0.2202] |
| qwen3-32b | grace@512 - grace-slots@512 | 0.2455 | [0.1877, 0.3069] | 0.2383 | [0.1805, 0.2960] |
| qwen3-32b | grace@1024 - grace-slots@1024 | 0.1877 | [0.1264, 0.2455] | 0.1877 | [0.1300, 0.2455] |
| qwen3-8b | grace@256 - grace-append-only@256 | -0.0108 | [-0.0433, 0.0253] | paired difference not computed |  |
| qwen3-8b | grace@512 - grace-append-only@512 | 0.0036 | [-0.0217, 0.0289] | 0.0072 | [-0.0181, 0.0325] |
| qwen3-8b | grace@1024 - grace-append-only@1024 | 0.0181 | [-0.0108, 0.0469] | 0.0144 | [-0.0144, 0.0433] |
| qwen3-32b | grace@256 - grace-append-only@256 | 0.0072 | [-0.0144, 0.0289] | 0.0108 | [-0.0108, 0.0325] |
| qwen3-32b | grace@512 - grace-append-only@512 | -0.0072 | [-0.0325, 0.0181] | -0.0036 | [-0.0325, 0.0253] |
| qwen3-32b | grace@1024 - grace-append-only@1024 | -0.0217 | [-0.0505, 0.0036] | -0.0217 | [-0.0505, 0.0036] |
| qwen3-8b | grace@256 - grace-template@256 | 0.0072 | [0.0000, 0.0181] | 0.0072 | [0.0000, 0.0181] |
| qwen3-8b | grace@512 - grace-template@512 | 0.0036 | [-0.0072, 0.0181] | 0.0000 | [-0.0108, 0.0108] |
| qwen3-8b | grace@1024 - grace-template@1024 | 0.0072 | [0.0000, 0.0181] | 0.0036 | [-0.0072, 0.0181] |
| qwen3-32b | grace@256 - grace-template@256 | 0.0000 | [-0.0144, 0.0144] | 0.0036 | [-0.0072, 0.0181] |
| qwen3-32b | grace@512 - grace-template@512 | 0.0036 | [0.0000, 0.0108] | 0.0000 | [0.0000, 0.0000] |
| qwen3-32b | grace@1024 - grace-template@1024 | -0.0144 | [-0.0289, -0.0036] | -0.0108 | [-0.0253, 0.0000] |
| qwen3-8b | grace@256 - rrf@256 | 0.0000 | [-0.0397, 0.0397] | -0.0072 | [-0.0469, 0.0289] |
| qwen3-8b | grace@512 - rrf@512 | -0.0072 | [-0.0361, 0.0217] | -0.0144 | [-0.0433, 0.0144] |
| qwen3-8b | grace@1024 - rrf@1024 | 0.0000 | [-0.0361, 0.0361] | -0.0036 | [-0.0397, 0.0325] |
| qwen3-32b | grace@256 - rrf@256 | -0.0181 | [-0.0542, 0.0181] | -0.0108 | [-0.0469, 0.0253] |
| qwen3-32b | grace@512 - rrf@512 | -0.0181 | [-0.0578, 0.0181] | -0.0108 | [-0.0505, 0.0289] |
| qwen3-32b | grace@1024 - rrf@1024 | -0.0253 | [-0.0650, 0.0144] | -0.0181 | [-0.0578, 0.0181] |
| qwen3-8b | grace@256 - slot-table@256 | 0.2635 | [0.2094, 0.3177] | 0.2419 | [0.1877, 0.2960] |
| qwen3-8b | grace@512 - slot-table@512 | 0.3032 | [0.2455, 0.3610] | 0.2780 | [0.2202, 0.3357] |
| qwen3-8b | grace@1024 - slot-table@1024 | 0.3285 | [0.2671, 0.3863] | 0.2996 | [0.2419, 0.3574] |
| qwen3-32b | grace@256 - slot-table@256 | 0.3177 | [0.2599, 0.3755] | 0.2888 | [0.2347, 0.3430] |
| qwen3-32b | grace@512 - slot-table@512 | 0.4152 | [0.3538, 0.4765] | 0.3899 | [0.3285, 0.4513] |
| qwen3-32b | grace@1024 - slot-table@1024 | 0.3610 | [0.3032, 0.4188] | 0.3430 | [0.2852, 0.4007] |
| qwen3-8b | grace@256 - summary-reuse@256 | 0.2708 | [0.2166, 0.3249] | 0.2527 | [0.1986, 0.3032] |
| qwen3-8b | grace@512 - summary-reuse@512 | 0.3141 | [0.2563, 0.3682] | 0.2888 | [0.2347, 0.3430] |
| qwen3-8b | grace@1024 - summary-reuse@1024 | 0.3538 | [0.2960, 0.4116] | 0.3249 | [0.2671, 0.3827] |
| qwen3-32b | grace@256 - summary-reuse@256 | 0.3213 | [0.2635, 0.3791] | 0.2924 | [0.2383, 0.3502] |
| qwen3-32b | grace@512 - summary-reuse@512 | 0.4260 | [0.3646, 0.4874] | 0.4007 | [0.3394, 0.4621] |
| qwen3-32b | grace@1024 - summary-reuse@1024 | 0.3863 | [0.3249, 0.4440] | 0.3646 | [0.3069, 0.4224] |
| qwen3-8b | grace@256 - summary-rewrite@256 | 0.2671 | [0.2130, 0.3213] | 0.2455 | [0.1949, 0.2960] |
| qwen3-8b | grace@512 - summary-rewrite@512 | 0.3032 | [0.2455, 0.3610] | 0.2780 | [0.2238, 0.3357] |
| qwen3-8b | grace@1024 - summary-rewrite@1024 | 0.3430 | [0.2816, 0.4007] | 0.3141 | [0.2563, 0.3718] |
| qwen3-8b | grace@256 - mem0@256 | -0.0758 | [-0.1264, -0.0217] | -0.0686 | [-0.1191, -0.0181] |
| qwen3-8b | grace@512 - mem0@512 | -0.0903 | [-0.1480, -0.0360] | paired difference not computed |  |
| qwen3-8b | grace@1024 - mem0@1024 | -0.0397 | [-0.0975, 0.0181] | paired difference not computed |  |
| qwen3-32b | grace@256 - mem0@256 | -0.0794 | [-0.1444, -0.0181] | -0.0722 | [-0.1372, -0.0108] |
| qwen3-32b | grace@512 - mem0@512 | -0.0144 | [-0.0758, 0.0469] | -0.0072 | [-0.0686, 0.0505] |
| qwen3-32b | grace@1024 - mem0@1024 | -0.0758 | [-0.1372, -0.0181] | -0.0542 | [-0.1155, 0.0036] |
| qwen3.5-27b | grace@1024 - full-history-cached@full | no pair: no registered grace run with this reader | | | |
| gemma-4-31b-it | grace@1024 - full-history-cached@full | no pair: no registered grace run with this reader | | | |

**Cost (D012 decision (41); descriptive, no verdict).** One formal run of `grace.cli.formal_longmemeval_b_report cost` at code `f7dfbe50f7ed24858855fd030d06e65c3c0a54c2` (clean worktree; 318 input runs, none missing; frozen config `configs/experiments/E019/cost.yaml`), output `runs/E019/analysis/cost-20261204T180132Z/` (`result.json` sha256 `3cfdac628c58ac7daa7ae7cc6b82b448aff6f31e4342257a1df729512fe0c273`). It ran `grace.cli.quality_cost` six times: settings (a) and (b), each once with the official judge score runs (primary) and once with the blind judge score runs (descriptive), and the two full-history runs in tokens only (`tokens` weighting, `reported` accounting only). Values below are copied from the `quality.csv`, `success.csv` and `similar-quality.csv` of those passes, `tokens` weighting (every model weight 1). Tokens per read include the ingestion (writes) spread over the reads; with one read per history, the ingestion of a history is charged to its single read. "Logical" counts every input and output token; "computed" counts input tokens minus cached input tokens, plus output tokens, under the accounting named (protocol section 2 and `cost.yaml`):
- `reported`: cached tokens as recorded.
- `imputed`: the static prompt prefix credited to runs that report no cached token.
- `probe`: the cached share per call type measured on the setting (a) runs `grace@1024` (`286c`) and the `mem0` ingest run `1a10`.

In setting (a) every server reported cached tokens, so the three accountings agree. In setting (b) the Qwen3-8B server reported none, so `reported` there is an upper bound. Tokens per success are total tokens over the reads judged correct (success: judge accuracy 1). Three blind passes of setting (b) each leave one unparsable judgement out of the denominator (`n_judge_invalid` 1: `grace-append-only@256`, `mem0@512`, `mem0@1024`). Cumulative curves (`cumulative.csv`, one read per history), the compute weighting and the c marks 0.130 / 0.191 are in the output files and not copied here. Break-even and crossings are not computed: there is no baseline in either setting (`baseline_for_break_even: null`; plan 8.4).

**Setting (a), reader Qwen3-32B.**

| System | Budget | Logical tokens per read | Computed tokens per read (reported / imputed / probe) | Official: successes | Official: logical / computed (imputed) tokens per success | Blind: successes | Blind: logical / computed (imputed) tokens per success |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `grace` | 256 | 418,060 | 175,169 / 175,169 / 175,169 | 111 | 1,043,266 / 437,132 | 103 | 1,124,296 / 471,084 |
| `grace` | 512 | 418,363 | 175,448 / 175,448 / 175,448 | 140 | 827,760 / 347,137 | 133 | 871,327 / 365,407 |
| `grace` | 1024 | 419,517 | 176,146 / 176,146 / 176,146 | 129 | 900,822 / 378,236 | 123 | 944,765 / 396,686 |
| `grace-slots` | 256 | 172,284 | 134,676 / 134,676 / 134,676 | 63 | 757,501 / 592,147 | 57 | 837,238 / 654,478 |
| `grace-slots` | 512 | 172,657 | 134,931 / 134,931 / 134,931 | 72 | 664,250 / 519,111 | 67 | 713,821 / 557,851 |
| `grace-slots` | 1024 | 173,340 | 135,490 / 135,490 / 135,490 | 77 | 623,573 / 487,413 | 71 | 676,270 / 528,603 |
| `grace-append-only` | 256 | 417,058 | 174,515 / 174,515 / 174,515 | 109 | 1,059,862 / 443,492 | 100 | 1,155,250 / 483,406 |
| `grace-append-only` | 512 | 417,510 | 174,827 / 174,827 / 174,827 | 142 | 814,438 / 341,035 | 134 | 863,061 / 361,395 |
| `grace-append-only` | 1024 | 418,504 | 175,476 / 175,476 / 175,476 | 135 | 858,709 / 360,050 | 129 | 898,649 / 376,797 |
| `grace-template` | 256 | 418,061 | 175,158 / 175,158 / 175,158 | 111 | 1,043,270 / 437,107 | 102 | 1,135,324 / 475,676 |
| `grace-template` | 512 | 418,384 | 175,455 / 175,455 / 175,455 | 139 | 833,758 / 349,647 | 133 | 871,371 / 365,421 |
| `grace-template` | 1024 | 419,539 | 176,146 / 176,146 / 176,146 | 133 | 873,776 / 366,861 | 126 | 922,319 / 387,242 |
| `rrf` | 256 | 811 | 326 / 326 / 326 | 116 | 1,937 / 778 | 106 | 2,120 / 851 |
| `rrf` | 512 | 1,078 | 601 / 601 / 601 | 145 | 2,058 / 1,147 | 136 | 2,195 / 1,223 |
| `rrf` | 1024 | 1,769 | 1,180 / 1,180 / 1,180 | 136 | 3,603 / 2,403 | 128 | 3,828 / 2,553 |
| `slot-table` | 256 | 467,615 | 240,498 / 240,498 / 240,498 | 23 | 5,631,709 / 2,896,427 | 23 | 5,631,709 / 2,896,427 |
| `slot-table` | 512 | 467,878 | 240,736 / 240,736 / 240,736 | 25 | 5,184,091 / 2,667,353 | 25 | 5,184,091 / 2,667,353 |
| `slot-table` | 1024 | 468,382 | 241,240 / 241,240 / 241,240 | 29 | 4,473,855 / 2,304,261 | 28 | 4,633,635 / 2,386,556 |
| `summary-reuse` | 256 | 146,675 | 134,711 / 134,711 / 134,711 | 22 | 1,846,770 / 1,696,137 | 22 | 1,846,770 / 1,696,137 |
| `summary-reuse` | 512 | 146,930 | 134,850 / 134,850 / 134,850 | 22 | 1,849,983 / 1,697,890 | 22 | 1,849,983 / 1,697,890 |
| `summary-reuse` | 1024 | 147,474 | 135,149 / 135,149 / 135,149 | 22 | 1,856,837 / 1,701,648 | 22 | 1,856,837 / 1,701,648 |
| `mem0` | 256 | 4,615,261 | 707,283 / 707,283 / 707,283 | 133 | 9,612,236 / 1,473,062 | 123 | 10,393,719 / 1,592,823 |
| `mem0` | 512 | 4,615,567 | 707,352 / 707,352 / 707,352 | 144 | 8,878,556 / 1,360,670 | 135 | 9,470,460 / 1,451,382 |
| `mem0` | 1024 | 4,616,163 | 707,611 / 707,611 / 707,611 | 150 | 8,524,514 / 1,306,722 | 138 | 9,265,776 / 1,420,350 |

Tokens at similar quality, setting (a), official judge (cheapest budget whose accuracy reaches GRACE@1024 minus the margin; logical tokens per read): `grace` 0.01: 512 (0.5054, 418,363); `grace-append-only` 0.01: 512 (0.5126, 417,510); `grace-slots` 0.01: none; `grace-template` 0.01: 512 (0.5018, 418,384); `mem0` 0.01: 256 (0.4801, 4,615,261); `rrf` 0.01: 512 (0.5235, 1,078); `slot-table` 0.01: none; `summary-reuse` 0.01: none; `grace` 0.03: 512 (0.5054, 418,363); `grace-append-only` 0.03: 512 (0.5126, 417,510); `grace-slots` 0.03: none; `grace-template` 0.03: 512 (0.5018, 418,384); `mem0` 0.03: 256 (0.4801, 4,615,261); `rrf` 0.03: 512 (0.5235, 1,078); `slot-table` 0.03: none; `summary-reuse` 0.03: none.

**Setting (b), reader Qwen3-8B.**

| System | Budget | Logical tokens per read | Computed tokens per read (reported / imputed / probe) | Official: successes | Official: logical / computed (imputed) tokens per success | Blind: successes | Blind: logical / computed (imputed) tokens per success |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `grace` | 256 | 419,255 | 180,067 / 175,739 / 175,221 | 96 | 1,209,726 / 507,080 | 90 | 1,290,374 / 540,886 |
| `grace` | 512 | 419,521 | 180,333 / 176,003 / 175,482 | 108 | 1,075,994 / 451,416 | 101 | 1,150,567 / 482,702 |
| `grace` | 1024 | 420,002 | 180,814 / 176,502 / 175,986 | 120 | 969,504 / 407,425 | 112 | 1,038,754 / 436,527 |
| `grace-slots` | 256 | 173,493 | 138,848 / 134,848 / 134,645 | 54 | 889,953 / 691,719 | 50 | 961,150 / 747,056 |
| `grace-slots` | 512 | 173,783 | 139,138 / 135,113 / 134,907 | 63 | 764,093 / 594,070 | 57 | 844,524 / 656,603 |
| `grace-slots` | 1024 | 174,302 | 139,657 / 135,624 / 135,418 | 65 | 742,793 / 577,966 | 61 | 791,501 / 615,865 |
| `grace-append-only` | 256 | 418,306 | 179,370 / 175,065 / 174,553 | 99 | 1,170,411 / 489,828 | 93 | 1,245,921 / 521,430 |
| `grace-append-only` | 512 | 418,606 | 179,670 / 175,342 / 174,826 | 107 | 1,083,680 / 453,922 | 99 | 1,171,250 / 490,603 |
| `grace-append-only` | 1024 | 419,099 | 180,163 / 175,850 / 175,336 | 115 | 1,009,482 / 423,569 | 108 | 1,074,911 / 451,023 |
| `grace-template` | 256 | 419,280 | 180,092 / 175,747 / 175,224 | 94 | 1,235,538 / 517,894 | 88 | 1,319,779 / 553,205 |
| `grace-template` | 512 | 419,553 | 180,365 / 176,011 / 175,486 | 107 | 1,086,133 / 455,655 | 101 | 1,150,656 / 482,723 |
| `grace-template` | 1024 | 420,057 | 180,869 / 176,517 / 175,991 | 118 | 986,067 / 414,365 | 111 | 1,048,251 / 440,496 |
| `rrf` | 256 | 756 | 756 / 324 / 250 | 96 | 2,182 / 935 | 92 | 2,276 / 976 |
| `rrf` | 512 | 1,015 | 1,015 / 583 / 509 | 110 | 2,555 / 1,467 | 105 | 2,677 / 1,537 |
| `rrf` | 1024 | 1,528 | 1,528 / 1,094 / 1,020 | 120 | 3,527 / 2,526 | 113 | 3,745 / 2,683 |
| `slot-table` | 256 | 463,279 | 463,279 / 352,668 / 352,594 | 23 | 5,579,494 / 4,247,354 | 23 | 5,579,494 / 4,247,354 |
| `slot-table` | 512 | 463,530 | 463,530 / 352,920 / 352,846 | 24 | 5,349,914 / 4,073,280 | 24 | 5,349,914 / 4,073,280 |
| `slot-table` | 1024 | 464,033 | 464,033 / 353,422 / 353,348 | 29 | 4,432,313 / 3,375,788 | 29 | 4,432,313 / 3,375,788 |
| `summary-reuse` | 256 | 145,070 | 145,070 / 132,192 / 132,118 | 21 | 1,913,548 / 1,743,678 | 20 | 2,009,225 / 1,830,862 |
| `summary-reuse` | 512 | 145,328 | 145,328 / 132,449 / 132,375 | 21 | 1,916,941 / 1,747,071 | 21 | 1,916,941 / 1,747,071 |
| `summary-reuse` | 1024 | 145,838 | 145,838 / 132,960 / 132,886 | 22 | 1,836,230 / 1,674,082 | 22 | 1,836,230 / 1,674,082 |
| `summary-rewrite` | 256 | 494,743 | 494,743 / 393,999 / 393,925 | 22 | 6,229,266 / 4,960,804 | 22 | 6,229,266 / 4,960,804 |
| `summary-rewrite` | 512 | 494,987 | 494,987 / 394,243 / 394,169 | 24 | 5,712,976 / 4,550,219 | 24 | 5,712,976 / 4,550,219 |
| `summary-rewrite` | 1024 | 495,476 | 495,476 / 394,731 / 394,657 | 25 | 5,489,871 / 4,373,624 | 25 | 5,489,871 / 4,373,624 |
| `mem0` | 256 | 4,639,441 | 4,639,441 / 4,639,009 / 704,095 | 117 | 10,983,977 / 10,982,954 | 109 | 11,790,140 / 11,789,042 |
| `mem0` | 512 | 4,639,701 | 4,639,701 / 4,639,269 / 704,355 | 133 | 9,663,137 / 9,662,237 | 126 | 10,199,978 / 10,199,028 |
| `mem0` | 1024 | 4,640,210 | 4,640,210 / 4,639,778 / 704,863 | 131 | 9,811,741 / 9,810,827 | 123 | 10,449,903 / 10,448,930 |

Tokens at similar quality, setting (b), official judge (cheapest budget whose accuracy reaches GRACE@1024 minus the margin; logical tokens per read): `grace` 0.01: 1024 (0.4332, 420,002); `grace-append-only` 0.01: none; `grace-slots` 0.01: none; `grace-template` 0.01: 1024 (0.4260, 420,057); `mem0` 0.01: 512 (0.4801, 4,639,701); `rrf` 0.01: 1024 (0.4332, 1,528); `slot-table` 0.01: none; `summary-reuse` 0.01: none; `summary-rewrite` 0.01: none; `grace` 0.03: 1024 (0.4332, 420,002); `grace-append-only` 0.03: 1024 (0.4152, 419,099); `grace-slots` 0.03: none; `grace-template` 0.03: 1024 (0.4260, 420,057); `mem0` 0.03: 256 (0.4224, 4,639,441); `rrf` 0.03: 1024 (0.4332, 1,528); `slot-table` 0.03: none; `summary-reuse` 0.03: none; `summary-rewrite` 0.03: none.

**Full-history rows (tokens only; reported cached tokens; readers Qwen3.5-27B and Gemma 4 31B IT).**

| System | Budget | Logical tokens per read | Computed tokens per read (reported) | Official: successes | Official: logical / computed tokens per success | Blind: successes | Blind: logical / computed tokens per success |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `full-history-cached:gemma-4-31b-it` | full | 123,114 | 122,733 | 168 | 202,992 / 202,364 | 162 | 210,510 / 209,858 |
| `full-history-cached:qwen3.5-27b` | full | 122,897 | 122,897 | 110 | 309,476 / 309,476 | 109 | 312,315 / 312,315 |

B-10 (Qwen3.5-27B) recorded no cached input token (`reported` computed = logical). Its server ran with prefix caching, so this is the recorded value, not a measurement of the cache. No `imputed` row is produced for the full-history runs: their readers have no measured static prefix.

**Setting (a), reader Qwen3-32B.**

| System | Budget | Run | Official judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Blind judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Evidence recall (scored / total; invalid outputs excluded) | Full-evidence hit | Score runs (official, blind, evidence) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `grace` | 256 | `3563` | 0.4007 (277/277; 5; 119; 0) | 0.3718 (277/277; 5; 119; 0) | 0.5471 (259/264; 5) | 0.3243 | `3e03`, `d0d0`, `12b9` |
| `grace` | 512 | `27cd` | 0.5054 (277/277; 4; 92; 0) | 0.4801 (277/277; 4; 92; 0) | 0.6968 (260/264; 4) | 0.5654 | `4979`, `88a1`, `c21c` |
| `grace` | 1024 | `286c` | 0.4657 (277/277; 19; 85; 0) | 0.4440 (277/277; 19; 85; 0) | 0.7816 (245/264; 19) | 0.6571 | `f468`, `6ef1`, `4644` |
| `grace-slots` | 256 | `db25` | 0.2274 (277/277; 2; 182; 0) | 0.2058 (277/277; 2; 182; 0) | 0.1649 (262/264; 2) | 0.0420 | `a8a2`, `d460`, `b3a6` |
| `grace-slots` | 512 | `d3bb` | 0.2599 (277/277; 7; 163; 0) | 0.2419 (277/277; 7; 163; 0) | 0.1720 (257/264; 7) | 0.0467 | `f588`, `ff71`, `52a7` |
| `grace-slots` | 1024 | `209b` | 0.2780 (277/277; 9; 161; 0) | 0.2563 (277/277; 9; 161; 0) | 0.1864 (255/264; 9) | 0.0627 | `d6c1`, `43a3`, `2fc4` |
| `grace-append-only` | 256 | `aec0` | 0.3935 (277/277; 4; 126; 0) | 0.3610 (277/277; 4; 126; 0) | 0.5472 (260/264; 4) | 0.3154 | `b0eb`, `d315`, `d6c8` |
| `grace-append-only` | 512 | `c5ee` | 0.5126 (277/277; 7; 89; 0) | 0.4838 (277/277; 7; 89; 0) | 0.7045 (257/264; 7) | 0.5720 | `e3a0`, `e016`, `ac9c` |
| `grace-append-only` | 1024 | `03ca` | 0.4874 (277/277; 14; 89; 0) | 0.4657 (277/277; 14; 89; 0) | 0.7836 (250/264; 14) | 0.6520 | `6baa`, `4079`, `d34c` |
| `grace-template` | 256 | `56e9` | 0.4007 (277/277; 5; 117; 0) | 0.3682 (277/277; 5; 117; 0) | 0.5503 (259/264; 5) | 0.3205 | `9b74`, `5639`, `912e` |
| `grace-template` | 512 | `2f19` | 0.5018 (277/277; 5; 90; 0) | 0.4801 (277/277; 5; 90; 0) | 0.7014 (259/264; 5) | 0.5714 | `b6c2`, `4731`, `41b4` |
| `grace-template` | 1024 | `0110` | 0.4801 (277/277; 18; 87; 0) | 0.4549 (277/277; 18; 87; 0) | 0.7805 (246/264; 18) | 0.6545 | `4136`, `4937`, `6001` |
| `rrf` | 256 | `fd0e` | 0.4188 (277/277; 5; 109; 0) | 0.3827 (277/277; 5; 109; 0) | 0.5662 (260/264; 4) | 0.3500 | `163a`, `22e9`, `88d9` |
| `rrf` | 512 | `79c3` | 0.5235 (277/277; 4; 91; 0) | 0.4910 (277/277; 4; 91; 0) | 0.7211 (261/264; 3) | 0.5900 | `cb3a`, `bec4`, `4281` |
| `rrf` | 1024 | `1a67` | 0.4910 (277/277; 11; 88; 0) | 0.4621 (277/277; 11; 88; 0) | 0.7885 (253/264; 11) | 0.6601 | `ae65`, `717c`, `1b6c` |
| `slot-table` | 256 | `4870` | 0.0830 (277/277; 0; 271; 0) | 0.0830 (277/277; 0; 271; 0) | 0.0000 (264/264; 0) | 0.0000 | `fa7d`, `33ea`, `e54a` |
| `slot-table` | 512 | `d6d5` | 0.0903 (277/277; 1; 267; 0) | 0.0903 (277/277; 1; 267; 0) | 0.0000 (263/264; 1) | 0.0000 | `f5b8`, `2772`, `cc83` |
| `slot-table` | 1024 | `fbd9` | 0.1047 (277/277; 0; 262; 0) | 0.1011 (277/277; 0; 262; 0) | 0.0000 (264/264; 0) | 0.0000 | `a095`, `45cc`, `a2fc` |
| `summary-reuse` | 256 | `8995` | 0.0794 (277/277; 0; 271; 0) | 0.0794 (277/277; 0; 271; 0) | 0.0000 (264/264; 0) | 0.0000 | `d6ff`, `110a`, `7a6a` |
| `summary-reuse` | 512 | `6cd8` | 0.0794 (277/277; 0; 268; 0) | 0.0794 (277/277; 0; 268; 0) | 0.0000 (264/264; 0) | 0.0000 | `df05`, `7813`, `7bcb` |
| `summary-reuse` | 1024 | `2489` | 0.0794 (277/277; 2; 260; 0) | 0.0794 (277/277; 2; 260; 0) | 0.0000 (262/264; 2) | 0.0000 | `613b`, `4d3c`, `5059` |
| `mem0` | 256 | `8ec6` | 0.4801 (277/277; 5; 105; 0) | 0.4440 (277/277; 5; 105; 0) | 0.6227 (259/264; 5) | 0.4440 | `1a95`, `0e66`, `9b9c` |
| `mem0` | 512 | `8030` | 0.5199 (277/277; 6; 80; 0) | 0.4874 (277/277; 6; 80; 0) | 0.7578 (258/264; 6) | 0.6047 | `9762`, `7d66`, `bc66` |
| `mem0` | 1024 | `e288` | 0.5415 (277/277; 9; 72; 0) | 0.4982 (277/277; 9; 72; 0) | 0.8777 (255/264; 9) | 0.7686 | `d52e`, `528c`, `0a62` |

**Setting (b), reader Qwen3-8B.**

| System | Budget | Run | Official judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Blind judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Evidence recall (scored / total; invalid outputs excluded) | Full-evidence hit | Score runs (official, blind, evidence) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `grace` | 256 | `ca99` | 0.3466 (277/277; 0; 105; 0) | 0.3249 (277/277; 0; 105; 0) | 0.5229 (264/264; 0) | 0.3295 | `0c30`, `c9b5`, `ddc7` |
| `grace` | 512 | `d9c4` | 0.3899 (277/277; 1; 87; 0) | 0.3646 (277/277; 1; 87; 0) | 0.6776 (263/264; 1) | 0.5551 | `705e`, `c136`, `44a9` |
| `grace` | 1024 | `ecad` | 0.4332 (277/277; 0; 76; 0) | 0.4043 (277/277; 0; 76; 0) | 0.7780 (264/264; 0) | 0.6591 | `e704`, `b5da`, `dff6` |
| `grace-slots` | 256 | `ebb2` | 0.1949 (277/277; 0; 176; 0) | 0.1805 (277/277; 0; 176; 0) | 0.1326 (264/264; 0) | 0.0265 | `f034`, `44ff`, `3aab` |
| `grace-slots` | 512 | `9113` | 0.2274 (277/277; 0; 164; 0) | 0.2058 (277/277; 0; 164; 0) | 0.1326 (264/264; 0) | 0.0265 | `fa3f`, `2444`, `4c8b` |
| `grace-slots` | 1024 | `7818` | 0.2347 (277/277; 0; 158; 0) | 0.2202 (277/277; 0; 158; 0) | 0.1326 (264/264; 0) | 0.0265 | `e090`, `09b9`, `c2d7` |
| `grace-append-only` | 256 | `beed` | 0.3574 (277/277; 0; 106; 0) | 0.3370 (276/277; 0; 106; 1) | 0.5388 (264/264; 0) | 0.3182 | `e298`, `b60f`, `23b2` |
| `grace-append-only` | 512 | `1d23` | 0.3863 (277/277; 0; 90; 0) | 0.3574 (277/277; 0; 90; 0) | 0.6767 (264/264; 0) | 0.5492 | `5cb5`, `6ac7`, `ca40` |
| `grace-append-only` | 1024 | `27fb` | 0.4152 (277/277; 1; 76; 0) | 0.3899 (277/277; 1; 76; 0) | 0.7896 (263/264; 1) | 0.6692 | `6b74`, `8970`, `d528` |
| `grace-template` | 256 | `2051` | 0.3394 (277/277; 0; 107; 0) | 0.3177 (277/277; 0; 107; 0) | 0.5202 (264/264; 0) | 0.3258 | `7ed5`, `d715`, `287e` |
| `grace-template` | 512 | `7cc2` | 0.3863 (277/277; 1; 83; 0) | 0.3646 (277/277; 1; 83; 0) | 0.6856 (263/264; 1) | 0.5665 | `06a0`, `9eec`, `9ec4` |
| `grace-template` | 1024 | `f4ab` | 0.4260 (277/277; 0; 74; 0) | 0.4007 (277/277; 0; 74; 0) | 0.7824 (264/264; 0) | 0.6629 | `5133`, `ccbd`, `8c9c` |
| `rrf` | 256 | `534c` | 0.3466 (277/277; 0; 94; 0) | 0.3321 (277/277; 0; 94; 0) | 0.5652 (264/264; 0) | 0.3447 | `5c42`, `8b79`, `afe8` |
| `rrf` | 512 | `2823` | 0.3971 (277/277; 0; 81; 0) | 0.3791 (277/277; 0; 81; 0) | 0.7212 (264/264; 0) | 0.5909 | `1bae`, `8e5f`, `febb` |
| `rrf` | 1024 | `f47e` | 0.4332 (277/277; 1; 78; 0) | 0.4079 (277/277; 1; 78; 0) | 0.7940 (263/264; 1) | 0.6730 | `86ed`, `fc79`, `e480` |
| `slot-table` | 256 | `e57f` | 0.0830 (277/277; 0; 272; 0) | 0.0830 (277/277; 0; 272; 0) | 0.0000 (264/264; 0) | 0.0000 | `a659`, `09a7`, `b884` |
| `slot-table` | 512 | `046e` | 0.0866 (277/277; 0; 270; 0) | 0.0866 (277/277; 0; 270; 0) | 0.0000 (264/264; 0) | 0.0000 | `b597`, `dd01`, `2955` |
| `slot-table` | 1024 | `245b` | 0.1047 (277/277; 0; 264; 0) | 0.1047 (277/277; 0; 264; 0) | 0.0000 (264/264; 0) | 0.0000 | `3e19`, `043c`, `5c2b` |
| `summary-rewrite` | 256 | `701f` | 0.0794 (277/277; 0; 273; 0) | 0.0794 (277/277; 0; 273; 0) | 0.0019 (264/264; 0) | 0.0000 | `fb68`, `3410`, `ee3b` |
| `summary-rewrite` | 512 | `8cdd` | 0.0866 (277/277; 0; 271; 0) | 0.0866 (277/277; 0; 271; 0) | 0.0000 (264/264; 0) | 0.0000 | `c339`, `6345`, `85c2` |
| `summary-rewrite` | 1024 | `eccd` | 0.0903 (277/277; 0; 271; 0) | 0.0903 (277/277; 0; 271; 0) | 0.0019 (264/264; 0) | 0.0000 | `5438`, `dbd9`, `e7bf` |
| `summary-reuse` | 256 | `65d7` | 0.0758 (277/277; 0; 271; 0) | 0.0722 (277/277; 0; 271; 0) | 0.0000 (264/264; 0) | 0.0000 | `bd75`, `06bf`, `2081` |
| `summary-reuse` | 512 | `8cda` | 0.0758 (277/277; 0; 265; 0) | 0.0758 (277/277; 0; 265; 0) | 0.0000 (264/264; 0) | 0.0000 | `3cfb`, `e6fc`, `2f30` |
| `summary-reuse` | 1024 | `af4c` | 0.0794 (277/277; 0; 268; 0) | 0.0794 (277/277; 0; 268; 0) | 0.0000 (264/264; 0) | 0.0000 | `c52b`, `1d16`, `9d77` |
| `mem0` | 256 | `cc97` | 0.4224 (277/277; 0; 96; 0) | 0.3935 (277/277; 0; 96; 0) | 0.6093 (264/264; 0) | 0.4129 | `50d0`, `8d5f`, `f698` |
| `mem0` | 512 | `d656` | 0.4801 (277/277; 0; 70; 0) | 0.4565 (276/277; 0; 70; 1) | 0.7800 (264/264; 0) | 0.6364 | `1627`, `d9bb`, `7824` |
| `mem0` | 1024 | `efb0` | 0.4729 (277/277; 0; 75; 0) | 0.4457 (276/277; 0; 75; 1) | 0.8814 (264/264; 0) | 0.7727 | `9517`, `f709`, `0835` |

**Full history, Qwen3.5-27B (B-10).**

| System | Budget | Run | Official judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Blind judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Evidence recall (scored / total; invalid outputs excluded) | Full-evidence hit | Score runs (official, blind, evidence) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `full-history-cached` | full | `01be` | 0.3971 (277/277; 0; 152; 0) | 0.3935 (277/277; 0; 152; 0) | 1.0000 (264/264; 0) | 1.0000 | `d965`, `deef`, `5d34` |

**Full history, Gemma 4 31B IT (B-11).**

| System | Budget | Run | Official judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Blind judge accuracy (scored / total; invalid outputs; unknown; judge-invalid) | Evidence recall (scored / total; invalid outputs excluded) | Full-evidence hit | Score runs (official, blind, evidence) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `full-history-cached` | full | `37cc` | 0.6065 (277/277; 0; 46; 0) | 0.5848 (277/277; 0; 46; 0) | 1.0000 (264/264; 0) | 1.0000 | `a931`, `79bc`, `03ba` |

**Per question type** (official and blind judge accuracy; the knowledge-update stratum, 63 reads, is descriptive only).

*Setting (a).*

| System | Budget | Official knowledge-update (n) | Official multi-session (n) | Official temporal-reasoning (n) | Blind knowledge-update (n) | Blind multi-session (n) | Blind temporal-reasoning (n) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `grace` | 256 | 0.6825 (63) | 0.2897 (107) | 0.3458 (107) | 0.6667 (63) | 0.2897 (107) | 0.2804 (107) |
| `grace` | 512 | 0.7619 (63) | 0.4299 (107) | 0.4299 (107) | 0.7619 (63) | 0.4393 (107) | 0.3551 (107) |
| `grace` | 1024 | 0.8095 (63) | 0.3551 (107) | 0.3738 (107) | 0.8095 (63) | 0.3458 (107) | 0.3271 (107) |
| `grace-slots` | 256 | 0.4603 (63) | 0.1682 (107) | 0.1495 (107) | 0.4444 (63) | 0.1495 (107) | 0.1215 (107) |
| `grace-slots` | 512 | 0.5079 (63) | 0.1682 (107) | 0.2056 (107) | 0.4921 (63) | 0.1682 (107) | 0.1682 (107) |
| `grace-slots` | 1024 | 0.4921 (63) | 0.2056 (107) | 0.2243 (107) | 0.4762 (63) | 0.2056 (107) | 0.1776 (107) |
| `grace-append-only` | 256 | 0.6508 (63) | 0.2897 (107) | 0.3458 (107) | 0.6349 (63) | 0.2897 (107) | 0.2710 (107) |
| `grace-append-only` | 512 | 0.7460 (63) | 0.4393 (107) | 0.4486 (107) | 0.7460 (63) | 0.4393 (107) | 0.3738 (107) |
| `grace-append-only` | 1024 | 0.8254 (63) | 0.4019 (107) | 0.3738 (107) | 0.8254 (63) | 0.4019 (107) | 0.3178 (107) |
| `grace-template` | 256 | 0.6667 (63) | 0.2991 (107) | 0.3458 (107) | 0.6508 (63) | 0.2991 (107) | 0.2710 (107) |
| `grace-template` | 512 | 0.7619 (63) | 0.4299 (107) | 0.4206 (107) | 0.7619 (63) | 0.4393 (107) | 0.3551 (107) |
| `grace-template` | 1024 | 0.8095 (63) | 0.3832 (107) | 0.3832 (107) | 0.8095 (63) | 0.3738 (107) | 0.3271 (107) |
| `rrf` | 256 | 0.6984 (63) | 0.2710 (107) | 0.4019 (107) | 0.6825 (63) | 0.2710 (107) | 0.3178 (107) |
| `rrf` | 512 | 0.7302 (63) | 0.4673 (107) | 0.4579 (107) | 0.7302 (63) | 0.4673 (107) | 0.3738 (107) |
| `rrf` | 1024 | 0.7937 (63) | 0.4112 (107) | 0.3925 (107) | 0.7937 (63) | 0.3925 (107) | 0.3364 (107) |
| `slot-table` | 256 | 0.1270 (63) | 0.0935 (107) | 0.0467 (107) | 0.1270 (63) | 0.0935 (107) | 0.0467 (107) |
| `slot-table` | 512 | 0.1429 (63) | 0.0935 (107) | 0.0561 (107) | 0.1429 (63) | 0.0935 (107) | 0.0561 (107) |
| `slot-table` | 1024 | 0.1746 (63) | 0.1028 (107) | 0.0654 (107) | 0.1746 (63) | 0.1028 (107) | 0.0561 (107) |
| `summary-reuse` | 256 | 0.0794 (63) | 0.1028 (107) | 0.0561 (107) | 0.0794 (63) | 0.1028 (107) | 0.0561 (107) |
| `summary-reuse` | 512 | 0.0794 (63) | 0.1121 (107) | 0.0467 (107) | 0.0794 (63) | 0.1121 (107) | 0.0467 (107) |
| `summary-reuse` | 1024 | 0.0794 (63) | 0.1121 (107) | 0.0467 (107) | 0.0794 (63) | 0.1121 (107) | 0.0467 (107) |
| `mem0` | 256 | 0.6825 (63) | 0.3645 (107) | 0.4766 (107) | 0.6508 (63) | 0.3738 (107) | 0.3925 (107) |
| `mem0` | 512 | 0.7143 (63) | 0.4766 (107) | 0.4486 (107) | 0.6984 (63) | 0.4766 (107) | 0.3738 (107) |
| `mem0` | 1024 | 0.7778 (63) | 0.4953 (107) | 0.4486 (107) | 0.7302 (63) | 0.4860 (107) | 0.3738 (107) |

*Setting (b).*

| System | Budget | Official knowledge-update (n) | Official multi-session (n) | Official temporal-reasoning (n) | Blind knowledge-update (n) | Blind multi-session (n) | Blind temporal-reasoning (n) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `grace` | 256 | 0.6190 (63) | 0.2804 (107) | 0.2523 (107) | 0.6190 (63) | 0.2804 (107) | 0.1963 (107) |
| `grace` | 512 | 0.6508 (63) | 0.3364 (107) | 0.2897 (107) | 0.6508 (63) | 0.3364 (107) | 0.2243 (107) |
| `grace` | 1024 | 0.7778 (63) | 0.3738 (107) | 0.2897 (107) | 0.7619 (63) | 0.3738 (107) | 0.2243 (107) |
| `grace-slots` | 256 | 0.4286 (63) | 0.1308 (107) | 0.1215 (107) | 0.4286 (63) | 0.1308 (107) | 0.0841 (107) |
| `grace-slots` | 512 | 0.4444 (63) | 0.1589 (107) | 0.1682 (107) | 0.4444 (63) | 0.1589 (107) | 0.1121 (107) |
| `grace-slots` | 1024 | 0.4444 (63) | 0.1682 (107) | 0.1776 (107) | 0.4444 (63) | 0.1682 (107) | 0.1402 (107) |
| `grace-append-only` | 256 | 0.6508 (63) | 0.2710 (107) | 0.2710 (107) | 0.6508 (63) | 0.2710 (107) | 0.2170 (106) |
| `grace-append-only` | 512 | 0.6984 (63) | 0.3178 (107) | 0.2710 (107) | 0.6984 (63) | 0.3178 (107) | 0.1963 (107) |
| `grace-append-only` | 1024 | 0.7460 (63) | 0.3364 (107) | 0.2991 (107) | 0.7302 (63) | 0.3271 (107) | 0.2523 (107) |
| `grace-template` | 256 | 0.6032 (63) | 0.2710 (107) | 0.2523 (107) | 0.6032 (63) | 0.2710 (107) | 0.1963 (107) |
| `grace-template` | 512 | 0.6508 (63) | 0.3458 (107) | 0.2710 (107) | 0.6508 (63) | 0.3458 (107) | 0.2150 (107) |
| `grace-template` | 1024 | 0.7778 (63) | 0.3645 (107) | 0.2804 (107) | 0.7619 (63) | 0.3551 (107) | 0.2336 (107) |
| `rrf` | 256 | 0.6508 (63) | 0.2523 (107) | 0.2617 (107) | 0.6508 (63) | 0.2523 (107) | 0.2243 (107) |
| `rrf` | 512 | 0.6825 (63) | 0.3364 (107) | 0.2897 (107) | 0.6825 (63) | 0.3364 (107) | 0.2430 (107) |
| `rrf` | 1024 | 0.7937 (63) | 0.3645 (107) | 0.2897 (107) | 0.7778 (63) | 0.3645 (107) | 0.2336 (107) |
| `slot-table` | 256 | 0.1270 (63) | 0.0935 (107) | 0.0467 (107) | 0.1270 (63) | 0.0935 (107) | 0.0467 (107) |
| `slot-table` | 512 | 0.1429 (63) | 0.0935 (107) | 0.0467 (107) | 0.1429 (63) | 0.0935 (107) | 0.0467 (107) |
| `slot-table` | 1024 | 0.2222 (63) | 0.0935 (107) | 0.0467 (107) | 0.2222 (63) | 0.0935 (107) | 0.0467 (107) |
| `summary-rewrite` | 256 | 0.1111 (63) | 0.0935 (107) | 0.0467 (107) | 0.1111 (63) | 0.0935 (107) | 0.0467 (107) |
| `summary-rewrite` | 512 | 0.1429 (63) | 0.0935 (107) | 0.0467 (107) | 0.1429 (63) | 0.0935 (107) | 0.0467 (107) |
| `summary-rewrite` | 1024 | 0.1587 (63) | 0.0935 (107) | 0.0467 (107) | 0.1587 (63) | 0.0935 (107) | 0.0467 (107) |
| `summary-reuse` | 256 | 0.0952 (63) | 0.0935 (107) | 0.0467 (107) | 0.0794 (63) | 0.0935 (107) | 0.0467 (107) |
| `summary-reuse` | 512 | 0.0952 (63) | 0.0935 (107) | 0.0467 (107) | 0.0952 (63) | 0.0935 (107) | 0.0467 (107) |
| `summary-reuse` | 1024 | 0.0794 (63) | 0.1121 (107) | 0.0467 (107) | 0.0794 (63) | 0.1121 (107) | 0.0467 (107) |
| `mem0` | 256 | 0.7143 (63) | 0.3645 (107) | 0.3084 (107) | 0.6825 (63) | 0.3645 (107) | 0.2523 (107) |
| `mem0` | 512 | 0.7937 (63) | 0.3738 (107) | 0.4019 (107) | 0.7619 (63) | 0.3832 (107) | 0.3491 (106) |
| `mem0` | 1024 | 0.7619 (63) | 0.4019 (107) | 0.3738 (107) | 0.7302 (63) | 0.4112 (107) | 0.3113 (106) |

*Full history, Qwen3.5-27B.*

| System | Budget | Official knowledge-update (n) | Official multi-session (n) | Official temporal-reasoning (n) | Blind knowledge-update (n) | Blind multi-session (n) | Blind temporal-reasoning (n) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `full-history-cached` | full | 0.7302 (63) | 0.2804 (107) | 0.3178 (107) | 0.7302 (63) | 0.2897 (107) | 0.2991 (107) |

*Full history, Gemma 4 31B IT.*

| System | Budget | Official knowledge-update (n) | Official multi-session (n) | Official temporal-reasoning (n) | Blind knowledge-update (n) | Blind multi-session (n) | Blind temporal-reasoning (n) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `full-history-cached` | full | 0.7619 (63) | 0.5701 (107) | 0.5514 (107) | 0.7460 (63) | 0.5794 (107) | 0.4953 (107) |

**Descriptive note on B-10 (not a registered analysis; Log 2026-12-04).** Qwen3.5-27B answered `unknown` on 152 of the 277 questions (Gemma 4 31B IT: 46). These are well-formed abstentions, scored as wrong on answerable questions; they are not invalid outputs and not an infrastructure failure. The integration owner's descriptive check found them concentrated in the question types that need aggregation or date arithmetic (multi-session 59/97, temporal-reasoning 62/102), not explained by context length.

**Disclosures.**

- D012 decision (34) and (35): both formal `mem0` ingests failed on code defects (`6a99`, `878e`; extraction entries that are not objects, and an adapter that was not thread-safe). The adapter was corrected (PR #279) and both ingests were run again as second attempts (`3936` setting (b), `1a10` setting (a), code `06f1862`); the six `mem0` reads read from them. The failed attempts stay listed.
- D012 decision (36) (i): E019 part B ran the budgets 256, 512 and 1,024 before that decision; those runs stay registered and are reported. Budget `full` of the nine budgeted systems is not run (D012 decision 31). No registered hypothesis uses a budget other than 1,024.
- D012 decision (40): the first evidence-score of B-10 (`2ceb`) failed on a code defect in the JSON Lines readers (`str.splitlines` broke lines at Unicode separators inside strings); every reader now splits on "\n" only (PR #289, `de7b057`). The evidence-score of B-10 was run again (`5d34`, second attempt) and that of B-11 (`03ba`) ran on the corrected code; `2ceb` stays listed. Earlier results cannot have been changed by the defect (a broken line never parses). Disclosed deviation from the tagged implementation (protocol section 11).
- D012 decision (29): the two full-history runs use the window of the long-context model (262,144 tokens) instead of the frozen 32,768 (deviation recorded 2026-12-02).
- Blind judge served with `--gpu-memory-utilization 0.57 --max-num-seqs 16` instead of the frozen 0.80 (user decision 2026-12-02, as T037; scheduling settings only; recorded in every judge run).
- The knowledge-update stratum (63 reads) is descriptive only (protocol section 2).

## Conclusion

Pending.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-12-02: manager session `m01-E019` started on `task/E019-formal-longmemeval` from base `fde2b93fc96b57512e3e5b7767bc76a6590dad55`; Issue #255. Dependency T033 is done (tag `preregistration` on `075d8a1`). `uv run python -m grace.cli.preregistration check`: 0 problems in 155 frozen files. This dispatch is preparation only: no model call, no server, no formal run.
- 2026-12-02: Design written from the protocol, before any run: two parts (A: ingest and natural-staleness probe, which completes the LongMemEval-S component of H2c; B: reads, baselines, judges, full history on the two long-context models), cell table, budget scaled from development runs, server plan, open points.
- 2026-12-02: **planned additions made from the data after the tag** (no frozen file is changed; no entry in `deviations.yaml` is needed): `configs/experiments/E019/main-strata-histories.txt` (the 277 held-out history IDs of the three main-text strata; SHA-256 `fa23af82…a31f33`) and `configs/experiments/E019/sessions.json` (history ID -> session IDs; SHA-256 `ae28558b…7e555a`), written by `grace.cli.formal_longmemeval lists --write` through `load_split`. Used: question IDs, the gold label `question_type` and session IDs. Not read, printed or stored: question text, answers, message text. Counts per stratum from the data: knowledge-update 63, temporal-reasoning 107, multi-session 107, equal to the protocol and the benchmark card. A second count straight from the source file (same fields only) gives the same list and mapping. From the session IDs: the 277 histories form one cluster when joined by shared sessions, and 273 of them share a session with a development history (section "Planned additions").
- 2026-12-02: driver and config of part A, new files only: `src/grace/cli/formal_longmemeval.py` calls `stages.run_ingest` (the harness stage behind the development ingests of E007) and `grace.cli.staleness.measure` (E009) with `configs/experiments/E019/natural-staleness.yaml`, which carries the values of the frozen procedure config of E009 (unit test `tests/unit/test_formal_longmemeval.py`). For one call it adds E019 to the experiment table of `grace.cli.staleness` and sets its run root; no existing file is changed. Guards as in the E016 driver: clean tree, held-out only, `--compute` for the ingest, the list files checked against their recorded checksums, attempts, upstream checks of the probe, `formal-run.json` and copies of the two list files in every formal run directory, smoke mode on development data. The ingest is one run of the 277 histories (`shards: 1`); the config can split it.
- 2026-12-02: dry run of part A on development data from the committed tree at `8b53951` (smoke mode of the driver, written outside `runs/E019`, every run directory marked `SMOKE.txt`; not a formal run, no result of it is reported; no model server and no API was called).
  - Probe, for real (CPU): `formal_longmemeval probe --smoke-root … --ingest E007-20261128T174321Z-ac51 --ingest E007-20261128T174321Z-8bf2` completed in 25 s; the record says experiment E019 and split `dev`. Its `events.jsonl` (37,154 events) equals that of the reported development run `E009-20261128T220326Z-0fbe` line for line after sorting (SHA-256 of the sorted file `10fa43bf…f4fd85` both); `histories.jsonl` differs only in the timing field; the resolved config differs only in `config`, `experiment` and `label`.
  - Registered analysis on that record: `grace.cli.registered_analysis --scope development --h2c-longmemeval <smoke probe>` reproduces the development row of protocol section 7: 15,525 rows, 98 histories, 0.9954 [0.9938, 0.9967], estimate 0.9950, standard error 0.00090, tau² 0.000048, z 551.87. With `--longmemeval-histories` and `--longmemeval-sessions` (the 98 development IDs and their sessions, written by the driver's own functions into a scratch directory) the session clusters are formed: one cluster of 98 histories.
  - Registered-scope checks, with the split relabelled: on scratch copies of `run.json` and `resolved-config.yaml` of the smoke probe and of the two development ingests, relabelled `held-out` and re-linked by checksum, `load_run`, `verify_upstream`, `verify_probe` and `verify_manifest` pass in scope `registered` with nothing left unverified (engine block equal to the frozen `grace.yaml`, writer Qwen3-32B, the strategies of the tagged probe, `state_speaker: null`, threshold 1, the bound manifest). The strict population path of H2c (`analyse_h2c` in scope `registered`) was run in memory with the 98 development IDs standing in for the registered list and count.
  - Ingest, record shapes only: `formal_longmemeval ingest --smoke-root … --backend fake --history 07b6f563 --history 09d032c9` (the harness's fake backend, no model) completed; `run.json` and `resolved-config.yaml` have the keys of the development ingest `E007-20261128T174321Z-8bf2`, the `engine` and `write_side` blocks are equal to it, and the snapshot of a history has the same entries. A smoke probe on this ingest (`probe --ingest <smoke ingest>`) completed, which exercises the chain ingest -> probe through the driver.
  - Formal mode on the real run root, refusals only (nothing created): an ingest without `--compute` and a probe on a development ingest are refused.
  - Not exercised: any writer or embedding call (the real ingest), the formal mode beyond its refusals and the unit tests with stand-in stages, `--scope registered` of the analysis as a whole (it needs held-out runs), and everything of part B.
- 2026-12-02: noted from the dry run: with one cluster the session-cluster analysis prints the point value as both interval bounds (development: 0.9954 [0.9954, 0.9954]) together with `most_histories_in_one_cluster: true`; a single cluster gives no interval, and the report must say so in words (protocol section 7).
- 2026-12-02: session `m01-E019` taken over by a new instance (the previous one stopped at an API usage limit after the preparation); startup checks agree with the assignment; worktree clean at `34cfe5b`. Merged `origin/main` (E018 and E019 active, PR #258; D012 Log readings 26 and 27, PR #259).
- 2026-12-02: changes to the driver and config of part A after the independent review of PR #257 at `34cfe5b` (new files of this PR only; no frozen file, no run, no server called):
  - **Server check before a formal ingest** (D012 Log reading 26). Before the run directory exists, `GET <url>/models` on the three servers the ingest names: the run's model (Qwen3-8B, named, no call), the writer and the embedding server. Each must serve exactly the `served_name` of `configs/models/qwen3-8b.yaml`, `configs/models/qwen3-32b.yaml` and the `embedding` block of `configs/engines/grace.yaml`; the writer's `max_model_len` must be at least 32,768 (largest writer input of the development ingests 12,752 tokens plus `max_tokens` 12,288). The replies, with `max_model_len`, are recorded in `formal-run.json` (`servers`).
  - **Post-run counts** (reading 26). After `run_ingest` returns (completed or not), `formal-run-counts.json` next to `formal-run.json`, also printed: call records of `calls.jsonl` by model and status; writer and embedding calls that failed all their transport attempts (a `failed` record at attempt `pipeline.transport_attempts` = 3); the sum of `failures` of the writer states (writer calls that failed all attempts, as the updater counts them); units given up (`failures` at or above `max_unit_failures` = 2); invalid outputs. Only statuses and failure counts are read. (Verdict as corrected below.) An ingest without the counts file is not registered.
  - **Config pinned.** A formal command refuses a `--config` other than the committed `configs/experiments/E019/natural-staleness.yaml`; its SHA-256 is recorded in `formal-run.json` (`config`).
  - **Probe upstream.** Each ingest given to a formal probe must lie in the formal run root, have an ingest cell in its `formal-run.json`, have post-run counts without an infrastructure failure, and be the first registered run of its cell (attempts listed from the run root).
  - **Workers: 8** (was 14), the larger value of the two development ingests (`E007-20261128T174321Z-ac51`: 8, `-8bf2`: 6). A formal ingest takes the value of the config (`--workers` is refused) and records it in `formal-run.json`. The workers have no effect on any history's inputs (each history is written by its own engine); server-side batching and load can change outputs and failure rates; the value is not covered by any frozen file. `shards: 1`. Disclosed here and with the results.
- 2026-12-02: **post-tag changes to `src/grace/` on the run path of part A.** Between the tag `preregistration` and `origin/main`, the only changes to code this path runs (the `ingest` stage of the harness and `grace.cli.staleness`) are those of PR #244 (`06a6c66`), which only open the held-out gate after the tag: `cli/staleness.py` `load_records` accepts a split when `splits.split_open` says it is open (before: development only); `eval/runner/harness/inputs.py` `load_dev` accepts held-out splits once the tag exists; `eval/datasets/benchmarks/splits.py` adds `split_open` (development always, held-out only once the tag exists, nothing else) and `held_out_access`. Nothing that computes a result changes. The rest of the post-tag changes (the registered analysis, the E016 driver, other development tools) are not on this path; `src/grace/cli/formal_longmemeval.py` is the new entry point of this PR.
- 2026-12-02: **what is reported for H2c.** Only the interval of the registered analysis (`grace.cli.registered_analysis --scope registered --h2c-longmemeval`, 10,000 resamples, seed 20261129, by history) is reported for H2c. The numbers in the probe's `distribution.json` (2,000 resamples, seed 0, the decision rule of E002) are descriptives of the E009 procedure and decide nothing. With one session cluster, the session-cluster analysis gives no bootstrap (reading 27; its reporting is handled in a separate PR, not by this session).
- 2026-12-02: **verdict of the post-run counts corrected** at the request of the integration owner (before PR #257 merged; the same correction is made in the E018 driver). The ingest is an infrastructure failure under D012 Log reading 26 if and only if at least one write-side call (writer or embedding) failed all its transport attempts; an embedding call that does so is raised by the harness and ends the run, and its records are counted as well. Only then does the driver print "INFRASTRUCTURE FAILURE", exit 1 and mark the ingest as not registered; a rerun then needs `--another-attempt`. Units given up stay in `formal-run-counts.json` as information, with the number of them in a history that has a transport-failed writer call. Attribution is by history only: a writer call record carries the history and the last version of its unit, the writer state keys a unit by its first version, and the unit bounds are not in what the count reads; the file says so. (In the tagged updater a unit's count in `failures` grows only when its extraction call failed all transport attempts; invalid outputs split the unit or commit it empty without counting.) A run that did not complete without such a failure is reported as not completed, not an infrastructure failure under reading 26, not registered and not marked for a rerun; the integration owner decides.
- 2026-12-02: **formal part A runs** on the instruction of the integration owner after PR #257 merged (merge commit `71e2171a5b60c0651ff9f4ecf647712597705adc`), from branch `task/E019-runs` at that commit, clean tree; `uv run python -m grace.cli.preregistration check`: 0 problems in 155 frozen files. Both commands started detached (`setsid nohup`), logs under `runs/E019/artifacts/logs/`. Servers (`runs/compute.yaml`): writer Qwen3-32B at 8255 (GPU 6) and embeddings Qwen3-Embedding-0.6B at 8256 (GPU 7), session `s01-integration`; the run's model Qwen3-8B at 8252 (GPU 3, `s00-super`, shared), named and not called. Processes, revisions, arguments and tokenizer hashes of these servers: `runs/E018/artifacts/logs/servers-20261202T0120Z.txt` (read-only check by the E018 manager); the 8256 server has the arguments of 8251 plus `--enable-prompt-tokens-details`, which does not affect embeddings. The servers were shared with the four formal E018 ingests from about 01:17 UTC.
  - **A-1** `E019-20261202T012058Z-66b4`, ingest of the 277 histories, 8 workers: completed, 01:20:58 to 04:37:42 UTC (11,804 s). Server check of the driver (`formal-run.json`): Qwen/Qwen3-8B (max_model_len 32,768), Qwen/Qwen3-32B (40,960), Qwen/Qwen3-Embedding-0.6B (32,768). Post-run counts (`formal-run-counts.json`): writer records ok 13,242, invalid_output 135; embedding records ok 135,805; no record of another model; 0 transport-failed records, 0 calls failed all attempts, 0 units given up: no infrastructure failure under D012 Log reading 26, registered. Record: 277 histories equal to the list, 277 writer states, engine block equal to the frozen `grace.yaml`, writer `configs/models/qwen3-32b.yaml`, held-out data with the bound manifest, `code_dirty: false`. Cost (from `calls.jsonl`): 13,377 writer calls, 110.1M input tokens (66.3M cached), 4.33M output tokens; 135,805 embedding calls, 29.2M tokens.
  - **A-2** `E019-20261202T043836Z-9163`, natural-staleness probe on A-1, CPU only: completed, 04:38:36 to 04:39:15 UTC (39 s), no model call. `histories.jsonl` holds the 277 listed histories; upstream the A-1 ingest by its `run.json` checksum; views, strategies and `full_check` as frozen (E009). The copies of the two list files in the run directory have the checksums of the config and are the files to give to the registered analysis. `distribution.json`, `events.jsonl` and `audit-sample.tsv` were not opened.
  - Reports: `report.yaml` in both run directories (experiment-report skill); no metric is copied, because the H2c result is the registered interval of A-3. A-3 (registered analysis) is not run in this dispatch.
- 2026-12-02: cell A-3, registered analysis of H2c, run once by the integration owner `s01-integration` (Results): supported.
- 2026-12-02: manager session `m02-E019` (part B preparation; integration owner `s01-integration`) on `task/E019-part-b` from `origin/main` `50fb72a`, rebased on `fc0d216` after PR #268 (D012 decisions 29 to 31) merged. `uv run python -m grace.cli.preregistration check`: 0 problems in 155 frozen files. No held-out data was read by any model call of this session and no formal run was made.
- 2026-12-02: **part B driver and config**, new files only: `src/grace/cli/formal_longmemeval_b.py` (commands `ingest`, `read`, `run`, `judge`, `official-judge`, `judge-score`, `evidence-score`; guards and post-run counts as in E018), `configs/experiments/E019/accuracy.yaml` (scope of decision 31; full-history window of decision 29), unit tests `tests/unit/test_formal_longmemeval_b.py` (25 tests; `make test` 1,417 tests OK, `make lint` clean). Cell table, driver, deviation of decision 29, budget and run plan rewritten above.
- 2026-12-02: **deviation recorded (D012 decision 29)**: the two full-history runs use `full-history-cached.yaml` with `window_tokens: 262144` and `prompt_reserve_tokens: 1024` set by the experiment config, not the frozen `window_tokens: 32768`; the frozen file is unchanged (section "The part B driver"). The reserve was checked with each long-context tokenizer on the 98 development reads (CPU only, `runs/E019/artifacts/m02-E019-dev/reserve/reserve-dev.json`).
- 2026-12-02: **summary-rewrite cost measured** (decision 31), development run `E019-20261202T180300Z-4b35` (10 development histories, Qwen3-8B on 8252, 8 workers): per history 477 calls, 368K input and 139K output tokens, 566 worker-seconds; extrapolated to the 277: about 132,200 calls, 102M input, 38.5M output, 43.6 worker-hours, about 5.5 to 7.7 h at 8 workers (Budget).
- 2026-12-02: **dry runs of part B on development data** (smoke mode, `runs/scratch/m02-E019/`, every run marked `SMOKE.txt`; no result is reported):
  - fake backend (record shapes): `ingest --system grace-slots` on 2 histories (`E019-20261202T181608Z-83bb`, completed), `read --system grace-slots --reader qwen3-8b --budget 1024` on it (`-181616Z-95ac`, completed), `run --system full-history-cached --reader gemma-4-31b-it --budget full` on 1 history (`-181625Z-5458`, completed; its `resolved-config.yaml` records `engine_config: configs/engines/full-history-cached.yaml` with `window_tokens: 262144`, `prompt_reserve_tokens: 1024`).
  - real servers: `read --system grace --reader qwen3-8b --budget 1024` on the development ingest `E007-20261128T174321Z-ac51`, 3 histories (`-181641Z-5a77`, completed, 11 read-side calls, no failure); `evidence-score` on it (`-181653Z-b290`, completed); `run --system rrf --reader qwen3-8b --budget 512`, 1 history (`-181709Z-efce`, completed); `ingest --system slot-table --reader qwen3-8b`, 1 history (`-181700Z-5cd9`, completed: 457 write-side calls, 4 invalid outputs, no transport failure); `read --system slot-table --reader qwen3-8b --budget 256` on it (`-182318Z-d9b6`, completed). A first attempt of that read (`-182305Z-59b7`) and of the first fake ingest (`-181552Z-8873`) were recorded as failed by the harness because the worktree had uncommitted changes (the harness fails a run of uncommitted code); both repeated after the commit.
  - not exercised: the blind judge (no judge server was up) and the official judge on real calls: the Azure variables were not set in this session. The official-judge stage is covered by unit tests with a scripted transport (templates by question type, deployment as `model`, `api-key` header, usage and spend recorded, key absent from every file, spend cap stops the run). It must be dry-run on development reads before any held-out use (decision 30).
- 2026-12-02: **user decisions** (relayed by the integration owner `s01-integration`): the official judge's spend cap for E019 is USD 10 (`--max-usd 10`; earlier project spend on the E001 comparison judge is accounted separately against D006); the blind-judge server runs with a memory fraction below the frozen 0.80, as in E018, disclosed with the results (open point 5); the setting (a) write sides of the baselines run without a separate cost measurement; the two long-context models are served on GPU 6, one after the other; the Azure credentials come from a file the user keeps outside the repository, loaded into the run's environment by the launcher and never read into a record.
- 2026-12-02: **changes after the independent review of PR #269 at `f1b3ce0`** (driver and tests only; no run): (1) official judge model check: pre-flight call before the run directory exists, every reply checked against `gpt-4.1-mini-2025-04-14` (prefix), mismatch fails the run, `judge-score` refuses such a run; (2) spend: `--max-usd` is the E019 cap over all official judge runs of E019 (formal, scratch and development roots), every attempt logged as it happens (`judge-attempts.jsonl`) and counted, fallback to `calls.jsonl` with proxy counts for a run cut off before its log, Ctrl-C writes the records, prices and cap must be finite; (3) a formal run reads only the committed `accuracy.yaml`; (4) D012 Log reading (32): read-side transport failures make a read or system run an infrastructure failure (section "The part B driver"); (5) a new run of a cell is refused while a completed earlier attempt has no post-run counts (`postrun --run`).
- 2026-12-02: **official judge price read again** (D012 decision 30) by `m02-E019` before any official judge call: Azure Retail Prices API (`https://prices.azure.com/api/retail/prices`, service `Foundry Models`, meters `gpt 4.1 mini` input / cached input / output, standard consumption), read 2026-12-02 19:25 UTC. The deployment type of the project's resource is not recorded (`configs/judges/blind.yaml` documents Sweden Central, standard: regional USD 0.484 / 0.121 / 1.936 per million tokens; Global 0.40 / 0.10 / 1.60). Every official judge run uses the highest standard price over all regions and deployment types, USD 0.55 / 0.138 / 2.20 per million input / cached input / output tokens (`--price 0.55,0.138,2.2`), an upper bound; the price and its source are recorded in `formal-run.json` of each judge run. Cap `--max-usd 10` over all official judge runs of E019 (user decision).
- 2026-12-02: **development dry runs of the official judge and of the run path** (decision 30: dry-run on development reads before any held-out use), by `m02-E019` from a clean detached worktree at `f8f7255e3421a078501bf090a1cad53884c60b47` (`origin/main` after PR #269), smoke root `runs/E019/artifacts/m02-E019-dev/`, every run marked `SMOKE.txt`; no result is reported. Credentials were loaded into the launcher's shell only (never read, printed or recorded).
  - `E019-20261202T192555Z-75d3`: `official-judge` on the smoke read `E019-20261202T181641Z-5a77` (3 development histories): completed; pre-flight and every reply reported `gpt-4.1-mini-2025-04-14`; 1 judged prediction, USD 0.0001.
  - `official-judge` on the smoke runs `-181709Z-efce` (`rrf`) and `-182318Z-d9b6` (`slot-table`): pre-flight passed, then "nothing to judge" (no prediction to send; no run directory).
  - `E019-20261202T192759Z-1c95`: `read --system grace --reader qwen3-8b --budget 1024` on the development ingest `E007-20261128T174321Z-ac51`, 12 development histories, Qwen3-8B 8252 and embeddings 8251: completed (21 s), 12 predictions.
  - `E019-20261202T192914Z-e07d`: `official-judge` on `1c95`: completed; 9 judged predictions, all replies `gpt-4.1-mini-2025-04-14`, USD 0.0006 (E019 total then USD 0.0007).
  - `E019-20261202T193010Z-c20f`: `judge-score` on `1c95` with `e07d` (metric `official-judge-accuracy`): completed.
- 2026-12-02: **formal part B runs started** by `m02-E019` on the instruction of the integration owner `s01-integration`, from a clean detached worktree at `f8f7255e3421a078501bf090a1cad53884c60b47`; `uv run python -m grace.cli.preregistration check` clean (checked by the driver before each formal run). Launchers (outside the repository): `runs/E019/artifacts/m02-E019-launch/chain.sh` runs the driver commands of one tab-separated list one after the other, each detached (`setsid nohup`) with its log under `runs/E019/artifacts/logs/`; `auto_official.py` starts, every 120 s, `official.sh` (B-13 official judge, then its `judge-score`, then B-14 `evidence-score`) for every completed read or system run whose post-run counts show no infrastructure failure; one official judge at a time (lock). Servers (`runs/compute.yaml`): Qwen3-32B 8255 (GPU 6) and 8258 (GPU 7), embeddings 8256 (GPU 7), all `s01-integration`; Qwen3-8B 8252 and embeddings 8251 (GPU 3, `s00-super`, shared). 8253 (GPU 0) is not used. Chains started 19:20 to 19:23 UTC: B-1 and B-4 reads in setting (a) on 8255 (embeddings 8251) and in setting (b) on 8252; the writer passes B-2 (`grace-slots`, writer 8255) and B-3 (`grace-append-only`, writer 8258), embeddings 8256; the setting (b) write side B-7 (`summary-rewrite`), and B-6 (`slot-table`), then B-8 (`summary-reuse`), then B-9 (`mem0`) in setting (b), on 8252 and 8251. Runs and attempts: table "Attempts" above.
- 2026-12-02: manager session `m03-E019` (integration owner `s01-integration`) takes over from `m02-E019`, whose session ended; its detached processes kept running and were checked alive (all chains, `auto_official.py`). Follow-on launchers, outside the repository in `runs/E019/artifacts/m03-E019-launch/` (`followon.sh` waits for a named run of a chain to end and starts the next list only if it exited 0 with no infrastructure failure by its post-run counts; otherwise it logs BLOCKED and starts nothing): B-5 `rrf` system runs (3 per setting; setting (a) on 8255 with embeddings 8256, setting (b) on 8252 with 8251), started 19:41 UTC; reads of B-2 and B-3 in setting (b) (8252, 8251) and setting (a) (B-2 on 8255, B-3 on 8258; embeddings 8256) once their write side ends; then the setting (a) write sides on Qwen3-32B with embeddings 8256: B-6 `slot-table` on 8255 after the B-2 reads; B-8 `summary-reuse` on 8258 after the B-3 reads; B-9 `mem0` on 8258 from the end of B-3; each write side's three reads once it ends. 8253 is not used without the integration owner's consent.
- 2026-12-03: **`mem0` ingests failed on a code defect; corrected (D012 decision 34)**. Both formal ingests of `mem0` failed with `AttributeError: 'str' object has no attribute 'get'` raised inside Mem0 2.2.1 (`Memory._add_to_vector_store`), on an extraction reply whose `memory` list held plain strings instead of objects: `E019-20261202T210434Z-6a99` (setting (b), Qwen3-8B, failed after about 10 minutes, no history finished) and `E019-20261202T225554Z-878e` (setting (a), Qwen3-32B, failed after 2.75 hours, 39 of 277 histories finished (saved in its snapshot)). The call records hold no reply text, so the reply itself is not on file; the shape follows from the traceback (an entry of `memory` was a string). The user decided to treat it as a code defect (D012 Log decision 34): the adapter now rejects such a reply as invalid output (retried once; if the final reply still has that shape, Mem0 stores nothing for the message, as for an unparsable reply) and lists every affected write in the ingest snapshot (`malformed_writes` in each history's `state.json`) and as a warning in `run.log`. The failed runs stay listed. Both ingests are rerun with the corrected code, each with `--another-attempt` citing decision 34, and the six `mem0` reads (two settings, budgets 256, 512 and 1,024) and their judge runs wait for them. This is a disclosed deviation from the tagged implementation; the number of affected writes is reported with the results.
- 2026-12-03: **`mem0` adapter not thread-safe; corrected (D012 decision 35)**. The time of the message being written, put into Mem0's extraction prompt, was kept in one module-level slot, and Mem0's provider factories were swapped without a lock while an engine built its Mem0 instance; with the 8 worker threads of the formal ingests a prompt could carry another history's date or the wall-clock date. The user approved the correction (thread-local time, lock on construction; single-threaded behaviour unchanged; PR #279). No formal `mem0` run had completed; the development `mem0` runs (T037, E014, E022; 2 workers) were exposed and are disclosed as such. Both `mem0` ingests are rerun with 8 workers on the code corrected under decisions 34 and 35, each with `--another-attempt` citing both decisions. This is a disclosed deviation from the tagged implementation.
- 2026-12-04: manager session `m04-E019-partB` (operations; integration owner `s01-integration`), runs B-10 to B-12 of part B, user approval 2026-12-04. Servers 8255, 8258 (Qwen3-32B) and 8256 (embeddings) were stopped and their reservations removed, after checking that no running or pending run used them (all setting (a) runs complete). **B-10** `full-history-cached` on Qwen3.5-27B (revision `81a287c`, GPU 6, port 8257, default window 262,144 accepted by the driver), code `321c0c3`: `E019-20261204T002553Z-01be` completed, 277 read-side calls, 0 failed attempts, no infrastructure failure under readings (26) and (32). Official judge `E019-20261204T010544Z-a1e6`, judge-score `-010555Z-d965`. Its evidence-score `E019-20261204T010621Z-2ceb` failed with `EvaluationError: unparsable_line: 71` on a valid `contexts.jsonl` (all 277 lines parse when split on "\n"). Cause: a code defect, `read_jsonl` split on Unicode line separators (`str.splitlines`) that occur in raw history text. **Deviation, D012 (40)**: every JSON Lines reader now splits on "\n" only (PR #289, main `de7b057`). The evidence-score was rerun on `de7b057` with `--another-attempt` citing D012 (40) and PR #289: `E019-20261204T145733Z-5d34`, completed. `2ceb` stays listed as a failed attempt. The Qwen3.5-27B server then sat idle on GPU 6 from 01:04 to 14:01 UTC (about 13 h), because the session's wait loop matched its own command line (`pgrep -f`) and never returned. No run was affected. **B-11** `full-history-cached` on Gemma 4 31B IT (revision `842da37`, GPU 6, port 8257, window 262,144), code `321c0c3`: `E019-20261204T140440Z-37cc` completed, 277 read-side calls, 0 failed attempts, no infrastructure failure. The official judge auto-runner `m02-E019-launch/auto_official.py` was stopped around 14:50 UTC with its STOP file, because its `official.sh` runs evidence-score right after the judge and B-11's evidence-score had to wait for D012 (40). All other 52 answer-producing runs had been officially judged by then. B-11 was judged by a copy of `official.sh` without the evidence step (`m04-E019-partB/official-noevidence.sh`, same code `f8f7255`, price and `--max-usd 10`): official judge `E019-20261204T151033Z-cfef`, judge-score `-151101Z-a931`. Evidence-score on `de7b057`: `E019-20261204T151128Z-03ba`, completed. Official judge spend of E019 after B-11: USD 0.5712. **B-12** blind judge: DeepSeek-V4-Flash-0731 on GPUs 6,7, port 8254, frozen serve block except `--gpu-memory-utilization 0.57 --max-num-seqs 16` (user decision 2026-12-02, as T037; recorded in every judge run). `judge` then `judge-score` for the 53 answer-producing runs, code `de7b057` (results: see Results).
- 2026-12-04: descriptive check of B-10's abstentions (integration owner, read-only, from `01be` and `37cc` predictions, call records and the LongMemEval-S question types; not a registered analysis). Qwen3.5-27B answered "unknown" on 152 of 277 questions (Gemma 4 31B IT, B-11: 46). Context length does not explain it: median input 122,864 tokens for "unknown" and 123,144 for answered questions. The position of the evidence explains little: by quartile of the earliest evidence session, 57/125, 48/83, 21/36 and 6/13 abstained. It is concentrated in question types that need aggregation or date arithmetic: multi-session 59/97 (B-11: 11/97), temporal-reasoning 62/102 (17/102), knowledge-update 11/58 (2/58); all 20 abstention questions abstained (B-11: 16/20). Where B-10 answered, its official accuracy is roughly 0.72 (B-11 roughly 0.66). Thinking was off as registered (`thinking: false`; median output 14 tokens, maximum 147). Reading: under the registered setting without thinking, Qwen3.5-27B abstains rather than compute across sessions. The raw answer text is not recorded, so this is not checked per answer. No rerun; B-10 is reported with this breakdown as a descriptive note.
- 2026-12-04: **part B Runs, Attempts and copied results** (session `m04-E019-partB`, sole writer of `task/E019-part-b-runs` on the instruction of the integration owner `s01-integration`). `report.yaml` written (experiment-report skill) in all 330 part B run directories, filled from `run.json`, `formal-run.json`, `formal-postrun.json`, `resolved-config.yaml` and `metrics.json` only (script outside the repository, `runs/E019/artifacts/m04-E019-partB/reports.py`, adapted from the E018 one). Runs and Attempts list every part B run with its status, code SHA and attempt reason; the Results tables are copied from the registered score runs (`runs/E019/artifacts/m04-E019-partB/results_md.py`; no value computed). All 53 answer-producing runs completed with no infrastructure failure; 3 of the 330 runs failed and stay listed: the two first `mem0` ingests `6a99` and `878e` (D012 (34)) and the first evidence-score of B-10, `2ceb` (D012 (40)); each was followed by a completed second attempt. Paired differences and cost are pending reporting code (D012 (41), user decisions 2026-12-04): `grace.cli.formal_longmemeval_b_report` in a separate PR (`task/E019-report`), then run once from a clean worktree at its merge SHA.
- 2026-12-04: **part B paired differences (D012 decision (41))** (session `m04-E019-partB`). One formal run of `grace.cli.formal_longmemeval_b_report tables` at `f25e1796af87e95721240c51b18784cd1f0f7728` (clean worktree; 318 inputs, 0 missing; 2026-12-04T17:07Z to 17:17Z, exit 0), output `runs/E019/analysis/tables-20261204T170702Z/`; the table is copied into Results, Part B. Three blind pairs are not computed (one left-out blind judgement each). Cost pending.
- 2026-12-04: **part B cost (D012 decision (41))** (session `m04-E019-partB`). One formal run of `grace.cli.formal_longmemeval_b_report cost` at `f7dfbe50f7ed24858855fd030d06e65c3c0a54c2` (clean worktree; 318 inputs, 0 missing; 2026-12-04T18:01Z to 19:31Z, exit 0; log `runs/E019/artifacts/logs/m04-cost-20261204T180132Z.log`), output `runs/E019/analysis/cost-20261204T180132Z/`. Six `quality_cost` passes: settings (a) and (b) under the official judge (primary) and under the blind judge, and the full-history runs in tokens only. The tables are copied into Results, Part B (Cost).
