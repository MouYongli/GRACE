"""One stored change sequence as a gold graph with its bindings and per-message labels (E003).

`load_gold_sequence` reads a sequence directory of a generated change-seq dataset (T015 output:
`events.jsonl`, `bindings.jsonl`, `labels.jsonl`, `meta.json`, `graph/changesets.jsonl`) and
returns the gold graph built from the event log (`gold.build_store`, design section 3.1), the
view bindings, the world of its scenario family, the generator's labels and the gold staleness
recomputed from the log (`invalidation.gold_staleness`, section 6.3). No message text is read.

Checks (each raises `GoldSequenceError`): the sequence is of the development split; with
`check_stored_graph` the change sets built from the log equal the stored `graph/changesets.jsonl`
record for record; with `check_labels` the recomputed labels equal `labels.jsonl`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from grace.context.memory.graph.store import ClaimStore
from grace.eval.datasets.benchmarks.splits import split_open
from grace.eval.datasets.changeseq import gold
from grace.eval.datasets.changeseq.events import LogRecord
from grace.eval.datasets.changeseq.generate import world_of
from grace.eval.datasets.changeseq.invalidation import (
    Binding,
    GoldStaleness,
    World,
    gold_staleness,
)
from grace.eval.datasets.changeseq.template_families import load_family

LABEL_KEYS = ("version", "message_id", "binding_id", "answer_stale", "citation_stale",
              "change_type", "sub_kinds")


class GoldSequenceError(ValueError):
    """A stored sequence is not development data or does not match its own event log."""


@dataclass(frozen=True)
class GoldSequence:
    sequence_id: str
    family: str
    setup_length: int
    primary_schedule: str
    log: tuple[LogRecord, ...]
    world: World
    bindings: tuple[Binding, ...]
    store: ClaimStore
    gold: GoldStaleness
    labels: tuple[dict[str, Any], ...]

    @property
    def length(self) -> int:
        return len(self.log)

    def change_types(self) -> dict[tuple[str, int], str]:
        """(binding ID, version) -> change type, for every label that is not `untouched`."""
        return {(x["binding_id"], x["version"]): x["change_type"] for x in self.labels
                if x["change_type"] != "untouched"}

    def focus_macros(self) -> dict[tuple[str, int], str]:
        """(focus binding ID, version) -> macro name of the message at that version."""
        return {(r.macro.focus, r.version): r.macro.name for r in self.log if r.macro}


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def read_points(seq_dir: Path, schedule: str) -> list[int]:
    """The distinct read versions of a stored schedule file, ascending."""
    path = Path(seq_dir) / "schedules" / f"{schedule}.jsonl"
    if not path.is_file():
        raise GoldSequenceError(f"{seq_dir.name}: no schedule {schedule}")
    return sorted({int(r["read_version"]) for r in _jsonl(path)})


def load_gold_sequence(seq_dir: Path, *, check_stored_graph: bool = True,
                       check_labels: bool = True,
                       tag_exists: Callable[[], bool] | None = None) -> GoldSequence:
    """A development sequence, or a held-out one once the preregistration tag exists
    (`splits.split_open`; `tag_exists` defaults to `splits.preregistration_tag_exists`)."""
    seq_dir = Path(seq_dir)
    meta = json.loads((seq_dir / "meta.json").read_text(encoding="utf-8"))
    if not split_open(meta.get("split"), tag_exists):
        raise GoldSequenceError(f"{seq_dir.name} is in split {meta.get('split')!r}; "
                                "development only (held-out after the preregistration tag)")
    sid = meta["sequence_id"]
    log = tuple(LogRecord.from_record(r) for r in _jsonl(seq_dir / "events.jsonl"))
    if [r.version for r in log] != list(range(1, len(log) + 1)):
        raise GoldSequenceError(f"{sid}: event log versions are not 1..{len(log)}")
    world = world_of(load_family(meta["family"]))
    bindings = tuple(Binding(b["template"], b["subject"], b.get("predicate"))
                     for b in _jsonl(seq_dir / "bindings.jsonl"))
    raw_ids = [b["binding_id"] for b in _jsonl(seq_dir / "bindings.jsonl")]
    if [b.binding_id for b in bindings] != raw_ids:
        raise GoldSequenceError(f"{sid}: binding IDs do not match their fields")
    store = gold.build_store(log, sid, validate=None)
    if check_stored_graph:
        stored = _jsonl(seq_dir / "graph" / "changesets.jsonl")
        built = [cs.to_record() for cs in store.changesets()]
        if len(stored) != len(built):
            raise GoldSequenceError(f"{sid}: {len(built)} change sets from the log, "
                                    f"{len(stored)} stored")
        for a, b in zip(built, stored, strict=True):
            if json.loads(json.dumps(a)) != b:
                raise GoldSequenceError(f"{sid}: change set of version {a.get('version')} "
                                        "differs from the stored graph")
    gs = gold_staleness(log, world, bindings)
    labels = tuple(_jsonl(seq_dir / "labels.jsonl"))
    if check_labels:
        def key(x):
            return {k: x[k] for k in LABEL_KEYS}

        if [key(x) for x in gs.labels] != [key(x) for x in labels]:
            raise GoldSequenceError(f"{sid}: labels.jsonl differs from the gold staleness "
                                    "recomputed from the event log")
    return GoldSequence(sid, meta["family"], int(meta["world"]["setup_length"]),
                        meta["primary_schedule"], log, world, bindings, store, gs, labels)
