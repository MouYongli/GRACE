---
id: T032
title: Vocabulary maintenance call
created: 2026-11-23
---

# T032 · Vocabulary maintenance call

## Goal

The vocabulary-maintenance call of plan sections 5.2 and 5.6: triggered when a candidate predicate has no mapping or keeps failing type checks, it proposes an alias, a new predicate or a split; the program validates and commits it, and new predicates start local to the current history.

## Scope

- In scope:
  - At most one proposal per message.
  - A vocabulary version change invalidates all standing views of the history; the events and rebuild tokens are reported.
- Out of scope: Learned routing or fusion.
- Candidate worker subtasks and write scopes: to be set by the manager.

## Acceptance

- [ ] Old vocabulary versions stay readable and affected queries recompile.
- [ ] `make test` and `make lint` pass.

## Deliverables

`src/grace/` vocabulary package.

## Log

- 2026-11-23: created from the full project DAG.
- 2026-11-24: renamed from `T032-vocabulary-role.md` and retitled to follow the plan terminology (an LLM call, not a role).
- 2026-11-29: D011 accepted with a narrowed scope (user decision). Worker session `w01-T032` (directed by the integration owner of round 2026-11-29, no manager layer) on `task/T032-vocabulary-maintenance`; Issue #209. Note: since PR #195 a vocabulary change invalidates only the views of predicates whose profile changed (entity merges still invalidate the whole store); the scope line above about invalidating all standing views predates that change.
- 2026-11-29: design note (`w01-T032`).
  - *Option.* `vocabulary_maintenance` in the writer config (`WriterConfig`; absent or null = off, the main configuration). The variant is `configs/engines/grace-vocab-maintenance.yaml` with writer config `configs/common/writer-vocab-maintenance.yaml` (the main writer config plus the option); `configs/engines/grace.yaml` is unchanged. Module `context/pipeline/update/vocab.py` (the name `structure.md` reserves); hooks: one optional argument of `validate.resolve_patch`, the maintainer built by `Updater` from the writer's client.
  - *Triggers.* (1) `unmapped`: a claim item, otherwise valid, whose predicate has no mapping (no predicate or alias of the vocabulary in force). (2) `type_failures: n` (default 2; 0 = off): a predicate "keeps failing type checks" when n items on it have failed its type check since its last maintenance call. The type check: each predicate's object kind (`entity` or the literal datatype) is fixed by its first accepted use in the history; an item whose object kind differs, or an item on it dropped as `bad_object`, is a failure. The call fires on the next failing item that otherwise passes. Without a call, items behave exactly as today (an unmapped predicate is added inline under the base policy, a kind mismatch is accepted).
  - *Budget.* At most one call per message (plan 5.6; `max_per_message`, at most 1); a trigger in a message that already had its call is counted (`vocabulary_trigger_skipped`) and falls back to the base behaviour.
  - *Call.* Call type `vocabulary` through the counted client (ledger category W, trigger of the unit). Prompt `maintain-vocabulary` with schema `llm/maintain-vocabulary`. It sees the vocabulary in force (name, single or multi, use count, description of predicates the call added, aliases, splits), the allowed proposal kinds, the trigger, and the candidate with its context (subject, object and type, the writer's exclusivity, quote, the message; for a type trigger the established kind and up to three accepted and failing uses). Nothing else, no gold data.
  - *Proposals* (one per call): `alias` (candidate -> existing predicate; unmapped trigger only), `new` (name, exclusivity, description; under the unmapped trigger a name other than the candidate's also aliases the candidate to it), `split` (an existing predicate into 2..`max_split_parts` new predicates with exclusivity and description, and the part this item uses; an unmapped candidate that is not a part becomes an alias of that part), `none`. The program validates (names normalised to lowerCamelCase, no redefinition, alias target exists, split parts new and distinct, `use` among the parts, kind allowed by `allowed` and the trigger) and commits the whole proposal as one new vocabulary version `<seed>+<n>` at the message's version; a rejected proposal, an invalid output or a failed call falls back to the base behaviour.
  - *Vocabulary.* `Vocabulary` gains an additive `splits` table (predicate -> parts); a split predicate stays defined and resolvable (old definitions kept, claims never rewritten); the writer's predicate list marks it as split. `LocalVocabulary` records aliases and splits next to `added` (record keys only when non-empty, so a history without calls has the same `writer.json` as today); `at(label)` replays every step, so every label of the history stays readable.
  - *Views and queries.* Per-predicate rule of PR #195 (`predicate_profile`, today the exclusivity rule): an alias of an unmapped candidate changes no profile of a predicate with claims (the candidate has none) and invalidates nothing; a new predicate invalidates nothing; a split keeps the split predicate's exclusivity and adds new predicates, so it invalidates nothing either: views on the split predicate query claims that are never rewritten, so their results stay the same (no false negative, tested), and the parts get their own views at the next materialisation with their own exclusivity. Queries are compiled at every read against the vocabulary fragment at the read version (no compiled-query cache), so queries recompile after every change; resident views are rebound through the view store's vocabulary lookup.
  - *Records.* Every call: trigger, candidate, status, proposal, accepted or rejected with the reason, the predicate used, vocabulary versions before and after, call IDs and tokens; in the unit's update record (`vocabulary_maintenance`, only when non-empty) and in `writer.json`, for E015 (trigger precision, schema growth, prompt cost).
  - *Open (not in scope).* A query on a split predicate does not also read its parts (the IR has no UNION); an exclusive split predicate's last value is not superseded by values on its parts. Both are E015 readouts, not handled here.
- 2026-11-30: implementation (`48ccc21`): `context/pipeline/update/vocab.py`, additive `Vocabulary.splits`, `LocalVocabulary.commit`/`steps`, hooks in `validate.resolve_patch` and `Updater`, split marks in the writer's predicate lines; prompt `maintain-vocabulary` (sha256 `96761773e95dce4266bc84bb6072aa42eb6cfcb8bffb36b83c181c631e28dd4b`; invented examples, no development-history pairs) and schema `llm/maintain-vocabulary`; variant `configs/engines/grace-vocab-maintenance.yaml`. Tests: `tests/unit/test_vocabulary_maintenance.py`, `tests/integration/test_vocabulary_maintenance.py` (scripted LLM); `make lint` and `make test` (1108 tests, 3 skipped) pass.
- 2026-11-30: smoke run (development data only; not E015). LoCoMo dev conv-26, first 40 messages, session units, Qwen3-32B writer on the shared server (port 8253, s00-super; nothing started or stopped), `configs/experiments/T032-vocab-smoke.yaml`, T022 writer smoke driver redirected to `runs/T032`. Run `T032-20261129T231303Z-e975` (code `a8014d4`, clean), status completed. 3 writer calls (17,685 input / 2,062 output tokens) and 14 maintenance calls (18,966 / 824), all `ok`: the server accepts the proposal schema as `response_format`, no invalid output. Every call was an `unmapped` trigger; 13 proposals `new` (the writer's own name kept), 1 `alias` (`supports` -> `wantsToSupport`, arguably not the same meaning); no split, no type trigger reached its threshold; 12 triggers skipped by the one-call-per-message limit (session units put many new predicates in one message), so 24 predicates were added in total, 11 of them inline. Near-synonyms of D011 still arose as separate predicates (`isInterestedIn` and `hasHobby`, both `new`). Observations for E015 (trigger precision, schema growth, prompt cost); no prompt round was made here.
