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
  global invalidation (`ViewStore.note_changeset`: every resident view is invalidated on an
  entity merge or a vocabulary version change, and repaired at the next read), which is what the
  implemented engine would do with that strategy.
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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from grace.context.memory.graph.changeset import ChangeSet
from grace.context.memory.graph.store import ClaimStore
from grace.context.memory.graph.vocabulary import Vocabulary
from grace.context.views.staleness import make_strategy
from grace.context.views.staleness.base import compare, fixed_cutoff
from grace.context.views.store import ViewStore
from grace.context.views.template_families import ViewConfig, load_families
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
    invalidation_versions: list[int] = field(default_factory=list)
    seconds: float = 0.0


def invalidation_versions(changesets: Sequence[ChangeSet]) -> list[int]:
    """Versions at which `ViewStore.note_changeset` invalidates every resident view: an entity
    merge, or a vocabulary version that differs from the last one seen."""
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
                   config: ViewConfig, reads: Sequence[ReadPoint], version: int
                   ) -> HistoryReplay:
    """Replay one history up to the read version `version` (module docstring)."""
    start = time.perf_counter()
    changesets = sorted(changesets, key=lambda cs: cs.version)
    if [cs.version for cs in changesets[:version]] != list(range(1, version + 1)):
        raise ValueError(f"{history_id}: change sets must cover versions 1..{version}")
    graph = ClaimStore(history_id)
    store = ViewStore(history_id, config=config, families=load_families(config.families),
                      vocabulary=vocabulary)
    marking = {name: make_strategy(s, store, **opts)
               for name, (s, opts) in ns.STRATEGIES.items() if name in CITATION}
    candidate = _make_candidate(store)
    created: dict[str, View] = {}          # view_id -> creation-time view
    marked = {name: set() for name in CITATION}
    events: dict[str, list[tuple[int, str, str]]] = defaultdict(list)   # view -> (v, level, C)
    for cs in changesets[:version]:
        graph.commit(cs)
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
                        invalidation_versions=invalidation_versions(changesets[:version]))
    out.resident_view_ids = sorted(created)
    levels: dict[str, str] = {}

    def stale_under(view_id: str) -> dict[str, str]:
        view = created[view_id]
        if view_id not in levels:
            levels[view_id] = _level(view, store, graph, version)
        refreshed_engine = any(view.cutoff < v <= version for v in out.invalidation_versions)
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
