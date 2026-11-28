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

Reports are under `$PROJECT_ROOT/runs/E009/artifacts/w01-E009/E009/<run-id>/report.yaml` (the correction run under `runs/E009/artifacts/correction/E009/`). CPU only, no model call, clean tree; the first three at code `3577277`, the final LoCoMo step at `b3b9fef`.

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| `E009-20261128T220326Z-0fbe` | 2026-11-28 | completed | `3577277` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T220326Z-0fbe/report.yaml` (LongMemEval-S dev, 98 histories, ingests `ac51` + `8bf2`) |
| `E009-20261128T220317Z-f155` | 2026-11-28 | completed | `3577277` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T220317Z-f155/report.yaml` (LoCoMo dev, uncorrected ingest `1b02`; comparison arm) |
| `E009-20261128T220319Z-de7b` | 2026-11-28 | completed | `3577277` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T220319Z-de7b/report.yaml` (LoCoMo dev, **preview: agent-only correction, human review pending**; correction run `E009-20261128T191606Z-5c5b`) |
| `E009-20261128T231521Z-3aae` | 2026-11-28 | completed | `b3b9fef` | `runs/E009/artifacts/correction/E009/E009-20261128T231521Z-3aae/report.yaml` (LoCoMo correction run of `locomo-final`: complete agent export `corrections-agent-final.jsonl` applied with `--require-complete` to ingest `1b02`; **agent correction, human review pending**) |
| `E009-20261128T231527Z-802b` | 2026-11-28 | completed | `b3b9fef` | `runs/E009/artifacts/w01-E009/E009/E009-20261128T231527Z-802b/report.yaml` (LoCoMo dev, **final: agent correction, human review pending**; the run's label "human-corrected" is a fixed string of `locomo-final`) |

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

## Conclusion

On the formal writer's graphs, the E002 conclusion holds: the change types citation-based dependencies miss (new matches C2, count/order C4, negation hits C3) are almost all answer staleness (99.5% on LongMemEval, interval 99.4-99.7%; 95.4% on the final agent-corrected LoCoMo, 99.0% uncorrected), at 317-512 answer-stale events per 1,000 messages against E002's rarity threshold of 1. The used-claims-only strategy misses 95-99.5% of answer staleness; adding negation and aggregation patterns still misses about half (LoCoMo, 48% on the final correction) to 62% (LongMemEval), all new matches. Supersessions of a cited claim (C1) are rare (1.5 per 1,000 on LongMemEval; on LoCoMo 5.4 uncorrected and 22.6 after the correction, where the agents added the plan endings and status changes the writer missed), negation hits nearly absent (0.04 per 1,000) and late corrections absent, so the C3/C5 evidence for RQ2 must come from the controlled sequences and MultiWOZ, as E002 concluded.

The RQ2 hypothesis "citation staleness is far more frequent than answer staleness in natural dialogue" is contradicted more strongly than in E002: the ratio is 0.17 (LongMemEval, interval 0.16-0.19) and 0.32 (final agent-corrected LoCoMo; 0.38 uncorrected). The change from E002 (0.75, 1.51) is explained by the writer recording about 5-15 times fewer repeated mentions; the hypothesis as stated depends on how often the extractor attributes re-mentions, which should be stated with the result.

**LoCoMo final, with a remark**: plan 6.5 measures LoCoMo on a corrected extraction; by user decision of 2026-11-29 the correction was made by agents (w01 proposals + w02 independent blind pass, adjudicated; Cohen's kappa 0.62 between the passes on accept/reject/edit, `agreement-w01-w02.json`), and human review is pending. The correction lowers answer staleness by 14% and citation staleness by 28% and raises C1 from 5.4 to 22.6 per 1,000 messages, without changing any qualitative result; if a human review changes decisions, `locomo-final` on the reviewed export replaces run `802b`.

Limits: the LongMemEval extraction is neither corrected nor audited (`audit-sample.tsv` of each run holds up to 20 typed events per type); rates are per resident view at `instantiation_threshold: 1`, with count views mirroring list views (C2 and C4 events largely coincide); the writer reads whole sessions (session units), so a claim committed at its message's version may use later messages of the same session; LongMemEval histories share sessions, and intervals resample histories, not sessions; vocabulary extensions, which make the engine invalidate every resident view, are not counted as staleness.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-28: preparation of the corrected LoCoMo input (worker w01-correction, outside this node's runs): correction page `web/human-reviewer/locomo/correction/`, agent pre-review `docs/research/annotations/locomo-correction/proposals-agent-w01.jsonl` of the shared ingest E007-20261128T174115Z-1b02 (final writer), and `python -m grace.cli.annotate.locomo_correction apply`, which writes the corrected change sets in the ingest's format. The human correction itself is pending.
- 2026-11-28: worker session `w01-E009` (no manager layer; directed by `s00-super`) on `task/E009-natural-staleness` from `main` at `f3765c4`; Issue #188. Design and config written before the first formal run. `staleness measure` generalised to writer ingests and corrected extractions (several upstream runs per measurement, entity-merge handling, bootstrap intervals over histories, `--input` keys of the config, subcommand `locomo-final`); E002's LoCoMo measurement `d589` is reproduced exactly by an in-memory replay on this code. Smoke checks (not runs): conv-26 uncorrected (no soundness violation, 33 s) and preview-corrected; LongMemEval `10d9b85a` (a history with an entity merge). No model server is used.
- 2026-11-28: formal runs at `3577277` (clean tree, CPU, no model call): LongMemEval-S dev over both shared ingests `E009-20261128T220326Z-0fbe`, LoCoMo uncorrected `E009-20261128T220317Z-f155`, LoCoMo preview correction `E009-20261128T220319Z-de7b` (preview: agent-only correction, human review pending); all completed, 0 soundness violations, reports written. Results and Conclusion from these runs; LoCoMo provisional until `locomo-final` runs on the human export. Status proposal `E009: planned -> review` (LoCoMo final number pending the human correction).
- 2026-11-29: LoCoMo correction by agents (w01 proposals + w02 independent pass, adjudicated); human review pending (user decision of 2026-11-29; worker session `w02-correction`, directed by `s00-super`, branch `task/E009-locomo-correction`). w02 decided all 559 items blind, then agreement with w01 (observed 0.868, Cohen's kappa 0.62; 5 of the 12 missed endings/supersessions proposed by both) and adjudication of the 81 differing items with one-line reasons: `docs/research/annotations/locomo-correction/` (`labels-agent-w02-blind.jsonl`, `agreement-w01-w02.json`, `corrections-agent-final.jsonl`, `README.md` with the guidelines). `locomo-final` at `b3b9fef` (clean tree, CPU, no model call): correction run `E009-20261128T231521Z-3aae`, measurement `E009-20261128T231527Z-802b`, both completed, 0 soundness violations, reports written. Results and Conclusion now give the final agent-corrected LoCoMo numbers next to the uncorrected and preview columns.
