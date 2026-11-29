---
id: D010
title: "Phase 4 gate: attribution-guard and open-predicate claims"
created: 2026-11-23
---

# D010 · Phase 4 gate: attribution-guard and open-predicate claims

## Context

The baseline comparisons decide the wording of RQ1 (plan section 9, phase 4 checkpoint).

## Options

- Tagged hybrid retrieval obtains most of the gain attributed to the guard: claim only that speaker and dialogue-act information helps.
- The 'system values are not written' rule also ties on paired correctness: claim no effect of the attribution guard.
- The slot table ties on open-domain slices: claim no gain from open predicates; RDF is a standards-based carrier only.
- Otherwise: keep RQ1 as planned.

## Decision

Taken by the user on 2026-11-29 (after one writer fix round chosen on 2026-11-28, option B of that day): the second option applies to the end-to-end system, the third does not, and RQ1 is narrowed as follows.

| Option | Evidence (MultiWOZ dev, 313 paired items, budget 256; paired cluster bootstrap, 95%) | Outcome |
| --- | --- | --- |
| Tagged hybrid retrieval obtains most of the guard gain | The guard gain is not positive end to end, so the share is undefined; tag gain (tagged - untagged) -0.6 [-3.9, +2.6]; GRACE guard arm - tagged -7.7 [-12.3, -3.1] with the final writer | Not applicable. No claim that speaker and dialogue-act tags help |
| The never-write rule ties on paired correctness | Final writer (E007 final round, offers written on the requirement's subject and predicate): guard on - off +2.2 [-0.3, +4.9]; GRACE guard arm - never-write rule -4.2 [-9.2, +0.7]; original-constraint retention 45.4 vs 77.8. Before the fix round (E011): on - off -1.3 [-4.2, +1.6], guard arm - never-write -3.5 [-8.2, +1.0] | Applies. RQ1 claims no end-to-end effect of the attribution guard on extracted graphs. The deterministic guard projection on T028 slot rows beats the never-write rule by +16.0 [+11.9, +20.2]; it is reported only as evidence that the mechanism works on structured state, and the paper states that the LLM writer and the state readout are the bottleneck |
| The slot table ties on open-domain slices | LoCoMo dev: claim graph 33.3 vs slot table 16.3 F1 (E011); on closed-domain MultiWOZ the slot table is ahead (graph - slots -6.4 [-10.8, -2.2], writer before the 2026-11-28 fix round; no final-writer slot-table arm was run) | Not triggered. The open-predicate claim is kept for open-domain dialogue; MultiWOZ is reported as the closed-domain case where a fixed schema wins |

Later nodes: E011's conclusion and the paper's RQ1 wording follow this table; no further writer tuning before the lock (the 2026-11-28 round was accepted as the last); the lock (D012) freezes the final writer (prompt `44bf11d6`, updater ending fix).

## Consequences

Feeds the lock (D012).

## Revisit when

Held-out results contradict the development comparison.

## Log

- 2026-11-23: proposed as part of the full project DAG.
- 2026-11-24: renamed from `D010-gate-role-claims.md` and retitled to follow the plan terminology (attribution guard instead of roles).
- 2026-11-26: evidence from the T022 writer smoke run `T022-20261126T184442Z-2a64` (Qwen3-8B, LoCoMo dev; development data, not a D010 measurement): the removal rule G2(ii) alone, which checks only that the ending stance comes from the same speaker with a matching function, let one message of conv-49 (`D16:10`, "I lost my job last month") end ten unrelated claims of its speaker. By user decision of 2026-11-26 the writer now drops an ending stance on a known claim unless its quote, found in the message, shares a content word with the claim's object (`validate.ending_evidence`, T022 follow-up `m01-T022c`); replayed on that run's 19 committed removals it keeps 2. In the comparison runs it dropped 54 ending stances for Qwen3-8B (`T022-20261126T214758Z-613e`, at most 2 removals per message) and 2 for Qwen3-32B (`T022-20261126T214758Z-c1fa`). This check is a writer-side filter in front of the guard; the guard's rules are unchanged.
- 2026-11-28: user chose one writer fix round before deciding (offers on the requirement's subject and predicate; updater ending fix; job example replaced), accepted as the last round whatever its result (E007, PR #185). The open-predicate claim is kept (user, same day).
- 2026-11-29: decided by the user as recommended: no end-to-end attribution-guard effect claimed, guard projection on structured state reported as mechanism evidence, open-predicate claim kept (table above).
- 2026-11-29: correction by the integration owner (round 2026-11-29; result check of the same day). The final-writer intervals above had no saved run output (E007 stated that no paired bootstrap was run). They are now computed and saved with `grace.cli.ablation_b compare` (10,000 resamples, seed 0) at `runs/E011/artifacts/s01-integration/compare/multiwoz-final-writer-20261129/summary.json` (graph arms: final-writer score runs `E011-20261128T180539Z-0f1c` and `E011-20261128T180619Z-42f8`; other arms as in E011): guard on - off +2.2 [-0.3, +4.9], guard arm - never-write -4.2 [-9.2, +0.7], guard arm - tagged -7.7 [-12.3, -3.1]. The guard projection interval is corrected to E011's saved value +16.0 [+11.9, +20.2] (T028 rows only; the writer fix cannot change it). The graph - slots figure is labelled as pre-fix. Point estimates and the decision are unchanged.
