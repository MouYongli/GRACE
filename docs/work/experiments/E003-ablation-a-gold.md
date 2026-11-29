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
| Benchmarks and splits | Controlled change sequences, development template families, gold graphs |
| Systems and baselines | The eight strategies of T019; re-querying is the reference |
| Metrics | Miss rate and over-marking rate against re-querying; agreement with full rebuild; rebuild tokens; answer and citation staleness reported separately |
| Seeds and budget | TBD in config |
| Config | `configs/experiments/E003-ablation-a-gold.yaml` (to be created) |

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
