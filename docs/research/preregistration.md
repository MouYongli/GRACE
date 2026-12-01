# GRACE: Preregistration Protocol

This file is the preregistration of the held-out evaluation of GRACE (task T033; research plan `docs/research/plan.md`, section 6.9). It is committed to the repository, tagged with the git tag `preregistration` before any held-out data is run (the tag is created only by the project lead, on the merge commit on the `main` branch that contains this file), and registered unchanged on OSF for a third-party timestamp. It states the hypotheses, data, metrics and analysis rules in full and defines its terms in section 1. Paths are relative to the repository root and are given so that every statement can be checked; the tagged commit of the repository holds the code and the files this protocol names, and an archive of that commit is registered together with this file.

- Protocol date: 1 December 2026.
- Frozen state: commit `ab710a99414cdfe30ae078323304b480e434a4aa` of the `main` branch, the merge commit that records the configuration lock (decision D012, `docs/work/decisions/D012-configuration-lock.md`). The tag is placed on the later commit that adds this file; none of the files frozen at the lock differs between the two commits (section 13). One frozen file was added after the lock and before the tag: the generation config of the held-out controlled sequences, committed in `43431ea5e76755c59d8598d0b38d7b8a13fdcb17` (section 6).
- Status of the data at this date: no system and no model has been run on any held-out or test item. Section 10 lists what was nevertheless known about the held-out data.

## 1. Background and scope

GRACE is a context engine for LLM agents: a memory layer (an append-only, bitemporal RDF claim graph extracted from dialogue by an LLM writer) and a pipeline layer (query planning, retrieval over lexical, dense and graph channels, query-defined views with a staleness criterion, and evidence-driven assembly of the context sent to the answering LLM). The study asks three research questions: RQ1, where a graph channel helps; RQ2, when a stored view is stale and how fine its dependencies must be; RQ3, when the accuracy-cost trade-off favours the system.

The project ran in two stages. Development (phases 0 to 5 of the plan) used development data only and ended with the configuration lock of 1 December 2026. The formal evaluation (phase 6) runs the frozen configuration once on held-out data. This protocol covers the formal evaluation.

The hypotheses below were written after the development results were seen (section 9). After development, RQ2 is the main question of the paper; RQ1 keeps two narrower hypotheses; RQ3 keeps none.

### Terms used in this protocol

- **History, read, read point.** A history is the unit of memory: one conversation, one generated sequence, one dialogue. A read is one question (or one state request) put to a system at a given version of the history. A read point is a version at which reads happen.
- **View, binding, witness.** A view is the stored result of one query template for one binding of its parameters (for example "the current value of predicate p of entity e"). The six template families are list, current, count, constraints, pending and choice. A witness is the set of claims that supports one answer of the view.
- **Answer staleness and citation staleness.** A stored view is answer-stale when re-running its query on the current graph gives different answers, and citation-stale when the answers are the same and the witnesses or the cited messages differ.
- **Staleness strategy.** A rule that decides, after writes, which stored views must be rebuilt. Eight strategies are compared; `configs/views/staleness.yaml` lists them as nine arms, because the claim-pattern strategy runs without and with local filters.
  - *Never invalidate* and *rebuild at every turn*: the two trivial bounds.
  - *Citation-based*: `used_claims` marks a view when a claim it cites is superseded; `used_claims_patterns` also watches the patterns inside negations and aggregations.
  - *Predicate level* (`predicate_level`): a view is marked when any write uses a predicate of its query.
  - *Claim pattern* (`claim_pattern`): at write time each new entry is matched against the claim patterns of the view's query (subject, predicate, attribution constraint, with the view's constants); a match marks the view. *Local filters* (`claim_pattern_filters`) add those filter conditions of a pattern that involve only the pattern's own variables.
  - *Re-query* (`requery`): at read time the query is run again and compared with the stored result by fingerprints of answers, witnesses and evidence. It is the reference of the claim graph.
  - `push_confirm`: claim-pattern matching with local filters at write time, and a re-query at read time only for the views that were marked. It is the strategy of the main configuration.
- **Repaired variant.** The citation-based strategies and "never invalidate" can miss a stale view. In the repaired variant, after each read the views the strategy missed are rebuilt by an oracle whose cost is not counted, so that a miss is counted once and is not carried into later reads.
- **Change types C1 to C7** of a message with respect to one view (decision list of `docs/research/change-sequences.md`, section 4.1; first match wins): C5 late correction of a relevant claim; C1 state change that supersedes a cited claim; C3 a stance (accept, reject) that matches a negated condition; C4 change of count or order; C2 new match; C6 repeated mention of a cited claim; C7 irrelevant update on a predicate of the view.
- **Controlled change sequences.** Generated dialogues whose ground truth is a program event log. A *scenario family* is one domain template (for example restaurant booking); families are the unit of the split and of clustering. *Revision density* is the number of changes of types C1 to C5 per 100 messages.
- **Read schedules.** `U<M>`: M read points evenly spaced. `A20d<d>`: 20 read points, half evenly spaced and half placed d messages after a randomly chosen change. `P10`: gaps drawn at random with mean 10. *Per turn*: every version after the setup episode is a read point; used for the staleness measures, which need no question.
- **Question types** of the controlled sequences. `changed`: about a view whose answer changed since the previous read point. `uniform`: about a view drawn uniformly. `presupposition`: the question presupposes an outdated state. `abstention`: the correct answer is that nothing is known. `known_then` and `seen_from_now`: paired questions about an earlier state; reported descriptively.
- **Set-match accuracy.** A deterministic scorer of the controlled sequences: after normalisation, the answer must mention every string of the gold answer set and no other string of the candidate pool (gold and outdated values of the same history and view template).
- **Token-F1.** The official LoCoMo scorer. **Joint goal accuracy and slot F1.** The usual MultiWOZ state metrics.
- **Retention and paired correctness** (MultiWOZ, turns after a system offer). Retention: the predicted state still holds the value the user asked for before the offer. Paired correctness: every original constraint of the domain is kept and the current choice (the offered entity after an acceptance) is right.
- **Hybrid retrieval.** BM25 and dense retrieval over message chunks fused by reciprocal rank fusion (`rrf`). **Query-time resolution.** The same writer and graph without stored views; conflicts are resolved at every read.
- **External systems.** Mem0: an open-source memory layer for LLM agents. Mem0g: its graph variant. Graphiti: a temporal knowledge-graph memory. ReacTOD: a zero-shot dialogue-state tracker with a verification loop (arXiv 2605.19077), reproduced here.
- **Project identifiers.** `T<NNN>` is a task, `E<NNN>` an experiment and `D<NNN>` a decision of the project; each has a file under `docs/work/`. The ones this protocol relies on: D002 (aggregation rules), D006 (model choices), D012 (configuration lock); E003 and E008 (development comparison of the staleness strategies on gold and on extracted graphs), E009 (development measurement of staleness in natural dialogue), E022 (development comparison of the two answering models), T037 (one shared rendering of dates, with a repeat of the E022 comparison), T016 (audit of the generated sequences), T035 (judge calibration); E016 to E021 are the formal experiments of section 8.

## 2. Hypotheses

The hypotheses are those of plan section 4.4, quoted with only the first letter capitalised. The analysis rules of section 7 apply to each. A comparison is a paired difference with a 95% paired cluster-bootstrap interval over the clustering unit named in the table. Three outcomes are distinguished:

- supported: the interval lies entirely on the predicted side of zero (of one half for H2c);
- contradicted: the interval lies entirely on the other side;
- not supported: the interval contains the threshold.

"Counts against" in the table means not supported or contradicted. No correction for multiple comparisons is applied; the five hypotheses are few, each is reported with its interval, and H1b is secondary. H2a holds only if it holds on gold and on extracted graphs, and H2b only if it holds against both citation-based strategies. H1a is different: it is evaluated in each of the two model settings and gets one verdict per setting and no overall verdict (decision (18) in the Log of D012). Both verdicts are stated wherever H1a is reported, whichever setting the paper shows as its main table.

The plan states the hypotheses and not their decision rules. The rules of this section were written for this protocol, after the development results and before any held-out run, and follow the rules used on development data. The project lead decided them on 1 December 2026, and the decisions are recorded in the Log of decision D012: the general decision rule above with no correction for multiple comparisons and accuracy hypotheses tested at the 1,024-token budget (decision (6) of that Log); the number of runs (decision (4)); the comparator of H1a (decision (5)); the data and thresholds of H2c (decision (7)); the stricter rule for H1a described below (decision (15)) and its two per-setting verdicts (decision (18)); the report of every LoCoMo result with and without conversation conv-30 (decision (14), section 10); and the bootstrap seed, the data of H1b, the report of H2c without the count family and the role of the mixed-model test (decision (16), section 7), with the estimation procedure of that test (decision (17)).

The five hypotheses expand to about eight interval tests: H2a on gold and on extracted graphs, H2b against two citation-based strategies, H2c on LongMemEval-S, H1a in two model settings and H1b in setting (b). No family-wise error rate is controlled; every interval is reported.

**Few clusters, and the stricter rule for H1a.** A percentile cluster bootstrap with 8 clusters (LoCoMo) or 15 clusters (scenario families) can give intervals that are too narrow. With 8 clusters this protocol therefore does not let the interval decide alone. For H2c the LoCoMo result is read from the point estimate and is not a test. H1a rests on LoCoMo only, so its rule is stricter than the general rule: H1a counts as supported, in a model setting, only when the 95% paired cluster-bootstrap interval lies entirely above 0 **and** every one of the 8 held-out conversations shows a positive difference. The difference of a conversation is the mean token-F1 of GRACE (`configs/engines/grace.yaml`) minus that of the slot table inside the same assembly (`configs/engines/grace-slots.yaml`) over the conversation's questions of categories 1 to 4, read at the end of the history with a memory budget of 1,024 tokens. A difference of exactly 0 is not positive. For H1a the second condition implies the first: if every conversation's mean difference is positive, every bootstrap resample of conversations has a positive ratio of sums, so the whole interval lies above 0. "Supported" for H1a therefore means exactly "all 8 conversations positive"; the interval is still reported. The second condition does not depend on the bootstrap: if each conversation were equally likely to move either way, all 8 would be positive with probability 0.5^8 ≈ 0.004 (the two-sided sign test gives p ≈ 0.008). In the sensitivity version without conversation conv-30 (section 10) the condition reads: all 7 remaining conversations positive (probability 0.5^7 ≈ 0.008; two-sided sign test p ≈ 0.016). With 15 families the interval rule stands alone; a sign test over the families is reported next to it (at least 12 of 15 in one direction gives p = 0.035).

| ID | Hypothesis (plan 4.4) | Benchmark and data | Metric | Comparison | Clustering unit | Result that counts against it |
| --- | --- | --- | --- | --- | --- | --- |
| H2a | "On the controlled sequences, claim-pattern decisions over-mark less than predicate-level decisions, on gold and on extracted graphs." | Controlled change sequences, held-out scenario families (experiment E016); gold graphs from the event log and graphs extracted by the frozen writer; all 525 sequences pooled over the four revision densities. Procedure of the development experiments E003 and E008 (their configs are in the appendix; details in section 7): one resident view per gold binding, built at the end of the setup episode, with the entity views bound to the user as state speaker (`state_speaker: user`, set by the config of E016 for this resident-view measurement only, as in development; `configs/views/default.yaml`, which is frozen with the value `null`, is not edited) | Over-marking rate: among (read point, view) instances that are fresh under read-time re-query, the share the strategy marks stale; per-turn read schedule (every version after the setup episode) | Strategy `claim_pattern` minus strategy `predicate_level` of `configs/views/staleness.yaml`, over the same fresh instances; `claim_pattern_filters` minus `predicate_level` is reported alongside | Scenario family (15 held-out families) | The upper bound of the interval is at or above 0 on gold graphs or on extracted graphs |
| H2b | "On extracted graphs the end-to-end miss rate of claim-pattern decisions is below that of the citation-based strategies." | Controlled change sequences, held-out scenario families (E016), extracted graphs | End-to-end miss rate: among instances that are stale according to the event log, the share where the view served after the strategy's read does not reflect the change (a binding with no extracted counterpart is a miss) | `claim_pattern` minus each of the two citation-based strategies, `used_claims` and `used_claims_patterns`, each in its repaired variant (section 1); per-turn schedule, the same event-log-stale instances for all strategies, all 525 sequences pooled | Scenario family (15) | The upper bound of the interval is at or above 0 for either citation-based strategy |
| H2c | "On held-out histories the three kinds of change that citation-based dependencies miss are the majority of answer staleness." | LoCoMo held-out histories (8) and LongMemEval-S held-out histories of the three main-text strata (277); the graphs extracted by the frozen writer in E018 and E019, with no manual correction; no answering call. Measurement as specified in section 7; it differs from the development measurement in two disclosed points (no correction of the LoCoMo graphs; three strata of LongMemEval-S instead of all histories) | Share of answer-stale (message, view) events whose change type is a new match, a write that matches a negated condition, or a change of count or order (types C2, C3, C4 of `docs/research/change-sequences.md`, section 4.1), measured by re-running every resident template view after every message | The pooled share of events against one half, per benchmark | LoCoMo: conversation (8); LongMemEval-S: instance (277) | The lower bound of the interval is at or below 0.5 on LongMemEval-S, or the point estimate is at or below 0.5 on LoCoMo (with 8 clusters the LoCoMo interval is reported and not used as a test) |
| H1a | "On open-domain dialogue the claim graph with open predicates is more accurate than the fixed slot table." | LoCoMo held-out, categories 1 to 4 (1,232 questions; E018), end-of-history reads, memory budget 1,024 tokens | Token-F1 (`configs/common/scorers.yaml#locomo`, metric `f1`); blind-judge accuracy is reported alongside | GRACE main configuration (`configs/engines/grace.yaml`) minus the fixed slot table inside the same assembly (`configs/engines/grace-slots.yaml`), in each model setting; the standalone slot table (`configs/engines/slot-table.yaml`) is reported alongside | Conversation (8) | In a model setting: the lower bound of the interval is at or below 0, or fewer than all 8 conversations show a positive difference. The hypothesis is then not supported for that setting; the two settings are not combined into one verdict. The version on all 8 conversations decides; the version without conv-30 (interval and all 7 conversations) and leave-one-conversation-out are sensitivity analyses |
| H1b (secondary) | "On the controlled sequences GRACE is more accurate than hybrid retrieval when planning and answering use Qwen3-8B; no difference is predicted with Qwen3-32B." | Controlled change sequences, held-out scenario families (E016), reads of the question types `changed`, `uniform`, `presupposition` and `abstention`, memory budget 1,024 tokens (the scored population of the development comparison, defined in `configs/experiments/T037-date-rendering.yaml`). The sequences and the read schedule are those of the development comparison: the primary read schedule (`A20d1`: 20 read points, half of them one message after a change) of the sequences at revision density 10, all 20 sequences per held-out family | Set-match accuracy (`configs/common/scorers.yaml#change-seq`, metric `set-match`) | GRACE main configuration minus hybrid retrieval (`configs/engines/rrf.yaml`) | Scenario family (15) | Model setting (b): the lower bound of the interval is at or below 0. Model setting (a): no direction is predicted; the difference and its interval are reported, and an interval that contains 0 is not read as evidence of equivalence |

Further statements of plan 4.4 that bind the paper:

- The cost crossover between matching at write time and re-query at read time rests on the scale experiment of development (E004) and is not re-estimated on held-out data.
- RQ3 has no hypothesis. Cumulative cost curves, break-even points over the cache ratio and cost per correct answer are reported for every system.
- The clause of the original RQ2 hypothesis that citation staleness is more frequent than answer staleness was contradicted on development data (ratio 0.17 to 0.32) and is dropped. The ratio is reported again on held-out histories.

### Comparisons without a hypothesis

"No hypothesis is stated for GRACE against hybrid retrieval, full history or Mem0 on LoCoMo, LongMemEval-S and MultiWOZ: the paired differences are reported with their intervals" (plan 4.4). The same holds for every other comparison of this protocol that is not in the table above, among them:

- GRACE against every other baseline of section 4 on every benchmark, at every budget and in both model settings;
- the attribution guard (no effect is claimed; decision D010) and every MultiWOZ comparison, including the fixed slot table on MultiWOZ, where development data put the slot table ahead;
- template serialisation against LLM rendering of view content;
- GRACE with and without each retrieval channel;
- every comparison on the optional benchmarks (HaluMem-Medium, MemoryAgentBench) and in the robustness checks.

These are reported as paired differences with 95% intervals. No test decides them, no equivalence is claimed from an interval that contains zero, and regions where GRACE is worse are reported as such.

## 3. Model settings

Two model settings are run with identical analyses and reported side by side. **No primary setting is named** (section 9, disclosure 1). A hypothesis that depends on the answering model is decided per setting: H1a has one verdict per setting and no overall verdict, and both are reported together (section 2); H1b predicts a direction in setting (b) only.

| Setting | Writer (extraction) | Planning and answering | Internal LLM of every baseline |
| --- | --- | --- | --- |
| (a) | Qwen3-32B | Qwen3-32B | Qwen3-32B |
| (b) | Qwen3-32B | Qwen3-8B | Qwen3-8B |

- Models: `Qwen/Qwen3-32B` at revision `9216db5781bf21249d130ec9da846c4624c16137` and `Qwen/Qwen3-8B` at revision `b968826d9c46dd6066d109eabc6255188de91218` (`configs/models/qwen3-32b.yaml`, `configs/models/qwen3-8b.yaml`, which also pin the tokenizer and chat-template files by SHA-256). Thinking is disabled and the temperature is 0 for every call of an evaluated system (writing, planning, answering, baselines' internal calls) and of the judges. The writer and the judge send seed 0. The one model call outside this rule is the renderer that writes the text of the controlled sequences when the data is generated: temperature 0.15, as its model card recommends, with a fixed seed per message (section 6).
- Embeddings: `Qwen/Qwen3-Embedding-0.6B` at revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`, with the query instruction "Given a question about a conversation, retrieve the messages that answer it". No reranker.
- All systems share one answer prompt (`resources/prompts/answer`, template hash `9f35fa285533a3d502476bf622f2cbb6331a32688220e3e238e41eb956f4a58b`) and one rendering of dates and times in the context (`render_time` and `render_times` in `src/grace/context/api.py`).
- The staleness measures of H2a, H2b and H2c do not depend on the answering LLM, and the writer is the same in both settings, so they are measured once. The accuracy tables, H1a and H1b are produced in both settings.
- LongMemEval-S histories (about 115K tokens) exceed the native window of both Qwen3 models. The full-history baseline on LongMemEval-S is therefore answered by long-context models and is labelled as such. Decision D006 selected two: `Qwen/Qwen3.5-27B` at revision `81a287ca484a5e71148f5beb7f367bb5286d70f9` and `google/gemma-4-31B-it` at revision `842da3794eaa0b77d5f08bae87a17459d91ff475` (`configs/models/qwen3.5-27b.yaml`, `configs/models/gemma-4-31b-it.yaml`, both in the appendix). Both are run and reported side by side, each as its own full-history row; neither is preferred. The comparison of GRACE with either row carries no hypothesis.

## 4. Main configuration, baselines and budgets

Everything in this section is frozen by D012 at the values of the files named. Values that config comments still call placeholders are frozen at their current values; these are the values every development run used.

**Main configuration (`configs/engines/grace.yaml`).**

| Component | Frozen value | File |
| --- | --- | --- |
| Writer | Qwen3-32B; one extraction call per session; prompt `extract-claims` with template hash `44bf11d6c58ee32841d72231a8833e97fa55f9e21dad0124461763e12ffc58c9` and schema hash `462ace0dca5d13c10724f432c0d8859fc466773ad4a0ef8829b2cf965de522f0`; attribution guard on; unknown predicates added as history-local predicates; no vocabulary-maintenance call; SHACL validation of every change set; no writer token cap (`write.per_history_tokens: null`) | `configs/common/writer.yaml`, `configs/common/prompts.yaml` |
| Planner | Rule templates first, then one LLM planning call (prompt `plan-query`), at most one compile repair; fallback to BM25 and dense retrieval | `configs/common/planner.yaml` |
| Retrieval | BM25 (k1 1.5, b 0.75), dense and graph channels, every channel at every read (`routing: all`); reciprocal rank fusion with k = 60; 20 candidates per channel and 20 after fusion | `configs/retrieval/default.yaml` |
| Assembly | Greedy evidence-driven selection, then rank-order fill; open items listed for planner variables only; one expansion per read; support threshold 0.5 | `configs/assembly/default.yaml` |
| Views | Six template families (list, current, count, constraints, pending, choice); instantiation threshold 1; view content serialised by template, no LLM rendering | `configs/views/default.yaml`, `resources/views/` |
| Staleness | Strategy `push_confirm` (matching at write time, confirmation at read time) with local filters | `configs/engines/grace.yaml` |

**Baselines (`configs/engines/`).** All run under the same protocol, answer prompt and budgets.

| Baseline | Config |
| --- | --- |
| Full history without and with prefix caching | `full-history.yaml`, `full-history-cached.yaml` |
| Hybrid retrieval: BM25 and dense, reciprocal rank fusion, top 20 | `rrf.yaml` |
| Rolling summary plus recent raw text, rewritten at every update, and reused without rewriting | `summary-rewrite.yaml`, `summary-reuse.yaml` |
| Fixed slot table (13 slots, 8 functions); standalone and inside the GRACE assembly | `slot-table.yaml`, `grace-slots.yaml` |
| Query-time resolution: append-only memory without views | `grace-append-only.yaml` |
| GRACE with template serialisation at every read (no stored views) | `grace-template.yaml` |
| Mem0 (mem0ai 2.2.1) with the corrected JSON response format | `mem0.yaml` |

The other files of `configs/engines/` are frozen too and define ablation arms and diagnostics (single channels, last-k, tagged retrieval, guard and time variants, writer variants, Graphiti). The eight staleness strategies compared in E016 are the nine arms of `configs/views/staleness.yaml` (the claim-pattern strategy without and with local filters; section 1). The MultiWOZ baselines of E017 (ReacTOD, deterministic overwrite, the rule that never writes system values, direct state output) have no engine config; they are defined by code and by the prompt `reactod` (section 11).

**Budgets (`configs/common/budgets.yaml`).** The memory budget of the answer prompt takes the levels 256, 512, 1,024 tokens and `full` (the whole visible history), counted with the answering model's tokenizer; the answering call may produce 256 tokens. Hypotheses on accuracy are tested at 1,024 tokens, the level of the development comparisons; the other levels are reported.

**Non-inferiority margins.** None is set on any benchmark. The paper claims no equivalence with any baseline (section 9, disclosure 3).

## 5. Judges

| Judge | Use | Model | Prompt |
| --- | --- | --- | --- |
| Blind judge, config version 2 (`configs/judges/blind.yaml`) | Unified judged accuracy on LoCoMo and LongMemEval-S | `deepseek-ai/DeepSeek-V4-Flash-0731` at revision `7872f01b1d1fe23eabc4c98b48bffcef5a386062`, served locally, thinking off, temperature 0, seed 0, at most 10 output tokens | Prompt `judge`, template hash (SHA-256) `a5407e110159d2dbe91efc3c7e60a73534de7ec04c65f423c3a226f9376bc4e2`; the reply is one word, `CORRECT` or `INCORRECT`, anything else is an invalid judgement |
| Official LongMemEval judge, config version 1 (`configs/judges/longmemeval-official.yaml`) | Official per-type accuracy on LongMemEval-S | Azure OpenAI `gpt-4.1-mini`, version `2025-04-14`, temperature 0, seed 0 | The five official templates, transcribed from `src/evaluation/evaluate_qa.py` of `xiaowu0162/LongMemEval` at `9e0b455f4ef0e2ab8f2e582289761153549043fc`; hashes in the config. The reply counts as correct when it contains "yes" |

- A prompt's template hash is computed over its directory under `resources/prompts/` (`grace.llm.prompts.tree_sha256`). The SHA-256 of every prompt file is in the appendix.
- The blind judge sees only the question, the reference answer and the system's answer. It never sees the system's name, its context or its citations.
- Deviation from upstream, decided in D006: the official LongMemEval judge model is `gpt-4o-2024-08-06`; this study uses `gpt-4.1-mini`. Answers `unknown` and invalid outputs are scored by rule and not sent to a judge.
- The blind judge is not yet calibrated against human labels. Calibration (agreement with two annotators on 200 development reads, negative controls, judge reruns, agreement with the official judge) is done in task T035 and does not change the judge config. Judged accuracies are reported with the calibration result.

## 6. Data and splits

Every system run loads its split through one function (`grace.eval.datasets.benchmarks.splits.load_split`), which refuses a held-out split until the git tag `preregistration` exists, verifies the data manifest and checks the record counts against the config. The guard is a default and not a lock. Two annotation tools can override it with a command-line flag: `--held-out-annotation-only` of `src/grace/cli/data/locomo_read_points.py` and `--allow-held-out-annotations` of `src/grace/cli/data/multiwoz_offers.py`. The data files themselves are readable by any program, and the two names-check scripts of this task read them directly. The uses of the two flags, the two names-check scripts, the search that verified a prompt fix, the first counting of the data, and this task's look at the field names and row counts of four stored files are exactly the contacts with held-out data listed in section 10. The `MANIFEST.sha256` file of each data version was hashed again on 1 December 2026 and equals the checksum in its config in all seven cases.

Sources of the counts below: "config" means `configs/benchmarks/<benchmark>.yaml`; "card" means `docs/research/benchmarks.md`. Held-out counts were produced once by the adapter code when the data was bound (task T002) and are checked again by the loader at the first held-out load; a mismatch stops the run. For this protocol the ID lists in the configs were counted again without opening any data file; every list has the stated length, no duplicate and no overlap between development and held-out.

| Benchmark | Data version, manifest checksum | Development | Held-out | Split rule |
| --- | --- | --- | --- | --- |
| Controlled change sequences | Generated in this project after the tag from the committed config `configs/changeseq/held-out.yaml` (see below) | 5 scenario families; 25 sequences, 5,000 messages (development dataset of task T015) | 15 scenario families; 525 sequences, 105,000 messages (generation config) | By scenario family, whole domain groups assigned by a seeded permutation committed before any sequence was generated (`resources/changeseq/split.yaml`) |
| MultiWOZ 2.4 (2.2 and 2.1 score the same predictions) | `2.4`, `78ca9c26ba6859151981b60d5cf23effd50b94594eb294d91e25ed16e481fc35`; `2.2`, `7916a2aa66e36be7681537b84cea89ea80bbcbe1ef9e3a55dad7adb3c745d49c`; `2.1`, `553f662f6103743e13c1d19b63ab8691a84aaf480488266566464ce94e5d3d17` | Official validation list: 1,000 dialogues, 14,748 messages, 7,374 state reads (config) | Official test list: 1,000 dialogues, 14,744 messages, 7,372 state reads (config) | Official lists of MultiWOZ 2.4 |
| LoCoMo | `3eb6f2c`, `c68369667248276b0b7b314d6cf566a877386471ac49f94dada7c9f1ca588ae7` | conv-26, conv-49: 928 messages, 308 questions (config) | conv-30, conv-41, conv-42, conv-43, conv-44, conv-47, conv-48, conv-50: 4,954 messages, 1,232 questions (config) | Fixed in the plan before any experiment |
| LongMemEval-S (cleaned) | `98d7416`, `235a008ad4654e1428456a18980eb90e2eb9d240416c4d854900c71056ff547d` | 98 histories, 48,781 messages, 98 questions (config) | 402 histories, 197,957 messages, 402 questions (config) | Stratified by question type and abstention label; per stratum the 20% (rounded half up) of question IDs with the smallest SHA-256 of `grace-T002:<question_id>` are development |
| HaluMem-Medium (optional) | `cb04336`, `de45bed84ccaf80d2c20750d5ac4414614b3b173b4fe59b0d3c5eb90b0677920` | 4 users, 12,980 messages, 709 questions (config) | 16 users, 47,166 messages, 2,758 questions (config) | The 4 of 20 users with the smallest SHA-256 of `grace-T002:<uuid>` are development |
| MemoryAgentBench (optional): LongMemEval(S\*), FactConsolidation 6K and 32K | `7ea0669`, `cb1ecc8464040175c472db62bb91f4d83af0cb994ed73a3003a34729d6b3f682` | 137 questions on 9 contexts: 57 LongMemEval(S\*), 20 per FactConsolidation subset (config) | 563 questions on the same 9 contexts: 243 and 80 per subset (config) | By question: a LongMemEval(S\*) question is development exactly when its LongMemEval question is; 20% of each FactConsolidation context by the same hash rule. Contexts are shared between the splits, questions are disjoint |

The ID lists of every split are in the configs (MultiWOZ: the official list files named there) and are part of the frozen files.

### Exclusions and counts per benchmark

**Controlled change sequences.** 20 scenario families in 8 domain groups. Development: the groups travel (train-travel, flight-travel, car-rental) and lodging (hotel-stay, apartment-search). Held-out: dining (restaurant-booking, grocery-delivery), events (concert-tickets, event-planning, gift-ordering), learning (music-lessons, course-enrolment, language-tutoring), health (dental-appointments, pet-care), leisure (sports-club, library-holds) and operations (service-operations, meeting-room-booking, home-repair). The held-out sequences have not been generated at the date of this protocol.

- **Generation config.** `configs/changeseq/held-out.yaml` (SHA-256 in the appendix) was committed before the tag. It names the 15 held-out families, the generator seed 20261201 (decision (16) in the Log of D012) and the sizes of the design (`docs/research/change-sequences.md`, section 12.1), which the power re-estimation of section 7 leaves unchanged: per family 20 sequences at revision density 10 and 5 at each of the densities 1, 3 and 30, each of 200 messages, with a uniform mix of the change types C1 to C5 and the read schedules of the development set. This gives 525 sequences and 105,000 messages.
- **Generation.** The sequences are generated after the tag from exactly this config. Three things determine them: the generator resources (`resources/changeseq/`: families, grammar, fillers, split), which are hashed file by file in the appendix; the generator code (`src/grace/eval/datasets/changeseq/`), which is fixed by the tagged commit and not hashed file by file (section 11); and the renderer (Mistral-Small-3.2-24B-Instruct-2506 at revision `95a6d26c4bfb886c58daf9d3f7332c857cb27b43`, prompt `render-changeseq`, temperature 0.15). The generator refuses a held-out config until the tag exists. Sizes may grow and never shrink; growth would be a recorded deviation. Rendering is not bit-reproducible, so the rendered text is frozen with the dataset and its manifest checksum.
- **Binding.** The benchmark config `configs/benchmarks/change-seq.yaml` is frozen in its unbound state (no version, no checksum, no split list). Binding it to the generated dataset (version, manifest checksum, the lists of development and held-out sequences) is a planned addition: it is recorded in `docs/research/preregistration/deviations.yaml` before any system reads the sequences.
- **No exclusion and no change of the data.** Once generated, the held-out sequences are never changed, and no sequence and no family is excluded from the registered analyses. A message that fails the renderer's output check three times falls back to its template sentence and is counted per family.
- **Audit.** The rendered text is audited against the event log with the procedure used on the development sequences (`docs/research/change-sequences.md`, section 8, and the guideline `docs/research/sequence-audit.md`): per family 5 sequences, one window of 30 messages each, two independent annotators who label every message, and adjudication of their disagreements. The audit of the held-out sequences is done after generation, first by independent LLM-agent annotators, and is marked "pending human review" until a human has reviewed it. E016 may start before the human review; its results carry the mark "sequence audit by agents, pending human review" until the review exists. The same rule holds for every other audit that the plan assigns to human annotators: an agent audit first, labelled as pending human review. (Decisions of the project lead of 1 December 2026, recorded in the Log of D012.)
- **If the audit finds mismatches.** The audited mismatch rate is reported as the label noise of the controlled sequences. One sensitivity analysis is fixed now: every registered test on the controlled sequences (H2a, H2b and H1b) is repeated without the union of the families that the agent audit flags and the families that the human review flags under the decision rule of the design (a mismatch rate above 5% of the audited messages, or the same mismatch three or more times), and both versions are reported. The analysis on all 15 families remains the registered one. This departs from section 8 of the design, under which a flagged family is "fixed ... and re-audited with fresh windows, or excluded"; that rule applied to the development sequences and is not applied to held-out data.

**MultiWOZ.** Every user turn of the 1,000 test dialogues is one state read (7,372). Excluded from the visible input and counted: the user goal (1 per dialogue). Slot values outside the 30-slot inventory of the five domains are excluded from gold and counted (development: 15 values of `hospital-department`; card). The offer-turn metrics use a derived annotation built by a fixed rule from the dialogue acts (`2.4-current-choice`); the number of held-out items is counted at the first held-out load and reported. No later turn is read and no gold state is fed back.

**LoCoMo.** The public file has 10 conversations and 1,986 questions. Excluded from the main evaluation: category 5 (adversarial), 446 questions, of which 87 are in development and 359 in the held-out conversations (card); if evaluated, it is reported separately. This leaves 1,540 questions of categories 1 to 4: 308 development, 1,232 held-out. Excluded from the input and counted: image fields of a turn (the text is kept; development 208 turns, held-out 1,018) and the human-written `event_summary`, `session_summary` and `observation` (card). 13 questions of categories 1 to 4 have missing or unresolvable evidence (development 6, held-out 7): they stay in answer evaluation and leave the denominator of evidence metrics and the streaming protocol. An independent audit lists 99 wrong answers among the 1,540; results are reported on all 1,232 held-out questions and again without the audited ones. Streaming protocol (each question is asked at the end of the session that holds its latest evidence turn, and again at the end of the history): 1,225 held-out questions have a read point (`configs/benchmarks/read-points/locomo.yaml`: 81, 152, 197, 177, 123, 149, 191 and 155 in the eight conversations); 7 are excluded (5 with unresolvable, 2 with missing evidence), and 40 held-out questions on the audit's evidence-error list are reported separately. The promotion criteria for reporting streaming in the main text were fixed on the two development conversations and are met (decision D007). Every LoCoMo held-out result is reported on all 8 conversations and, as a sensitivity analysis, on the 7 without conv-30 (section 10).

**LongMemEval-S.** 500 questions, one history each. Held-out counts per question type (card): knowledge-update 63, temporal-reasoning 107, multi-session 107, single-session-user 56, single-session-assistant 45, single-session-preference 24; 25 of the 402 are abstention questions (counted again from the ID suffix `_abs` in the config). The main text uses the three strata knowledge-update, temporal-reasoning and multi-session: 277 held-out questions. The other strata are run as capacity allows and reported in the supplementary material. Excluded and counted: 12 turns with empty text (development 1, held-out 11). 13 histories repeat a session ID (development 7, held-out 6); the copies are kept and renamed. The fields `has_answer` and `answer_session_ids` are masked. Sessions are ingested in the order of the file. Histories of different questions can contain the same sessions. How much the held-out histories overlap with each other, and whether any session occurs both in a development and in a held-out history, was not checked before the tag, because it needs held-out content; it is measured from the session IDs after the tag and published with the results (section 7 says how H2c handles it).

**HaluMem-Medium and MemoryAgentBench.** Optional. Excluded and counted: `persona_info` and `token_cost` of HaluMem; the sources of MemoryAgentBench other than the two named. Their scorers are not registered at the lock (section 11).

## 7. Metrics and statistical analysis

### Registered metrics

Every metric is registered before the formal comparison in `configs/common/scorers.yaml` with its code, direction, population, abstention rule and invalid-output policy.

| Benchmark | Primary metrics | Further metrics reported |
| --- | --- | --- |
| Controlled change sequences | Miss rate and over-marking rate of each staleness strategy against read-time re-query; end-to-end miss rate against the event log, split into extraction-induced and detection-induced misses; set-match accuracy (normalised set match against the generator's answer set, no judge) | Agreement with full rebuild; rebuilds and rebuild tokens; results by change type C1 to C7; historical questions (`set-match-historical`, descriptive) |
| MultiWOZ | Paired correctness of "original constraint" and "current choice" (`paired_correct`); retention of original constraints (`retained`) | Joint goal accuracy and slot F1 against the 2.4, 2.2 and 2.1 annotations separately; `choice_correct`; the conflict stratum (descriptive) |
| LoCoMo | Token-F1 of the official scorer (verified equal to upstream at `3eb6f2c`); blind-judge accuracy | Evidence recall, strict and lenient; view hit rate; per category; under streaming, answer consistency between the two read points, over-marking and rebuild tokens; cumulative tokens against read count |
| LongMemEval-S | Accuracy by the official per-type judge; blind-judge accuracy | Session-level and turn-level evidence recall; per question type |

Cost is reported per system as cumulative tokens over reads (cache-adjusted), break-even points over the cache ratio and cost per correct answer.

### Point estimates, strata and missing values (decision D002)

- **No cross-benchmark score.** Results are reported per benchmark. No overall, normalised or weighted score is computed.
- **Point estimate.** The micro mean over the reads of the registered population: questions, or user turns for MultiWOZ. The macro mean of cluster means is reported as a sensitivity analysis where clusters differ in size (MultiWOZ dialogues, scenario families).
- **Strata.** The overall value pools all reads; it is not a mean of strata. Each registered stratum is reported separately. A stratum with fewer than 100 reads is descriptive only: counts and an interval, no test and no claim. This applies to the held-out knowledge-update stratum of LongMemEval-S (63), LoCoMo category 3 (96 questions in the whole file), single-session-preference (24) and abstention (25).
- **Annotations.** Each annotation is reported separately and never combined. MultiWOZ 2.4 is the main annotation.
- **Invalid outputs.** An invalid output counts as wrong for every registered metric.
- **Abstention.** An answer `unknown` is correct exactly on the tasks the abstention label marks as unanswerable, and wrong otherwise.
- **Invalid judgements.** A judgement whose own output cannot be parsed leaves the denominator and is counted.
- **Failed runs and reruns.** A failed run leaves its cell empty with the reason. Nothing is imputed. A run may be started again only after an infrastructure failure (a server, hardware, storage or network fault, or an interruption of the job), never because of its results. Every attempt is listed with its run ID and the reason it ended. The first run that completes is the registered one; later runs of the same cell, if any exist, are reported as additional and replace nothing. A hypothesis whose run cannot be completed on all clusters is reported as "not tested"; it is not analysed on the clusters that did complete.
- **Denominators.** The number of reads in the population and the number scored are always shown.

### Uncertainty and tests (plan 6.9, decision D002)

- **Intervals.** 95% percentile intervals from a cluster bootstrap with 10,000 resamples over the clustering unit of the benchmark. For a difference between two systems the bootstrap is paired: the same clusters are drawn for both. The hypothesis analyses use the random seed 20261129 (the seed of the development analyses E003 and E008; decision (16)). Percentile intervals from few clusters can be too narrow (section 2).
- **The registered bootstrap routine.** Every hypothesis interval is computed by one routine, the one that produced the development table below: the functions `ratio_bootstrap` and `_quantile` of `src/grace/eval/analysis/metrics/ablation_a.py` at the tagged commit. (1) For every cluster, sum the numerator and the denominator of the ratio over its rows (for a mean of row values the denominator is the number of rows; for a paired difference the numerator is the sum of the row differences). (2) Sort the K cluster names as strings. (3) Create one generator `random.Random(20261129)` of the Python standard library. (4) Repeat 10,000 times: draw K names with replacement by K successive calls of the generator's `choice` on the sorted list, and compute the sum of the drawn numerators divided by the sum of the drawn denominators; a resample whose denominator is 0 is skipped. (5) Sort the resulting values v_0 ≤ … ≤ v_(B−1). The bound at level q (0.025 and 0.975) is linearly interpolated at position q × (B − 1): with i the integer part of that position, the bound is v_i + (v_(i+1) − v_i) × (position − i). The point estimate is the ratio of the sums over all clusters. This routine applies to every hypothesis interval, including those whose reporting code is a planned addition (section 11); that code must call this routine or reproduce it exactly.
- **Clustering units.** Controlled sequences: scenario family. LoCoMo: conversation. LongMemEval-S: instance. MultiWOZ: dialogue. HaluMem: user. MemoryAgentBench: context.
- **What decides a hypothesis.** The paired cluster-bootstrap interval, by the rules of section 2. This is the primary analysis.
- **Test reported next to it.** The plan (section 6.9) and the Evaluation contract name a question-level paired test with the history as a random effect, and decision D002 says that tests follow the plan. This test is reported for every hypothesis test and decides none (decision (16)). It is specified in full in the next subsection. If the test and the interval rule disagree, the paper says so where it reports the hypothesis.
- **Sensitivity analyses.** Per-cluster differences, leave-one-cluster-out, the macro mean of cluster means, and the sign test over clusters.
- **LoCoMo has 8 held-out clusters.** A two-sided sign test reaches p of about 0.008 only if all 8 conversations move in the same direction. No 1-point non-inferiority is claimed on LoCoMo, and its intervals are read with this limit.
- **Model settings.** Both settings get the same analyses and are reported side by side.
- **Small subsets are descriptive only** (the strata listed above).
- **Uncertainty by source.** Judge reruns, answer prompt, answering model, sampling error and label noise are reported separately. Judge reruns are summarised as mean, sample standard deviation and number of runs.
- **Runs.** Each system is run once per benchmark, budget and model setting, at temperature 0 with seed 0. If more seeds are run, each is reported and the summary gives mean, sample standard deviation and number of runs.
- **View settings on the controlled sequences.** For the resident-view measurement of H2a and H2b only, E016 binds the entity views to the user as state speaker (`state_speaker: user`), as the development experiments E003 and E008 did (decision (1) in the Log of D012). The accuracy runs of E016, H1b among them, run the engines as frozen: GRACE uses `configs/views/default.yaml` with `state_speaker: null`, as the development runs behind H1b did (their configs, `configs/experiments/E022-reader-scale.yaml` and `configs/experiments/T037-date-rendering.yaml`, set no state speaker).
- **Scope rules.** The rules of plan section 9.1 that narrow a claim apply again to the held-out results. A result that contradicts a hypothesis is reported in the main text.

### The mixed-model test

The test is defined here by formulas and a fixed numerical procedure (decision (17) in the Log of D012). It replaces an earlier draft that named a library routine: run on development data with its default settings, that routine did not reach the optimum for H2a on gold graphs and did not converge for H1b in setting (a). The procedure below was run on development data before the tag (table at the end of this subsection). Its implementation in the project code is a planned addition (section 11); it must follow this specification without change and reproduce the development values of the table, that is, agree with every printed digit.

- **Unit and response.** One row per paired unit; the response d is a difference on the identity scale, not transformed.
  - H1a and H1b: one row per read of the registered population; d = value of GRACE minus value of the comparator on the same read (token-F1 for H1a, set-match 0 or 1 for H1b; an invalid output has the value 0).
  - H2a: one row per instance that is fresh for both strategies; d = over-marked indicator of `claim_pattern` minus that of `predicate_level` (each 0 or 1).
  - H2b: one row per instance that is stale according to the event log; d = miss indicator of `claim_pattern` minus that of the citation-based strategy.
  - H2c (LongMemEval-S only): one row per answer-stale event; d = 1 if the event is of type C2, C3 or C4, else 0, minus 0.5.
- **Model.** d_ij = μ + u_i + ε_ij for row j of cluster i, with u_i ~ N(0, τ²) independent across clusters and ε_ij ~ N(0, σ²) independent across rows. Fixed effects: the intercept μ only. Random effects: one random intercept per cluster, the cluster being the clustering unit of the benchmark (scenario family; LoCoMo conversation; LongMemEval-S instance). No covariate, no stratum term, no random slope, no nested or crossed term.
- **Notation.** K clusters; cluster i has n_i rows with mean m_i; N = Σ n_i; SSW = Σ_i Σ_j (d_ij − m_i)². For λ = τ²/σ² ≥ 0: w_i(λ) = n_i / (1 + n_i λ); μ(λ) = Σ w_i m_i / Σ w_i; Q(λ) = SSW + Σ w_i (m_i − μ(λ))²; σ²(λ) = Q(λ) / (N − 1).
- **Restricted likelihood.** Profiled over μ and σ², the restricted log-likelihood is ℓ(λ) = −½ [ (N − 1) (ln 2π + ln σ²(λ) + 1) + Σ ln(1 + n_i λ) + ln Σ w_i(λ) ]. It is a function of the single number λ; τ² = λ σ²(λ).
- **Maximisation.** (1) Compute ℓ(0). (2) Compute ℓ at the 121 grid points λ = 10^x, x = −10.0, −9.9, …, 2.0, and take the grid point x* with the largest value (the smallest x on a tie). (3) Maximise ℓ(10^x) over x in [x* − 0.1, x* + 0.1], cut to [−10, 2], by bounded scalar minimisation of −ℓ (`scipy.optimize.minimize_scalar`, method `bounded`, `xatol` 10^−10, at most 500 iterations); keep the grid point if its value is larger than the result. (4) Compare with the boundary: the estimate is λ = 0 unless the value found exceeds ℓ(0) by more than 10^−8 × max(1, |ℓ(0)|). If the estimate is the upper end λ = 100, this is reported.
- **Estimate and test.** With the estimated λ: the estimate of μ is μ(λ), its standard error is sqrt(σ²(λ) / Σ w_i(λ)) (the generalised-least-squares values in closed form), z is their ratio, and p is the two-sided value from the standard normal distribution; level 0.05. Reported: the estimate of μ, its standard error, z, p, τ², σ², ℓ at the estimate and at λ = 0, N and K.
- **At τ² = 0** the test is the ordinary one-sample z-test on the rows: μ is the mean of all d and its standard error is their sample standard deviation divided by √N.
- **When the test is available.** It is available when N ≥ 2 and the estimate of μ and its standard error are finite and the standard error is positive. If all d are identical, Q is 0 and the test is "not available: all differences identical". If every cluster has exactly one row, ℓ does not depend on λ beyond rounding, the value found cannot exceed ℓ(0) by more than the tolerance of step (4), the estimate is λ = 0, and the test is the one-sample z-test; this is available and reported as such. In no case is another model, link, estimator or test substituted.
- **Software.** `numpy` 2.5.5 and `scipy` 1.18.1, the versions pinned in `uv.lock` at the tagged commit. Sums are taken in double precision.
- **Where it is run.** For each of the interval tests of section 2: H2a on gold and on extracted graphs, H2b against each citation-based strategy, H2c on LongMemEval-S, H1a in each model setting, H1b in setting (b); and for H1a also on the 7 conversations without conv-30. It is also reported for H1b in setting (a), descriptively: no direction is predicted there, so there is no verdict and no statement of agreement or disagreement. Not for LoCoMo in H2c, which has no test.
- **What the two analyses estimate.** The bootstrap estimates a ratio of sums, that is the micro mean over rows. The model's μ is a precision-weighted mean of the cluster means: with τ² > 0 small clusters get more weight than in the micro mean. For clusters of unequal size the two point estimates can differ; with τ² = 0 they coincide.
- **Approximations.** The rows are not Gaussian: d takes the values −1, 0 and 1 for indicator differences and lies between −1 and 1 for token-F1, and the test treats its z as normal. Rows of one cluster are also not independent beyond the cluster effect (instances of one sequence or one read point, questions of one session), which the model ignores; its standard error can therefore be too small, most clearly for H2a, where one family contributes thousands of instances. The z value is referred to the standard normal distribution although there are only 8, 15 or 277 clusters, and the uncertainty of the estimate of τ² is ignored; a t reference with about K − 1 degrees of freedom would be the conventional choice. At τ² = 0 the test is a z-test over the rows as if they were independent: for H2a on gold graphs the development value z = −109.1 comes from 5 families. These are reasons why the test decides nothing.
- **Disagreement.** The verdict of the interval rule (for H1a with its co-requirement) always stands. The test "agrees" with a verdict of supported when p < 0.05 and the estimate of μ is on the predicted side; with a verdict of contradicted when p < 0.05 and the estimate is on the other side; with a verdict of not supported when p ≥ 0.05. Every other combination is a disagreement and is stated where the hypothesis is reported: supported with p ≥ 0.05 or with the estimate on the other side; contradicted with p ≥ 0.05 or with the estimate on the predicted side; not supported with p < 0.05 in either direction. A test that is not available is stated as such and is not a disagreement.

Development values of this procedure (development families and histories only; bootstrap with 10,000 resamples and seed 20261129 over the clusters; script and output in `runs/T033/artifacts/mixed-model-20261201/`):

| Analysis (development run) | Rows; clusters | Bootstrap: ratio of sums [95%] | Estimate of μ | Standard error | τ² | z |
| --- | --- | --- | --- | --- | --- | --- |
| H2a, gold graphs (E003) | 66,140; 5 | −0.1526 [−0.1538, −0.1513] | −0.1526 | 0.00140 | 0 | −109.1 |
| H2a, extracted graphs (E008) | 44,959; 5 | −0.1258 [−0.1296, −0.1204] | −0.1253 | 0.00284 | 0.000028 | −44.1 |
| H2b, against `used_claims` (E008) | 1,360; 5 | −0.5096 [−0.5579, −0.4747] | −0.5093 | 0.0248 | 0.00215 | −20.6 |
| H2b, against `used_claims_patterns` (E008) | 1,360; 5 | −0.2949 [−0.3273, −0.2693] | −0.2948 | 0.0171 | 0.00071 | −17.2 |
| H1b, setting (b) (T037) | 262; 5 | +0.0992 [+0.0545, +0.1423] | +0.0992 | 0.0263 | 0 | 3.77 |
| H1b, setting (a) (T037) | 262; 5 | +0.0153 [+0.0037, +0.0277] | +0.0153 | 0.0248 | 0 | 0.62 |
| H2c, LongMemEval-S (E009), share | 15,525; 98 | 0.9954 [0.9938, 0.9967] | 0.9950 (μ + 0.5) | 0.00090 | 0.000048 | 551.9 |

For H2a on gold graphs the procedure reproduces the optimum that an independent check of the earlier draft had found (τ² at 0, standard error 0.00140, ℓ = −26206.39). In the row of H1b in setting (a) the two analyses point different ways on 5 clusters: the family-level interval excludes 0 and the test has p = 0.54. H1b predicts no direction for that setting, so there is no verdict and this is not a disagreement in the sense defined above; the row is descriptive. H1a has no row: its development data are 2 conversations.

### Analysis of H2a and H2b

- **Sequences.** All 525 held-out sequences, pooled over the revision densities 1, 3, 10 and 30, on the per-turn schedule. Results per density are reported as strata.
- **Instance.** One (read point, view) pair. The reference is the re-query of the strategy's own stored view at the read point. An instance is *fresh* when the reference shows neither answer nor citation staleness, and *over-marked* when it is fresh and the strategy decided that the view is stale. On extracted graphs only views whose gold binding has an extracted counterpart enter H2a, each extracted view once.
- **The same fresh instances.** The H2a contrast is computed over the instances that are fresh for both strategies (the intersection). In development the two sets were identical; if they differ on held-out data, the sizes of both sets and of the intersection are reported.
- **Estimator.** A ratio of sums: for H2a, over-marked instances of the first strategy minus those of the second, divided by the fresh instances; for H2b, missed instances of the first minus those of the second, divided by the instances that are stale according to the event log (the same for all strategies; a view without an extracted counterpart is a miss). The bootstrap resamples scenario families and recomputes the ratio from the families' sums. Answer and citation staleness are also reported separately.
- **Soundness check before any number is read.** The six strategies that cannot miss by construction (rebuild at every turn, predicate level, claim pattern without and with local filters, re-query, `push_confirm`) must show no miss against re-query. A miss is a bug; it is explained and reported before the hypothesis results.

### Measurement of H2c

- **Input.** The change sets the frozen writer produced for each held-out history in E018 (LoCoMo) and E019 (LongMemEval-S), replayed version by version. No model is called.
- **Views.** The six template families of `configs/views/default.yaml` as frozen: instantiation threshold 1 and `state_speaker: null` (any speaker; the value `user` of section 7 applies to the controlled sequences only). A view is created when its query first has a result; creating a view is not an event. In LongMemEval-S the task families (constraints, pending, choice) are bound to (user, assistant). LoCoMo has two peers, so its task families are measured in both speaker orientations and its entity families (list, current, count) once.
- **Event.** One (message, view) pair at which the view is stale: after every message, every resident view that the claim-pattern strategy without local filters marks is re-queried and compared with its state one version earlier (fingerprints of answers, witnesses and evidence). On LoCoMo every view is re-queried at every version. A stale view is repaired at once, so each event is counted once. An event is typed C1 to C6 by the decision list of section 1 and is answer-stale or citation-stale.
- **Count views mirror list views.** With threshold 1 each (entity, predicate) pair has a list view and a count view, and a new member is a new match (C2) for the list and a count change (C4) for the count. Each is its own event, so C2 and C4 events of one message largely coincide. This is a property of the configuration. The share over all six families decides H2c; the share without the count family is reported next to it (decision (16)).
- **Estimator.** The pooled share: answer-stale events of types C2, C3 and C4 divided by all answer-stale events of the benchmark. The interval resamples histories with replacement and recomputes the pooled share (10,000 resamples; the development measurement used 2,000).
- **Differences from the development measurement (E009).** Development measured all 98 LongMemEval-S development histories; the test of H2c on LongMemEval-S uses exactly the 277 held-out histories of the three main-text strata. If E019 ingests histories of other strata, their share is reported separately and is never pooled into the tested share. The development LoCoMo number most quoted (95.4%) was measured after a correction of the extracted graphs made by LLM agents (two independent passes, adjudicated; human review pending); without the correction it was 99.0%. The held-out LoCoMo graphs are not corrected, so the comparable development number is 99.0%.
- **Overlapping histories.** LongMemEval-S histories share sessions, so events of different histories are not independent and the interval by instance can be too narrow. As a sensitivity analysis, histories that share at least one session ID are joined into one cluster (transitively) and the bootstrap resamples these clusters. If this joins most histories into one cluster, the paper says so and labels the interval by instance as a lower bound on the uncertainty.

### Sizes of the controlled sequences: power re-estimation

The design of the controlled sequences fixed its sizes from assumed variances and required that they be re-estimated on the development families before this preregistration (`docs/research/change-sequences.md`, section 12.2). This was done on 1 December 2026 from existing development runs, with no new model call. The numbers below describe development data that was already known (section 9); they add no information about held-out data.

Method. Inference is at the level of scenario families, with K = 15 held-out families. For a paired difference the smallest difference detectable by a two-sided paired t-test over families at level 0.05 with power 0.80 is (2.145 + 0.868) × s / √15, where s is the standard deviation of the per-family difference. s was estimated over the 5 development families (4 degrees of freedom); the "conservative" column replaces s by its one-sided 95% upper confidence bound, s × 2.372. Intraclass correlations are one-way analysis-of-variance estimates with the family as cluster. Runs: E003 `E003-20261129T193415Z-0946` (gold graphs, per-turn schedule), E008 `E008-20261129T213002Z-171d` (extracted graphs, per-turn schedule), and the score runs of GRACE and hybrid retrieval of T037 and E022 on the development sequences (262 scored reads, 52.4 per family).

| Quantity | Design assumption | Estimate on the 5 development families | Smallest detectable difference, K = 15 (estimate; conservative) | Development difference |
| --- | --- | --- | --- | --- |
| H2a, over-marking, claim pattern minus predicate level, gold graphs | none | s = 0.0016 | 0.001; 0.003 | −0.153 |
| H2a, the same on extracted graphs | none | s = 0.0069 | 0.005; 0.013 | −0.126 |
| H2b, end-to-end miss rate, claim pattern minus `used_claims` | s = 0.10 | s = 0.055 | 0.043; 0.102 | −0.510 |
| H2b, claim pattern minus `used_claims_patterns` | s = 0.10 | s = 0.038 | 0.030; 0.071 | −0.295 |
| H1b, set-match accuracy, GRACE minus hybrid retrieval, setting (b) | between-family s = 0.03; discordance 0.15 | Discordance 0.19. The between-family variance of the difference (0.0031) is below its sampling variance at 52 reads per family (0.0034), so the between-family s is not distinguishable from 0; without the sampling correction s = 0.056 | 0.011 to 0.045; 0.104 | +0.099 (T037), +0.088 (E022) |
| H1b, the same in setting (a) | as above | Discordance 0.16; s not distinguishable from 0; without the correction 0.016 (T037) and 0.035 (E022) | 0.010 to 0.029 | +0.015 (T037), +0.019 (E022) |
| Intraclass correlation of the end-to-end miss indicator within a family | 0.05 | All stale instances: 0.024 (claim pattern), 0.020 and 0.015 (citation-based). By change type, claim pattern, 16 to 140 instances per family: C1 0.10, C2 0.05, C3 0.11, C4 −0.02, C5 0.12, C6 0.04 | | |

Caveats.

- The 5 development families come from 2 domain groups (travel and lodging). Families of one group share predicates and vocabulary, so the standard deviations above may understate the spread over the 15 held-out families, which come from 6 other groups.
- For H1b, the per-family differences come from one sequence per family (about 52 scored reads), so sequence-to-sequence variation and family-to-family variation cannot be separated.
- The detectable differences come from a paired t-test formula, while the decision rule is a percentile bootstrap interval over 15 clusters. The two need not agree, and the bootstrap can be too narrow with 15 clusters. The figures are a guide to sizes, not a statement about the power of the decision rule.

Resulting sizes.

- The sizes of the design are kept: 15 held-out families, 525 sequences. Nothing shrinks.
- H2a and H2b: the development differences are at least 4 times the conservative detectable difference. More sequences are not needed.
- H1b: with the estimated variance the design detects a difference of 0.01 to 0.05 in setting (b). Under the conservative reading (no sampling correction and the upper bound of s) the detectable difference is 0.104, about the size of the development difference. In that reading the between-family term dominates: with unlimited questions per family the value would still be 0.103. Precision could only be raised by more held-out families, and the generator has 20 families in total, 15 of them held out. The size is therefore not changed, and H1b, which is secondary, may be underpowered if families differ as much as the conservative reading allows.
- Miss rates per change type are descriptive strata. The design aimed at a 95% half-width of about 0.063 at 80 instances per family and an intraclass correlation of 0.05. With the larger correlations estimated for C1, C3 and C5 (up to 0.12) the half-width is up to 0.092, and it is again bounded by the number of families, not by the number of sequences. These strata are reported with their intervals and carry no test.

## 8. Formal experiments

These experiments run after the tag exists. Their configs are created after the tag from the frozen files only; each records the code commit, resolved config, data checksums, split, seed, command and compute resources of every run.

| ID | Experiment | Data | Systems | Reports | Hypotheses |
| --- | --- | --- | --- | --- | --- |
| E016 | Controlled sequences | Held-out scenario families; gold and extracted graphs | The eight staleness strategies; GRACE; hybrid retrieval; full history with prefix caching; query-time resolution; template variant. Starts on the agent audit of the rendered text, pending human review; results carry that mark until the human review exists (section 6) | Miss and over-marking rates; end-to-end miss rate and its split; rebuild tokens; set-match accuracy; total cost over revision density and reads per history, with the regions where GRACE does not win | H2a, H2b, H1b |
| E017 | MultiWOZ | The 1,000 test dialogues, read turn by turn; predictions scored against 2.4, 2.2 and 2.1 | GRACE; the arms of the attribution-guard ablation; ReacTOD; deterministic overwrite; the rule that never writes system values; direct state output | Paired correctness; retention of original constraints; stale-value use; joint goal accuracy and slot F1; over-marking on per-turn reads | None |
| E018 | LoCoMo | The 8 held-out conversations, categories 1 to 4 (1,232 questions); also without the audited questions; category 5 separately; streaming read points | GRACE; all baselines of section 4; the channel ablation | Token-F1 and blind-judge accuracy; evidence recall; view hit rate; cumulative tokens over reads; under streaming, answer consistency, over-marking and rebuild tokens; the natural distribution of staleness on the extracted graphs | H1a, H2c |
| E019 | LongMemEval-S | Held-out histories of the knowledge-update, temporal-reasoning and multi-session strata (277) | GRACE; the baselines of section 4; full history answered by each of the two long-context models of section 3 | Official per-type judged accuracy and blind-judge accuracy; session-level and turn-level evidence recall; the knowledge-update stratum descriptively; the natural distribution of staleness on the extracted graphs | H2c |
| E020 | Optional benchmarks and systems | HaluMem-Medium; MemoryAgentBench LongMemEval(S\*) and FactConsolidation at 6K and 32K | GRACE; Graphiti (`configs/engines/graphiti.yaml`, `graphiti-native.yaml`); Mem0g, which has no frozen config and is run only if its config is added and recorded as an addition | Operation-level correctness of extraction and updates; question accuracy; cumulative tokens over reads | None; supporting evidence |
| E021 | Robustness checks | Subsets of the main-text benchmarks, fixed in the experiment's config before it runs | A contemporary small model; a long-context answering model; temperature 0.7; reranking switched on for every method | The primary metrics of E016 to E018 and their paired differences under each variation | None; the claimed scope is restricted if the conclusions hold only in the main settings |

E020 and E021 are not confirmatory. E020 runs as capacity allows. An experiment that is not run is reported as not run.

## 9. Disclosures

Three points are disclosed here and in the paper (decision D012).

1. **No primary model setting was named before the held-out runs.** The two settings of section 3 are run with identical analyses. Which setting the paper shows as its main table is chosen after the formal results are seen. The session that prepared the lock advised naming a primary setting beforehand, as plan section 6.9 asks; the project lead decided to name none.
2. **The hypotheses were written after the development results and before any held-out run.** The original hypotheses of the plan (section 4.2, kept unchanged in the plan as the record) were narrowed on 1 December 2026 according to rules written before the experiments. The hypotheses of section 2 are the result. They are confirmatory with respect to held-out data only.
3. **No non-inferiority margin is set.** The paper claims no equivalence with any baseline; it reports paired differences with intervals.

Development results that were known when the hypotheses were written (development data only, one seed, 95% bootstrap intervals; plan section 4.4):

- H2a: on gold graphs claim-pattern decisions over-marked 0.75% of fresh views per turn against 16.0% at predicate level, a difference of -15.3 points. The interval the plan quotes for it, [-17.2, -13.5], resamples the 25 sequences; resampling the 5 families, the unit of the formal analysis, gives [-15.4, -15.1]. On extracted graphs 0.66% against 13.2%.
- H2b: on extracted graphs the end-to-end miss rate of claim-pattern decisions was 51.0 and 29.5 points below the two citation-based strategies. Up to 32.0% of the changes in the event log never reached the answering LLM under any sound strategy, all lost in extraction.
- H2c: the three kinds of change were 99.5% [99.4, 99.7] of answer staleness on LongMemEval-S (98 histories). On LoCoMo (2 histories, no interval) they were 99.0% on the writer's graphs as extracted and 95.4% after a correction of the extraction made by LLM agents (human review pending). The plan quotes the 95.4%; the held-out measurement has no correction and compares with the 99.0%.
- H1a: 33.3 against 16.3 token-F1 on the two LoCoMo development conversations; on MultiWOZ the slot table was ahead.
- H1b: GRACE minus hybrid retrieval on the development sequences (5 sequences, 262 scored reads) was +0.099 [+0.046, +0.149] with Qwen3-8B planning and answering and +0.015 [-0.034, +0.065] with Qwen3-32B. These intervals, quoted in the plan, are bootstraps over reads. Resampling the 5 families, as the formal analysis does, gives [+0.054, +0.142] and [+0.004, +0.028]: with Qwen3-32B the family-level interval excludes zero although the read-level interval does not. Five clusters are too few to rely on, and H1b predicts no direction for that setting.
- Comparisons without a hypothesis: GRACE minus hybrid retrieval on LoCoMo at 1,024 tokens was -0.011 [-0.034, +0.012] in setting (a) and -0.008 [-0.028, +0.013] in setting (b); on LongMemEval-S judge accuracy +0.045 [-0.045, +0.134] and -0.030 [-0.104, +0.045]. Removing the graph channel changed LoCoMo F1 by -0.002 [-0.014, +0.009]. The attribution guard showed no end-to-end effect. LLM rendering was 0.016 to 0.018 below template serialisation.

**Audit of the development sequences.** The rendered text of the development sequences was checked against the event log by two independent LLM-agent annotators and a third adjudicating agent; no human label exists yet. Result after adjudication: 8 of 750 audited messages (1.1%; bootstrap over audit windows, 95% interval 0.4% to 1.7%) do not agree with their events; per family 0 to 2.0%; no family reaches the flagging rule (above 5%, or the same mismatch three times). Five of the eight are one defect: a past residence or home airport with a short interval is rendered as a stay ("was in", "was at"), so the text no longer says that the person lived there. The project lead decided on 1 December 2026 (Log of D012) not to change the generator: it and its resources stay as frozen. The held-out sequences are therefore expected to carry the same defect at a similar rate. A message with this defect states a change that no system can extract from the text, so it counts against every system and every strategy equally; it raises the end-to-end miss rates of H2b for all strategies and can lower accuracy for all systems in H1b. The audit of the held-out sequences (section 6) measures the rate.

Development evidence on natural dialogue is thin: one seed, two LoCoMo histories, 67 LongMemEval-S reads in the main-text strata, and a blind judge that is not calibrated. The held-out results replace these numbers.

## 10. What was known about the held-out data before the tag

No system output, model call or score exists for any held-out or test item. The following model-free facts were computed from held-out files during development and are disclosed:

- **Counts and structural facts.** When the data was bound (task T002), the adapter code read every source file in full, held-out part included, and recorded: the record counts of every held-out split (histories, messages, questions, question types); the exclusion counts of section 6 (LoCoMo category 5, image fields and unresolvable evidence; empty turns in LongMemEval-S); the 13 LongMemEval-S histories that repeat a session ID (6 held-out) and that no repeated session is an answer session; that haystack dates are not chronological in 211 of the 500 histories (3,167 adjacent inversions) and that 1,475 sessions are dated after their question date; that none of the 12 empty turns carries the `has_answer` flag; and the per-benchmark manifests. The list of an external audit of LoCoMo was mapped onto question IDs, which places 40 of its evidence-error entries in held-out conversations. No question, answer or message text of a held-out item was used to design a prompt, a rule or a threshold.
- **LoCoMo read points.** The evidence annotations and session boundaries of the 8 held-out conversations were read to compute the streaming read points and to apply the promotion criteria that had been fixed on the development conversations (share of questions asked before the final session 0.968; median 29.5 read points per history; median 579 tokens between adjacent read points). No question was answered.
- **MultiWOZ offer turns.** The dialogue-act and state annotations of the test dialogues were counted to size the offer-turn analysis: 1,149 test turns accept or reject a system offer (1,104 and 45), and the 2.2 and 2.4 annotations were compared on 932 system-offered values. No prediction was made.
- **Stored files with held-out content.** The two annotation runs above left files in run directories that contain rows about held-out items. These directories are ordinary files of the project store: they can be read without the tag guard.
  - `runs/T007/artifacts/read-points-all-20261125T005549Z/read_tasks.streaming.jsonl`: 3,007 read-task rows over all 10 LoCoMo conversations, each with a `question` field; and `read_points.jsonl` in the same directory: 1,540 rows, one per question of categories 1 to 4, with the evidence IDs of the held-out questions among them.
  - `runs/T006/artifacts/census/T006-20261125T010134Z-8d26/turns.jsonl` and `runs/T006/artifacts/census/T006-20261125T010248Z-25f5/turns.jsonl`: 4,074 per-turn records each, about turns of MultiWOZ test dialogues (dialogue ID, turn index, offer and state annotations; no utterance text field).
  - For this protocol only the field names and row counts of these files were looked at, not their values. It is not known whether any session or person read the held-out rows of these files between 25 November 2026, when they were written, and 1 December 2026; there is no access log, and no evidence either way.
  - On 1 December 2026 the read permission of the four files was removed (file mode 664 to 220), with the project lead's approval (decision (19) in the Log of D012). It is restored only after the tag exists. No test and no command of the repository needs these files; the streaming read points used by the formal runs are the committed list `configs/benchmarks/read-points/locomo.yaml`.
- **Controlled sequences.** No held-out sequence has been generated. The generation config and its seed are committed (section 6).
- **One incident with a prompt.** A draft of the prompt `maintain-vocabulary` (the vocabulary-maintenance call, which is switched off in the main configuration) used in its examples the first names of the two speakers of LoCoMo conv-42, a held-out conversation, with pet and age facts close to facts of that conversation, and the name of a speaker of a development conversation. This was found in review before the lock. The examples were replaced by invented names and facts, and the fix was verified by a case-insensitive search for the new names and facts over every benchmark file under the data directory, held-out files included, and over the scenario families, with no match. The frozen prompt is the corrected one. The search itself read held-out files, for exact strings only.
- **Names-only check of the examples in the frozen prompts** (approved by the project lead and run on 1 December 2026). This is one more contact with held-out files before the tag.
  - *Method.* The 14 person names that occur in the examples of the frozen prompts were collected by hand (no pet or other proper name of a person occurs). Each name was searched, case-insensitively and as a whole word, in the dialogue of every history of every benchmark under the data directory, by a plain search over the files; the loader of held-out splits was not used. "Dialogue" means the message texts and speaker names; for LoCoMo it means every string of the `conversation` object of the source file, which also holds the image captions and image search queries of the turns and the session dates. Question, answer, evidence, summary, persona and memory-point fields were not searched. Only counts were kept: per name, benchmark and split, the number of histories that contain the name. In this first run no matching text and no history ID was printed, stored or read. A second run on the same day repeated the search for the one flagged pair on the LoCoMo held-out conversations and printed and stored one conversation ID (`flagged_id.json` next to the counts), again without any text. For the pairs of names that share one prompt example, the number of histories that contain both names was counted in the same way.
  - *Result.* Histories containing the name; in parentheses the number that contain it with the capitalisation of the prompt. No name occurs in any MultiWOZ dialogue (1,000 development, 1,000 held-out) or in the 4 development users of HaluMem-Medium. MemoryAgentBench contexts belong to both splits.

  | Name | Prompts | LoCoMo dev (2) | LoCoMo held-out (8) | LongMemEval-S dev (98) | LongMemEval-S held-out (402) | HaluMem-Medium held-out (16) | MemoryAgentBench contexts (9) |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | Ana | `extract-claims`, `tag-dialogue-acts` | 0 | 1 (0) | 13 (6) | 54 (26) | 0 | 2 (1) |
  | Tom | `extract-claims` | 2 (1) | 0 | 57 (54) | 194 (184) | 0 | 7 (7) |
  | Sam | `extract-claims` | 1 (1) | 0 | 35 (31) | 119 (108) | 1 (1) | 4 (4) |
  | Mia | `extract-claims` | 0 | 0 | 12 (9) | 59 (38) | 0 | 5 (2) |
  | Mel | `extract-claims` | 1 (1) | 0 | 4 (4) | 10 (10) | 0 | 0 |
  | Melanie | `extract-claims`, `render-view`, `rewrite-view` | 1 (1) | 0 | 3 (3) | 6 (6) | 0 | 0 |
  | Jon | `extract-claims` | 0 | 1 (1) | 10 (10) | 81 (79) | 0 | 2 (2) |
  | Gina | `extract-claims` | 0 | 1 (1) | 1 (1) | 8 (6) | 0 | 0 |
  | Lea | `extract-claims` | 0 | 0 | 1 (1) | 2 (2) | 0 | 0 |
  | Ben | `plan-query` | 0 | 0 | 31 (31) | 150 (144) | 0 | 7 (7) |
  | Lia, Oswin, Tamsin, Lina | `extract-claims`; `maintain-vocabulary`; `plan-query` | 0 | 0 | 0 | 0 | 0 | 0 |

  - *Two names of one example in the same history.* Jon and Gina, the two speakers of the second example of the writer prompt `extract-claims`: 1 LoCoMo held-out conversation and 1 LongMemEval-S held-out history. Gina and Ana (same example): 3 LongMemEval-S held-out histories. Jon and Ana (same example): 10 LongMemEval-S held-out and 2 development histories, 1 MemoryAgentBench context. Sam and Mia (one rule of `extract-claims`): 12 LongMemEval-S held-out and 8 development histories, 3 MemoryAgentBench contexts. Mel and Melanie: the LoCoMo development conversation from which the plan takes its running example. Sam and Lia, Lina and Ben: none.
  - *Reading.* Common first names occur by chance in LongMemEval-S, whose histories have about 115K tokens: the pair counts there are close to what independent occurrence gives (for Jon and Ana 81 × 54 / 402 ≈ 11 against 10 observed; for Sam and Mia 18 against 12; for Jon and Gina 1.6 against 1; for Gina and Ana 1.1 against 3). The LoCoMo case is different in kind: Jon and Gina each occur in exactly one of the 8 held-out conversations, and it is the same one. This is flagged as a possible collision between the writer prompt's example and a held-out conversation. What the names are in that conversation (speakers or people mentioned) and whether any fact of the example resembles its content was not looked at, because that needs held-out text. The example's other content (a first half marathon, a sister, running since college) was written as invented and was not compared with the conversation. Where the names of the example came from is not known: the example entered the prompt in commit `ad6b12f` (task T022, 26 November 2026), written by an LLM agent, and the task log does not say how the names were chosen. LoCoMo is a public dataset, so the names may come from the authoring model's knowledge of it. The incident with the prompt `maintain-vocabulary` above had the same pattern. (Disclosure as decided in decision (20) of the Log of D012.)
  - *Decision.* The conversation is conv-30 (its ID was obtained by the same names-only search; its content was not read). The project lead decided on 1 December 2026 (decision (14) in the Log of D012, confirmed by decision (20)) not to change the prompt: the writer prompt stays as frozen, and the collision is disclosed here. Because the writer could treat the two names of its example differently in a conversation that contains them, every LoCoMo held-out result that enters a registered analysis is reported twice: on all 8 held-out conversations, which is the registered version and the one that decides, and on the 7 conversations without conv-30 (1,151 questions of categories 1 to 4; 1,144 questions with a read point), as a sensitivity analysis fixed now. This covers H1a (interval, the all-conversations condition read as all 7, and the mixed-model test), the LoCoMo share of H2c, and every LoCoMo comparison without a hypothesis. A difference between the two versions is reported and discussed; it does not change which version decides.

## 11. Not covered by the lock, and deviations

Not frozen by D012, and recorded as additions when they are fixed:

- the scorers of the optional benchmarks (HaluMem-Medium, MemoryAgentBench), fixed before E020;
- the models of the robustness checks (those of decision D006);
- the binding of the generated controlled sequences in `configs/benchmarks/change-seq.yaml` (section 6), a planned addition;
- the experiment configs of E016 to E021, which may only combine frozen files and the settings stated in this protocol;
- a config for Mem0g, if it is run (E020);
- the implementation of the mixed-model test of section 7 in the project code, which must follow that specification without change and reproduce the development values of its table to every printed digit, and the other reporting code of section 7. The registered implementation of a paired analysis must fail when a read or an instance of one system has no counterpart in the other; it must not drop the unpaired row.

**Code.** The tagged commit is the registered implementation. Configs, prompts, schemas and resources are hashed file by file (section 13); code is not, with one exception (`src/grace/context/api.py`, which D012 names). Code is fixed by the tag instead:

- Any change under `src/grace/` after the tag that can affect a result is a deviation and is recorded like a change to a frozen file, with the commit, date and reason, in the log of the experiment it affects and in the paper.
- Every formal run records the full commit of its code (`code_sha` in `run.json`). The paper publishes, for each formal run, that commit and its difference to the tagged commit.
- Result-determining code that no hashed file covers includes: the scorer implementations (`src/grace/eval/analysis/metrics/`) and judges (`src/grace/eval/analysis/judging/`); the staleness strategies and their matching (`src/grace/context/views/staleness/`); the change-type classifier and the staleness measurement (`src/grace/eval/datasets/changeseq/invalidation.py`, `src/grace/eval/runner/probes/`); the generator of the controlled sequences (`src/grace/eval/datasets/changeseq/`); the engines and baselines (`src/grace/context/`, `src/grace/eval/engines/`), among them the MultiWOZ baselines of E017, which have no engine config (`src/grace/eval/engines/baselines/multiwoz.py`, `multiwoz_reactod.py`); and defaults that live in code, such as the exclusive slots of the slot table (`DEFAULT_EXCLUSIVE` in `src/grace/context/memory/graph/slots.py`) and the defaults of the writer config (`unknown_predicates: local`, vocabulary maintenance off, in `src/grace/context/pipeline/update/updater.py`).
- Code that only adds what this protocol leaves open (the experiment configs and drivers of E016 to E021, the reporting code of the analyses of section 7) is an addition, recorded with the run that uses it.

Nothing is tuned after the lock. A change to a frozen file after the tag is a deviation, not a revision. It is recorded with the file's new SHA-256, date and reason in `docs/research/preregistration/deviations.yaml` and in the log of the experiment it affects, and it is disclosed in the paper. The manifest of section 13 is never rewritten.

**The research plan and the contracts document are not in the list of frozen files.** D012 names `docs/research/plan.md` (hypotheses) and `docs/research/contracts.md` (metrics and statistics) among the frozen items. Both are working documents with many other sections, so the project lead decided on 1 December 2026 (recorded in the Log of D012) that this protocol carries the registered text instead: the hypotheses quoted in section 2 and the metric, aggregation and analysis rules of section 7 are what is registered, and the two documents may be edited later. If a later edit of either document contradicts this protocol, the protocol holds and the edit is a deviation.

## 12. Known stale comments in frozen files

Frozen files are not edited, not even their comments. The comments below were written during development and no longer describe the state at the lock. The values next to them are frozen as they stand, and this protocol and D012 take precedence over the comments.

| File | Comment | What holds |
| --- | --- | --- |
| `configs/engines/grace.yaml` | "the planner, view rendering and answering stay on the run's model (Qwen3-8B)" | True for model setting (b). In setting (a) the run's model is Qwen3-32B |
| `configs/retrieval/default.yaml` | "every value below is a placeholder until it is frozen on development data" | The values are frozen as written |
| `configs/assembly/default.yaml` | "UNFROZEN PLACEHOLDERS ... to be fixed on development data before D012" | `support_threshold: 0.5`, `support_stem: 5` and `min_budget: 16` are frozen as written |
| `configs/views/default.yaml` | "PROVISIONAL: to be frozen on development data" | `instantiation_threshold: 1` is frozen. `state_speaker: null` is the frozen default; E016 sets `user` in its own config (section 7) |
| `configs/engines/slot-table.yaml` | "The slot inventory below is a PILOT PLACEHOLDER"; "a coarse pilot list" | The 13 slots and 8 functions are frozen as written |
| `configs/engines/rrf.yaml`, `configs/engines/mem0.yaml` | "`top_k` is a placeholder"; the query instruction is "a placeholder until frozen"; "All are placeholders until fixed on development data" | The values are frozen as written |
| `configs/engines/summary-rewrite.yaml`, `configs/engines/summary-reuse.yaml` | "Window and block sizes are placeholders" | `recent_k: 8`, `block_size: 8`, `max_summary_tokens: 512` are frozen as written |
| `configs/common/budgets.yaml` | "Values marked pending ... until then they are null"; "Pending E001 and the go/no-go of plan 9 phase 1" | `write.per_history_tokens: null` is the frozen value: no writer budget cap |
| `configs/common/writer.yaml`, `configs/common/planner.yaml` | "Development settings; the values are frozen at the configuration lock" | The lock has happened; the values are frozen |
| `configs/common/scorers.yaml` | HaluMem-Medium and MemoryAgentBench: "pending: register ... before E001 uses it" | Not registered at the lock; registered before E020 as an addition (section 11) |
| `configs/benchmarks/change-seq.yaml` | "Fill in when the data is bound" | Unbound at the lock; bound after generation as a planned addition (section 6) |

Other project documents that differ from this protocol are superseded by it for the formal evaluation: the plan's benchmark table names the "official per-type GPT-4o judge" for LongMemEval-S, and the judge used is `gpt-4.1-mini` (section 5); the plan's model table mentions a "preregistered stratified subset" for the writer-scale comparison, and no such subset is registered; the plan's section 6.9 says that "the main analysis uses question-level paired tests with history as a random effect", and here the bootstrap interval decides and that test is reported next to it (decisions (6) and (16) in the Log of D012).

## 13. Frozen files

The appendix lists every frozen file with its SHA-256: the files named in the decision table of D012 except the two documents of section 11 (group `d012`), the prompts, schemas, model pins, templates, vocabulary and config variants those files pin (group `pinned`), the scenario families, generator grammar, split and held-out generation config of the controlled sequences (group `split`), and the configs of the development experiments whose procedure this protocol tells the formal experiments to repeat (group `procedure`: E003, E008, E009, E022, T037; they fix procedures and populations, and the formal experiments do not reuse their inputs or run directories). Hashes are those at commit `ab710a99414cdfe30ae078323304b480e434a4aa`, except for `configs/changeseq/held-out.yaml`, which did not exist at the lock and is hashed at the commit that added it, `43431ea5e76755c59d8598d0b38d7b8a13fdcb17`. The same list is in `docs/research/preregistration/manifest.json`.

- Regenerate the manifest: `uv run python -m grace.cli.preregistration manifest --rev ab710a99414cdfe30ae078323304b480e434a4aa --added-rev 43431ea5e76755c59d8598d0b38d7b8a13fdcb17`.
- Check a working tree, a commit or the tag against it: `uv run python -m grace.cli.preregistration check` or `check --rev preregistration`. The check fails when a frozen file differs, is missing, or when an unrecorded file appears under a frozen directory. Once the tag exists it also fails when this protocol or the manifest differs byte for byte from the tagged version. It runs with the test suite.
- The loader of held-out splits and the generator of held-out sequences accept the tag only if it points at a commit that contains this file and that the running checkout descends from.

The SHA-256 of this protocol file and of the manifest are written into the message of the `preregistration` tag and into the OSF registration.

## Appendix: SHA-256 of every frozen file

| File | Group | SHA-256 |
| --- | --- | --- |
| `configs/assembly/default.yaml` | d012 | `74bd7f7cc44320d3a077577977ce3321f2d416226d0cd20c96788402671b0403` |
| `configs/assembly/no-state-citations.yaml` | pinned | `daa76bcba61154643832855e427751fa47a381400d6a7362c64d0dd16eaf1252` |
| `configs/assembly/no-state-no-verification.yaml` | pinned | `cff69152af53f4600f7200a5c443f32c23d8f7c665084f3519be5105cb8a5131` |
| `configs/assembly/no-state.yaml` | pinned | `eadf6e44ed28006a77ed17b6452e6d410fddba793f00742a33e552622e35a8ac` |
| `configs/assembly/no-verification.yaml` | pinned | `c7fce58f20306ca93fe5b1a33a0bf51eaf44cdcf54a37d5a8aee23f6265d96b8` |
| `configs/assembly/truncate.yaml` | pinned | `68e2a0ba9671759c4a8f915bd5d93c72d4904b6bbe8e2ae326d219daae78f8b5` |
| `configs/benchmarks/change-seq.yaml` | d012 | `c9f1fc0c9ae8af9569f140c6428243677ea7ede302ee80c22cb4b3e6e3a68fb3` |
| `configs/benchmarks/halumem-medium.yaml` | d012 | `59ed2e72e8254de45e0dfebb793fe8f0ab8a0ffe99792a152f9b8b65bed6881f` |
| `configs/benchmarks/locomo.yaml` | d012 | `2d4874f2c1d5f00e0654a8576244f15e24c06e75a92580c4f5a6eba44aa479e8` |
| `configs/benchmarks/longmemeval-s.yaml` | d012 | `1300e7608b62d80aaae91df2807eb62954000500ce19248cb5a2ef06a9ddd44c` |
| `configs/benchmarks/memoryagentbench.yaml` | d012 | `075812b5d2a99e004cff1567663c129888de28def8025380fcb0dd77764772e2` |
| `configs/benchmarks/multiwoz.yaml` | d012 | `d4af1a080b333311dc28b592e4ecb9712736e4078aae836b4c61bf2203c1436b` |
| `configs/benchmarks/read-points/locomo.yaml` | d012 | `e611b674859145ce8b71ecea24cabc619149768f8d3158b5f532ca92f5e96b7d` |
| `configs/changeseq/held-out.yaml` | split | `a6442f2fd02db983bdd58c8ea8f59bfc8c9940d6dc1db8103cd2ed038c61d554` |
| `configs/common/budgets.yaml` | d012 | `451475f274cddc9143861c15a6a7b10161ccd52ea7259c2481d9c0f3807efb93` |
| `configs/common/paths.yaml` | pinned | `2778e7284078d09f5b18c2873854e7b7df7df32aaf82321f14db930287a542c7` |
| `configs/common/planner.yaml` | d012 | `35577cfd4060505caa814e6d9a94b33666cafa8c6d8354ebb3923291cc26a241` |
| `configs/common/prompts.yaml` | d012 | `c2e765b62d06c95335fb7caac0034eba5f987c6110d3b2ff40570e82d8ce54ea` |
| `configs/common/scorers.yaml` | d012 | `20697c00ee61d4fe2337da1d7e8b0ed1bc4d3efea844ef102c86e5a6cf022b6e` |
| `configs/common/writer-noguard.yaml` | pinned | `cac539a29264143675e5d35e5cc616313fe67573efa449a0c4d10f9ff66bfb11` |
| `configs/common/writer-segment8.yaml` | pinned | `87ac840b45c3f07347eece8c9e4fefa702e046e7d896a805c8556a0d759c4c34` |
| `configs/common/writer-vocab-maintenance.yaml` | pinned | `313a73aec97c384438a4215f2842241d2b54ff0e841705eabec48c7cb69bf548` |
| `configs/common/writer.yaml` | d012 | `46e63b982b37041538a655c0f927adc59b4022ae802dc7eb31b21efa3b039229` |
| `configs/engines/bm25.yaml` | d012 | `15d62c264e72ab93224c76a488fdf88698ff65b4eb5d4347b5dd77e5c53889cd` |
| `configs/engines/dense.yaml` | d012 | `4f95e9ca4c472e5a170021e7980a16f58746cb9ddd305481e6edb46d23ca36d8` |
| `configs/engines/full-history-cached.yaml` | d012 | `0e4e8548a99e857df34da9008f8e4c02a5d490d4cc969e0b682f3aa6ec10675c` |
| `configs/engines/full-history.yaml` | d012 | `825e4f1e4b12a67b3a7e4de6d6777c4ddf30ea51a7e2232a1865b8a0e67df44b` |
| `configs/engines/grace-append-only.yaml` | d012 | `992c7d1c23c242ed4c8c0ba4d2cc53bbd1eb88cc5c97a34e36d3d45286e96fc8` |
| `configs/engines/grace-noguard-single.yaml` | d012 | `b2998ec1fc39c67889532d79615dcf40037d3a0fa9b9956e2b9676d1b5c5126c` |
| `configs/engines/grace-noguard.yaml` | d012 | `f4d3c7b046a003647974ba0fad954c47f19f327be00c1eb9d2a388541916fbd8` |
| `configs/engines/grace-single.yaml` | d012 | `717f5df4e470532884a89c55eb163fdfa4ae3a36a6c45097d656f6cf9f9925fe` |
| `configs/engines/grace-slots-noguard-single.yaml` | d012 | `f75c7ff0829026be63806e0bfa890b4563e77b5f22c5a7ca737ee1420379f91a` |
| `configs/engines/grace-slots-noguard.yaml` | d012 | `e5f2bb4b361868b059086b649a6494f1509d12c0543e78c0c0232e8a98d0fb7b` |
| `configs/engines/grace-slots-single.yaml` | d012 | `66815182d97f14aa987e5c286ca09ba604bd050053873a0d6b4658d66a515ee2` |
| `configs/engines/grace-slots.yaml` | d012 | `5657f743da84a8c4be38f24bfe4dd182678e485990a2a77e547c6f5b7c05796d` |
| `configs/engines/grace-template.yaml` | d012 | `57437351f6ce154160ee4ff988dc0569c1823ec2b137e681a4913a040d061158` |
| `configs/engines/grace-vocab-maintenance.yaml` | d012 | `d2d019259284245c84d3d3d3683062d54c065cb5e5fddcbb44685aa637e5f8d9` |
| `configs/engines/grace-writer-8b.yaml` | d012 | `096765a6d7769670c5f853a96d5aa284676038c43376d68c9eefffa552fbe607` |
| `configs/engines/grace-writer-segment8.yaml` | d012 | `871b137ec0adb83a9dbb3e3b5f8662d3e21cd02ec4153809339b0d3d01660b66` |
| `configs/engines/grace.yaml` | d012 | `b30fedbd47b1bd1cd4ef56293d0db1b14b332f6aeec2941637aa3b9a2215b5eb` |
| `configs/engines/graphiti-native.yaml` | d012 | `b8c9814416a96824bcc1aa3597a5c219995e794e9626e51baa65c764443d3a91` |
| `configs/engines/graphiti.yaml` | d012 | `c4cbea3c2b4fc5683b3868adf84786525cccebe241c989502dde67563c38420c` |
| `configs/engines/last-k.yaml` | d012 | `7ebd73460934cc1f257a965813039ac1ce73850c39d772ae6089175b0b138677` |
| `configs/engines/mem0.yaml` | d012 | `8d44b17c12129f818971673544fbfc023e9402f7b9a1bbff077565eaa1fed4b1` |
| `configs/engines/rrf-tagged.yaml` | d012 | `9c6d268a306d4a04c68fb5995580426f51ae0f63e515d31e0d61e8afd423eb0d` |
| `configs/engines/rrf.yaml` | d012 | `4e4d8bdbca559397c44c715e5db5a5659f1aa9c266d79c1e05009eae4880d8c4` |
| `configs/engines/slot-table.yaml` | d012 | `1f3be7e4bad55438a8c754d0c1ed8bb33dc7895202ae7ef5d270eaa3ababbec7` |
| `configs/engines/summary-reuse.yaml` | d012 | `0f32e5c9a971ae85049909536703d164fb96dc92cf7a52545959cd23c519c6eb` |
| `configs/engines/summary-rewrite.yaml` | d012 | `78b90206f1a3e802e799fe7090789564d50fd085ce3cd6393d59695f978c7146` |
| `configs/experiments/E003-ablation-a-gold.yaml` | procedure | `e35ccf3d1ce41c1f709368846f156b6e44a752dd8cfd3b2afbd89ce8e3120a28` |
| `configs/experiments/E008-ablation-a-extracted.yaml` | procedure | `5084b6b5c8031a4ce442fb87537cbdfc39d9292fc68d8836a7dd1753a8f18a7b` |
| `configs/experiments/E009-natural-staleness-distribution.yaml` | procedure | `36f9628b7db5ba30ee24b91d3b8878e59c3de2bd04ddfe93c8a1ea988f99ca6e` |
| `configs/experiments/E022-reader-scale.yaml` | procedure | `df8e287d3233ece5f1490901af4db11c298e48ac54c5a41533e4ef7199b33f9d` |
| `configs/experiments/T037-date-rendering.yaml` | procedure | `aef90a8562394e767869461419b3a9763c8444cb7a06c25f0ecd9b1c97142943` |
| `configs/judges/blind.yaml` | d012 | `12eced24d449e3ad17ed715426c83d09f538671819ae4b262a850499c675bfa5` |
| `configs/judges/longmemeval-official.yaml` | d012 | `64b556ddb9590947093c4dc057db0ad440a9ea2b59360313a429672e13dc0ebc` |
| `configs/models/deepseek-v4-flash-0731.yaml` | pinned | `f67575caaac1ff6157db6de7c8916f4e3c7e109451a2934bb4732b76bdc3b856` |
| `configs/models/gemma-4-31b-it.yaml` | pinned | `e6de47029e650a4ff2d7a059d1c01bcdf6980de98a910629974ec4fe10898c20` |
| `configs/models/mistral-small-3.2-24b.yaml` | pinned | `42be209d953d0c5e379aee2e86269afacdacdfeb0d6b338d6cf517d996a2c64c` |
| `configs/models/qwen3-32b.yaml` | d012 | `2794bf0184314e8275d5eada86cd510da25efa4588427f192c6c299b0c253f35` |
| `configs/models/qwen3-8b.yaml` | d012 | `a9f7ed727b4d81a74568e3a928059c0f8d4fee30defe2cd88070ecfbc0d18e15` |
| `configs/models/qwen3.5-27b.yaml` | pinned | `57826558a055bef864925d77cb2fc355257f16b2adb1c931ee7bc96af5c39d52` |
| `configs/retrieval/default.yaml` | d012 | `4bf8dcab7f826bd26fd9cd2eec95f86a0ca79d0915275677b262934c2fe74606` |
| `configs/retrieval/no-bm25.yaml` | pinned | `b40d42031dcf3be3ce8e65dcf704a343ed7bb969379dbed07db1b1397eca77b5` |
| `configs/retrieval/no-dense.yaml` | pinned | `257b5c2b790c32a0df6f94a53800a7b3d605ccc78a83faa8e771f1cc671184f0` |
| `configs/retrieval/no-graph.yaml` | pinned | `d3c8ab50f38cdbf5ca23dea4f2b3a90615cb0985fc313f411ed88611521e2e57` |
| `configs/retrieval/rules.yaml` | pinned | `4dacff6b7bdeaeb0b69a985e994934e600e076e36d036600397d4e4462c13b43` |
| `configs/views/default.yaml` | d012 | `519cfdd932a3c4c245f08390133bfa20f1cf4bedbbb9c2a91a4ce4593b521a9e` |
| `configs/views/staleness.yaml` | pinned | `794a472f416914681eaf09d5814b9eff3a3aca4c32460a4ce7243ca6b922d630` |
| `resources/changeseq/families/apartment-search.yaml` | split | `57003f262ffdc6eb56377298eb7b9bd3e22767eff96292a13f9632df4d402e37` |
| `resources/changeseq/families/car-rental.yaml` | split | `f71803d1c6d1bf5f1378e79ebca1d89686cc92931249196806b690075f1f9a1d` |
| `resources/changeseq/families/concert-tickets.yaml` | split | `6121a4b4bedfb9d3b1b726050ded898c4ce38ecf30ac36c86a8be2e16b8eca63` |
| `resources/changeseq/families/course-enrolment.yaml` | split | `1ce42028205e0a4db7dedff5a4df2da2157bd3b48f08d2bd73266197cf67d12c` |
| `resources/changeseq/families/dental-appointments.yaml` | split | `7b7400d898ccc2816718e1d83c5008e0c7dbbbac0156ef6ba39c6345d5775f44` |
| `resources/changeseq/families/event-planning.yaml` | split | `b82b2c022be7e7710d7621aeda399dfbda7c8a75d729afe620354b8314d37a03` |
| `resources/changeseq/families/flight-travel.yaml` | split | `985b0ba59fafeb667c1b922465966dce44db32a4731cd41bc22f03f65a6d80ab` |
| `resources/changeseq/families/gift-ordering.yaml` | split | `f617c721c7270d197366bb7ca0763e2abddafa1642a513230a0a3187ae79d04b` |
| `resources/changeseq/families/grocery-delivery.yaml` | split | `231ba0148465c09be6e0dfcc1383960190d7f34594a395a6c7aeca75ccbddd53` |
| `resources/changeseq/families/home-repair.yaml` | split | `0bb1586615261f9b0f95a923b0e6e2e6d896e96c8c635489e25bc7d0dcb3c403` |
| `resources/changeseq/families/hotel-stay.yaml` | split | `5110017d03f3d61afcaf48ec445127e24901c2f0b4ccbf06ba2b82e1c4b85a0e` |
| `resources/changeseq/families/language-tutoring.yaml` | split | `1075adca1a80995fd127b941515ac443e386826bd77b96dad363a5406afa0f19` |
| `resources/changeseq/families/library-holds.yaml` | split | `174019c0ff259d7fc3a01dae56426c75f7cf4a8b487544d40a408f4b15399bd1` |
| `resources/changeseq/families/meeting-room-booking.yaml` | split | `6e303e3f01cda329e297e2a480c670678c684b50d642b077bd76f6e68ce0227f` |
| `resources/changeseq/families/music-lessons.yaml` | split | `6ac7cb9a588ff6f6f85c22ef0236cdb2f3e36203d50454055710b0c0d76f9ff9` |
| `resources/changeseq/families/pet-care.yaml` | split | `5d2e31ead35eba139744007d76a9a6ccbf6464daa9a167b0ebf93e9a65b9dd1f` |
| `resources/changeseq/families/restaurant-booking.yaml` | split | `eb4983cd37c29addbfa893625e201d5ccea6c7c6a692c74c8d6746bf701800f2` |
| `resources/changeseq/families/service-operations.yaml` | split | `8b8e6c6d9b50bfbfee8fd5855008211e996b39cee40184a1aeb306535f24e8ee` |
| `resources/changeseq/families/sports-club.yaml` | split | `8bf258bc6b63e11163f515dff3f9a622880e92a33bda312c4e4f04513c37fed5` |
| `resources/changeseq/families/train-travel.yaml` | split | `416504046eadd36e9367b4380f6c2c98cb4ba7b69f85bc215491ce97049162c1` |
| `resources/changeseq/fillers.yaml` | split | `09347c32b730efe70753f3a263df8fc19d9f6b90eaf39518c1b3aad2404c17e3` |
| `resources/changeseq/grammar.yaml` | split | `26944cfcaf4db8fec8ae7b1ebbc8e1c752689f1644a4cbf86933ec2a5dbf0daa` |
| `resources/changeseq/split.yaml` | split | `660d92f788a68cd0a66e8b0b43bb22b3e9d3983f3f1b529f5ce52dcc4f6e30dd` |
| `resources/prompts/answer/system.txt` | pinned | `664a6beb8df16a24e0684ecaf32026386c186f6569f2874208b5afcbfc2094d1` |
| `resources/prompts/answer/user.txt` | pinned | `fc3160bcbb6cd5d32727049e7360c5f55ddc42c6dae1c44c8c4f681e7074811e` |
| `resources/prompts/entailment-judge/system.txt` | pinned | `5a1d2083d92f703d690ca85e742ba7e79d8e3f54431ef3bdaff43b9bbd775818` |
| `resources/prompts/entailment-judge/user.txt` | pinned | `b15edeb399c7b9d44df8ed318b1696d7df7f87730da15fd7dec13c660184b294` |
| `resources/prompts/extract-claims-rough/system.txt` | pinned | `f8a833cca1681b157276a105e60051a46f23ce1fbb92867bc0d900ce3d573e9e` |
| `resources/prompts/extract-claims-rough/user.txt` | pinned | `46a6aa5faab874afff083b84dedb47728c8af250ca4d08464c04dd0320c7c482` |
| `resources/prompts/extract-claims/system.txt` | pinned | `81cdc7cb45ad95a1ea030e35c452a1ddf3657754710033b2d3c243bdbd8039cf` |
| `resources/prompts/extract-claims/user.txt` | pinned | `69bdc2568a2f2a9dce888d15988ddff538a0872e1c44e4cd5b5f33534b00a738` |
| `resources/prompts/extract-slots-attributed/system.txt` | pinned | `1653c6f4f43edbdb01383fd2155608784101b70159a07a658e51ea6b8d1df8cb` |
| `resources/prompts/extract-slots-attributed/user.txt` | pinned | `f4a01c9d2295f368b7004a0ed0736932733d28014ba1e17cf1431b660c50f150` |
| `resources/prompts/extract-slots/system.txt` | pinned | `1a73c629f7ec71e7dd058b12fdc687597f0214172518faee0fa6375f73345d8a` |
| `resources/prompts/extract-slots/user.txt` | pinned | `9e80904755dc64a559d4cd8aeb8b7de43068be41188e4c83a012c772280889c2` |
| `resources/prompts/judge-longmemeval-abstention/system.txt` | pinned | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `resources/prompts/judge-longmemeval-abstention/user.txt` | pinned | `a6dded0222dc946e2d8b4717cebef3be224e09e8292f1ad4f03d5aec57a14c7f` |
| `resources/prompts/judge-longmemeval-default/system.txt` | pinned | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `resources/prompts/judge-longmemeval-default/user.txt` | pinned | `1633e2b24a2a67d2ef660fd84ce0d7ebf1cb98d8853b6d5e110ff5d873444034` |
| `resources/prompts/judge-longmemeval-knowledge-update/system.txt` | pinned | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `resources/prompts/judge-longmemeval-knowledge-update/user.txt` | pinned | `8d6ab29b3711fa9fea8c50a985554bfc424c8bc7def9a29d44be4b887f7f57f3` |
| `resources/prompts/judge-longmemeval-single-session-preference/system.txt` | pinned | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `resources/prompts/judge-longmemeval-single-session-preference/user.txt` | pinned | `6abb722d9d767c228a6bbeef5394ad0eba2e115e37deb1aec0e44d80fced9439` |
| `resources/prompts/judge-longmemeval-temporal-reasoning/system.txt` | pinned | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `resources/prompts/judge-longmemeval-temporal-reasoning/user.txt` | pinned | `d7f5e66f82f0a625e8a93216689c0a6dbf78e20c5a918ccc19623af34c9d8bc3` |
| `resources/prompts/judge/system.txt` | pinned | `e5ad04b6090033e98f82b45e4cf3c0e07249c6f7bfea83384dc16dd362ee1046` |
| `resources/prompts/judge/user.txt` | pinned | `66d3f7dde7450b90bce610f0036da89a8bacca2a927957de7352b85bdf1b115a` |
| `resources/prompts/maintain-vocabulary/system.txt` | pinned | `72cfe3745fd9fe437e4e6227821ad2fe926890c88fb4ea5c0b2572f5ee7eeadf` |
| `resources/prompts/maintain-vocabulary/user.txt` | pinned | `f86b40725aec71c753c720c35b35fa5ee0523cd93eff7148ebc6c3311329b7d6` |
| `resources/prompts/plan-query-repair/system.txt` | pinned | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `resources/prompts/plan-query-repair/user.txt` | pinned | `962b6b2e3c586dc943fe4ae666212b234192537b95255c11d92fa56808e6fe05` |
| `resources/prompts/plan-query/system.txt` | pinned | `3df87e4cca5430025051ec75a1cac508ba7374e8b36904c5b1f0d097e10437c0` |
| `resources/prompts/plan-query/user.txt` | pinned | `a865f1c9ad7ff926b93ce6e151ca35b41b8ecdcfb513190a919155176a301356` |
| `resources/prompts/predicate-judge/system.txt` | pinned | `c446214cb73e9648a791dd4413fa55b487f8c06096bbdb84c2a6401070b9ebc7` |
| `resources/prompts/predicate-judge/user.txt` | pinned | `0ef1d8dfb83dbf034ea1575ed7cb77d1672ff07bd52b8e233c78508a66bc4644` |
| `resources/prompts/reactod/system.txt` | pinned | `8cd663cd4704c1c7a6b01178eba4300597b37b083a30429882b6ba02ade46e2d` |
| `resources/prompts/reactod/user.txt` | pinned | `764b2670bb2b95a55fc77b7be8dd98023f6e9285f62fa8111b7b4764493cecf1` |
| `resources/prompts/render-changeseq/system.txt` | pinned | `36db6a9f45249d37acf6c231b027ec74fbd37c6cd05dcf139172cb8e03593beb` |
| `resources/prompts/render-changeseq/user.txt` | pinned | `751ca7958a95b73e8b2aae66512265b25875c61a5b47692cc0732228a95d8c7c` |
| `resources/prompts/render-view/system.txt` | pinned | `296812f43868c8e1ce55d249a2a536a96436f9877a71b04b5bb770f83b4ac9cf` |
| `resources/prompts/render-view/user.txt` | pinned | `c3f3f869aa9f43b18d827ccdc7a7959a88f4f3f2bf27808c0dd068ec63469163` |
| `resources/prompts/rewrite-view/system.txt` | pinned | `d4ed216726dfb6b3043bd3f23633af8900c628caf2cda5266af44b8c1b491dbb` |
| `resources/prompts/rewrite-view/user.txt` | pinned | `bf3d38410780e27477fbee49f146c16948e40bb3e242950858e836c6227b8d97` |
| `resources/prompts/summary/system.txt` | pinned | `abc3de9891eeb69b6cd17d436526b98c99e7f8c547dda9a4e4a76734c9fbb2bd` |
| `resources/prompts/summary/user.txt` | pinned | `c8d05b95cbebce0eb71fd230b4a0a3aa1d8be9221b045e62475e54f1866af032` |
| `resources/prompts/tag-dialogue-acts/system.txt` | pinned | `739bcf8ff40ae7d16bf1c00ba57489c3fae1b851d21e86630cf02fecc1c6716b` |
| `resources/prompts/tag-dialogue-acts/user.txt` | pinned | `2a3ff398d936ebbd58cdf5e9e608599f4644bb829dc1f691a2a44c1113bd009e` |
| `resources/rdf/core.ttl` | pinned | `b5084e6e39ec11337d91c94b0e425ffef54f9b43cb2ca9fe59591f7d7df5e640` |
| `resources/rdf/functions.ttl` | pinned | `198474d254c8cdc16c7c4bf835854a8b3d496ce0902ad988a8d0535a0a4aeb7b` |
| `resources/rdf/predicates.yaml` | pinned | `c5dc6990c59da1e4ed79c492167fdbd45de5baccc8e0622f935dc93c9251b1f9` |
| `resources/rdf/shapes.ttl` | pinned | `cc9b67e88593a9af8679d12e4c7e14dc84efd471681d741a6667a4fb83c134ba` |
| `resources/schemas/llm/answer.json` | pinned | `1180564c05861a3cf2d39d47656287371a1ca7235ef10276cc8b5810135af36d` |
| `resources/schemas/llm/extract-claims.json` | pinned | `462ace0dca5d13c10724f432c0d8859fc466773ad4a0ef8829b2cf965de522f0` |
| `resources/schemas/llm/extract-slots-attributed.json` | pinned | `f07799611ca5de2423dd422897d4f40ae49015b92c39a31172583c26971c2a08` |
| `resources/schemas/llm/maintain-vocabulary.json` | pinned | `35db5d0ed1656b1b3eb041d2bebc622ba52cfb28a0dac73d1f4c99119a98f653` |
| `resources/schemas/llm/plan-query.json` | pinned | `e0eb10bff9dd1c9e303deef835385895f113432cb0571c4d85fae1cc1e11eb3c` |
| `resources/schemas/llm/render-view.json` | pinned | `a6891608c8077ed97c5005b3b4dea56398857cbbea73d941a1578ed6419e68dc` |
| `resources/schemas/llm/rewrite-view.json` | pinned | `32128b25375a850fe44872966a87b46b3bfcce99f93f4de312f3d661fb5ba06a` |
| `resources/schemas/llm/tag-dialogue-acts.json` | pinned | `83b93e8ccf0f16d0ad5f2eede810929e8d45c77b2089ab860c05aa414e0dc6d2` |
| `resources/views/choice.yaml` | pinned | `485e3b2638df2b390949e6f5dfec18de2dfaa4b96bdf2f3afe86792c93222da0` |
| `resources/views/constraints.yaml` | pinned | `a1215d35ca0be402acf7430919f185a6ae03ca3f9ffdefeeb5af85c8fae951d5` |
| `resources/views/count.yaml` | pinned | `1a7dc2b6bb353874eb4ea64c1355aecbaa03e966a6c2bca4ef965f8cdb5b5762` |
| `resources/views/current.yaml` | pinned | `c59df4b95e78583819028040bd760631b0f92fe842de0105731823daf0739fd0` |
| `resources/views/list.yaml` | pinned | `fc062b6dc48d839ea49b13ee90f7ff4fe898e63181bafc34538dbdb5f5ae05a7` |
| `resources/views/pending.yaml` | pinned | `1cd923c907558e03ef50b55a3589b395c39dc6a9824adf2d8c2277e75c333a98` |
| `src/grace/context/api.py` | d012 | `aae158c27535381d5c3cc6a34293c5a5c5c9d059592dcacfd2560dda7d4196a1` |
