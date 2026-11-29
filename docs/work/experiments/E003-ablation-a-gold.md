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

- [x] Every number traces to a run report: the reported probe runs `E003-20261129T193415Z-0946` and `E003-20261129T193508Z-afc3` (and the four earlier runs, whose `metrics.json` are identical), each with `run.json` (completed, clean code), `metrics.json` and `report.yaml`.
- [x] Soundness: the six sound arms miss nothing under both schedules (`soundness.ok: true` in both `metrics.json`).
- [x] D008 overturn test computed with paired intervals (over-marking, claim pattern vs predicate level).

## Runs

Runs directory: `runs/E003/artifacts/w01-E003/E003/` (under `PROJECT_ROOT`). All runs are `probe` runs: CPU only, no model call, clean code, data `T015-devmodel-20261125T192037Z/dataset` (manifest `9b147185…` verified). **Reported runs: `0946` (per turn) and `afc3` (native)**, at `f2e569579a002676a0f68501139e6b0c7220944b`. That code includes the review fixes: the replay asserts that an arm which did not miss serves the reference state after the read, and sequences are written in sorted order. The `metrics.json` of all three pairs are identical apart from `run_id`. Their `instances.jsonl` hold the same records, only in a different line order before the sorting fix.

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |
| `E003-20261129T191625Z-e52f` | 2026-11-29 | completed | `fbb1a0a` | `runs/E003/artifacts/w01-E003/E003/E003-20261129T191625Z-e52f/report.yaml` (schedule per turn, primary; 67,500 instances) |
| `E003-20261129T191706Z-0087` | 2026-11-29 | completed | `fbb1a0a` | `runs/E003/artifacts/w01-E003/E003/E003-20261129T191706Z-0087/report.yaml` (schedule native, secondary; 5,250 instances) |
| `E003-20261129T193206Z-0c05` | 2026-11-29 | completed | `0fc6aab` | `runs/E003/artifacts/w01-E003/E003/E003-20261129T193206Z-0c05/report.yaml` (per turn, rerun with the not-missed assert) |
| `E003-20261129T193257Z-2862` | 2026-11-29 | completed | `0fc6aab` | `runs/E003/artifacts/w01-E003/E003/E003-20261129T193257Z-2862/report.yaml` (native, rerun with the not-missed assert) |
| `E003-20261129T193415Z-0946` | 2026-11-29 | completed | `f2e5695` | `runs/E003/artifacts/w01-E003/E003/E003-20261129T193415Z-0946/report.yaml` (per turn, **reported**) |
| `E003-20261129T193508Z-afc3` | 2026-11-29 | completed | `f2e5695` | `runs/E003/artifacts/w01-E003/E003/E003-20261129T193508Z-afc3/report.yaml` (native, **reported**) |

Two dry runs at uncommitted code were written to a scratch directory outside the run tree (status `failed`, `code_dirty`). They are not evidence. The first of them led to the repaired variants (Log).

## Results

All numbers are copied from the `metrics.json` of the reported runs (`0946`, `afc3`). Intervals are 95% cluster-bootstrap percentile intervals (10,000 resamples, seed 20261129): clusters are template families (5), with sequences (25) in brackets marked "seq". An instance is one (read point, view) pair. Rates in parentheses give counts as numerator/denominator.

**Instances and reference.** Per turn: 25 sequences × 180 read points × 15 views = 67,500 instances. Against re-query, 1,360 are stale (627 answer-stale, 733 citation-stale) and 66,140 are fresh. Native: 5,250 instances, 954 stale (466 answer, 488 citation), 4,296 fresh. The re-query reference and the event-log reference (the generator's gold staleness for the same cut-off and read point) agree on every instance in both runs (`gold_disagree` 0). On these sequences, finding F1 of T019 did not separate the two references. Every arm's end-to-end staleness against the event log therefore equals its exposure below.

**Stale instances by change type** (per turn; the type of the interval, the generator's labels):

| Type | C1 | C2 | C3 | C4 | C5 | C6 | C7 | none |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| stale (answer / citation) | 133 (133/0) | 216 (216/0) | 80 (80/0) | 103 (103/0) | 128 (95/33) | 700 (0/700) | 0 | 0 |
| fresh | 0 | 0 | 51 | 0 | 0 | 0 | 3,049 | 63,040 |

**Headline table, per turn (primary schedule).** Miss rate is over stale instances that were not carried. Over-marking rate is over fresh instances. Agreement is the share of instances where the arm's view after the read has the same answer fingerprint (answer) or the same answer, witness and evidence fingerprints (all) as the full-rebuild arm's view. Rebuild tokens = units rendered × 435.4 LLM tokens per rendered unit (E005 llm arm, run `E005-20261126T024149Z-4287`: 278,213 tokens over 639 units). Template serialisation costs 0 LLM tokens in every arm.

| Arm | Miss rate | Over-marking rate | Agreement answer / all | Full / local rebuilds | Citation repairs | Re-query checks | Units rendered | LLM rebuild tokens (est.) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `requery` (reference) | 0 (0/1,360) | 0 (0/66,140) | 1.000 / 1.000 | 0 / 645 | 715 | 67,500 | 512 | 222,919 |
| `push_confirm` | 0 (0/1,360) | 0 (0/66,140); flag rate 0.0042 | 1.000 / 1.000 | 0 / 645 | 715 | 1,637 | 512 | 222,919 |
| `claim_pattern_filters` | 0 (0/1,360) | 0.0042 [0.0037, 0.0046], seq [0.0028, 0.0058] (277) | 1.000 / 1.000 | 1,195 / 0 | 429 | 0 | 1,318 | 573,842 |
| `claim_pattern` | 0 (0/1,360) | 0.0075 [0.0071, 0.0080], seq [0.0060, 0.0091] (496) | 1.000 / 1.000 | 1,414 / 0 | 429 | 0 | 1,537 | 669,192 |
| `predicate_level` | 0 (0/1,360) | 0.1601 [0.1589, 0.1612], seq [0.1414, 0.1808] (10,588) | 1.000 / 1.000 | 11,948 / 0 | 0 | 0 | 7,195 | 3,132,617 |
| `rebuild_every_turn` | 0 (0/1,360) | 1 (66,140/66,140) | 1.000 / 1.000 | 67,500 / 0 | 0 | 0 | 42,441 | 18,478,307 |
| `used_claims_patterns@repaired` | 0.493 [0.487, 0.502] (671/1,360) | 0.0008 (51) | 0.997 / 0.990 | 593 / 0 | 147 | 0 | 537 | 233,803 |
| `used_claims@repaired` | 0.808 [0.798, 0.818] (1,099/1,360) | 0 | 0.994 / 0.984 | 261 / 0 | 0 | 0 | 329 | 143,243 |
| `never_invalidate@repaired` | 1 (1,360/1,360) | 0 | 0.991 / 0.980 | 0 / 0 | 0 | 0 | 0 | 0 |
| `used_claims_patterns` (own state) | 0.343 [0.334, 0.352] (259/755; 15,338 carried) | 0.0024 (122) | 0.892 / 0.770 | 545 / 0 | 147 | 0 | 440 | 191,571 |
| `used_claims` (own state) | 0.794 [0.777, 0.814] (332/418; 22,009 carried) | 0 | 0.838 / 0.671 | 183 / 0 | 0 | 0 | 202 | 87,948 |
| `never_invalidate` (own state) | 1 (268/268; 28,360 carried) | 0 | 0.733 / 0.576 | 0 / 0 | 0 | 0 | 0 | 0 |

**What is informative.** For `requery` and `push_confirm`, 0 misses and 0 over-marking hold by construction. Their verdict on a checked view is the same fingerprint comparison (`staleness.base.compare`) as the reference, and `push_confirm` re-queries every view it flags. For `push_confirm` the informative number is its **flag rate**: the share of fresh views it sends to a re-query that confirms no staleness. That rate is 0.0042 [0.0037, 0.0046] over families, [0.0028, 0.0058] over sequences (277 of 66,140), the same marks as `claim_pattern_filters`. It costs 1,637 re-queries against `requery`'s 67,500 and no extra rendering. For the push arms without confirmation (claim pattern, predicate level), 0 misses is a real check of the matching code, and their over-marking is the measured quantity.

**1. Misses.** No sound arm misses anything (soundness holds in both runs), and there is no level miss (an answer-stale view decided citation only) in any arm. The citation-based arms miss what plan 3.4 predicts. The repaired variants count misses on the same 1,360 instances as the sound arms:

| Misses by change type (per turn, repaired variants) | C1 | C2 | C3 | C4 | C5 | C6 |
| --- | --- | --- | --- | --- | --- | --- |
| `used_claims@repaired` | 0/133 | 216/216 | 80/80 | 103/103 | 0/128 | 700/700 |
| `used_claims_patterns@repaired` | 0/133 | 216/216 | 0/80 | 5/103 | 0/128 | 450/700 |
| `never_invalidate@repaired` | 133/133 | 216/216 | 80/80 | 103/103 | 128/128 | 700/700 |

Answer and citation staleness separately: `used_claims@repaired` misses 0.636 [0.620, 0.655] of answer-stale and 0.955 [0.949, 0.961] of citation-stale instances; `used_claims_patterns@repaired` misses 0.353 [0.344, 0.362] and 0.614 [0.597, 0.630]. Their C6 misses come from configuration: `watch_mentions: false` in `configs/views/staleness.yaml`, since plan 5.4 watches supersessions only. In their own state the unsound arms keep missed views stale: the share of served views that are stale (exposure) is 0.424 (`never_invalidate`), 0.330 (`used_claims`) and 0.230 (`used_claims_patterns`). By focus macro, `used_claims_patterns@repaired` misses every stale instance of `m-offer` (63), `m-constraint` (31), `m-add` (10), `m-accept-first` (1), `m-accept-switch` (2) and 450 of `m-mention`, and none of `m-change`, `m-correct`, `m-remove`, `m-reject`, `m-accept`, `m-add-count`, `m-catalogue-change` or `m-constraint-revise`.

**2. Over-marking by change type** (per turn, over-marked / fresh instances):

| Arm | C3 (no answer change) | C7 | none (untouched) |
| --- | --- | --- | --- |
| `predicate_level` | 51/51 | 3,049/3,049 | 7,488/63,040 |
| `claim_pattern` | 51/51 | 445/3,049 | 0/63,040 |
| `claim_pattern_filters` | 51/51 | 226/3,049 | 0/63,040 |
| `push_confirm`, `requery` | 0/51 | 0/3,049 | 0/63,040 |

Over-marking by view family (per turn, `claim_pattern` vs `predicate_level`): choice 246 vs 4,014, current 219 vs 963, pending 31 vs 343, constraints 0 vs 4,026, list 0 vs 621, count 0 vs 621.

**3. Agreement with full rebuild.** Every sound arm's views agree with the full-rebuild arm's views on answer, witnesses, evidence and text at every instance (1.000 in both runs). The unsound arms' agreement is in the headline table; text agreement equals all-fingerprint agreement in every arm.

**4. Rebuild tokens.** Per pass over the 25 sequences at per-turn reading: full rebuild every turn would render 42,441 units (about 18.5M LLM tokens with LLM rendering). Predicate level renders 7,195 units (3.1M), claim-pattern push 1,537 (0.67M) and with local filters 1,318 (0.57M), re-query and push-confirm 512 (0.22M). The pure push arms render 2.6 to 3 times what the confirming arms render, for two reasons. They rebuild over-marked views, and without confirmation an answer mark regenerates the whole view instead of the changed rows (full rather than local rebuild). With template serialisation every arm costs 0 LLM tokens; re-query then pays 67,500 view re-queries and push-confirm 1,637.

**5. D008 overturn test** (paired over-marking differences over the same fresh instances; the fresh sets are identical across the compared arms in both runs):

| Schedule | Contrast | Difference | 95% CI family | 95% CI sequence |
| --- | --- | --- | --- | --- |
| per turn | `claim_pattern` − `predicate_level` | −0.1526 | [−0.1538, −0.1513] | [−0.1718, −0.1353] |
| per turn | `claim_pattern_filters` − `predicate_level` | −0.1559 | [−0.1571, −0.1547] | [−0.1751, −0.1386] |
| per turn | `claim_pattern_filters` − `claim_pattern` | −0.0033 | [−0.0036, −0.0031] | [−0.0036, −0.0030] |
| native | `claim_pattern` − `predicate_level` | −0.5833 | [−0.5932, −0.5741] | [−0.6104, −0.5610] |
| native | `claim_pattern_filters` − `predicate_level` | −0.6099 | [−0.6188, −0.6028] | [−0.6415, −0.5844] |
| native | `claim_pattern_filters` − `claim_pattern` | −0.0265 | [−0.0292, −0.0247] | [−0.0327, −0.0217] |

Within the C7 stratum (per turn), `claim_pattern` − `predicate_level` is −0.854 [−0.861, −0.844]. On the 51 C3 instances without an answer change the two arms tie (both mark all). Decision rule of the design: upper family bound −0.151 < 0, so **not overturned**.

**Native schedule (secondary).** The same ordering holds, at higher rates because an interval collects several writes. Over-marking: `predicate_level` 0.663 [0.654, 0.673], `claim_pattern` 0.080 [0.076, 0.083], `claim_pattern_filters` 0.053 [0.050, 0.057], confirming arms 0. Miss rates of the repaired variants: `used_claims` 0.748 [0.727, 0.769] (714/954), `used_claims_patterns` 0.473 [0.465, 0.482] (451/954), `never_invalidate` 1 (954/954). 651 instances have a mixed interval: 592 of them are stale and 59 fresh. Sound arms miss none.

## Conclusion

On gold graphs of the 25 development sequences, the implementation passes the correctness check. Re-query, push with confirmation, both claim-pattern pushes, predicate level and full rebuild miss no stale view, under per-turn and anchored/uniform reading. Their views agree with full rebuild everywhere. The two citation-based strategies miss exactly the change types plan 3.4 predicts: new matches (C2), negation hits (C3, used claims only), count and order changes (C4; used claims plus patterns misses 5 of 103), and repeated mentions (C6, by the `watch_mentions: false` setting). As plan 6.4 states, this is a property of the design checked on the configured change mix, not an empirical finding about how often these misses occur.

Over-marking falls down the ladder as plan 3.4 says. Per turn, predicate-level decisions mark 16.0% of fresh views needlessly, claim-pattern push 0.75% and with local filters 0.42%. Re-query and push with confirmation have 0 by construction, because their verdict is the reference computation. Push with confirmation flags 0.42% of fresh views for a re-query that then clears them. The paired difference of claim pattern minus predicate level is −15.3 points [−15.4, −15.1] over families ([−17.2, −13.5] over sequences). On the native schedules it is −58.3 points. The D008 overturn condition for RQ2 ("claim-pattern-level decisions over-mark as much as predicate-level decisions") is **not met**; the finer dependency buys a large reduction in over-marking. The remaining claim-pattern over-marking comes from irrelevant updates on the same pattern (C7, mostly choice and current views) and from acceptances or rejections that leave the answer unchanged (C3). Confirmation removes both.

For cost, over-marking matters only when rendering is by LLM. With template serialisation (E005: not worse in accuracy) every arm's rebuild costs 0 LLM tokens, and the difference between arms is database work. Under E005's measured LLM rendering cost, full rebuild every turn would spend about 83 times the tokens of re-query, predicate level about 14 times and pure claim-pattern push about 3 times. Limits: gold graphs and development families only; 5 family clusters, so the family intervals are narrow and the sequence intervals are the conservative reading; rebuild tokens are estimates from E005, not new rendering.

Status proposal: `E003: active -> done`.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-29: user decision (integration owner round 2026-11-29): E003 no longer depends on T016. Gold graphs are built from the event log and E003 reads no generated text, so the sequence audit does not bear on its validity; T016 gates E016 instead. Worker session `w01-E003` (directed by the integration owner, no manager layer) on `task/E003-ablation-a-gold`; Issue #197.
- 2026-11-29: design note and config committed before any run (`1719c33`). Before the first formal run, a dry run outside the run tree showed that carried staleness dominates the unsound arms' stale instances (for example 28,360 of 28,628 for `never_invalidate`). That confounds their misses by change type. The config therefore adds `repaired_variants`: the three unsound arms also run with an oracle repair of their missed views after each read, so their misses are counted on the reference trajectory, as E002/E009 do. This is a design change before any formal run, not a deviation.
- 2026-11-29: formal runs at `fbb1a0a` (clean): `E003-20261129T191625Z-e52f` (per turn, 67,500 instances) and `E003-20261129T191706Z-0087` (native, 5,250), both completed, about 40 s each on CPU, with reports. Soundness holds (0 misses for the six sound arms). The re-query and event-log references agree on every instance. D008 overturn test: claim pattern − predicate level over-marking −0.153 [−0.154, −0.151] per turn; not overturned. Results and Conclusion filled.
- 2026-11-29: review of PR #201 by the integration owner (`s01-integration`). The repaired variants are accepted as a design change made before the first formal run. Four fixes followed. (a) The replay asserts that an arm which did not miss serves the reference state after the read (`compare(after, re-query) == none`). This guards against an eager arm skipping a write inside a multi-write interval. The assert was added after the runs at `fbb1a0a`. (b) A construction check for the confirming arms, a native-schedule test with multi-write intervals, and a negative soundness test. (c) run.json records the command as `python -m grace.cli.ablation_a …`. (d) Sequences are written in sorted order, because the split's histories are a frozenset and the line order of `instances.jsonl` varied between runs. Both probes were rerun as formal runs at `0fc6aab` (with the assert) and again at `f2e5695` (sorted order). The assert never fired, and every `metrics.json` is identical to those of the runs at `fbb1a0a`. The runs at `f2e5695` are the reported ones. Results and Conclusion now state that the 0 misses and 0 over-marking of `requery` and `push_confirm` hold by construction, and give `push_confirm`'s flag rate (0.0042).

