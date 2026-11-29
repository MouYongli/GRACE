---
id: D011
title: Whether to run vocabulary evolution
created: 2026-11-23
---

# D011 · Whether to run vocabulary evolution

## Context

Phase 5 is conditional: a vocabulary-maintenance call is added only if the frozen vocabulary shows real naming conflicts in the extracted graphs (plan section 9, phase 5).

## Options

- Accept: run T032 and E015.
- Reject: keep the frozen vocabulary with aliases; mark T032 and E015 as dropped.

## Decision

Taken by the user on 2026-11-29: accept, with a narrowed scope. T032 (vocabulary-maintenance call) runs, and E015 is limited to ablation F.

Evidence (shared main-configuration ingests: LoCoMo dev `E007-20261128T174115Z-1b02`, LongMemEval-S dev `E007-20261128T174321Z-ac51` and `-8bf2`, controlled sequences `E008-20261129T195639Z-9b86`; writer state `vocabulary` records):

| Benchmark | Seed-vocabulary share of predicate uses | Predicates added by the writer |
| --- | --- | --- |
| LoCoMo dev (2 histories) | 0.010 (6 of 627) | 26 and 55 per history, 76 distinct |
| LongMemEval-S dev (98 histories) | 0.035 (782 of 22,663) | median 41 per history (max 76), 1,785 distinct |
| Controlled sequences (25) | 0.343 (461 of 1,345) | median 4 per history (max 7), 39 distinct |

- The main configuration is not a frozen vocabulary: the writer adds unknown predicates to the history-local vocabulary (`policy: local`, T022) without a maintenance call. A frozen vocabulary (`drop`) would discard nearly all natural-dialogue claims, so the reject option as worded ("frozen vocabulary with aliases") is not a workable main configuration without aliases for most of these predicates.
- Naming conflicts are real (examples from inspection, not a systematic count): `plansToExplore` / `plansToVisit` / `plansToTry` / `wantsToTry`; `hasInjury` / `injury` / `hadAccident`; `visited` / `wentTo` / `attended`; `hasHobby` / `hasInterest` / `isInterestedIn` / `likes`; objects folded into predicate names (`usesPaintingFor`, `usesArtFor`, `usesRunningFor`).
- Related: 35 of E008's 435 end-to-end misses put the value on another predicate or subject; the two T024 agent annotators agreed on predicate wording in 69% of pairs; the graph channel adds no measurable accuracy (E012).

Scope: E015 runs ablation F (frozen with aliases, the current inline local extension, and local extension with the maintenance call; predicate-linking accuracy on unseen expressions, schema growth, prompt cost, quality and cost per read, trigger precision of the call). The routing and fusion arms of ablation H are dropped as answered by E012 (rule routing does not lower cost at equal quality; RRF is the main fusion); the call-type invocation arm of G is limited to the maintenance call's trigger.

## Consequences

If rejected, D012 proceeds without E015.

## Revisit when

Predicate miss rates on held-out histories turn out high.

## Log

- 2026-11-23: proposed as part of the full project DAG.
- 2026-11-29: decided by the user (accept, narrowed scope; table above); recorded by the integration owner of round 2026-11-29. T032 active (Issue #209).
