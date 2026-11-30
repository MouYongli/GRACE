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
  - A development check in both model settings of D012 (all modules on Qwen3-32B; Qwen3-32B writer with Qwen3-8B planning and answering): LoCoMo dev at budget 1,024 for GRACE, rrf, full history (cached) and Mem0; controlled sequences for GRACE and rrf; LongMemEval-S dev (67 main-text reads) for GRACE and rrf with the local blind judge. Compared against E022's runs of the same arms: temporal-category F1 and judge accuracy, and whether GRACE - baseline changes.
- Out of scope: answer prompt changes, scorer changes, any other tuning.
- Candidate worker subtasks and write scopes: to be set by the integration owner of the round.

## Acceptance

- [ ] Every system's context renders dates through the shared formatter; a test checks one context per system.
- [ ] Development check runs completed with reports; results and the comparison with E022 recorded in this file.
- [ ] `make test` and `make lint` pass.

## Deliverables

Shared formatter in `src/grace/`, tests, development check runs and their comparison.

## Design

Written by worker w01-T037 before coding (2026-11-30).

**Where a time reaches the answering LLM.** Searched in `src/grace/` for every place that writes a
time into a working context or into the answer prompt:

| Place | System(s) | Text before |
| --- | --- | --- |
| `eval/engines/baselines/base.py` `render_message` | every message line of rrf, bm25, dense, last-k, full history, full history (cached), summary (its recent messages and its summariser input) | `[D1:3] (2023-05-08T13:56) Caroline: ...` |
| `eval/engines/baselines/tagged.py` `_message_fragment` | tagged retrieval | same, with the act tags |
| `eval/engines/baselines/slots.py` `render_row` | slot-table baseline | `[m3] (2023-05-08T13:56) slot = value ...` |
| `eval/engines/baselines/mem0.py` `_build` | Mem0 (time of the message a memory came from) | `[D1:2] (2023-05-18T13:47) Evan ...` |
| `eval/engines/baselines/graphiti.py` `render_bound` | Graphiti (edge validity) | `(valid 2023-05-08T13:56 to unknown)` |
| `context/pipeline/assembly/layout.py` `line` | GRACE: recent, evidence and further-retrieval message lines | `[D1:3] (2023-05-08T13:56) Caroline: ...` |
| same, state items (kinds `claim`, `view`) | GRACE: query answers (`date = 2023-05-08`), view sentences (template or checked LLM rendering, which must contain the value's ISO lexical form) | ISO literals of `xsd:date` / `xsd:dateTime` values |
| `eval/runner/harness/answer.py` `messages_for` | every system: the `Current date:` line of the answer prompt (`asked_at`, else the time of the last visible message) | `Current date: 2023-08-25T13:33` |

Not changed, because they do not reach the answering LLM's context or are model-written text:
the writer, vocabulary, slot-extraction, tagging, planner (`reference_date`), view-rendering and
view-rewrite prompt inputs, Mem0's and Graphiti's ingest-time reference dates; stored records
(adapters keep ISO, contracts.md "Benchmark records"); message text itself; free text written by a
model (Mem0 memories, summaries, Graphiti facts). The answer prompt template is unchanged; only
the value filled into its `asked_at` slot is rendered.

One intended exception on the write side: the summary baselines (`summary-reuse`,
`summary-rewrite`) build their summariser input with the same `render_message` as their context
lines, so the summariser now also sees natural dates. Keeping one rendering per message for that
baseline is preferred over a second, ISO-stamped variant; no summary baseline is run in the
development check below.

**Formatter.** One pure function, `render_time` in `context/api.py` (the one module that GRACE,
the baselines and the harness may all import, structure.md), with no locale or time-zone
dependence (fixed English month names, no `strftime`, no conversion):

- `2023-05-08` -> `8 May 2023`;
- `2023-05-08T13:56` and `2023-05-08T13:56:00` -> `8 May 2023, 13:56`; non-zero seconds are
  kept (`13:56:07`), fractions of a second are dropped;
- an offset is kept as written (`Z` -> `UTC`, `+02:00` -> `UTC+02:00`);
- anything that is not an ISO 8601 extended date or date-time (`unknown`, `None`, raw strings) is
  returned unchanged.

`render_times` applies it to every ISO date or date-time token inside a text; GRACE uses it on the
text of state items (kinds `claim` and `view`) only, where such tokens are serialisations of typed
graph values; message text is never rewritten. Budgets are enforced on the rendered text as before
(GRACE's item costs and the baselines' packer count the rendered lines), so token counts change
slightly. The form is not tailored to one benchmark: LoCoMo gold writes `7 May 2023`;
LongMemEval-S gold for temporal reasoning is mostly durations and counts, and its question dates
are rendered the same way; change-seq messages carry date-only episode times.

## Runs

Worker w01-T037. Run directories `runs/T037/artifacts/w01-T037/T037/<run-id>/` under PROJECT_ROOT, each with `run.json` and `report.yaml`. Driver `grace.cli.reader_scale` with `configs/experiments/T037-date-rendering.yaml` (E022's inputs, budgets, seeds and servers; only the code differs); LoCoMo scoring `grace.cli.locomo_score`, change-seq `reader_scale score`. Comparisons (not runs): `compare-locomo-20261130/` (`reader_scale compare`, code `7339144`), `compare-change-seq-20261130/` (`reader_scale compare`, code `05176d0`), `strata-locomo-20261130b/` (`grace.cli.date_rendering strata`, code `05176d0`; supersedes `strata-locomo-20261130/`, same numbers without the relative-answer count), from `manifest-locomo.yaml` and `manifest-change-seq.yaml` in the same directory; `outputs-longmemeval-s-20261130/summary.json` (LongMemEval-S output counts, `grace.cli.date_rendering outputs` from `manifest-longmemeval-s.yaml`, with code SHA and command; it replaces `lme-outputs-20261130.json`, an earlier inline script's output with the same counts and no provenance). Code: runs at `cdce935`, `d299595`, `7339144` or `05176d0`, all clean; the commits after `cdce935` add only the comparison module and the `mem0-m32` upstream in the config, so contexts are identical across them.

| Run ID | Status | Arm | E022 counterpart |
| --- | --- | --- | --- |
| `T037-20261130T151524Z-6f96` | completed | Mem0 ingest, LoCoMo dev, memory LLM Qwen3-32B (928 messages) | (none; E022 used E014's 8B ingest) |
| `T037-20261130T151524Z-cc0e` | completed | LoCoMo grace, 32B; score `T037-20261130T152743Z-461a` | `E022-20261129T230313Z-f940` / `231226Z-fa51` |
| `T037-20261130T152235Z-8528` | completed | LoCoMo grace, 8B; score `T037-20261130T152744Z-481a` | `230313Z-9342` / `230815Z-2cac` |
| `T037-20261130T152507Z-fa10` | completed | LoCoMo rrf, 32B; score `T037-20261130T153926Z-c9cf` | `230313Z-00dd` / `230812Z-6fd0` |
| `T037-20261130T152831Z-0f67` | completed | LoCoMo rrf, 8B; score `T037-20261130T153927Z-c983` | `230313Z-afb8` / `230816Z-7d6c` |
| `T037-20261130T152945Z-35c6` | completed | LoCoMo full history (cached), 32B; score `T037-20261130T153928Z-40fd` | `230805Z-6943` / `231613Z-d520` |
| `T037-20261130T153342Z-2aa4` | completed | LoCoMo full history (cached), 8B; score `T037-20261130T153929Z-c535` | `230313Z-6aa6` / `230813Z-82d9` |
| `T037-20261130T153630Z-e5c7` | completed | LoCoMo Mem0 (E014 8B ingest), 32B reader; score `T037-20261130T153930Z-4be5` | `230313Z-7ca3` / `230814Z-821c` |
| `T037-20261130T153830Z-a4a1` | completed | LoCoMo Mem0 (E014 8B ingest), 8B; score `T037-20261130T153931Z-fdcf` | `230313Z-d6c0` / `230818Z-21b6` |
| `T037-20261130T152740Z-ed91` | completed | LoCoMo Mem0 on the 32B ingest `6f96`, 32B (`mem0-m32`); score `T037-20261130T153932Z-8342` | (none) |
| `T037-20261130T153442Z-f2c0` | completed | change-seq grace, 32B; score `T037-20261130T155356Z-fc4d` | `230806Z-b21e` / `233300Z-83ba` |
| `T037-20261130T154520Z-4a2b` | completed | change-seq grace, 8B; score `T037-20261130T155538Z-04d8` | `230806Z-4cfb` / `232018Z-3cce` |
| `T037-20261130T154520Z-5a8f` | completed | change-seq rrf, 32B; score `T037-20261130T155358Z-b6bd` | `230438Z-fe6c` / `230821Z-288e` |
| `T037-20261130T154811Z-3882` | completed | change-seq rrf, 8B; score `T037-20261130T155400Z-4d96` | `230438Z-967c` / `230819Z-0698` |
| `T037-20261130T151532Z-cf3d` | completed | LongMemEval-S grace, 32B (67 reads); judge `T037-20261130T221256Z-4a6b`, judge accuracy `T037-20261130T221336Z-1e4e` | `231234Z-3f75` |
| `T037-20261130T151734Z-d7e5` | completed | LongMemEval-S grace, 8B (67 reads); judge `T037-20261130T221305Z-2400`, judge accuracy `T037-20261130T221345Z-8f75` | `230820Z-2e61` |
| `T037-20261130T151836Z-cc2a` | completed | LongMemEval-S rrf, 32B (98 reads); judge `T037-20261130T221314Z-c4a8`, judge accuracy `T037-20261130T221354Z-2fae` | `231247Z-980c` |
| `T037-20261130T152710Z-2667` | completed | LongMemEval-S rrf, 8B (98 reads); judge `T037-20261130T221322Z-7b78`, judge accuracy `T037-20261130T221402Z-4554` | `230821Z-3e6a` |

34 further runs, `T037-20261130T151112Z-4be8` to `T037-20261130T151514Z-f7b7` (list in `runs/T037/artifacts/w01-T037/logs/failed-setup-runs.txt`) are `failed` at start: the session pointed `HF_HOME` and then `XDG_CACHE_HOME` into RUN_DIR/cache, so the pinned tokenizer was not found (`TokenizerPinError`); no model call was made. Not used.

## Results

Development data only; seed 0, temperature 0; budget 1,024 (full history: `full`). Setting (a) = all modules Qwen3-32B (reader `qwen3-32b`); setting (b) = Qwen3-32B writer, Qwen3-8B planning and answering (reader `qwen3-8b`). Intervals: 95% percentile bootstrap at read level, 10,000 resamples, seed 20261128 (as E022); "a / b" = reads where the first / second arm scores higher. E022 numbers are recomputed from E022's score runs by the same code and equal those in E022's file.

### LoCoMo dev (308 reads, F1, categories 1-4)

Per arm (`strata-locomo-20261130b/summary.json`, `compare-locomo-20261130/summary.json`). Categories 1 multi-hop / 2 temporal / 3 open-domain / 4 single-hop; unknown / invalid outputs; "ISO / natural" = category-2 answers containing an ISO date / a natural-language date.

| System | Setting | F1 T037 [read CI] | F1 E022 | T037 - E022 [read CI] (a / b) | temporal T037 vs E022 | temporal diff [read CI] | categories 1 / 3 / 4 T037 | unknown / invalid T037 (E022) | ISO / natural T037 (E022) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRACE | a (32B) | 0.414 [0.370, 0.459] | 0.335 | +0.079 [+0.053, +0.106] (63 / 14) | 0.441 vs 0.112 | +0.329 [+0.248, +0.413] | 0.254 / 0.166 / 0.524 | 56 / 6 (58 / 5) | 0 / 37 (37 / 1) |
| GRACE | b (8B) | 0.417 [0.374, 0.461] | 0.340 | +0.078 [+0.051, +0.106] (54 / 20) | 0.436 vs 0.077 | +0.359 [+0.279, +0.440] | 0.284 / 0.126 / 0.525 | 47 / 1 (43 / 1) | 0 / 42 (42 / 0) |
| rrf | a | 0.425 [0.381, 0.469] | 0.339 | +0.086 [+0.058, +0.117] (61 / 20) | 0.475 vs 0.119 | +0.356 [+0.268, +0.443] | 0.250 / 0.213 / 0.524 | 57 / 5 (63 / 2) | 0 / 38 (36 / 2) |
| rrf | b | 0.425 [0.383, 0.467] | 0.343 | +0.082 [+0.053, +0.111] (61 / 15) | 0.453 vs 0.081 | +0.372 [+0.293, +0.450] | 0.294 / 0.177 / 0.520 | 43 / 1 (44 / 0) | 0 / 44 (40 / 0) |
| full history (cached) | a | 0.378 [0.338, 0.420] | 0.348 | +0.030 [+0.005, +0.056] (52 / 41) | 0.302 vs 0.150 | +0.152 [+0.082, +0.227] | 0.318 / 0.215 / 0.474 | 58 / 2 (48 / 2) | 0 / 21 (16 / 3) |
| full history (cached) | b | 0.449 [0.405, 0.493] | 0.357 | +0.092 [+0.060, +0.124] (68 / 24) | 0.448 vs 0.055 | +0.392 [+0.317, +0.470] | 0.397 / 0.067 / 0.544 | 26 / 21 (27 / 23) | 0 / 43 (32 / 0) |
| Mem0 (8B memory LLM) | 32B reader | 0.423 [0.380, 0.466] | 0.387 | +0.036 [+0.013, +0.061] (27 / 26) | 0.465 vs 0.332 | +0.133 [+0.057, +0.212] | 0.339 / 0.321 / 0.462 | 53 / 9 (57 / 5) | 0 / 43 (14 / 28) |
| Mem0 (8B memory LLM) | b | 0.417 [0.375, 0.461] | 0.362 | +0.056 [+0.032, +0.080] (40 / 18) | 0.426 vs 0.217 | +0.209 [+0.124, +0.296] | 0.356 / 0.196 / 0.483 | 56 / 1 (60 / 2) | 0 / 40 (28 / 12) |
| Mem0 (32B memory LLM, `mem0-m32`) | a | 0.428 [0.386, 0.472] | (not run) | | 0.486 | | 0.336 / 0.291 / 0.469 | 65 / 6 | 0 / 37 |

GRACE - baseline under the new rendering, and the change against E022 (difference in differences, `compare-locomo-20261130`):

| Pair | Setting | T037 [read CI] (a / b) | temporal [read CI] | E022 | DiD T037 - E022 [read CI] |
| --- | --- | --- | --- | --- | --- |
| GRACE - rrf | a | -0.011 [-0.034, +0.012] (32 / 38) | -0.034 [-0.076, -0.004] | -0.003 | -0.008 [-0.027, +0.010] |
| GRACE - rrf | b | -0.008 [-0.028, +0.013] (22 / 32) | -0.017 [-0.052, +0.014] | -0.004 | -0.004 [-0.023, +0.015] |
| GRACE - full history (cached) | a | +0.036 [-0.006, +0.080] (102 / 74) | +0.139 [+0.052, +0.229] | -0.012 | +0.049 [+0.020, +0.078] |
| GRACE - full history (cached) | b | -0.032 [-0.073, +0.010] (67 / 82) | -0.011 [-0.094, +0.069] | -0.018 | -0.014 [-0.044, +0.015] |
| GRACE - Mem0 (8B memory LLM) | 32B reader | -0.009 [-0.051, +0.035] (91 / 95) | -0.024 [-0.120, +0.071] | -0.052 | +0.043 [+0.012, +0.072] |
| GRACE - Mem0 (32B memory LLM) | a | -0.014 [-0.054, +0.027] (86 / 94) | -0.045 [-0.129, +0.039] | (not run) | |
| GRACE - Mem0 (8B memory LLM) | b | -0.000 [-0.040, +0.041] (85 / 85) | +0.010 [-0.073, +0.090] | -0.022 | +0.022 [-0.005, +0.049] |

Reading (descriptive): the rendering removes the ISO answers entirely (0 of about 60 temporal answers in every arm, against 14 to 42 in E022) and raises temporal F1 from 0.06-0.15 to 0.30-0.48 in GRACE, rrf and full history (cached), and from 0.332 / 0.217 to 0.465 / 0.426 in Mem0; overall F1 rises by +0.03 to +0.09 in every arm, with no category other than temporal moving consistently. The gain is shared, so the ordering of GRACE, rrf and Mem0 is unchanged within the intervals: GRACE stays level with rrf (-0.011, -0.008) and now also with Mem0 (-0.009 / -0.014 in setting a, -0.000 in b); Mem0 gained less because its memories already carried natural dates (28 of 59 temporal answers natural in E022). Full history (cached) with the 32B reader gains least (+0.030; temporal 0.302): it answers 26 of 55 temporal questions with an unresolved relative phrase (`Yesterday`, `Last week`), as in E022 (28 of 58), against 6 to 16 for the other 32B arms (`relative_only` in `strata-locomo-20261130b`); with the 8B reader it is the best arm (0.449) but has 21 invalid outputs (E022: 23). So GRACE - full history flips sign between the settings (+0.036 in a, -0.032 in b), both intervals including 0.

**Mem0 ingest with Qwen3-32B (`mem0-m32`), extraction failures.** From `calls.jsonl` of `T037-20261130T151524Z-6f96` and E014's 8B ingest `E014-20261128T090720Z-c4f1` (same adapter, engine config, decoding, `max_tokens` 2,000 and thinking disabled through `chat_template_kwargs` in both model configs): of 987 Mem0 extraction calls, 108 are `invalid_output` (E014: 8 of 932). Every message gets one call and one retry after invalid output (928 messages + 59 retries = 987). 59 messages failed the first attempt; 10 recovered on the retry; 49 messages (5.3%) failed both attempts, and Mem0 stored nothing for them (E014: 4, 0.4%). The ingest log (`logs/ingest-mem0-m32.r3.log`) gives the cause of these 49 final failures as Mem0's own parser: 47 `Extra data` (a complete JSON value followed by more text: the invalid replies are short, median 76 output tokens, with the error at character 184 to 815; Mem0's fallback takes the text from the first `{` to the last `}`, which still spans more than one value) and 2 truncations at the 2,000-token cap (`Expecting ',' delimiter` near character 7,000; 4 invalid attempts reach 2,000 tokens). E014's 8 invalid attempts are all 2,000-token truncations. The raw reply text is not stored in the ledger, so the exact form of the extra content is inferred from the parser errors. Under identical settings this is the 32B model's own output behaviour, recorded as a limitation of the `mem0-m32` arm: its store holds 1,086 memories against 1,133 in E014's ingest. One adapter choice applies to both models and may matter more for the 32B model: Mem0 asks for `response_format: json_object`, which the model port does not pass on (module docstring of `eval/engines/baselines/mem0.py`); with it, vLLM would constrain the reply to one JSON object. Changing it is a baseline-configuration decision; the user took it the same day (next section).

### Mem0 correction: json_object request passed to the server

User decision 2026-11-30, before the configuration lock (D012), recorded as a baseline-configuration correction: the Mem0 adapter now passes Mem0's own `response_format: {"type": "json_object"}` through the model port to vLLM, for both models and for Mem0's extraction calls only (commit `34d9fb9`; `tests/integration/test_response_format.py` checks that every other engine's port calls are unchanged: none for all engines except rrf-tagged's and Graphiti's configured `json_schema`). New Mem0 ingests of the same two LoCoMo dev conversations, otherwise as `c4f1` (8B) and `6f96` (32B), at code `34d9fb9`; reads at 1,024 with the T037 rendering at `c24677f`; comparisons at `7b1f660` (`strata-locomo-mem0json-20261130/` with `--pair`, `compare-locomo-mem0json-20261130/`, from `manifest-locomo-mem0json.yaml`).

| Ingest | Memory LLM | json_object | extraction calls | invalid attempts | messages without memories | memories |
| --- | --- | --- | --- | --- | --- | --- |
| `E014-20261128T090720Z-c4f1` | Qwen3-8B | no | 932 | 8 | 4 (truncation) | 1,133 |
| `T037-20261130T162434Z-6b32` | Qwen3-8B | yes | 934 | 10 | 4 (truncation) | 1,138 |
| `T037-20261130T151524Z-6f96` | Qwen3-32B | no | 987 | 108 | 49 (47 extra data, 2 truncation) | 1,086 |
| `T037-20261130T162434Z-eff4` | Qwen3-32B | yes | 934 | 10 | 4 (truncation) | 1,181 |

With the request passed on, the 32B model's extra-text failures disappear; the remaining failures in both ingests are replies cut at the 2,000-token cap (every invalid attempt reaches 2,000 output tokens; ingest logs `logs/ingest-mem0-json-8b.log`, `-32b.log`).

| Arm (T037 rendering, budget 1,024) | Read / score run | F1 [read CI] | categories 1 / 2 / 3 / 4 | unknown / invalid |
| --- | --- | --- | --- | --- |
| Mem0, 32B ingest `eff4`, 32B reader (setting a) | `T037-20261130T163711Z-c90d` / `T037-20261130T163936Z-d67b` | 0.430 [0.388, 0.472] | 0.336 / 0.431 / 0.243 / 0.508 | 61 / 3 |
| Mem0, 8B ingest `6b32`, 8B reader (setting b) | `T037-20261130T163711Z-5320` / `T037-20261130T163935Z-542b` | 0.436 [0.392, 0.479] | 0.374 / 0.487 / 0.174 / 0.487 | 55 / 0 |

| Pair | Setting | F1 difference [read CI] (a / b) | temporal [read CI] |
| --- | --- | --- | --- |
| Mem0 corrected - Mem0 before (`eff4` vs `6f96` ingest) | a | +0.001 [-0.030, +0.033] (72 / 64) | -0.055 [-0.126, +0.016] |
| Mem0 corrected - Mem0 before (`6b32` vs `c4f1` ingest) | b | +0.018 [-0.008, +0.044] (56 / 42) | +0.062 [+0.011, +0.120] |
| GRACE - Mem0 corrected | a | -0.015 [-0.054, +0.023] (81 / 92) | +0.010 [-0.076, +0.096] |
| GRACE - Mem0 corrected | b | -0.018 [-0.060, +0.023] (81 / 90) | -0.051 [-0.140, +0.033] |

Reading (descriptive): the correction changes Mem0's F1 within the intervals in both settings (it recovers 45 messages' memories with the 32B memory LLM, but the F1 of that arm moves by +0.001); GRACE - Mem0 stays within about -0.02 with intervals including 0 in both settings (before the correction: -0.014 in a, -0.000 in b). These corrected arms (`mem0-j32`, `mem0-j8`) replace `mem0-m32` and `mem0` (E014 ingest) as T037's Mem0 arms for D012. Mem0 has no LongMemEval-S ingest in E014 or E022 (Mem0 was run on LoCoMo only), so nothing there needs a rerun.

### Controlled sequences, change-seq (5 sequences, 262 scored reads, set match)

`compare-change-seq-20261130/summary.json`. Change-seq dates are date-only episode times and the gold slot values are already natural (`14 March 2026`), so little change is expected; GRACE's system runs also carry writer rerun noise (as E022).

| System | Setting | T037 [read CI] | E022 | T037 - E022 [read CI] (a / b) | unknown / invalid T037 |
| --- | --- | --- | --- | --- | --- |
| GRACE | a | 0.695 [0.637, 0.748] | 0.706 | -0.011 [-0.046, +0.023] (10 / 13) | 120 / 4 |
| GRACE | b | 0.618 [0.561, 0.676] | 0.630 | -0.011 [-0.046, +0.023] (9 / 12) | 115 / 10 |
| rrf | a | 0.679 [0.622, 0.737] | 0.687 | -0.008 [-0.038, +0.023] (8 / 10) | 138 / 9 |
| rrf | b | 0.519 [0.458, 0.580] | 0.542 | -0.023 [-0.046, +0.000] (2 / 8) | 118 / 12 |

GRACE - rrf: setting a +0.015 [-0.034, +0.065] (E022 +0.019; DiD -0.004 [-0.050, +0.046]); setting b +0.099 [+0.046, +0.149] (E022 +0.088; DiD +0.011 [-0.031, +0.057]). By question type the only visible shift is the presupposition stratum (27 reads) with the 32B reader: GRACE 0.407 -> 0.259, rrf 0.333 -> 0.185 (4 of 27 reads each); descriptive. The same drop of 4 reads in both systems under the 32B reader may be an effect of the rendering (the context and the current date line are the only inputs that changed for rrf); it is not explained.

### LongMemEval-S dev (67 main-text reads, judge accuracy)

Local blind judge DeepSeek-V4-Flash-0731 (revision `7872f01`, `configs/judges/blind.yaml` v2, same model, judge config and prompt as E022's pass; uncalibrated, T035 pending), served at `http://127.0.0.1:8254/v1` on GPUs 3,4 by the integration owner. The serve arguments differ from E022's pass because the GPUs are shared with other jobs: `--gpu-memory-utilization 0.57` (E022: 0.80) and `--max-num-seqs 16` (new), recorded in each judge run's `run.json` (`environment.device`) and `resolved-config.yaml` (`server_args`, judge CLI option added at `3574e31`). Judge runs at `3574e31`; comparison `compare-longmemeval-s-judge-20261130/summary.json` (`reader_scale compare --reads-of grace@qwen3-32b`, code `3574e31`) from `manifest-longmemeval-s-judge.yaml`, against E022's judge-accuracy score runs (`runs/E022/artifacts/w02-E022/`). Judge-invalid verdicts: 0 in all four judge runs (48, 52, 73 and 76 judgements). rrf read all 98 dev histories; every arm is restricted to the 67 main-text reads of the GRACE arm.

| System | Setting | Judge run | Score run | accuracy T037 [read CI] | E022 | T037 - E022 [read CI] (a / b) | unknown / invalid (67 reads) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GRACE | a | `T037-20261130T221256Z-4a6b` | `T037-20261130T221336Z-1e4e` | 0.537 [0.418, 0.657] | 0.522 | +0.015 [-0.045, +0.075] (3 / 2) | 17 / 2 |
| GRACE | b | `T037-20261130T221305Z-2400` | `T037-20261130T221345Z-8f75` | 0.403 [0.284, 0.522] | 0.403 | +0.000 [-0.060, +0.060] (2 / 2) | 15 / 0 |
| rrf | a | `T037-20261130T221314Z-c4a8` | `T037-20261130T221354Z-2fae` | 0.493 [0.373, 0.612] | 0.507 | -0.015 [-0.090, +0.060] (3 / 4) | 15 / 3 |
| rrf | b | `T037-20261130T221322Z-7b78` | `T037-20261130T221402Z-4554` | 0.433 [0.313, 0.552] | 0.418 | +0.015 [-0.045, +0.090] (3 / 2) | 18 / 0 |

GRACE - rrf: setting a +0.045 [-0.045, +0.134] (6 / 3; E022 +0.015; difference in differences +0.030 [-0.045, +0.104]); setting b -0.030 [-0.104, +0.045] (2 / 4; E022 -0.015; DiD -0.015 [-0.090, +0.045]). GRACE by question type (knowledge-update 15 / multi-session 26 / temporal-reasoning 26 reads; descriptive): setting a 0.800 / 0.462 / 0.462 (E022 0.800 / 0.385 / 0.500), setting b 0.867 / 0.308 / 0.231 (E022 0.933 / 0.231 / 0.269). The rendering changes LongMemEval-S judge accuracy within the intervals in every arm; 55 to 59 of the 67 predictions per arm are identical to E022's.

Output counts on the 67 reads (`outputs-longmemeval-s-20261130/summary.json`), T037 (E022): GRACE 32B answer 48 / unknown 17 / invalid 2 (51 / 14 / 2), 55 of 67 predictions identical to E022; GRACE 8B 52 / 15 / 0 (52 / 15 / 0), 56 identical; rrf 32B 49 / 15 / 3 (50 / 16 / 1), 57 identical; rrf 8B 49 / 18 / 0 (48 / 19 / 0), 59 identical.

## Log

- 2026-11-30: created by the integration owner of round 2026-11-29 on the user's decision of the same day (D012: change the shared date rendering before the lock). D012 depends on this task.
- 2026-11-30: worker w01-T037: design written (section Design); shared formatter `api.render_time` / `render_times` used by every context (GRACE layout, all baseline renderings, Mem0, Graphiti, the answer prompt's current date), tests in `tests/unit/test_date_rendering.py`; `make lint` and `make test` pass (1,144 tests at `cdce935`). Development check run in both D012 settings (Runs, Results): LoCoMo temporal F1 rises from 0.06-0.15 to 0.30-0.48 in GRACE, rrf and full history (Mem0 0.332 / 0.217 -> 0.465 / 0.426), overall F1 by +0.03 to +0.09; GRACE - rrf and GRACE - Mem0 unchanged within intervals; change-seq unchanged within intervals. New Mem0 ingest with Qwen3-32B as memory LLM (setting a). LongMemEval-S judge pass pending (judge server down). 34 runs failed at start from a cache-path setting of the session (listed in Runs), not used.
- 2026-11-30: worker w01-T037, after review of PR #225: Mem0 32B ingest diagnosed (49 of 928 messages without memories, 47 from extra text after the JSON reply, 2 from truncation; same settings as E014; limitation of `mem0-m32`, see Results); summary-baseline write-side exception stated in Design; wording of the temporal ranges, relative answers and presupposition drop corrected; LongMemEval-S output counts regenerated with `grace.cli.date_rendering outputs`; compare-locomo code SHA corrected to `7339144`.
- 2026-11-30: worker w01-T037, Mem0 correction (user decision 2026-11-30, before D012): the adapter passes Mem0's `json_object` request to the server (`34d9fb9`, test that no other engine changes); new Mem0 LoCoMo ingests `6b32` (8B) and `eff4` (32B), 4 messages without memories each (32B before: 49); Mem0 F1 0.436 (b) / 0.430 (a); GRACE - Mem0 -0.018 / -0.015, intervals including 0 (section "Mem0 correction"). No Mem0 LongMemEval-S ingest exists.
- 2026-11-30: worker w01-T037, LongMemEval-S judge pass (judge server up, served by the integration owner on GPUs 3,4 with `--gpu-memory-utilization 0.57` instead of E022's 0.80 and `--max-num-seqs 16`, both because the GPUs are shared; model, revision, judge config and prompt unchanged; recorded in each judge run.json via the new `--server-args` option of `grace.cli.run.judge`): 4 judge runs, 0 judge-invalid; judge accuracy GRACE 0.537 (a) / 0.403 (b), rrf 0.493 / 0.433; every T037 - E022 difference within its interval; GRACE - rrf +0.045 (a) / -0.030 (b), intervals including 0.
- 2026-12-01: integration owner of round 2026-11-29: PRs #225, #226 and #227 reviewed and merged; the task is accepted and D012 takes the shared rendering and the corrected Mem0 arms (`mem0-j8`, `mem0-j32`).
