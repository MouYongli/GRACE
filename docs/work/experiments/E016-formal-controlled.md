---
id: E016
title: "Formal run: controlled sequences"
created: 2026-11-23
---

# E016 · Formal run: controlled sequences

## Question

On held-out template families, do the staleness results hold, and in which region of revision density and reads per history is maintaining views cheaper than full history and query-time resolution? Primary evidence for RQ2 and for the maintenance part of RQ3.

## Design

Governed by the preregistration (`docs/research/preregistration.md` at the git tag `preregistration`, sections 2, 3, 6, 7, 8 and 11) and by the Log of D012 (decisions 1 to 22). Where this file and the protocol differ, the protocol holds. Config: `configs/experiments/E016-formal-controlled.yaml`, written from frozen files only.

| Item | Value |
| --- | --- |
| Benchmarks and splits | Controlled change sequences, the 15 held-out scenario families: 525 sequences (per family 20 at revision density 10 and 5 at each of the densities 1, 3 and 30), 200 messages each, 105,000 messages; generated after the tag from the frozen `configs/changeseq/held-out.yaml` (seed 20261201). Gold graphs (event log) and graphs extracted by the frozen writer |
| Systems and baselines | The nine arms (eight strategies) of `configs/views/staleness.yaml` on resident views; GRACE (`grace.yaml`); hybrid retrieval (`rrf.yaml`); full history with prefix caching (`full-history-cached.yaml`); query-time resolution (`grace-append-only.yaml`); the template variant (`grace-template.yaml`). Model settings (a) and (b) of protocol section 3, no primary |
| Metrics | Miss and over-marking rates against re-query; end-to-end miss rate against the event log and its split into extraction-induced and detection-induced misses; rebuild tokens; set-match accuracy; total cost over revision density x reads per history, with the regions where GRACE does not win |
| Hypotheses | H2a (gold and extracted graphs), H2b (against both citation-based strategies, repaired), H1b (setting (b); setting (a) descriptive). Decision rules, bootstrap routine (10,000 resamples, seed 20261129, scenario family) and the mixed-model test: protocol sections 2 and 7 |
| Seeds and budget | One run per system, budget and model setting; temperature 0, seed 0. Memory budgets 256, 512, 1,024 and full; hypotheses on accuracy at 1,024. A rerun only after an infrastructure failure; every attempt is listed; the first completed run is the registered one |
| View settings | Resident-view measurement (H2a, H2b): `state_speaker: user`, set by the experiment config (D012 decision 1). Accuracy runs (H1b): engines as frozen, `state_speaker: null` |
| Mark | Results carry "sequence audit by agents, pending human review" until the human review exists |
| Config | `configs/experiments/E016-formal-controlled.yaml` |

### Run plan

Order of the runs. Nothing is chosen from a held-out result; a later run does not depend on the numbers of an earlier one.

| Step | Run | Needs | Estimate (from development runs, scaled) |
| --- | --- | --- | --- |
| 1 | Generation of the held-out sequences (stage `data`, `grace.cli.data.changeseq configs/changeseq/held-out.yaml`) | A renderer server: Mistral-Small-3.2-24B at the pinned revision, served with the arguments of `configs/models/mistral-small-3.2-24b.yaml` | About 105,400 render calls, 88M input and 1.0M output tokens, about 45 min at 25 workers (development: 5,017 calls, 4.19M input and 48K output tokens, 118 s) |
| 2 | Binding of the dataset (planned addition) and the audit sheet: 5 sequences per family, one window of 30 messages each (75 windows, 2,250 audit messages, at most 375 questions) | CPU | Minutes |
| 3 | Agent audit: two independent annotators, then an adjudicator; launched by the integration owner | Subagents | Not estimated here |
| 4 | Staleness strategies on gold graphs, schedule per turn (H2a gold) | CPU | About 1.42M instances (525 x about 180 versions x 15 views); about 15 min at 25 processes (development: 67,500 instances in about 40 s) |
| 5 | The same, native schedule (secondary) | CPU | About 110K instances; about 15 min |
| 6 | Shared ingest of the 525 sequences by the frozen writer | Qwen3-32B (port 8253), embeddings (8251) | About 6,700 extraction calls, 37.6M input and 2.3M output writer tokens, 105,000 embedding calls; about 2.3 h at 5 workers (development: 319 calls, 1.79M and 0.11M tokens, 6.5 min) |
| 7 | Staleness strategies on extracted graphs, schedule per turn (H2a extracted, H2b), with the predicate judge of the alignment | CPU; Qwen3-8B (8252) for at most about 3,600 judge calls of 4 output tokens | 15 to 30 min |
| 8 | The same, native schedule (secondary) | as 7 | 15 to 30 min |
| 9 | Accuracy at budget 1,024: GRACE and hybrid retrieval in settings (a) and (b) (H1b), 300 sequences at density 10, schedule A20d1 | Qwen3-32B, Qwen3-8B, embeddings | About 20,300 reads per run (about 15,700 scored). GRACE: about 4,900 planner and answer tokens per read (about 99M per run) plus about 2,480 writer tokens per read (about 50M per run on Qwen3-32B). Hybrid retrieval: about 1,200 tokens per read (about 25M per run). Wall-clock, sequences one after another: GRACE 10 to 19 h per run, hybrid retrieval 1 to 3 h (development: 611 to 1,144 s and 64 to 169 s for 5 sequences); less with sequences in parallel |
| 10 | Accuracy at budget 1,024: full history with prefix caching (budget full), query-time resolution, template variant, both settings | as 9 | Query-time resolution and the template variant are assumed to cost about as much as GRACE (not measured in the development comparison). Full history: not measured on these sequences; of the order of the visible history per read |
| 11 | The other budgets (256, 512, full) of the systems of steps 9 and 10, both settings | as 9 | Three more runs per system and setting: 24 runs, 18 of them with a writer pass |

All 34 accuracy cells (4 systems x 4 budgets + full history, in 2 settings) sum to about 3.5 billion tokens for the three GRACE-family systems, about 1.2 billion of them writer tokens on Qwen3-32B, because the development procedure runs the writer inside every system run. The estimates are extrapolations from 5 to 25 development sequences and are not measurements.

## Acceptance

- [ ] Every number traces to a run report.
- [ ] The held-out sequences are generated from the frozen generation config and bound as a planned addition before any system reads them.
- [ ] The registered analyses of H2a, H2b and H1b are reported in full, with the soundness check, the mixed-model test and the sensitivity analyses of the protocol.

## Runs

| Run ID | Date | Status | Code SHA | Report |
| --- | --- | --- | --- | --- |

## Results

Not run.

## Conclusion

Pending.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-29: T016 (sequence audit) added to `depends_on` (user decision, integration owner round 2026-11-29): the human audit of the generated text must exist before the formal run.
- 2026-12-01: manager session `m01-E016` started on `task/E016-formal-controlled` from base `6d3023007e98ede8024fc8ff210904f8e42f9de4`; Issue #241. Dependencies T033 (tag `preregistration` on `075d8a1`) and T016 are done. `uv run python -m grace.cli.preregistration check`: 0 problems in 155 frozen files. Design table and run plan written and the config `configs/experiments/E016-formal-controlled.yaml` committed as a draft, before any run and before the held-out sequences exist; the dataset binding in the config is empty.
- 2026-12-01: no run was started. Found before the first run and reported to the integration owner for a decision: (1) generation needs a renderer server (Mistral-Small-3.2-24B), none is running; (2) the code at the tag refuses held-out controlled sequences outside the generator: `load_dev` in `src/grace/eval/runner/harness/inputs.py` (every `system`, `ingest` and `read` stage), `load_gold_sequence` in `src/grace/eval/datasets/changeseq/gold_sequence.py`, the drivers `grace.cli.ablation_a`, `ablation_a_extracted`, `ablation_c` (score) and `reader_scale`, and the audit sampler `select_sequences` in `src/grace/eval/analysis/annotation/sequence_sheet.py`; lifting these guards changes existing code under `src/grace/` after the tag; (3) the mixed-model test and the hypothesis reports of protocol section 7 are not implemented yet (planned additions); (4) the form of the dataset binding (`configs/benchmarks/change-seq.yaml` is a frozen file whose `data_root` points under the read-only data directory). No held-out sequence exists and no held-out result has been seen.
- 2026-12-01: generation attempt 1, run `E016-heldout-20261201T111413Z` (stage `data`, code `adb068cfc7fe4d819725a1d3fd5acf09e40e8db8`, clean; config SHA-256 `a6442f2f…c61d554`; renderer server on GPU 6, port 8106, started by the integration owner with the pinned serve arguments; 25 workers as in the development generation): **failed** after 5 min 4 s and 14,767 render calls with `GenerationError: concert-tickets-rho10-L200-005: render_checks: 1 (t=114: forbidden value 'stalls')`. No dataset was written (`dataset/` is empty, no manifest); no rerun was made. This is not an infrastructure failure. Cause, found from the code and the frozen resources: the lexicon of the seat-section predicate of the held-out family `concert-tickets` (`resources/changeseq/families/concert-tickets.yaml`, line 37) holds both `stalls` and `front stalls`. A message that must mention `front stalls` has `stalls` among its forbidden values, and the output check (`check_output` in `src/grace/eval/datasets/changeseq/render.py`) finds `stalls` inside `front stalls`. No text can pass, the template fallback fails the same check, and the generator stops the whole build. A CPU-only replay of the generation config with the deterministic template renderer (no model call, nothing written) reproduces it: 11 of the 525 sequences fail, all of `concert-tickets` (7 of its 20 at density 10, 4 of its 5 at density 30; 13 messages), each with `forbidden value 'stalls'`; the other 514 sequences pass every generator check with the template renderer. The held-out sequences therefore cannot be generated from the frozen config, resources and generator code as they are. Any way out changes a frozen resource or generator code, or the registered sizes, and is a deviation; reported to the integration owner for the user's decision. No held-out sequence exists.
- 2026-12-01: `origin/main` merged into the task branch (held-out guards of PR #244; D012 Log entries 23 and 24).
- 2026-12-01: **deviation from a frozen file** (user decision of 2026-12-01, relayed by the integration owner as D012 Log decision (25); recorded in `docs/research/preregistration/deviations.yaml`): in `resources/changeseq/families/concert-tickets.yaml` the lexicon value `front stalls` of the predicate `seatCategory` is replaced by `front row` (SHA-256 `6121a4b4…8eca63` to `d46e2772…e5619c`). Nothing else changes: generator, output check, generation config and all other resources are as tagged; no sequence and no family is excluded. The change was made before any held-out sequence existed. Checked before the edit: `front row` collides with no other value of the family under the generator's word-boundary rule (the only collision among the 50 values was `stalls` inside `front stalls`). CPU-only template replay of the generation config (no model call, nothing written), before and after: before, 514 of 525 sequences pass and 11 fail (all `concert-tickets`); after, all 525 pass. The 490 sequences of the other 14 families are identical before and after (digest over event logs, bindings, template sentences and read schedules `306efc3b…350c5a` both times), and so are the 24 `concert-tickets` sequences that passed before; only the 11 sequences that could not be generated differ. `uv run python -m grace.cli.preregistration check`: 0 problems with the recorded deviation.
- 2026-12-01: generation attempt 2, run `E016-heldout-20261201T125707Z` (stage `data`; code `b16e138f57584ccbc7cb357365965b7479f3531a`, clean; same command, 25 workers and renderer server arguments as attempt 1; GPU 6, port 8106): **completed** in 35 min 49 s. This is the first completed generation and the registered dataset; attempt 1 (`E016-heldout-20261201T111413Z`) stays listed as failed. Against the tagged commit the generation code path differs in nothing (`git diff preregistration` over `src/grace/eval/datasets/changeseq/` and `src/grace/cli/data/changeseq.py` shows only the held-out guard of `gold_sequence.py`, which generation does not call) and the resources differ in the one lexicon value of the deviation above. Dataset: `runs/E016/artifacts/E016-heldout-20261201T125707Z/dataset`, 15 families, 525 sequences (per family 20 at density 10 and 5 at each of 1, 3 and 30), 105,000 messages, every sequence in split `held-out`; `MANIFEST.sha256` has SHA-256 `32aa5f353fd1fe02dadee84a83a4395fe87646b80cd8abc801831d5c5a4b64a7` and lists 8,776 files, all present and matching, none unlisted. Renderer: 105,784 calls, all `ok` (89,883,743 input tokens, 47,721,280 of them cached, and 1,049,595 output tokens); 483 messages needed a retry and 239 messages (0.23%) fell back to their template sentence, per family between 2 (dental-appointments) and 40 (pet-care; 0.57%), no family over the 10% limit; the local token count equals the server's on every call.
- 2026-12-01: cross-check of the invalidation truth against the query compiler, as T015 ran it on the development set (`grace.cli.data.changeseq_crosscheck … --modes rdf11 rdf12`), run `E016-crosscheck-20261201T133351Z` (code `b16e138`, clean; CPU, 47 min 49 s): 525 sequences, 1,582,875 (binding, version) values checked in each of the four graph variants, 0 value mismatches, 0 label mismatches, 0 unexplained mismatches.
- 2026-12-01: binding prepared (planned addition; not final until the integration owner confirms the copy of the dataset to `data/change-seq/held-out-20261201/` and its checksum): `configs/benchmarks/change-seq.yaml` names version `held-out-20261201`, the manifest checksum and the split `held-out` with its 525 sequence IDs and counts (525 histories, 105,000 messages, 27,193 read tasks, 215,545 gold records, counted by the adapter); `data_root` is unchanged; the 25 development sequence IDs are a record block that is not loaded. Entry in `deviations.yaml`; `preregistration check`: 0 problems. The loader (`load_split`) accepts the binding on a temporary root that links the version directory to the generation run's dataset. `make test`: 1,213 tests pass (4 skipped); `make lint` passes.
- 2026-12-01: audit sample of the held-out sequences drawn with the T016 sampler (seed string `T016-audit-v1`, code `b16e138`): `runs/E016/artifacts/audit-20261201/` with `sheet.csv`, `sample.json`, `run.json`: 5 sequences per family (densities 1, 1, 3, 10, 30), 75 windows, 2,250 audit messages, 345 audit questions, 770 context messages, 2 pilot windows (60 messages, 8 questions). Two annotator packets `annotator-a/` and `annotator-b/`, each with `guideline.md` (byte-identical to the T016 guideline), `sheet.csv` with empty annotator columns and `SOURCE_SHA`. No annotation was made by this session. No system has read the sequences.
