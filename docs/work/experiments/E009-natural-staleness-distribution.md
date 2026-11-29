---
id: E009
title: Natural staleness distribution
created: 2026-11-23
---

# E009 · Natural staleness distribution

## Question

How often do answer and citation staleness occur in natural dialogue, by change type, and how much do the citation-based strategies miss there? This is the empirical answer for RQ2; it repeats E002 with the formal writer and compiler.

## Design

Written on 2026-11-28 before the first formal run (worker session `w01-E009`, directed by `s00-super`). Repeats E002 (same measurement code, change types, strategies and metrics) on the graphs of GRACE's formal writer instead of E002's one-off extractor. Config: `configs/experiments/E009-natural-staleness-distribution.yaml`; driver: `uv run python -m grace.cli.staleness measure` (E002's driver, generalised: `load_upstream` reads a GRACE writer ingest run or a corrected extraction of `locomo_correction apply`; E002's `extract` runs are still read the old way, and an in-memory replay of E002's LoCoMo extraction `dd83` reproduces the events and `distribution.json` of E002's final run `d589` exactly). Replay `src/grace/eval/runner/probes/natural_staleness.py`, totals and intervals `src/grace/eval/analysis/metrics/natural_staleness.py`.

| Item | Value |
| --- | --- |
| Benchmarks and splits | LoCoMo dev (conv-26, conv-49; 928 messages) and LongMemEval-S dev (98 histories), every message, loaded through `load_split` with manifest checks; each upstream's message log is checked against the split. No held-out data |
| Inputs (no model call in E009) | The shared ingest runs of the final writer (Qwen3-32B, session units, prompt `44bf11d6` with the updater ending fix; `configs/engines/grace.yaml`): LongMemEval-S dev `E007-20261128T174321Z-ac51` (67 main-text-strata histories) and `E007-20261128T174321Z-8bf2` (the other 31), measured together as one run; LoCoMo dev `E007-20261128T174115Z-1b02`. LoCoMo with corrected extraction (plan 6.5): a run of `python -m grace.cli.annotate.locomo_correction apply` over that ingest. Until the human correction exists, the preview correction `E009-20261128T191606Z-5c5b` (agent proposals `proposals-agent-w01.jsonl` for every item, no human decision) is measured; every number from it is labelled "preview: agent-only correction, human review pending". By user decision of 2026-11-29 the correction was made by agents instead of a human (w01 proposals, an independent blind w02 pass, adjudicated; `docs/research/annotations/locomo-correction/corrections-agent-final.jsonl`); `locomo-final` on that export gives the final LoCoMo numbers (correction run `E009-20261128T231521Z-3aae`, measurement `E009-20261128T231527Z-802b`), labelled "agent correction, human review pending". The uncorrected ingest is measured as well, so the effect of the correction is visible |
| Vocabulary | Per history, the seed vocabulary plus the predicates the writer added (`snapshot/<history>/writer/writer.json`); exclusivity is fixed when a predicate is added. Predicates introduced by a correction edit are non-exclusive (counted in the run's resolved config) |
| Views | The six template families of plan 5.4 as in the main configuration: `configs/views/default.yaml`, `instantiation_threshold: 1`, `state_speaker: null`, `choice_predicate: selectedService` (the predicate GRACE's writer prompt prescribes for offers; E002 used `selectedOption`). LongMemEval binds the task families to (user, assistant); LoCoMo's task families are measured in both speaker orientations and its entity families once (as E002). Creating a view is not a staleness event |
| Measurement (stage `probe`, CPU) | As E002: replay of the upstream change sets version by version; after every message every resident view marked by the sound candidate filter (claim-pattern push without local filters) is re-queried and compared with its state one version earlier by the answer, witness and evidence fingerprints; a stale view is repaired at once. On LoCoMo every view is re-queried at every version (a stale view outside the filter fails the run). New for writer graphs: at a version with an entity merge every view is re-queried and staleness the filter missed is flagged and counted (`entity_merges` in `distribution.json`), not a violation; vocabulary extensions are not replayed as invalidations (they change no answer) |
| Change types | Decision list of `docs/research/change-sequences.md` 4.1, unchanged from E002: C1 state change superseding a cited claim, C2 new match, C3 negation hit, C4 count or order, C5 late correction, C6 repeated mention, C7 irrelevant update |
| Strategies scored | The two citation-based strategies of plan 5.4 (`configs/views/staleness.yaml`: used claims only; used claims plus negation and aggregation patterns; both `watch_mentions: false`); a stale (message, view) pair they do not mark is a miss. Over-marking: claim-pattern push with local filters, predicate level |
| Metrics | As E002 per benchmark: C1-C6 per 1,000 messages (events and messages with an event); answer- and citation-stale events per 1,000 messages and their ratio; misses of each citation-based strategy (count, per 1,000, share of answer staleness, by type); missed-by-design types C2+C3+C4 and E002's D007 rarity rule (below 1 per 1,000 and below 10% of answer staleness), applied unchanged for comparison; over-marking; cross-table |
| Intervals | New in E009 (E002 had none): 95% percentile bootstrap over histories (2,000 resamples, seed 0) for the rates, the citation:answer ratio, the missed-by-design share and the misses; only for benchmarks with at least 10 histories, so LongMemEval only (LoCoMo dev has two histories) |
| Seeds and budget | Seed 0; deterministic replay (no model). One measurement run per input |
| Human labels | The LoCoMo extraction correction (page `web/human-reviewer/locomo/correction/`, PR #187); done by agents (user decision 2026-11-29), human review pending; the reviewer imports `corrections-agent-final.jsonl` into the page. Each run writes `audit-sample.tsv` (20 typed stale events per type, seed 20261128) for a later audit |
| Final LoCoMo step | `uv run python -m grace.cli.staleness locomo-final --config configs/experiments/E009-natural-staleness-distribution.yaml --corrections <human export JSONL> [<more JSONL> ...]` runs `locomo_correction apply --require-complete` (no agent fallback; refuses when any item has no human decision) on the shared LoCoMo ingest and then `measure` on the corrected run; it prints both run directories. Run it from a clean checkout of the merged code |

## Acceptance

- [x] Every number traces to a run report: three measurement runs (`0fbe`, `f155`, `de7b`), each with `report.yaml` (Runs table).
- [x] LoCoMo on the corrected extraction (plan 6.5): `locomo-final` on the agent correction (user decision 2026-11-29), runs `3aae` and `802b`, each with `report.yaml`. Remark: human review of the correction pending; rerun `locomo-final` on a human export if the review changes decisions.

## Runs

Reports are under `$PROJECT_ROOT/runs/E009/artifacts/w01-E009/E009/<run-id>/report.yaml` (the correction run under `runs/E009/artifacts/correction/E009/`). CPU only, no model call, clean tree; the first three at code `3577277`, the final LoCoMo step at `b3b9fef`. (This holds for the distribution runs; the later read-point bound section includes read runs that call Qwen3-8B, and two failed runs on a dirty tree, as its rows state.)

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| `E009-20261128T220326Z-0fbe` | 2026-11-28 | completed | `3577277` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T220326Z-0fbe/report.yaml` (LongMemEval-S dev, 98 histories, ingests `ac51` + `8bf2`) |
| `E009-20261128T220317Z-f155` | 2026-11-28 | completed | `3577277` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T220317Z-f155/report.yaml` (LoCoMo dev, uncorrected ingest `1b02`; comparison arm) |
| `E009-20261128T220319Z-de7b` | 2026-11-28 | completed | `3577277` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T220319Z-de7b/report.yaml` (LoCoMo dev, **preview: agent-only correction, human review pending**; correction run `E009-20261128T191606Z-5c5b`) |
| `E009-20261128T231521Z-3aae` | 2026-11-28 | completed | `b3b9fef` | `runs/E009/artifacts/correction/E009/E009-20261128T231521Z-3aae/report.yaml` (LoCoMo correction run of `locomo-final`: complete agent export `corrections-agent-final.jsonl` applied with `--require-complete` to ingest `1b02`; **agent correction, human review pending**) |
| `E009-20261128T231527Z-802b` | 2026-11-28 | completed | `b3b9fef` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T231527Z-802b/report.yaml` (LoCoMo dev, **final: agent correction, human review pending**; the run's label "human-corrected" is a fixed string of `locomo-final`; fixed on 2026-11-29, the label now follows the export's `basis`/`review` fields, run not repeated) |
| `E009-20261129T063359Z-1e53` | 2026-11-29 | completed | `ca46551` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T063359Z-1e53/report.yaml` (view replay of ingest `1b02` after the view-vocabulary fix; stage ingest, CPU, no model call) |
| `E009-20261129T063409Z-2d47` | 2026-11-29 | completed | `ca46551` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T063409Z-2d47/report.yaml` (view replay of ingest `ac51`) |
| `E009-20261129T063908Z-8eb6` | 2026-11-29 | failed | `ca46551` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T063908Z-8eb6/report.yaml` (view replay of `8bf2`; code_dirty, an untracked config file; replaced by `2896`) |
| `E009-20261129T064224Z-2896` | 2026-11-29 | completed | `655059b` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T064224Z-2896/report.yaml` (view replay of ingest `8bf2`) |
| `E009-20261129T063742Z-a653` | 2026-11-29 | failed | `ca46551` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T063742Z-a653/report.yaml` (LoCoMo read; code_dirty; replaced by `58b6`) |
| `E009-20261129T063957Z-58b6` | 2026-11-29 | completed | `655059b` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T063957Z-58b6/report.yaml` (read, main configuration, LoCoMo, replay `1e53`) |
| `E009-20261129T064429Z-87d7` | 2026-11-29 | completed | `655059b` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T064429Z-87d7/report.yaml` (read, LongMemEval-S 67, replay `2d47`) |
| `E009-20261129T064530Z-c723` | 2026-11-29 | completed | `655059b` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T064530Z-c723/report.yaml` (read, LongMemEval-S 31, replay `2896`) |
| `E009-20261129T064558Z-55d5` | 2026-11-29 | completed | `8168a44` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T064558Z-55d5/report.yaml` (LoCoMo F1 of `58b6`) |
| `E009-20261129T064601Z-edd3` | 2026-11-29 | completed | `8168a44` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T064601Z-edd3/report.yaml` (read-point bound, LoCoMo, after the fix) |
| `E009-20261129T064611Z-1a1d` | 2026-11-29 | completed | `8168a44` | `runs/E009/artifacts/w01-viewvocab/E009/E009-20261129T064611Z-1a1d/report.yaml` (read-point bound, LongMemEval-S, after the fix) |

## Results

From completed runs only, numbers copied from `distribution.json` / `report.yaml` of the runs named in each column (code `3577277`; column "LoCoMo final" code `b3b9fef`). An event is one (message, view) pair; "messages" counts messages with at least one event of the type. Intervals: 95% percentile bootstrap over the 98 LongMemEval histories (2,000 resamples, seed 0); LoCoMo has two histories, so none. Columns "LoCoMo final" (measurement `802b` on correction `3aae`) are the final LoCoMo numbers: **agent correction (w01 proposals + w02 independent pass, adjudicated), human review pending**. Columns "LoCoMo preview" are the earlier **preview: agent-only correction (w01 proposals alone), human review pending**, kept for comparison. E002 columns are from E002's final runs `d589` (LoCoMo) and `48a7` (LongMemEval) for comparison.

**Graphs measured** (counted from the upstream `changesets.jsonl`; not a run metric).

| | LoCoMo uncorrected (`1b02`) | LoCoMo final (`3aae`) | LoCoMo preview (`5c5b`) | LongMemEval (`ac51`+`8bf2`) | E002 LoCoMo (`dd83`) | E002 LongMemEval (`f084`) |
| --- | --- | --- | --- | --- | --- | --- |
| Messages / with empty change set | 928 / 586 | 928 / 625 | 928 / 623 | 48,781 / 38,788 | 928 / 239 | 48,781 / 17,763 |
| New claims | 430 | 378 | 381 | 19,367 | 439 | 66,736 |
| Mentions of earlier claims (attributions) | 126 | 88 | 94 | 2,072 | 667 | 30,840 |
| Supersessions (change / correction) | 3 / 0 | 12 / 0 | 7 / 0 | 83 / 0 | 5 / 0 | 1,318 / 115 |
| Resident views created (run metric) | 241 | 241 | 247 | 9,283 | 96 | 11,182 |
| Entity merges (versions; stale events at them; outside filter) | 0 | 0 | 0 | 14; 24; 0 | 0 | 0 |

**Change types per 1,000 messages** (stale events; messages with an event in parentheses).

| Type | LoCoMo uncorrected | LoCoMo final | LoCoMo preview | LongMemEval [95% interval of events] | E002 LoCoMo | E002 LongMemEval |
| --- | --- | --- | --- | --- | --- | --- |
| C1 state change superseding a cited claim | 5.4 (3.2) | 22.6 (10.8) | 12.9 (6.5) | 1.5 (1.4) [1.0, 1.9] | 6.5 (5.4) | 16.8 (14.7) |
| C2 new match | 257.5 (217.7) | 212.3 (186.4) | 215.5 (187.5) | 196.3 (156.1) [183.2, 208.3] | 292.0 (264.0) | 447.0 (356.2) |
| C3 negation hit | 0 | 0 | 0 | 0.04 (0.04) [0, 0.10] | 0 | 3.6 (3.5) |
| C4 count or order | 254.3 (214.4) | 210.1 (184.3) | 212.3 (184.3) | 120.5 (96.9) [111.9, 128.7] | 281.3 (256.5) | 258.1 (223.2) |
| C5 late correction | 0 | 0 | 0 | 0 | 0 | 2.5 (0.9) |
| C6 repeated mention | 196.1 (91.6) | 139.0 (67.9) | 156.3 (76.5) | 55.3 (25.4) [50.3, 60.6] | 872.8 (399.8) | 547.5 (268.1) |

C2 falls on `list` (LoCoMo uncorrected 236 of 239, final 195 of 197, preview 197 of 200; LongMemEval 5,877 of 9,574) and `constraints` (3; 2; 3; 3,695); C4 only on `count`, which mirrors `list`. C3 on LongMemEval: 2 answer-stale `pending` events (plus 3 negation hits with the answer unchanged).

**Answer and citation staleness.**

| | LoCoMo uncorrected | LoCoMo final | LoCoMo preview | LongMemEval [95% interval] | E002 LoCoMo | E002 LongMemEval |
| --- | --- | --- | --- | --- | --- | --- |
| Answer-stale events (per 1,000 messages) | 480 (517.2) | 411 (442.9) | 408 (439.7) | 15,525 (318.3) [297.9, 337.4] | 537 (578.7) | 35,519 (728.1) |
| Citation-stale events (per 1,000 messages) | 182 (196.1) | 131 (141.2) | 146 (157.3) | 2,698 (55.3) [50.3, 60.6] | 811 (873.9) | 26,704 (547.4) |
| Citation : answer | 0.379 | 0.319 | 0.358 | 0.174 [0.157, 0.193] | 1.51 | 0.75 |
| Missed-by-design C2+C3+C4, answer-stale | 475 = 511.9 per 1,000, 99.0% | 392 = 422.4 per 1,000, 95.4% | 397 = 427.8 per 1,000, 97.3% | 15,453 = 316.8 per 1,000 [296.3, 336.1], 99.5% [99.4, 99.7] | 573.3 per 1,000, 99.1% | 708.7 per 1,000, 97.3% |
| E002 rarity rule (below 1 per 1,000 and below 10%) | not rare | not rare | not rare | not rare | not rare | not rare |

**Misses of the citation-based strategies** (answer-stale events not marked; share of answer staleness).

| Strategy | LoCoMo uncorrected | LoCoMo final | LoCoMo preview | LongMemEval [95% interval of share] | E002 LoCoMo | E002 LongMemEval |
| --- | --- | --- | --- | --- | --- | --- |
| Used claims only | 475 (99.0%): C2 239, C4 236 | 392 (95.4%): C2 197, C4 195 | 397 (97.3%): C2 200, C4 197 | 15,454 (99.5%) [99.4, 99.7]: C2 9,574, C4 5,877, C3 2, C6 1 | 532 (99.1%) | 34,580 (97.4%) |
| Used claims + negation and aggregation patterns | 239 (49.8%): all C2 | 197 (47.9%): all C2 | 200 (49.0%): all C2 | 9,575 (61.7%) [60.4, 62.9]: C2 9,574, C6 1 | 271 (50.5%) | 21,843 (61.5%) |
| Citation-stale missed (used claims; + patterns) | 182; 92 | 129; 65 | 145; 73 | 2,697; 1,496 | 810; 431 | 26,700; 17,392 |

**Sound strategies and checks.** Claim-pattern push with local filters missed nothing and over-marked 0 of 662 (LoCoMo uncorrected), 0 of 542 (final), 0 of 554 (preview) and 5 of 18,228 (LongMemEval) marked events; predicate level missed nothing and over-marked 683 of 1,345 (50.8%), 545 of 1,087 (50.1%), 571 of 1,125 (50.8%) and 18,931 of 37,154 (51.0%) (E002: 74.5% and 83.5%). The full re-query on LoCoMo found 0 soundness violations (all three inputs); on LongMemEval the 14 merge versions were fully re-queried and every stale view there was inside the filter. Every stale event received a type C1-C6. Type/outcome deviations from change-sequences.md 4.2 (diagnostic): two C1 events with a citation outcome in the LoCoMo final, one in the preview and one on LongMemEval, one C6 event with an answer outcome on LongMemEval.

**Differences from E002.** (1) Missed-by-design share of answer staleness is about the same (95-99.5%; E002 97-99%) and far from the rarity rule on every input. (2) Rates are lower with the formal writer: answer staleness 517 vs 579 (LoCoMo) and 318 vs 728 (LongMemEval) per 1,000 messages; the writer writes about 3.4 times fewer claims on LongMemEval (19,367 vs 66,736; most LongMemEval messages give an empty change set, 80% vs 36%), so fewer new list members. (3) The citation:answer ratio drops from 1.51 to 0.38 (LoCoMo) and from 0.75 to 0.17 (LongMemEval): the writer records far fewer repeated mentions (126 vs 667; 2,072 vs 30,840), so C6 falls 4-10 fold. (4) C1 is rarer on LongMemEval (1.5 vs 16.8 per 1,000; 83 vs 1,433 supersessions), and C3 (0.04 vs 3.6) and C5 (0 vs 2.5; the writer wrote no correction supersession) nearly vanish. (5) More, smaller views on LoCoMo (241 vs 96) because the writer uses more distinct predicates. (6) The final agent correction lowers LoCoMo answer staleness by 14% (443 vs 517 per 1,000 messages) and citation staleness by 28% (141 vs 196; fewer repeated mentions, 88 vs 126), and quadruples C1 (22.6 vs 5.4 per 1,000: 9 agent-added endings and 3 supersessions, while the writer's 3 were all rejected), without changing any qualitative result; it differs from the preview mainly in C1 (22.6 vs 12.9) and C6 (139 vs 156).

### Read-point bound

Supplementary question approved by the user on 2026-11-29 (worker session `w02-E009`, directed by `s00-super`). E009 counts stale (message, view) pairs. An answer can only change when a read hits a view that is stale at that read. This section bounds the end-to-end accuracy difference between each citation-based strategy and read-time re-query on natural dialogue. Measured on the **uncorrected final-writer graphs** (ingests `1b02`, `ac51`, `8bf2`); the preview correction is not measured. Config `configs/experiments/E009-read-point-bound.yaml`; driver `uv run python -m grace.cli.read_bound`; replay `src/grace/eval/runner/probes/read_point_staleness.py`; totals `src/grace/eval/analysis/metrics/read_point_bound.py`. The bound runs make no model call.

*How the reads were obtained.* The planner LLM decides which view a read hits, and no read run existed on these ingests. Three read runs of the main configuration were made with s00-super's approval: `configs/engines/grace.yaml`, budget 1,024, Qwen3-8B planner and answering on the shared server, `--workers 2`, code `bcfb5c1`. The read traces do not record plans. A read's hits are therefore the engine's `view_hits`: the resident view whose bound query equals the plan's query modulo variable renaming, counted only when its lines were shown in the context. A hit's identity does not depend on the staleness strategy, because the binding and its bound query are fixed.

*Measurement.* Each history's change sets are replayed into the main configuration's resident view store. The replayed resident view set equals the ingest snapshot's for every history. One detail: the engine's view store is built with the seed vocabulary, so writer-added exclusive predicates get `list`/`count` views rather than `current` views, and the replay does the same. Every read is at the end of its history, and the engine repairs marked views lazily at the read. Under a strategy, a view is therefore exact at the read if the strategy marked it at least once after creation; otherwise it still holds its creation-time state. That state is compared with the view re-queried at the read version (two-level fingerprints, `staleness.base.compare`).

Two modes are reported:
- **Citation only:** the strategy alone, E009's convention.
- **Engine:** the strategy plus the engine's global invalidation of every resident view on a vocabulary version change or an entity merge (`ViewStore.note_changeset`), as the implemented engine would run it.

Change types are those of E009's decision list, taken from an exact companion store maintained at every version. A read counts once per type among its stale hits.

The share of reads that hit an answer-stale view bounds the accuracy difference in points of a per-read score in [0, 1]. Every other read gets the same view content as re-query.

| | LoCoMo dev (`555a`; 2 histories) | LongMemEval-S dev (`293f`; 98 histories) [95% interval] |
| --- | --- | --- |
| Reads | 308 | 98 |
| Reads with a view hit (shown) | 52 (16.9%): `list` 50, `count` 2 | 6 (6.1%) [2.0, 11.2]: `count` 4, `list` 2 |
| Hit views stale if never refreshed since creation (answer / citation / none) | 41 / 0 / 11 | 4 / 1 / 1 |
| **Bound, used claims only, citation only** (reads hitting an answer-stale view) | **41 = 13.3 points**: C2 39, C4 2, C1 2 | **4 = 4.1 points** [1.0, 8.2]: C2 2, C4 2 |
| **Bound, used claims + patterns, citation only** | **39 = 12.7 points**: C2 39, C1 2 | **2 = 2.0 points** [0, 5.1]: C2 2 |
| Bound, either strategy, engine mode (global vocabulary rule; superseded by the per-predicate rule below) | 0 | 0 [0, 0] |
| Reads hitting only citation-stale views (any arm) | 0 | 0 |
| Resident views at the read; answer-stale under used claims / + patterns, citation only | 241; 124 / 62 | 9,348; 2,885 / 1,507 |
| Same, engine mode | 0 / 0 | 63 / 31 |

The C1 events in LoCoMo's stale hits occur together with C2 on the same views. They are supersessions of claims that entered the view after its creation, so a creation-time view never cited them. The engine-mode zero has a mechanical cause. The writer extends the vocabulary throughout each history: LoCoMo has 43 and 22 invalidation versions, the latest at 409 of 419 and 487 of 509, and every LongMemEval history has at least 9. So every view hit at the end of a history was invalidated after its creation and was re-queried at the read.

*Within noise?* Not as a bound for the strategies themselves. With the strategy alone, the bound is 12.7-13.3 points on LoCoMo and 2.0-4.1 points on LongMemEval-S (intervals up to 5.1-8.2). The LoCoMo bound is several times larger than E013's 0.003 F1 rerun noise and than typical paired interval half-widths of about 0.02 F1. The LongMemEval-S bound is comparable to that width. The bound is loose, because a stale list view still holds its earlier members and the answer may not need the missing ones. It cannot rule out a real end-to-end difference on LoCoMo; only an end-to-end arm could. In the engine as implemented, the global vocabulary invalidation repairs every hit view before these end-of-history reads. There, the two citation-based strategies and re-query present identical view content on every measured read, so end-to-end F1 differences would be noise. That equivalence comes from the vocabulary invalidation, not from the strategies. (Superseded on 2026-11-29: with per-predicate invalidation, PR #195, the engine-mode bound equals the strategy-alone bound on LoCoMo; see "Read-point bound after the view-vocabulary fix" below.)

Limits: one ingest per benchmark, uncorrected graphs, development data. Hits whose lines were not shown are not counted. The E010 follow-up on an older ingest had 50 hit presentations against 47 shown hits. Reads at other points of a history are not measured.

By-product: the LoCoMo read run scored F1 **0.341** (308 reads, 1 invalid counted as 0; score run `a76b`). This is the main-configuration reference on the final writer. The 0.330 it was compared with (run `E013-20261128T075426Z-89f2`, score `-080905Z-053e`) is not a read of the main configuration on the older shared ingest: it is an E013 diagnostic system run that wrote its own graph, driven by a script outside the repository. Reads of the main configuration on the older shared ingest `E006-20261128T082608Z-21cb` score 0.341-0.343 (E012, E013, E014, E010 references). So the final writer does not improve LoCoMo F1; the paired difference of +0.011 [−0.007, +0.029] against 0.330 compares unlike runs and is withdrawn (correction of 2026-11-29). After the view-vocabulary fix the same reads score 0.339 (`55d5`).

Runs (reports `runs/E009/artifacts/w02-E009/E009/<run-id>/report.yaml`; all completed, clean tree):

| Run ID | Stage | Code SHA | What |
| --- | --- | --- | --- |
| `E009-20261128T230930Z-dc96` | read | `bcfb5c1` | main configuration, LoCoMo dev, ingest `1b02` |
| `E009-20261128T230941Z-bf5c` | read | `bcfb5c1` | main configuration, LongMemEval-S dev (67), ingest `ac51` |
| `E009-20261128T230944Z-5491` | read | `bcfb5c1` | main configuration, LongMemEval-S dev (31), ingest `8bf2` |
| `E009-20261128T231228Z-a76b` | score | `bcfb5c1` | LoCoMo F1 of `dc96` |
| `E009-20261128T232106Z-555a` | probe | `fc64fc7` | read-point bound, LoCoMo |
| `E009-20261128T232117Z-293f` | probe | `fc64fc7` | read-point bound, LongMemEval-S |

#### After the view-vocabulary fix (2026-11-29)

The engine-mode zero above came from the engine invalidating every resident view on any vocabulary version change. By user decision of 2026-11-29 the engine now invalidates per predicate (`ViewStore.note_changeset`): a new predicate invalidates no view; a change of an existing predicate's profile (its exclusivity rule, aliases resolved: everything the view code reads from a vocabulary, `template_families.predicate_profile`) invalidates only the views bound to it; entity merges still invalidate every view. This keeps no false negatives: a view's bound query depends only on its binding and the view config, and its evaluation never reads the vocabulary (claims carry the predicate the writer resolved; earlier claims are never rewritten), so a vocabulary change alone changes no view's result, only which family a predicate is bound to, and that only through its profile. Second fix (bug): the view store was built with the seed vocabulary, so predicates the writer added as exclusive got `list`/`count` views; it now follows the writer's vocabulary (`LocalVocabulary.at`). On LoCoMo this replaces `list`/`count` by `current` for `Caroline:relationshipStatus` (conv-26) and `Evan:employmentStatus` (conv-49).

The resident views are write-side, so the three shared ingests were not rerun: their snapshots were re-derived on CPU from their committed change sets (`grace.cli.replay_views`, `GraceEngine.replay_views`; every snapshot file outside `views/` checked byte-identical to the source; run.json names the source ingest in `upstream`), and read again by the main configuration (Qwen3-8B, budget 1,024, `--workers 2`). Config `configs/experiments/E009-read-point-bound-vocab.yaml`. The probe now replays `note_changeset` with each history's vocabulary labels (writer state) and refreshes a view in engine mode only when that view was invalidated; at every vocabulary change it checks that each view left valid keeps the family the new vocabulary assigns (0 violations on both benchmarks).

| | LoCoMo dev, before (`555a`) | LoCoMo dev, after (`edd3`) | LongMemEval-S dev, before (`293f`) | LongMemEval-S dev, after (`1a1d`) [95% interval] |
| --- | --- | --- | --- | --- |
| Reads with a view hit (shown) | 52: `list` 50, `count` 2 | 53: `list` 50, `count` 2, `current` 1 | 6: `count` 4, `list` 2 | 6: `count` 3, `list` 2, `current` 1 |
| Bound, used claims only, citation only | 41 = 13.3 points | 41 = 13.3 points | 4 = 4.1 points | 4 = 4.1 points [1.0, 8.2] |
| Bound, used claims + patterns, citation only | 39 = 12.7 points | 39 = 12.7 points | 2 = 2.0 points | 2 = 2.0 points [0, 5.1] |
| **Bound, used claims only, engine as implemented** | 0 | **41 = 13.3 points** | 0 | **3 = 3.1 points** [0, 7.1] |
| **Bound, used claims + patterns, engine as implemented** | 0 | **39 = 12.7 points** | 0 | **1 = 1.0 point** [0, 3.1] |
| Invalidation events (engine rule) | 65 versions (global rule) | 0 | 2,654 versions (global rule) | 14 (entity merges) |
| Resident views at the read | 241 | 239 | 9,348 | 9,283 |

The strategy-alone rows are unchanged: the hit sets differ only by the one LoCoMo `current` hit (`conv-26:q7`, Caroline's relationship status, not stale under any arm) and on LongMemEval-S one hit lost (`1cea1afa`: `count:user:hasFollowerCount`, citation-stale only; the writer added that predicate as exclusive, so it now has a `current` view, which this read did not hit) and one new hit (`4100d0a0`: `current:user:ethnicity`, not stale); every other hit is the same view in both runs, with the same unrefreshed level. With per-predicate invalidation the engine no longer masks the strategies: on LoCoMo no invalidation happens at all, so the engine as implemented equals the strategy alone; on LongMemEval-S only entity merges still refresh views. The earlier conclusion that "the two citation-based strategies and re-query present identical view content on every measured read" no longer holds for the engine: in the engine as implemented, used claims only can differ from re-query on 13.3% of LoCoMo reads and 3.1% of LongMemEval-S reads (a loose upper bound on the accuracy difference, as above). By-product: LoCoMo F1 of read `58b6` is **0.339** (308 reads, 1 invalid as 0; score `55d5`), against 0.341 of `dc96` on the old view set; the two runs differ in view set and planner output, and E013's rerun noise is 0.003.

Earlier results that may shift because view instances change (not rerun here): every resident-view number on ingests made before this fix (E010's main-configuration follow-up read `8b84` and its hit counts; E013's main-configuration reads on the E007 ingests) used `list`/`count` views for writer-added exclusive predicates and whole-store invalidation at every vocabulary extension, so their staleness decisions (full rebuilds at every read) and a few hits can change; read-time view sources (E010 template, llm, rewrite arms) bound with the restored final vocabulary in read runs and are unaffected there, but in system runs they bound with the seed vocabulary.

## Conclusion

On the formal writer's graphs, the E002 conclusion holds: the change types citation-based dependencies miss (new matches C2, count/order C4, negation hits C3) are almost all answer staleness (99.5% on LongMemEval, interval 99.4-99.7%; 95.4% on the final agent-corrected LoCoMo, 99.0% uncorrected), at 317-512 answer-stale events per 1,000 messages against E002's rarity threshold of 1. The used-claims-only strategy misses 95-99.5% of answer staleness; adding negation and aggregation patterns still misses about half (LoCoMo, 48% on the final correction) to 62% (LongMemEval), all new matches. Supersessions of a cited claim (C1) are rare (1.5 per 1,000 on LongMemEval; on LoCoMo 5.4 uncorrected and 22.6 after the correction, where the agents added the plan endings and status changes the writer missed), negation hits nearly absent (0.04 per 1,000) and late corrections absent, so the C3/C5 evidence for RQ2 must come from the controlled sequences and MultiWOZ, as E002 concluded.

The RQ2 hypothesis "citation staleness is far more frequent than answer staleness in natural dialogue" is contradicted more strongly than in E002: the ratio is 0.17 (LongMemEval, interval 0.16-0.19) and 0.32 (final agent-corrected LoCoMo; 0.38 uncorrected). The change from E002 (0.75, 1.51) is explained by the writer recording about 5-15 times fewer repeated mentions; the hypothesis as stated depends on how often the extractor attributes re-mentions, which should be stated with the result.

**LoCoMo final, with a remark**: plan 6.5 measures LoCoMo on a corrected extraction; by user decision of 2026-11-29 the correction was made by agents (w01 proposals + w02 independent blind pass, adjudicated; Cohen's kappa 0.62 between the passes on accept/reject/edit, `agreement-w01-w02.json`), and human review is pending. The correction lowers answer staleness by 14% and citation staleness by 28% and raises C1 from 5.4 to 22.6 per 1,000 messages, without changing any qualitative result; if a human review changes decisions, `locomo-final` on the reviewed export replaces run `802b`.

**Read-point bound** (supplementary question, after the view-vocabulary fix of PR #195): a citation-based strategy serves an answer-stale view to 12.7-13.3% of LoCoMo end-of-history reads and 2.0-4.1% of LongMemEval-S reads when it acts alone; in the engine as implemented, with per-predicate invalidation, the bound is 12.7-13.3 points on LoCoMo and 1.0-3.1 points on LongMemEval-S (runs `edd3`, `1a1d`). Before the fix the engine's global vocabulary invalidation made it 0. The bound is loose (a stale list view keeps its earlier members), so it limits, but does not measure, an end-to-end difference; on LoCoMo it is several times the rerun noise, so an end-to-end arm (E008) is needed before claiming citation-based strategies are harmless in practice.

Limits: the LongMemEval extraction is neither corrected nor audited (`audit-sample.tsv` of each run holds up to 20 typed events per type); rates are per resident view at `instantiation_threshold: 1`, with count views mirroring list views (C2 and C4 events largely coincide); the writer reads whole sessions (session units), so a claim committed at its message's version may use later messages of the same session; LongMemEval histories share sessions, and intervals resample histories, not sessions; vocabulary extensions, which invalidate the views of the affected predicates (per-predicate rule since PR #195; every resident view before it), are not counted as staleness.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-28: preparation of the corrected LoCoMo input (worker w01-correction, outside this node's runs): correction page `web/human-reviewer/locomo/correction/`, agent pre-review `docs/research/annotations/locomo-correction/proposals-agent-w01.jsonl` of the shared ingest E007-20261128T174115Z-1b02 (final writer), and `python -m grace.cli.annotate.locomo_correction apply`, which writes the corrected change sets in the ingest's format. The human correction itself is pending.
- 2026-11-28: worker session `w01-E009` (no manager layer; directed by `s00-super`) on `task/E009-natural-staleness` from `main` at `f3765c4`; Issue #188. Design and config written before the first formal run. `staleness measure` generalised to writer ingests and corrected extractions (several upstream runs per measurement, entity-merge handling, bootstrap intervals over histories, `--input` keys of the config, subcommand `locomo-final`); E002's LoCoMo measurement `d589` is reproduced exactly by an in-memory replay on this code. Smoke checks (not runs): conv-26 uncorrected (no soundness violation, 33 s) and preview-corrected; LongMemEval `10d9b85a` (a history with an entity merge). No model server is used.
- 2026-11-28: formal runs at `3577277` (clean tree, CPU, no model call): LongMemEval-S dev over both shared ingests `E009-20261128T220326Z-0fbe`, LoCoMo uncorrected `E009-20261128T220317Z-f155`, LoCoMo preview correction `E009-20261128T220319Z-de7b` (preview: agent-only correction, human review pending); all completed, 0 soundness violations, reports written. Results and Conclusion from these runs; LoCoMo provisional until `locomo-final` runs on the human export. Status proposal `E009: planned -> review` (LoCoMo final number pending the human correction).
- 2026-11-29: read-point bound (user-approved supplementary question; worker session `w02-E009`, directed by `s00-super`, branch `task/E009-read-point-bound`). Three read runs of the main configuration on the shared ingests (`dc96`, `bf5c`, `5491`; Qwen3-8B, approved by s00-super), the LoCoMo score run `a76b` (F1 0.341) and two CPU probe runs at `fc64fc7` (`555a` LoCoMo, `293f` LongMemEval-S). All completed, with reports. Results in "Read-point bound". The preview-correction arm was dropped on s00-super's instruction.
- 2026-11-29: LoCoMo correction by agents (w01 proposals + w02 independent pass, adjudicated); human review pending (user decision of 2026-11-29; worker session `w02-correction`, directed by `s00-super`, branch `task/E009-locomo-correction`). w02 decided all 559 items blind, then agreement with w01 (observed 0.868, Cohen's kappa 0.62; 5 of the 12 missed endings/supersessions proposed by both) and adjudication of the 81 differing items with one-line reasons: `docs/research/annotations/locomo-correction/` (`labels-agent-w02-blind.jsonl`, `agreement-w01-w02.json`, `corrections-agent-final.jsonl`, `README.md` with the guidelines). `locomo-final` at `b3b9fef` (clean tree, CPU, no model call): correction run `E009-20261128T231521Z-3aae`, measurement `E009-20261128T231527Z-802b`, both completed, 0 soundness violations, reports written. Results and Conclusion now give the final agent-corrected LoCoMo numbers next to the uncorrected and preview columns.
- 2026-11-29: E009 follow-up before the lock D012 (worker session `w01-viewvocab`, directed by `s00-super`, branch `task/view-vocabulary-invalidation`). User decision: per-predicate view invalidation on vocabulary changes instead of whole-store invalidation (entity merges unchanged); bug fix: the view store follows the writer's vocabulary instead of the seed (writer-added exclusive predicates now get `current` views). The three shared ingests' snapshots re-derived on CPU (`grace.cli.replay_views`: `1e53`, `2d47`, `2896`; no writer call), read again by the main configuration on Qwen3-8B (`58b6`, `87d7`, `c723`; score `55d5`, F1 0.339), and the read-point bound rerun (`edd3`, `1a1d`). Engine as implemented: 0 -> 13.3/12.7 points on LoCoMo and 0 -> 3.1/1.0 points on LongMemEval-S; strategy-alone rows unchanged. Two runs failed as not formal (`a653`, `8eb6`: an untracked config file) and were replaced. Results in "After the view-vocabulary fix".
- 2026-11-29: labelling defect fixed (same branch): `staleness locomo-final` wrote the fixed input label "LoCoMo dev, human-corrected" into the resolved config; the label now follows the correction export's `basis`/`review` fields (agent correction, human review pending; human-corrected; mixed) or `--label`. Run `802b` keeps its old label and is not repeated; its input is the agent correction, human review pending.
- 2026-11-29: corrections by the integration owner (round 2026-11-29, result check): the Conclusion now states the read-point bound after the view-vocabulary fix; the engine-mode zero and the 'end-to-end F1 differences would be noise' sentence are marked superseded; the 0.330 comparison in the by-product paragraph is withdrawn (0.330 was an E013 diagnostic system run, not a main-configuration read on the older ingest, which scores 0.341-0.343); the Limits sentence on vocabulary invalidation and the Runs-section 'no model call' statement are made accurate. No number of this experiment's runs changes.
