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

## Log

- 2026-11-30: created by the integration owner of round 2026-11-29 on the user's decision of the same day (D012: change the shared date rendering before the lock). D012 depends on this task.
