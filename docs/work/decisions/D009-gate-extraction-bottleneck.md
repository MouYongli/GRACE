---
id: D009
title: "Phase 3 gate: extraction bottleneck"
created: 2026-11-23
---

# D009 · Phase 3 gate: extraction bottleneck

## Context

The end-to-end results decide whether the gains survive extraction (plan section 9, phase 3 checkpoint) and fix the extraction granularity of the main configuration.

## Options

- Most gains disappear with extracted graphs: conclude that the bottleneck is extraction and key alignment, and report how much a larger writer recovers.
- View hit rate is low: maintenance conclusions rest on the controlled sequences alone.
- Otherwise: keep the claims; choose the granularity from E007.

## Decision

Taken by the user on 2026-11-29: the first and second options both apply; extraction granularity stays session units (E007).

| Option | Evidence (development data, main configuration: Qwen3-32B writer, session units) | Outcome |
| --- | --- | --- |
| Most gains disappear with extracted graphs | Views vs the raw window: +0.289 on gold graphs (E005), +0.027 [-0.039, +0.086] on extracted graphs (E010 change-seq addendum). End to end, 0.320 of stale instances never reach the answering LLM under any sound strategy, all from extraction (E008; an upper bound, 0.311 with lenient alignment). LoCoMo dev F1 at 1,024: GRACE 0.342, rrf 0.347, full history cached 0.359, Mem0 0.362 (E014). Graph quality on LoCoMo: loose precision 0.237-0.253, recall 0.190-0.260 (E006, agent gold). Detection survives extraction: sound strategies miss no change of the writer's graph; claim pattern - used claims end-to-end miss -0.510 [-0.558, -0.475], - used claims + patterns -0.295 [-0.327, -0.269]; over-marking ladder -0.126 [-0.130, -0.120] (E008) | Applies. The paper concludes that the end-to-end bottleneck is extraction and key alignment, while staleness detection stays sound and its granularity gain survives extraction. A larger writer recovers part of it: Qwen3-32B is about 3 times as precise as Qwen3-8B with session units (0.25-0.27 vs 0.09; about 4 times with segment-8 units, E007) |
| View hit rate is low | Under the alpha-equivalent hit rule: LoCoMo 54 of 308 reads (17.5%), controlled sequences 164 of 338 (48.5%); no read served by views alone (E010 addenda). Read-point bound of citation-based strategies on LoCoMo 12.7-13.3 points (E009) | Applies. Maintenance conclusions rest on the controlled sequences (E003, E004, E008); LoCoMo is reported as the low-hit-rate natural-dialogue case |
| Otherwise: keep the claims; choose the granularity from E007 | Session units have the best loose precision and the fewest writer tokens for both writers (E007) | Granularity: session units, as in the main configuration |

Later nodes: D011 (vocabulary evolution) and the lock (D012) take this framing; no further writer tuning before the lock (D010).

## Consequences

Feeds the lock (D012) and the decision on vocabulary evolution (D011).

## Revisit when

Formal runs on held-out data contradict the development results.

## Log

- 2026-11-23: proposed as part of the full project DAG.
- 2026-11-29: decided by the user as recommended (table above); recorded by the integration owner of round 2026-11-29.
