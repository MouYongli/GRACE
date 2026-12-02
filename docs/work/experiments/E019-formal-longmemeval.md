---
id: E019
title: "Formal run: LongMemEval-S"
created: 2026-11-23
---

# E019 · Formal run: LongMemEval-S

## Question

With one question per history, where amortisation is least favourable, how do quality and use of the answering LLM's context window compare? Serves RQ1 and the adverse case of RQ3. Required for the paper, not for the preprint; it is the most compute-heavy item and runs after the core.

## Design

Governed by the preregistration (`docs/research/preregistration.md` at the git tag `preregistration`, sections 2, 3, 4, 5, 6, 7, 8 and 11), by the Log of D012 (decisions 1 to 25, readings 23a to 24j, 26 and 27) and by `docs/research/preregistration/deviations.yaml`. Where this file and the protocol differ, the protocol holds. The experiment has two parts. Part A is what the one hypothesis of E019 needs: H2c on LongMemEval-S uses only the change sets of the frozen writer and a CPU-only replay; no question is answered and no judge is called. Part B is the accuracy comparison, which carries no hypothesis.

| Item | Value |
| --- | --- |
| Benchmarks and splits | LongMemEval-S (cleaned), version `98d7416`, manifest `235a008a…ff547d`; the 277 held-out histories of the strata knowledge-update (63), temporal-reasoning (107) and multi-session (107), one question per history, read at the end of the history. ID list: `configs/experiments/E019/main-strata-histories.txt` (planned addition, see below). The other held-out strata (125 histories) are not run in this plan and are reported as not run |
| Systems and baselines | Part A: GRACE's write side (`configs/engines/grace.yaml`, writer Qwen3-32B). Part B: GRACE; the baselines of protocol section 4 (`rrf`, `summary-rewrite`, `summary-reuse`, `slot-table`, `grace-slots`, `grace-append-only`, `grace-template`, `mem0`) in the model settings (a) and (b), no primary; full history answered by each of the two long-context models (Qwen3.5-27B, Gemma 4 31B IT; D012 decision 21) |
| Metrics | Part A: the natural distribution of staleness on the extracted graphs; share of answer-stale events of the types C2, C3 and C4 (H2c). Part B: accuracy by the official per-type judge (Azure OpenAI `gpt-4.1-mini`) and blind-judge accuracy (DeepSeek-V4-Flash-0731); session-level and turn-level evidence recall; per question type; the knowledge-update stratum (63) is descriptive only; cumulative tokens and cost per correct answer |
| Hypothesis | H2c, LongMemEval-S component: the pooled share against one half, 95% interval over the 277 histories (10,000 resamples, seed 20261129), mixed-model test next to it, share without the count family, session-cluster sensitivity analysis (protocol sections 2 and 7). Computed by `grace.cli.registered_analysis --scope registered --h2c-longmemeval <probe run> --longmemeval-histories <list> --longmemeval-sessions <mapping>`. H2c as a whole also needs the LoCoMo component of E018 (reading 23a) |
| Seeds and budget | One run per system, budget and model setting; temperature 0, seed 0, thinking off. Memory budgets 256, 512, 1,024 and full (`configs/common/budgets.yaml`). A rerun only after an infrastructure failure; every attempt is listed; the first completed run is the registered one |
| View settings | As frozen: `configs/views/default.yaml`, instantiation threshold 1, `state_speaker: null`; the task families bound to (user, assistant) |
| Config | Part A: `configs/experiments/E019/natural-staleness.yaml` (shape and values of the frozen procedure config of E009). Part B: configs of the shape of `configs/experiments/T037-date-rendering.yaml`, added with the part B driver before its first run |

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

Part B (no hypothesis). "W" is a write side (stage `ingest`), "R" a read run on it (stage `read`), "S" a `system` run (write and read in one run). One ingest serves every budget. The write side of the four GRACE engines calls only the writer (Qwen3-32B) and the embeddings and so serves both model settings; the write side of `slot-table`, `summary-rewrite`, `summary-reuse` and `mem0` calls the run's model and is made once per setting. The registered analysis requires that a read run sits on an ingest run of its own engine config (`provenance._write_side`).

| Cell | System (engine config) | Write side | Reads per setting | Runs |
| --- | --- | --- | --- | --- |
| B-1 | `grace.yaml` | W: the ingest A-1 | R x budgets | 2 settings x budgets |
| B-2 | `grace-slots.yaml` | W: own writer pass (Qwen3-32B), both settings | R x budgets | 1 W + 2 x budgets |
| B-3 | `grace-append-only.yaml` | W: own writer pass, both settings | R x budgets | 1 W + 2 x budgets |
| B-4 | `grace-template.yaml` | W: own writer pass, both settings (the harness could restore the ingest A-1; the provenance rule would refuse it) | R x budgets | 1 W + 2 x budgets |
| B-5 | `rrf.yaml` | embeddings only | S x budgets (or one W and R x budgets) | 2 x budgets |
| B-6 | `slot-table.yaml` | W per setting (one extraction call per message on the run's model) | R x budgets | 2 W + 2 x budgets |
| B-7 | `summary-rewrite.yaml` | W per setting (one summary call per message) | R x budgets | 2 W + 2 x budgets |
| B-8 | `summary-reuse.yaml` | W per setting (one summary call per block of 8 messages) | R x budgets | 2 W + 2 x budgets |
| B-9 | `mem0.yaml` | W per setting (Mem0's internal calls on the run's model) | R x budgets | 2 W + 2 x budgets |
| B-10 | `full-history.yaml`, `full-history-cached.yaml` on Qwen3.5-27B | none | S, budget full | 1 or 2 |
| B-11 | the same on Gemma 4 31B IT | none | S, budget full | 1 or 2 |
| B-12 | Blind judge (`configs/judges/blind.yaml`) | | one judge run and one judge-score run per answer-producing run | as B-1 to B-11 |
| B-13 | Official LongMemEval judge (`configs/judges/longmemeval-official.yaml`) | | one judge run and one score run per answer-producing run | as B-1 to B-11 |
| B-14 | Evidence recall (`grace.cli.evidence_score`, CPU) | | one per answer-producing run | as B-1 to B-11 |

With the budgets 256, 512 and 1,024 for the nine budgeted systems and `full` for full history only: 54 read or system runs, 2 to 4 full-history runs and 11 write-side runs besides A-1. If `full` is also run for the nine budgeted systems: 18 more read runs (see "Open points").

### What the part B driver needs (second PR)

- Reads and system runs: `grace.cli.reader_scale run` (the driver of T037 and E022; its experiment table is `("E022", "T037")` and must hold E019 for the call, as `formal_controlled` does for E016), with a config of the shape of `configs/experiments/T037-date-rendering.yaml` per budget; write sides through the `ingest` stage of the harness (as part A) per engine config and, for the four baselines above, per setting.
- Blind judge: `grace.cli.run.judge` and `grace.cli.judge_score` (both take a held-out run after the tag; local vLLM judge only).
- Official judge: **no command exists.** `grace.eval.analysis.judging.official.longmemeval_judge` is called from tests only, `grace.cli.run.judge` refuses a provider other than vLLM, and no development run used the official templates. A judge stage for `configs/judges/longmemeval-official.yaml` and its score stage are new code (reporting code of protocol section 11, an addition), to be dry-run on development reads first.
- Evidence scoring: `grace.cli.evidence_score` (CPU, no model).
- Full history on the long-context models: a `system` run with `--model-config configs/models/qwen3.5-27b.yaml` or `gemma-4-31b-it.yaml`. The frozen engine configs `full-history.yaml` and `full-history-cached.yaml` set `window_tokens: 32768`, the window of Qwen3-8B; as they stand they cut the context to 31,744 tokens whatever the model (see "Open points").
- The same guards as part A: clean tree, held-out only, required `--compute`, attempts, upstream checks, smoke mode on development data.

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
| `grace-slots`, `grace-append-only`, `grace-template` (Qwen3-32B writer; one run each) | not measured on LongMemEval-S; assumed equal to A-1 | about 13,400 each | about 110.5M each | about 4.6M each | about 30 each |
| `slot-table`, setting (b) | `E001-20261125T182216Z-feaf` (1 history, Qwen3-8B, a GPU shared with another job): 473 calls, 443,690 input, 12,865 output, 481 s | about 131,000 | about 123M | about 3.6M | about 37 |
| `summary-rewrite`, setting (b) | `E001-20261125T182215Z-1826` (1 history): 464 calls, 409,032 input, 189,047 output, 3,409 s; `T003-20261125T010341Z-eb82` (1 history): 388 calls, 87,732 output, 434 s | about 128,500 | about 113M | 24M to 52M | 33 to 262 |
| `summary-reuse`, setting (b) | `E001-20261125T182220Z-e5f7` (3 histories): 186 calls, 404,217 input, 42,650 output, 1,040 s | about 17,200 | about 37M | about 3.9M | about 27 |
| `mem0`, setting (b) | LoCoMo only, `T037-20261130T162434Z-6b32` (928 messages, Qwen3-8B): 934 calls, 8.12M input, 80K output, 1,849 embeddings, 436 worker-seconds | about 136,700 | about 1.19G | about 11.7M | about 18 |
| `mem0`, setting (a) | LoCoMo only, `T037-20261130T162434Z-eff4` (Qwen3-32B): 8.15M input (7.41M cached), 91K output, 1,468 worker-seconds | about 136,700 | about 1.19G (mostly cached prefix) | about 13.3M | about 60 |
| `slot-table`, `summary-rewrite`, `summary-reuse`, setting (a) | no development run on Qwen3-32B | as setting (b) | as setting (b) | as setting (b) | not measured; Mem0 took 3.4 times as long on Qwen3-32B |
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

The reads are small next to the write sides: one question per history.

Judges (56 to 58 answer-producing runs; 74 to 76 if `full` is run for every system; at most 277 judged reads per run, and outputs `unknown` or `invalid` are scored by rule and not sent: in development 69% to 78% of the reads were judged).

| Judge | Scaled from | Calls | Input tokens | Output tokens |
| --- | --- | --- | --- | --- |
| Blind judge | E022 and T037 judge runs (for example `T037-20261130T221305Z-2400`): 295 input and 3.4 output tokens per call, under 1 s per run | at most 16,066 (58 runs); 21,052 (76 runs) | at most 4.7M; 6.2M | at most 55K; 72K |
| Official judge, Azure OpenAI | never run with the official templates. Nearest evidence: the blind prompt on `gpt-4.1-mini`, `E001-20261126T024744Z-dd91` and five more runs: 313 prompt and 2.2 completion tokens per call. The official templates hold the same three texts; replies are capped at 10 tokens | at most 16,066; 21,052 | about 5.0M; 6.6M | at most 0.16M; 0.21M |

Cost of the official judge: the repository records one price, USD 0.484 per million input tokens and USD 1.936 per million output tokens (Azure retail price of `gpt-4.1-mini`, Sweden Central, read on 2026-11-25; `docs/work/tasks/T034-optional-adapters.md` and the E001 file). At that price the calls above cost about USD 2.8 (58 runs) to USD 3.6 (76 runs). The price must be read again before the run; D006 sets a project budget of EUR 50 and expected USD 4 to 8 for this judge.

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

### Open points (listed, not resolved)

1. **Full history and `window_tokens`.** The frozen `full-history.yaml` and `full-history-cached.yaml` set `window_tokens: 32768` and `prompt_reserve_tokens: 1024`. A run on a long-context model with these files cuts the history to 31,744 tokens. The protocol says the baseline is "answered by long-context models" because the histories "exceed the native window of both Qwen3 models". Running it on the whole history needs the window of the long-context model in the engine parameters: either set by the experiment config for this run (as E016 sets `state_speaker`), which then differs from the frozen engine block, or a changed frozen file (a deviation). Not decided here.
2. **Which full-history rows.** Section 4 lists full history "without and with prefix caching"; section 3 says each long-context model is "its own full-history row". Two runs (one per model) or four (each model without and with caching)? The two engine configs give the same answers at temperature 0 and differ in the cost accounting.
3. **Budget `full` for the budgeted systems.** "One run per system, budget and setting" with the levels 256, 512, 1,024 and full: for GRACE, `rrf` and the others, `full` means the whole visible history as memory (about 115K tokens), which does not fit the window of Qwen3-8B or Qwen3-32B. Development ran `full` only for full history. Are the 18 `full` runs of the budgeted systems left out, and reported how?
4. **Serving arguments of the long-context models and of the writer.** The frozen model configs record none. The window (`--max-model-len`), the memory fraction and the number of concurrent sequences are chosen at start-up; neither model was ever served here, and the token count of the held-out histories under their tokenizers is not known (development histories: at most 125,876 tokens with the Qwen3 tokenizer). The default window 262,144 is the safe choice. The shared Qwen3-32B server runs with window 40,960 and `--reasoning-parser qwen3`; an earlier one ran with 32,768 and a memory fraction of 0.5; which one served the development ingest `ac51` is not recorded in that run.
5. **Judge memory fraction.** The frozen `serve:` block of the judge says `--gpu-memory-utilization 0.80`; that does not fit beside other jobs today, and T037 used 0.57. Is the fraction part of what is frozen?
6. **One writer pass or four.** `grace-template` reads the same write side as `grace` at harness level; the registered provenance rule (written for H1a and H1b) requires an ingest per engine config. LongMemEval-S accuracy carries no hypothesis. Re-using A-1 for `grace-template` would save one writer pass (about 30 worker-hours); `grace-slots` and `grace-append-only` need their own pass in any case.
7. **Cost of the baselines' write sides.** `summary-rewrite` alone is estimated at 24M to 52M output tokens per setting, and the four baselines with an LLM write side are run in two settings. Whether all of them run on all 277 histories is a scope question for the integration owner; this file plans them in full.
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

### Attempts

Every attempt of every formal run is listed here, completed or failed. A cell is run again only after an infrastructure failure (protocol section 7); the first completed run is the registered one. The driver lists the earlier attempts of a cell before it starts and records them in `formal-run.json` of the new run directory.

| Run ID | Cell | Started (UTC) | Status | Reason, if not the first attempt |
| --- | --- | --- | --- | --- |
| `E019-20261202T012058Z-66b4` | A-1 (ingest, shard 1/1) | 2026-12-02 01:20:58 | completed, registered | first attempt |
| `E019-20261202T043836Z-9163` | A-2 (probe) | 2026-12-02 04:38:36 | completed | first attempt |

## Results

Part A: runs A-1 and A-2 completed. Cell A-3, the registered analysis of H2c, ran once on 2026-12-02 (`grace.cli.registered_analysis --scope registered` with `--h2c-locomo` E018 `5f27` and `--h2c-longmemeval` A-2 `9163`, code `31522f71b4096f2cc6a646e309b13cf4356f9933`, clean detached worktree; exit 0, `complete: true`, no error; output `runs/E019/artifacts/registered-analysis-h2c-20261202/`, `table.md` SHA-256 prefix `4194c2be`, `result.json` `bea36ee1`).

**H2c: supported.** Share of answer invalidations caused by changes of classes C2-C4:

| Analysis | Rows | Share [95% interval] | Rule |
| --- | --- | --- | --- |
| LongMemEval-S, 277 histories | 45,276 | 0.9963 [0.9955, 0.9970] | interval above 0.5: supported; mixed model agrees |
| LoCoMo, 8 conversations | 2,811 | 0.9932 [0.9862, 0.9977] | point estimate above 0.5 |
| LoCoMo without conv-30 (sensitivity) | 2,733 | 0.9952 [0.9917, 0.9985] | no verdict |
| Without the count family | | LongMemEval-S 0.9941 [0.9928, 0.9953]; LoCoMo 0.9873 [0.9739, 0.9956] | no verdict |

Session clusters are not available: the 277 histories form one cluster through shared sessions (D012 reading (27)), so the instance interval is labelled a lower bound of the uncertainty. 273 of the 277 held-out histories share sessions with development histories (disclosure). Part B: not run.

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
