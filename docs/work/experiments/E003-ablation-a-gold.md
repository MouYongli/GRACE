---
id: E003
title: Ablation A on gold graphs
created: 2026-11-23
---

# E003 · Ablation A on gold graphs

## Question

On gold graphs, how many stale views does each strategy miss and how many does it mark needlessly, by change type? Serves RQ2. This is a correctness check and a measurement of over-marking, not an empirical finding (plan section 6.4).

## Design

| Item | Value |
| --- | --- |
| Benchmarks and splits | Controlled change sequences, development template families only: the 25 sequences (5 families, 200 messages, densities 1, 3, 10, 30) of run `T015-devmodel-20261125T192037Z` (generator `changeseq-generator-2`), read with the inline benchmark config of E005 (`configs/benchmarks/change-seq.yaml` is not bound yet); manifest checksum verified. No held-out data |
| Gold graphs | Built from the event log (`events.jsonl`) by `eval/datasets/changeseq/gold.build_store`, one change set per version, cross-checked against the stored `graph/changesets.jsonl`; the generator's labels (`labels.jsonl`) cross-checked against `gold_staleness` recomputed from the log. No message text is read (T016 does not bear on E003) |
| Resident views | One per gold binding (15 per sequence; V1..V6 -> list, current, count, constraints, pending, choice), built by the frozen view code at the end of the setup episode (version L0) and resident for the rest of the sequence; `configs/views/default.yaml` with `state_speaker: user` and `choice_predicate: selectedService` (the E005 gold-graph convention); template rendering, no model call |
| Systems and baselines | The nine arms of `configs/views/staleness.yaml` (the eight strategies of T019; claim-pattern push without and with local filters), each on its own view store over the same gold graph. Re-querying (`requery`) is the reference; `rebuild_every_turn` is the full-rebuild reference for agreement. The three unsound arms (`never_invalidate`, `used_claims`, `used_claims_patterns`) also run as `<arm>@repaired`: after each read (after the agreement check) the views they missed are repaired by an oracle maintenance not counted as their cost, so every interval starts from the reference state (as E002/E009 repair stale views at t) and their misses by change type are counted on the same instances as the sound arms', unconfounded by carried staleness |
| Read schedules | Instance = (read point r_j, view); interval (r_{j-1}, r_j], the first starting at L0 (change-sequences.md section 5). **Primary: per turn**, every version r > L0 (single-message intervals). **Secondary: native**, the primary schedule of each sequence (A20d1, the anchored schedule made for ablation A, at density 10; U10 otherwise), with mixed-type intervals and carried misses |
| Reference and definitions | Reference w.r.t. the claim graph: re-query of the arm's own view (as it was after the previous read) at r, compared by answer, witness and evidence fingerprints (`staleness.base.compare`). Stale = reference answer or citation. Missed = stale and not maintained at the read (nor eagerly in the interval), or answer-stale and decided citation only. Carried = stale and already missed at the previous read. Over-marked = reference none and the arm decided stale (flags from its write-side marks, an eager rebuild, or its fingerprint verdict when it re-queries). Secondary end-to-end reference: the generator's gold staleness from the event log for (cut-off, r) |
| Change types | Per instance, the generator's labels of the view's binding over the interval: C1..C7 (change-sequences.md 4.1, the taxonomy of E002/E009), `none` or `mixed`; secondary stratum: the macros focused on the binding in the interval (`m-change`, `m-add`, ..., change-sequences.md 3.3) |
| Metrics | (1) miss rate (stale instances, carried excluded) and over-marking rate (fresh instances) of every arm against re-query, by change type, answer and citation staleness separately; exposure (share of served views that are stale, carried included); (2) agreement of each arm's views after the read with the full-rebuild arm's views (answer fingerprint, all fingerprints, view text); (3) answer and citation staleness reported separately throughout; (4) rebuilds (full, local) and citation repairs per arm; rebuild tokens = units rendered x E005's mean LLM tokens per rendered unit (llm arm, budget 1024, run `E005-20261126T024149Z-4287`); template serialisation 0; (5) D008 overturn test: paired over-marking difference claim_pattern - predicate_level (and claim_pattern_filters - predicate_level) over the same fresh instances |
| Statistics | Cluster bootstrap over sequences clustered by template family (5 clusters; D002, as E005), 10,000 resamples, seed 20261129, 95% percentile intervals; sensitivity: sequence as the unit (25 clusters) |
| Decision rules | Soundness: the six sound arms (`rebuild_every_turn`, `predicate_level`, `claim_pattern`, `claim_pattern_filters`, `requery`, `push_confirm`) must have 0 misses; any miss is a bug to explain before any number is reported. D008 overturn: the RQ2 granularity hypothesis is overturned if the upper bound of the 95% interval of over-marking(claim_pattern) - over-marking(predicate_level) on the primary schedule is >= 0 |
| Seeds and budget | Replay deterministic (seed 0 recorded); bootstrap seed 20261129; CPU only, one probe run per schedule |
| Config | `configs/experiments/E003-ablation-a-gold.yaml` |
| Driver | `uv run python -m grace.cli.ablation_a probe --config <config> --schedule <per_turn|native>`; `summary --config <config> --run <run dir>` (analysis in `eval/analysis/metrics/ablation_a.py`, reads run files only) |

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
- 2026-11-29: user decision (integration owner round 2026-11-29): E003 no longer depends on T016. Gold graphs are built from the event log and E003 reads no generated text, so the sequence audit does not bear on its validity; T016 gates E016 instead. Worker session `w01-E003` (directed by the integration owner, no manager layer) on `task/E003-ablation-a-gold`; Issue #197.
