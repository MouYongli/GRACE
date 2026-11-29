"""E009 supplement: staleness of the views that reads actually hit, under the citation-based
strategies (plan 3.4, 5.4; the read-point bound of the experiment file).

E009 counts stale (message, view) pairs. An answer can only be affected when a read hits a view
that is stale at that read. For one history, `replay_history` commits the change sets of the
ingest version by version into a fresh claim graph, keeps the resident views of the main
configuration (`ViewStore` with the engine's view config and the same instantiation), and at the
read version reports, for each view the read hit, whether that view would be answer- or
citation-stale under each arm:

- **Citation strategies** (`used_claims`, `used_claims_patterns`; options as E009). A strategy
  marks a view on a write; the engine repairs a marked view lazily, at the next read that checks
  it (`Strategy.read`). Every read of the measured runs is at the end of its history (one read
  version per history, checked), so under a strategy a view is exact at the read when the
  strategy marked it at least once between its creation and the read, and otherwise still holds
  its creation-time state. Marks are therefore computed against the creation-time view (its
  dependencies never change before the first repair).
- **Invalidation modes.** `citation_only`: the strategy alone (E009's convention; vocabulary
  extensions and entity merges are not replayed as invalidations). `engine`: also the engine's
  invalidation (`ViewStore.note_changeset`, replayed on the replay's own store with the
  history's vocabulary labels): every resident view on an entity merge, and, on a vocabulary
  version change, only the views whose predicate changed its profile (per-predicate rule, user
  decision of 2026-11-29; a new predicate invalidates nothing). A view invalidated between its
  creation and the read is repaired at the read. Until 2026-11-29 the engine invalidated every
  view on any vocabulary change (`invalidation_versions`, still reported for comparison).
- **Vocabulary.** With a label lookup (`vocabularies`, from the ingest's writer state) the store
  follows the vocabulary in force, as the engine does: a predicate the writer adds as exclusive
  gets `current` views. At every vocabulary change, each view the rule leaves valid is checked to
  still have the family the new vocabulary assigns to its predicate (`vocabulary_rule_violations`,
  expected 0).
- **Exact** (read-time re-query) is the reference: the view re-queried at the read version.
  Staleness is the two-level fingerprint comparison (`staleness.base.compare`).

Change types: an exact companion store, maintained at every version as in E009 (claim-pattern
push without local filters as the sound candidate filter, every view re-queried at a version with
an entity merge), types each stale (version, view) event with E009's decision list
(`natural_staleness.classify`). A view stale under an arm at the read carries the types of the
companion's events on it between its creation and the read.

Hits come from the read runs (the engine's `view_hits` in `traces/read.jsonl`): the resident
view of the main configuration (push_confirm, hit rule modulo variable renaming) whose lines were
shown in the context. A hit view's identity does not depend on the staleness strategy (the
binding and its bound query are fixed), so the same view is the one hit under every arm.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from grace.context.memory.graph.changeset import ChangeSet
from grace.context.memory.graph.store import ClaimStore
from grace.context.memory.graph.vocabulary import Vocabulary
from grace.context.views.staleness import make_strategy
from grace.context.views.staleness.base import compare, fixed_cutoff
from grace.context.views.store import ViewStore
from grace.context.views.template_families import ViewConfig, load_families, predicate_profile
from grace.context.views.view import View
from grace.eval.runner.probes import natural_staleness as ns

CITATION = ("used_claims", "used_claims_patterns")
MODES = ("citation_only", "engine")
ARMS = tuple(f"{s}/{m}" for s in CITATION for m in MODES)


@dataclass
class ReadPoint:
    read_id: str
    view_hits: tuple[str, ...]


@dataclass
class HistoryReplay:
    history_id: str
    version: int
    reads: list[dict[str, Any]] = field(default_factory=list)
    resident: dict[str, Any] = field(default_factory=dict)
    resident_view_ids: list[str] = field(default_factory=list)
    invalidation_versions: list[int] = field(default_factory=list)   # old global rule
    invalidations: list[dict[str, Any]] = field(default_factory=list)  # per-predicate rule
    vocabulary_rule_violations: list[dict[str, Any]] = field(default_factory=list)
    seconds: float = 0.0


def invalidation_versions(changesets: Sequence[ChangeSet]) -> list[int]:
    """Versions at which the engine's former rule invalidated every resident view (until
    2026-11-29): an entity merge, or a vocabulary version that differs from the last one seen."""
    out, last = [], None
    for cs in changesets:
        hit = bool(cs.entity_merges)
        new = cs.vocabulary_version
        if new is not None:
            hit |= last is not None and new != last
            last = new
        if hit:
            out.append(cs.version)
    return out


def _level(view: View, store: ViewStore, graph: ClaimStore, version: int) -> str:
    if fixed_cutoff(view):
        return "none"
    evaluation, _ = store.evaluate(view.view_id, graph, version)
    return compare(view, evaluation).level


def replay_history(history_id: str, changesets: Sequence[ChangeSet], vocabulary: Vocabulary,
                   config: ViewConfig, reads: Sequence[ReadPoint], version: int,
                   vocabularies: Callable[[str], Vocabulary] | None = None
                   ) -> HistoryReplay:
    """Replay one history up to the read version `version` (module docstring)."""
    start = time.perf_counter()
    changesets = sorted(changesets, key=lambda cs: cs.version)
    if [cs.version for cs in changesets[:version]] != list(range(1, version + 1)):
        raise ValueError(f"{history_id}: change sets must cover versions 1..{version}")
    graph = ClaimStore(history_id)
    store = ViewStore(history_id, config=config, families=load_families(config.families),
                      vocabulary=vocabulary, vocabularies=vocabularies)
    violations: list[dict[str, Any]] = []
    marking = {name: make_strategy(s, store, **opts)
               for name, (s, opts) in ns.STRATEGIES.items() if name in CITATION}
    candidate = _make_candidate(store)
    created: dict[str, View] = {}          # view_id -> creation-time view
    marked = {name: set() for name in CITATION}
    events: dict[str, list[tuple[int, str, str]]] = defaultdict(list)   # view -> (v, level, C)
    for cs in changesets[:version]:
        graph.commit(cs)
        # the engine's invalidation and vocabulary following (strategy write, before marks)
        label_before = store.vocabulary.version if store.vocabulary is not None else None
        store.note_changeset(cs)
        if vocabularies is not None and store.vocabulary is not None and (
                store.vocabulary.version != label_before):
            violations += _rule_violations(store, cs.version)
        views = store.views()
        # citation strategies on the creation-time views they have not marked yet
        for name, strategy in marking.items():
            pending = [created[v.view_id] for v in views if v.view_id not in marked[name]
                       and v.cutoff < cs.version and not fixed_cutoff(created[v.view_id])]
            marked[name] |= set(ns._marks(strategy, cs, pending))
        # exact companion (E009's loop, one orientation): type every stale event, repair at once
        filtered = ns._marks(candidate, cs, views)
        merged = bool(cs.entity_merges)
        index = candidate.index
        for view in views:
            if not (merged or view.view_id in filtered):
                continue
            evaluation, _ = store.evaluate(view.view_id, graph, cs.version)
            level = compare(view, evaluation).level
            if level == "none":
                continue
            after = frozenset(c for r in evaluation.rows for w in r.witnesses for c in w.claims)
            kind, _ = ns.classify(view, cs, index, after, not view.rows)
            events[view.view_id].append((cs.version, level, kind))
            store.maintain(view.view_id, graph, cs.version, confirm=True, evaluation=evaluation)
        for view_id in store.materialise(graph, cs.version):
            created[view_id] = store.get(view_id)
    out = HistoryReplay(history_id, version,
                        invalidation_versions=invalidation_versions(changesets[:version]),
                        invalidations=[{"version": v, "reason": r, "views": len(ids)}
                                       for v, r, ids in store.invalidations],
                        vocabulary_rule_violations=violations)
    invalidated: dict[str, list[int]] = defaultdict(list)
    for v, _, ids in store.invalidations:
        for view_id in ids:
            invalidated[view_id].append(v)
    out.resident_view_ids = sorted(created)
    levels: dict[str, str] = {}

    def stale_under(view_id: str) -> dict[str, str]:
        view = created[view_id]
        if view_id not in levels:
            levels[view_id] = _level(view, store, graph, version)
        refreshed_engine = any(view.cutoff < v <= version for v in invalidated[view_id])
        arms = {}
        for name in CITATION:
            fresh = view_id in marked[name]
            arms[f"{name}/citation_only"] = "none" if fresh else levels[view_id]
            arms[f"{name}/engine"] = "none" if fresh or refreshed_engine else levels[view_id]
        return arms

    for read in reads:
        hits = []
        for view_id in read.view_hits:
            if view_id not in created:
                raise ValueError(f"{history_id}: read {read.read_id} hit {view_id}, which the "
                                 f"replay does not hold at version {version}")
            view = created[view_id]
            window = [e for e in events[view_id] if view.cutoff < e[0] <= version]
            hits.append({"view_id": view_id, "family": view.binding.family,
                         "created": view.cutoff, "arms": stale_under(view_id),
                         "unrefreshed_level": levels[view_id],
                         "types_answer": sorted({k for _, lv, k in window if lv == "answer"}),
                         "types_any": sorted({k for _, _, k in window}),
                         "events_answer": sum(1 for _, lv, _ in window if lv == "answer"),
                         "events_citation": sum(1 for _, lv, _ in window if lv == "citation")})
        out.reads.append({"history_id": history_id, "read_id": read.read_id,
                          "version": version, "hits": hits})
    # every resident view at the read (context for the hit numbers)
    counts: dict[str, Any] = {"views": len(created)}
    for arm in ARMS:
        counts[arm] = {"answer": 0, "citation": 0}
    for view_id in created:
        for arm, level in stale_under(view_id).items():
            if level != "none":
                counts[arm][level] += 1
    out.resident = counts
    out.seconds = time.perf_counter() - start
    return out


def _rule_violations(store: ViewStore, version: int) -> list[dict[str, Any]]:
    """Views the per-predicate rule left valid at a vocabulary change whose family no longer
    matches the new vocabulary (expected none: their predicate's profile is unchanged)."""
    out = []
    for view in store.views():
        b = view.binding
        if b is None or b.predicate is None or store.flags(view.view_id).invalid:
            continue
        family = store.families[b.family]
        exclusive = predicate_profile(b.predicate, store.vocabulary)[0]
        if (family.predicates == "exclusive") != exclusive:
            out.append({"version": version, "view_id": view.view_id})
    return out


def _make_candidate(store: ViewStore):
    """The sound candidate filter of E009 (claim-pattern push without local filters)."""
    name, opts = ns.STRATEGIES["filter"]
    return make_strategy(name, store, **opts)


def reads_by_history(traces: Sequence[Mapping[str, Any]]
                     ) -> dict[str, tuple[int, list[ReadPoint]]]:
    """Group read-trace records by history; every read of a history must share one version."""
    out: dict[str, tuple[int, list[ReadPoint]]] = {}
    for t in traces:
        h, v = t["history_id"], int(t["version"])
        if h in out and out[h][0] != v:
            raise ValueError(f"{h}: reads at versions {out[h][0]} and {v}; the bound assumes "
                             f"one read version per history")
        out.setdefault(h, (v, []))[1].append(ReadPoint(t["read_id"], tuple(t["view_hits"])))
    return out
