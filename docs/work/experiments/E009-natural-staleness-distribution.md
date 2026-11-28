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
| Inputs (no model call in E009) | The shared ingest runs of the final writer (Qwen3-32B, session units, prompt `44bf11d6` with the updater ending fix; `configs/engines/grace.yaml`): LongMemEval-S dev `E007-20261128T174321Z-ac51` (67 main-text-strata histories) and `E007-20261128T174321Z-8bf2` (the other 31), measured together as one run; LoCoMo dev `E007-20261128T174115Z-1b02`. LoCoMo with corrected extraction (plan 6.5): a run of `python -m grace.cli.annotate.locomo_correction apply` over that ingest. Until the human correction exists, the preview correction `E009-20261128T191606Z-5c5b` (agent proposals `proposals-agent-w01.jsonl` for every item, no human decision) is measured; every number from it is labelled "preview: agent-only correction, human review pending". The uncorrected ingest is measured as well, so the effect of the correction is visible |
| Vocabulary | Per history, the seed vocabulary plus the predicates the writer added (`snapshot/<history>/writer/writer.json`); exclusivity is fixed when a predicate is added. Predicates introduced by a correction edit are non-exclusive (counted in the run's resolved config) |
| Views | The six template families of plan 5.4 as in the main configuration: `configs/views/default.yaml`, `instantiation_threshold: 1`, `state_speaker: null`, `choice_predicate: selectedService` (the predicate GRACE's writer prompt prescribes for offers; E002 used `selectedOption`). LongMemEval binds the task families to (user, assistant); LoCoMo's task families are measured in both speaker orientations and its entity families once (as E002). Creating a view is not a staleness event |
| Measurement (stage `probe`, CPU) | As E002: replay of the upstream change sets version by version; after every message every resident view marked by the sound candidate filter (claim-pattern push without local filters) is re-queried and compared with its state one version earlier by the answer, witness and evidence fingerprints; a stale view is repaired at once. On LoCoMo every view is re-queried at every version (a stale view outside the filter fails the run). New for writer graphs: at a version with an entity merge every view is re-queried and staleness the filter missed is flagged and counted (`entity_merges` in `distribution.json`), not a violation; vocabulary extensions are not replayed as invalidations (they change no answer) |
| Change types | Decision list of `docs/research/change-sequences.md` 4.1, unchanged from E002: C1 state change superseding a cited claim, C2 new match, C3 negation hit, C4 count or order, C5 late correction, C6 repeated mention, C7 irrelevant update |
| Strategies scored | The two citation-based strategies of plan 5.4 (`configs/views/staleness.yaml`: used claims only; used claims plus negation and aggregation patterns; both `watch_mentions: false`); a stale (message, view) pair they do not mark is a miss. Over-marking: claim-pattern push with local filters, predicate level |
| Metrics | As E002 per benchmark: C1-C6 per 1,000 messages (events and messages with an event); answer- and citation-stale events per 1,000 messages and their ratio; misses of each citation-based strategy (count, per 1,000, share of answer staleness, by type); missed-by-design types C2+C3+C4 and E002's D007 rarity rule (below 1 per 1,000 and below 10% of answer staleness), applied unchanged for comparison; over-marking; cross-table |
| Intervals | New in E009 (E002 had none): 95% percentile bootstrap over histories (2,000 resamples, seed 0) for the rates, the citation:answer ratio, the missed-by-design share and the misses; only for benchmarks with at least 10 histories, so LongMemEval only (LoCoMo dev has two histories) |
| Seeds and budget | Seed 0; deterministic replay (no model). One measurement run per input |
| Human labels | The LoCoMo extraction correction (page `web/human-reviewer/locomo/correction/`, PR #187); pending. Each run writes `audit-sample.tsv` (20 typed stale events per type, seed 20261128) for a later audit |
| Final LoCoMo step | `uv run python -m grace.cli.staleness locomo-final --config configs/experiments/E009-natural-staleness-distribution.yaml --corrections <human export JSONL> [<more JSONL> ...]` runs `locomo_correction apply --require-complete` (no agent fallback; refuses when any item has no human decision) on the shared LoCoMo ingest and then `measure` on the corrected run; it prints both run directories. Run it from a clean checkout of the merged code |

## Acceptance

- [ ] Every number traces to a run report.

## Runs

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |

## Results

Not run.

## Conclusion

Pending.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-28: preparation of the corrected LoCoMo input (worker w01-correction, outside this node's runs): correction page `web/human-reviewer/locomo/correction/`, agent pre-review `docs/research/annotations/locomo-correction/proposals-agent-w01.jsonl` of the shared ingest E007-20261128T174115Z-1b02 (final writer), and `python -m grace.cli.annotate.locomo_correction apply`, which writes the corrected change sets in the ingest's format. The human correction itself is pending.
- 2026-11-28: worker session `w01-E009` (no manager layer; directed by `s00-super`) on `task/E009-natural-staleness` from `main` at `f3765c4`; Issue #188. Design and config written before the first formal run. `staleness measure` generalised to writer ingests and corrected extractions (several upstream runs per measurement, entity-merge handling, bootstrap intervals over histories, `--input` keys of the config, subcommand `locomo-final`); E002's LoCoMo measurement `d589` is reproduced exactly by an in-memory replay on this code. Smoke checks (not runs): conv-26 uncorrected (no soundness violation, 33 s) and preview-corrected; LongMemEval `10d9b85a` (a history with an entity merge). No model server is used.
