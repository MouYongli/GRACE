"""The paired rows of each hypothesis, read from the records of run directories.

One row per paired unit, as the protocol defines it (section 7, "Unit and response"):

- H2a: one row per (read point, view) instance that is fresh for both strategies;
  d = over-marked indicator of the first strategy minus that of the second. On extracted graphs
  only bound instances enter, each extracted view once (the first record of a view, as in the
  development analysis of E008).
- H2b: one row per instance that is stale according to the event log; d = miss indicator of the
  first strategy minus that of the second (a binding with no extracted counterpart is a miss).
- H1a, H1b: one row per read of the registered population; d = value of the first system minus
  value of the second on the same read (an invalid output has the value 0).
- H2c: one row per answer-stale event; d = 1 for a type C2, C3 or C4, else 0, minus 0.5.

Pairing is strict (protocol section 11): a read or an instance of one system without a
counterpart in the other raises `UnpairedError`. Nothing is dropped to make a pair.

Record shapes are those of the development runs: `instances.jsonl` of the replay probe (E003,
E008), `scores.jsonl` of a score run, `events.jsonl` and `histories.jsonl` of the
natural-staleness probe (E009).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from grace.eval.analysis.metrics import ablation_a as gold_graphs
from grace.eval.analysis.metrics import ablation_a_extracted as extracted_graphs

STALE = gold_graphs.STALE
H2C_TYPES = ("C2", "C3", "C4")
H2C_THRESHOLD = 0.5
H1B_QUESTION_TYPES = ("changed", "uniform", "presupposition", "abstention")
H1A_METRIC = "f1"
H1B_METRIC = "value"


class UnpairedError(ValueError):
    """A read or an instance of one system has no counterpart in the other."""


@dataclass(frozen=True)
class Rows:
    """Paired rows of one analysis: `d[i]` belongs to row `keys[i]` of cluster `cluster[i]`.
    `histories`: every history of the run's population; `clusters`: every cluster of it (also
    those without a row). `detail`: counts that are reported with the analysis."""

    keys: tuple[str, ...]
    d: tuple[float, ...]
    cluster: tuple[str, ...]
    histories: frozenset[str]
    clusters: frozenset[str]
    detail: dict[str, Any] = field(default_factory=dict)


def pair_keys(first: Iterable[str], second: Iterable[str], names: Sequence[str]) -> list[str]:
    """The common keys in the order of `first`; an error unless both sides have the same keys."""
    a, b = list(first), list(second)
    for name, keys in zip(names, (a, b), strict=True):
        duplicates = [k for k, c in Counter(keys).items() if c > 1]
        if duplicates:
            raise UnpairedError(f"{name}: {len(duplicates)} keys occur more than once, "
                                f"for example {sorted(duplicates)[:3]}")
    only_a, only_b = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    if only_a or only_b:
        raise UnpairedError(
            f"unpaired rows: {len(only_a)} only in {names[0]} (for example {only_a[:3]}), "
            f"{len(only_b)} only in {names[1]} (for example {only_b[:3]}); "
            "a paired analysis does not drop them")
    return a


# ---------------------------------------------------------------------------------------------
# H2a and H2b: instances of the replay probe


def _instance(row: Mapping[str, Any]) -> str:
    return f"{row['history_id']}|v{row['version']}|{row['binding_id']}|{row['view_id']}"


def _arm(row: Mapping[str, Any], arm: str, entry: Callable[..., Any]) -> Any:
    if arm not in row["arms"]:
        raise UnpairedError(f"{_instance(row)}: no record of the strategy {arm}")
    return entry(row, arm)


def _population(rows: Sequence[Mapping[str, Any]]) -> tuple[frozenset[str], frozenset[str]]:
    return (frozenset(r["history_id"] for r in rows), frozenset(r["family"] for r in rows))


def h2a_rows(instances: Sequence[Mapping[str, Any]], first: str, second: str, *,
             extracted: bool) -> Rows:
    """Over-marking of `first` minus `second` over the instances fresh for both strategies."""
    entry = extracted_graphs.arm_entry if extracted else gold_graphs.arm_entry
    keys, d, cluster = [], [], []
    seen: set[tuple] = set()
    fresh = Counter()
    considered = 0
    for row in instances:
        if extracted:
            if not row["bound"]:
                continue
            view = (row["history_id"], row["version"], row["view_id"])
            if view in seen:                 # each extracted view once
                continue
            seen.add(view)
        considered += 1
        a, b = _arm(row, first, entry), _arm(row, second, entry)
        if a is None or b is None:
            raise UnpairedError(f"{_instance(row)}: the instance has a record for only one of "
                                f"{first} and {second}")
        fresh_a, fresh_b = a["ref"] not in STALE, b["ref"] not in STALE
        fresh[first] += fresh_a
        fresh[second] += fresh_b
        if not (fresh_a and fresh_b):
            continue
        keys.append(_instance(row))
        d.append(float(bool(a["over"])) - float(bool(b["over"])))
        cluster.append(str(row["family"]))
    histories, clusters = _population(instances)
    return Rows(tuple(keys), tuple(d), tuple(cluster), histories, clusters,
                {"instances": considered, "fresh": {first: fresh[first], second: fresh[second]},
                 "fresh_for_both": len(keys),
                 "same_fresh_instances": fresh[first] == fresh[second] == len(keys)})


def h2b_rows(instances: Sequence[Mapping[str, Any]], first: str, second: str) -> Rows:
    """End-to-end miss of `first` minus `second` over the instances stale by the event log."""
    keys, d, cluster = [], [], []
    missed = Counter()
    for row in instances:
        if row["gold"] not in STALE:
            continue
        miss = []
        for arm in (first, second):
            e = _arm(row, arm, extracted_graphs.arm_entry)
            miss.append(float(not (e and e["reflects"])))    # no extracted counterpart: a miss
            missed[arm] += int(miss[-1])
        keys.append(_instance(row))
        d.append(miss[0] - miss[1])
        cluster.append(str(row["family"]))
    histories, clusters = _population(instances)
    return Rows(tuple(keys), tuple(d), tuple(cluster), histories, clusters,
                {"stale_by_event_log": len(keys), "missed": dict(missed)})


# ---------------------------------------------------------------------------------------------
# H1a and H1b: reads of two score runs


def read_values(scores: Iterable[Mapping[str, Any]], hypothesis: str
                ) -> dict[str, tuple[float, str, str]]:
    """read ID -> (value, cluster, history) over the registered population of one score run.

    H1a: the reads that carry the registered token-F1 (`f1`: LoCoMo categories 1 to 4); cluster
    and history are the conversation, the part of the read ID before `:`. H1b: the reads of the
    four registered question types; cluster = scenario family. An invalid output has the value
    0."""
    out: dict[str, tuple[float, str, str]] = {}
    for row in scores:
        if hypothesis == "H1a":
            if H1A_METRIC not in row:
                continue
            value = row[H1A_METRIC]
            history = cluster = str(row["read_id"]).split(":")[0]
        elif hypothesis == "H1b":
            if row["question_type"] not in H1B_QUESTION_TYPES:
                continue
            value, cluster, history = row[H1B_METRIC], str(row["family"]), str(row["history_id"])
        else:
            raise ValueError(f"no read population for {hypothesis!r}")
        if row["read_id"] in out:
            raise UnpairedError(f"read {row['read_id']} occurs more than once in one run")
        invalid = row.get("output") == "invalid" or value is None
        out[str(row["read_id"])] = (0.0 if invalid else float(value), cluster, history)
    return out


def read_rows(first: Mapping[str, tuple[float, str, str]],
              second: Mapping[str, tuple[float, str, str]], names: Sequence[str]) -> Rows:
    """Paired reads of two systems; `detail["values"]` keeps (first, second) per row."""
    keys = pair_keys(first, second, names)
    for k in keys:
        if first[k][1:] != second[k][1:]:
            raise UnpairedError(f"read {k}: cluster or history differs between {names[0]} "
                                f"{first[k][1:]} and {names[1]} {second[k][1:]}")
    return Rows(tuple(keys), tuple(first[k][0] - second[k][0] for k in keys),
                tuple(first[k][1] for k in keys),
                frozenset(first[k][2] for k in keys), frozenset(first[k][1] for k in keys),
                {"values": [(first[k][0], second[k][0]) for k in keys],
                 "mean": {names[0]: _mean([first[k][0] for k in keys]),
                          names[1]: _mean([second[k][0] for k in keys])}})


def without_cluster(rows: Rows, name: str) -> Rows:
    """The rows of every cluster except `name` (H1a without conversation conv-30)."""
    keep = [i for i, c in enumerate(rows.cluster) if c != name]
    values = rows.detail.get("values")
    return Rows(tuple(rows.keys[i] for i in keep), tuple(rows.d[i] for i in keep),
                tuple(rows.cluster[i] for i in keep), rows.histories - {name},
                rows.clusters - {name},
                {"values": [values[i] for i in keep]} if values is not None else {})


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


# ---------------------------------------------------------------------------------------------
# H2c: answer-stale events of the natural-staleness probe


def h2c_events(events: Iterable[Mapping[str, Any]], histories: Iterable[Mapping[str, Any]],
               benchmark: str, *, without_family: str | None = None
               ) -> tuple[Rows, dict[str, tuple[int, int]]]:
    """Rows (one per answer-stale event of `benchmark`) and, per history of the run, the counts
    (events of types C2, C3 or C4; all answer-stale events). Every history of the run is a
    cluster, also one without an answer-stale event. `without_family` leaves out the events of
    one template family (the share without the count family)."""
    counts: dict[str, list[int]] = {}
    for h in histories:
        if h["benchmark"] != benchmark:
            continue
        if h["history_id"] in counts:
            raise ValueError(f"history {h['history_id']} occurs more than once")
        counts[str(h["history_id"])] = [0, 0]
    keys, d, cluster = [], [], []
    for i, e in enumerate(events):
        if e["benchmark"] != benchmark or e["outcome"] != "answer":
            continue
        if without_family is not None and e["family"] == without_family:
            continue
        history = str(e["history_id"])
        if history not in counts:
            raise ValueError(f"event of history {history}, which the run does not list")
        hit = e["type"] in H2C_TYPES
        counts[history][0] += hit
        counts[history][1] += 1
        keys.append(f"{history}|event{i}")
        d.append((1.0 if hit else 0.0) - H2C_THRESHOLD)
        cluster.append(history)
    names = frozenset(counts)
    rows = Rows(tuple(keys), tuple(d), tuple(cluster), names, names,
                {"answer_stale_events": len(keys),
                 "events_of_types_c2_c3_c4": sum(c[0] for c in counts.values()),
                 "histories_without_answer_stale_event":
                     sorted(h for h, c in counts.items() if not c[1])})
    return rows, {h: (c[0], c[1]) for h, c in counts.items()}
