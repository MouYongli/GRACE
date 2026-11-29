---
id: D008
title: "Phase 2 gate: paper framing"
created: 2026-11-23
---

# D008 · Phase 2 gate: paper framing

## Context

The gold-graph results decide the framing of the paper (plan section 9, phase 2 checkpoint).

## Options

- Template serialisation ties with LLM rendering (E005): the paper becomes 'a staleness criterion plus computing at query time' and later cost experiments shrink.
- Re-querying is never more expensive in the scale experiment (E004): RQ2 narrows to 'exact staleness checks are cheap'; push matching is reported as an implementation.
- Claim-pattern-level decisions over-mark as much as predicate-level decisions on the controlled sequences (E003): the RQ2 hypothesis on dependency granularity is overturned (plan section 4.2) and no benefit is claimed for the finer dependency.
- None of these: keep the three claims as planned.

## Decision

Taken by the user on 2026-11-29: the first option applies, the second and third do not.

| Option | Evidence (development data) | Outcome |
| --- | --- | --- |
| Template serialisation ties with LLM rendering (E005) | Gold graphs (E005): LLM rendering - template -0.016 [-0.024, -0.007] at 1,024 tokens, -0.005 [-0.021, +0.009] at 512. Extracted graphs on the fixed engine (E010 addendum, LoCoMo dev): -0.018 [-0.033, -0.006] | Applies: template serialisation is not worse than LLM rendering. The paper is framed as a staleness criterion plus computing at query time, view content is template-serialised, and view maintenance carries no rendering-cost claim |
| Re-querying is never more expensive in the scale experiment (E004) | When a read checks all standing views, push and hybrid are cheaper than pull in all 110 such cells; pull is cheaper only when a read checks few views while many writes fall between reads (crossovers about 39 to 187 writes per read) | Not triggered. RQ2 keeps the cost claim of exact staleness detection against read-time re-querying in the regime the scale experiment measured |
| Claim-pattern-level decisions over-mark as much as predicate-level decisions (E003) | Over-marking against re-querying on gold graphs: claim pattern 0.0075 (0.0042 with local filters) vs predicate level 0.160; difference -0.153, 95% sequence-cluster interval [-0.172, -0.135]; native schedules -0.583. Sound strategies miss nothing | Not triggered. The finer dependency's benefit is claimed |

Later nodes: T021 (preprint) uses this framing; the configuration lock (D012) fixes template serialisation for view content.

## Consequences

Fixes the framing of the preprint (T021) and the scope of the cost experiments in M4 and M6.

## Revisit when

Extracted-graph results (E010) contradict the gold-graph result on rendering.

## Log

- 2026-11-23: proposed as part of the full project DAG.
- 2026-11-25: added the option for the RQ2 overturn condition of plan section 4.2 (over-marking of claim-pattern-level against predicate-level decisions); the phase 2 checkpoint of plan section 9 and the M2 gate now state it too.
- 2026-11-29: decided by the user as recommended (table above); recorded by the integration owner of round 2026-11-29. Evidence that arrived the same day and is consistent with the decision: E010's change-seq addendum on the fixed engine (PR #204) gives LLM rendering - template +0.023 [0.000, +0.043] on 5 controlled sequences, a tie, so the 'revisit when' condition (extracted-graph results contradict the gold-graph result on rendering) is not met; E008 (PR #205) finds the over-marking ladder on extracted graphs too (claim pattern - predicate level -0.126 [-0.130, -0.120]).
