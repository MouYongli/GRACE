"""The paired rows of each hypothesis, read from the records of run directories.

One row per paired unit, as the protocol defines it (section 7, "Unit and response"):

- H2a: one row per (read point, view) instance that is fresh for both strategies;
  d = over-marked indicator of the first strategy minus that of the second. On extracted graphs
  only bound instances enter, each extracted view once: records of the same view at the same
  read point must agree on every field used (`ref` and `over` of both strategies), otherwise
  `DuplicateViewError`; the first is kept and the number collapsed is reported.
- H2b: one row per instance that is stale according to the event log; d = miss indicator of the
  first strategy minus that of the second (a binding with no extracted counterpart is a miss).
- H1a, H1b: one row per read of the registered population; d = value of the first system minus
  value of the second on the same read (an invalid output has the value 0).
- H2c: one row per answer-stale event; d = 1 for a type C2, C3 or C4, else 0, minus 0.5.

Pairing is strict (protocol section 11: "The registered implementation of a paired analysis
must fail when a read or an instance of one system has no counterpart in the other; it must not
drop the unpaired row."): `UnpairedError`. Nothing is dropped to make a pair.

Input contracts (the record shapes of the development runs; a formal run must write the same):

- replay probe (E003 on gold graphs, E008 on extracted graphs), `instances.jsonl`: `history_id`,
  `version`, `binding_id`, `view_id`, `family`, `arms` (strategy -> the list of
  `ablation_a.ARM_FIELDS`, or of `ablation_a_extracted.ARM_FIELDS` on extracted graphs, where an
  unbound instance has `null`); on extracted graphs also `bound` and `gold` (staleness by the
  event log). The sequence ID has the form the generator writes,
  `<family>-rho<density>-L<length>-<index>`; the revision density is read from it.
- score run, `scores.jsonl`: `read_id` (`<history or question>@<version>`), `output`, and
  `f1` on the LoCoMo reads of categories 1 to 4 (optionally `category`), or `value`,
  `question_type`, `family`, `history_id` on the controlled sequences.
- judge score run, `scores.jsonl`: `read_id`, `output`, `verdict`, `judge-accuracy`.
- natural-staleness probe (E009), `events.jsonl`: `benchmark`, `history_id`, `outcome`, `type`,
  `family`; `histories.jsonl`: `benchmark`, `history_id`, and optionally `session_ids` (the
  session IDs of the history; needed only for the clusters of histories that share a session,
  and only when no file of session IDs is given).
- replay probe instances also carry `schedule` (`per_turn` in the registered measurement).
- a read of the controlled sequences is named `<sequence>:<schedule>:r<nn>:q<n>@<version>`.
"""

from __future__ import annotations

import functools
import re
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
H1A_CATEGORIES = (1, 2, 3, 4)
H1B_METRIC = "value"
JUDGE_METRIC = "judge-accuracy"
# Protocol section 7, "Soundness check before any number is read": "The six strategies that
# cannot miss by construction (rebuild at every turn, predicate level, claim pattern without and
# with local filters, re-query, `push_confirm`) must show no miss against re-query."
SOUND_STRATEGIES = ("rebuild_every_turn", "predicate_level", "claim_pattern",
                    "claim_pattern_filters", "requery", "push_confirm")
SEQUENCE_ID = re.compile(r"^(?P<family>.+)-rho(?P<density>\d+(?:\.\d+)?)-L\d+-\d+$")


class UnpairedError(ValueError):
    """A read or an instance of one system has no counterpart in the other."""

    def __init__(self, message: str, summary: str | None = None) -> None:
        super().__init__(message)
        self.summary = summary or message


class DuplicateViewError(ValueError):
    """Two records of one extracted view at one read point disagree on a field that is used."""


class InputShapeError(ValueError):
    """A record file is not of the kind the input asks for."""


def _explicit(reader: Callable[..., Any]) -> Callable[..., Any]:
    """A record that lacks a field of the input contract is an `InputShapeError` that names the
    field, not a `KeyError`."""
    @functools.wraps(reader)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        try:
            return reader(*args, **kwargs)
        except KeyError as error:
            raise InputShapeError(f"{reader.__name__}: a record lacks the field {error} of the "
                                  "input contract (see the module docstring)") from error
    return wrapped


@dataclass(frozen=True)
class Rows:
    """Paired rows of one analysis: `d[i]` belongs to row `keys[i]` of cluster `cluster[i]`.
    `histories`: every history of the run's population; `clusters`: every cluster of it (also
    those without a row). `labels`: per-row labels by name (strata, the two values of a pair).
    `detail`: counts that are reported with the analysis."""

    keys: tuple[str, ...]
    d: tuple[float, ...]
    cluster: tuple[str, ...]
    histories: frozenset[str]
    clusters: frozenset[str]
    labels: dict[str, tuple[Any, ...]] = field(default_factory=dict)
    detail: dict[str, Any] = field(default_factory=dict)

    def subset(self, keep: Callable[[int], bool], *, clusters: Iterable[str] | None = None
               ) -> Rows:
        """The rows `i` with `keep(i)`; the population stays the same unless `clusters` names
        the clusters that remain."""
        index = [i for i in range(len(self.keys)) if keep(i)]
        remaining = self.clusters if clusters is None else frozenset(clusters)
        return Rows(tuple(self.keys[i] for i in index), tuple(self.d[i] for i in index),
                    tuple(self.cluster[i] for i in index), self.histories, remaining,
                    {name: tuple(v[i] for i in index) for name, v in self.labels.items()}, {})

    def without_clusters(self, names: Iterable[str]) -> Rows:
        gone = frozenset(names)
        return self.subset(lambda i: self.cluster[i] not in gone, clusters=self.clusters - gone)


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
        summary = (f"unpaired ({len(only_a)} reads only in {names[0]}, "
                   f"{len(only_b)} only in {names[1]})")
        raise UnpairedError(
            f"{summary}; for example {only_a[:3]} and {only_b[:3]}; "
            "a paired analysis does not drop them", summary)
    return a


def density_of(history_id: str, family: str | None = None) -> str | None:
    """Revision density of a controlled sequence from its generator ID, or None when the ID is
    not of that form (or names another family)."""
    match = SEQUENCE_ID.match(history_id)
    if not match or (family is not None and match["family"] != family):
        return None
    return match["density"]


# ---------------------------------------------------------------------------------------------
# H2a and H2b: instances of the replay probe


def _instance(row: Mapping[str, Any]) -> str:
    return f"{row['history_id']}|v{row['version']}|{row['binding_id']}|{row['view_id']}"


def _arm(row: Mapping[str, Any], arm: str, entry: Callable[..., Any]) -> Any:
    if arm not in row["arms"]:
        raise UnpairedError(f"{_instance(row)}: no record of the strategy {arm}",
                            f"unpaired (an instance has no record of the strategy {arm})")
    return entry(row, arm)


def _flag(row: Mapping[str, Any], entry: Mapping[str, Any], name: str) -> bool:
    """A field that is used as an indicator must be a boolean (not null, not a number)."""
    if not isinstance(entry[name], bool):
        raise InputShapeError(f"{_instance(row)}: `{name}` is {entry[name]!r}, not a boolean")
    return entry[name]


def _population(rows: Sequence[Mapping[str, Any]]) -> tuple[frozenset[str], frozenset[str]]:
    """Histories and families of all instances; the family of an instance must be the family
    its sequence ID names."""
    for r in rows:
        named = SEQUENCE_ID.match(str(r["history_id"]))
        if named and named["family"] != str(r["family"]):
            raise InputShapeError(f"{_instance(r)}: family {r['family']!r}, but the sequence "
                                  f"ID names {named['family']!r}")
    return (frozenset(str(r["history_id"]) for r in rows),
            frozenset(str(r["family"]) for r in rows))


@_explicit
def check_kind(instances: Sequence[Mapping[str, Any]], *, extracted: bool) -> None:
    """Gold-graph and extracted-graph probe runs differ in their records; a swapped input is an
    error with a message that says so."""
    if not instances:
        raise InputShapeError("no instance record")
    has_bound = "bound" in instances[0]
    if extracted and not has_bound:
        raise InputShapeError("the run given for extracted graphs has gold-graph records (no "
                              "field `bound`): are the gold and the extracted run swapped?")
    if not extracted and has_bound:
        raise InputShapeError("the run given for gold graphs has extracted-graph records "
                              "(field `bound`): are the gold and the extracted run swapped?")


@_explicit
def schedules(instances: Iterable[Mapping[str, Any]]) -> list[str]:
    """The read schedules the instances of a replay probe run name."""
    return sorted({str(row["schedule"]) for row in instances})


@_explicit
def soundness(instances: Iterable[Mapping[str, Any]], *, extracted: bool) -> dict[str, int]:
    """Misses against re-query of each strategy that cannot miss by construction (field `missed`
    of the strategy's record; an unbound instance has no record and no re-query)."""
    entry = extracted_graphs.arm_entry if extracted else gold_graphs.arm_entry
    misses = dict.fromkeys(SOUND_STRATEGIES, 0)
    for row in instances:
        for arm in SOUND_STRATEGIES:
            if arm not in row["arms"]:
                raise InputShapeError(f"{_instance(row)}: no record of the strategy {arm}; the "
                                      "soundness check needs all six")
            e = entry(row, arm)
            if e is not None and _flag(row, e, "missed"):
                misses[arm] += 1
    return misses


@_explicit
def h2a_rows(instances: Sequence[Mapping[str, Any]], first: str, second: str, *,
             extracted: bool) -> Rows:
    """Over-marking of `first` minus `second` over the instances fresh for both strategies.
    Protocol section 7: "The H2a contrast is computed over the instances that are fresh for both
    strategies (the intersection). [...] if they differ on held-out data, the sizes of both sets
    and of the intersection are reported." """
    check_kind(instances, extracted=extracted)
    entry = extracted_graphs.arm_entry if extracted else gold_graphs.arm_entry
    keys, d, cluster, density = [], [], [], []
    seen: dict[tuple, tuple] = {}
    fresh = Counter()
    considered = collapsed = 0
    for row in instances:
        if extracted and not row["bound"]:
            continue
        a, b = _arm(row, first, entry), _arm(row, second, entry)
        if a is None or b is None:
            raise UnpairedError(
                f"{_instance(row)}: the instance has a record for only one of {first} and "
                f"{second}", f"unpaired (an instance has a record for only one of {first} and "
                             f"{second})")
        if extracted:
            view = (row["history_id"], row["version"], row["view_id"])
            used = (a["ref"], _flag(row, a, "over"), b["ref"], _flag(row, b, "over"))
            if view in seen:                 # each extracted view once
                if seen[view] != used:
                    raise DuplicateViewError(
                        f"{_instance(row)}: two records of the extracted view {view} disagree "
                        f"on ref or over of {first} or {second}: {seen[view]} and {used}")
                collapsed += 1
                continue
            seen[view] = used
        considered += 1
        fresh_a, fresh_b = a["ref"] not in STALE, b["ref"] not in STALE
        fresh[first] += fresh_a
        fresh[second] += fresh_b
        if not (fresh_a and fresh_b):
            continue
        keys.append(_instance(row))
        d.append(float(_flag(row, a, "over")) - float(_flag(row, b, "over")))
        cluster.append(str(row["family"]))
        density.append(density_of(str(row["history_id"]), str(row["family"])))
    histories, clusters = _population(instances)
    return Rows(tuple(keys), tuple(d), tuple(cluster), histories, clusters,
                {"density": tuple(density)},
                {"instances": considered, "fresh": {first: fresh[first], second: fresh[second]},
                 "fresh_for_both": len(keys),
                 "same_fresh_instances": fresh[first] == fresh[second] == len(keys),
                 "records_of_an_already_counted_view_collapsed": collapsed})


@_explicit
def h2b_rows(instances: Sequence[Mapping[str, Any]], first: str, second: str) -> Rows:
    """End-to-end miss of `first` minus `second` over the instances stale by the event log."""
    check_kind(instances, extracted=True)
    keys, d, cluster, density, level = [], [], [], [], []
    missed = Counter()
    for row in instances:
        if row["gold"] not in STALE:
            continue
        miss = []
        for arm in (first, second):
            e = _arm(row, arm, extracted_graphs.arm_entry)
            # a binding with no extracted counterpart (no record) is a miss
            miss.append(float(e is None or not _flag(row, e, "reflects")))
            missed[arm] += int(miss[-1])
        keys.append(_instance(row))
        d.append(miss[0] - miss[1])
        cluster.append(str(row["family"]))
        density.append(density_of(str(row["history_id"]), str(row["family"])))
        level.append(row["gold"])
    histories, clusters = _population(instances)
    return Rows(tuple(keys), tuple(d), tuple(cluster), histories, clusters,
                {"density": tuple(density), "staleness": tuple(level)},
                {"stale_by_event_log": len(keys), "missed": dict(missed)})


# ---------------------------------------------------------------------------------------------
# H1a and H1b: reads of two score runs


@dataclass(frozen=True)
class Reads:
    """The registered read population of one score run. `values`: read ID -> (value, cluster,
    history); `histories`: every history with any read in the run; `left_out`: reads without a
    value (judge accuracy: the judgement could not be parsed)."""

    values: dict[str, tuple[float, str, str]]
    histories: frozenset[str]
    left_out: frozenset[str] = frozenset()
    schedules: frozenset[str] = frozenset()


@_explicit
def read_values(scores: Iterable[Mapping[str, Any]], hypothesis: str) -> Reads:
    """H1a: the reads that carry the registered token-F1 (`f1`: LoCoMo categories 1 to 4);
    cluster and history are the conversation, the part of the read ID before `:`. When the
    records carry `category`, it is checked: a category 1 to 4 without `f1`, or `f1` on another
    category, is an error. H1b: the reads of the four registered question types; cluster =
    scenario family, which must be the family the sequence ID names; `schedules` collects the
    read schedule of every read of the run. An invalid output has the value 0."""
    out: dict[str, tuple[float, str, str]] = {}
    histories, read_schedules = set(), set()
    for row in scores:
        read = str(row["read_id"])
        if hypothesis == "H1a":
            history = cluster = read.split(":")[0]
            histories.add(history)
            if "category" in row and ((row["category"] in H1A_CATEGORIES)
                                      != (H1A_METRIC in row)):
                raise InputShapeError(f"read {read}: category {row['category']!r} "
                                      f"{'with' if H1A_METRIC in row else 'without'} "
                                      f"`{H1A_METRIC}`")
            if H1A_METRIC not in row:
                continue
            value = row[H1A_METRIC]
        elif hypothesis == "H1b":
            cluster, history = str(row["family"]), str(row["history_id"])
            histories.add(history)
            read_schedules.add(schedule_of(read, history))
            named = SEQUENCE_ID.match(history)
            if named and named["family"] != cluster:
                raise InputShapeError(f"read {read}: family {cluster!r}, but the sequence ID "
                                      f"names {named['family']!r}")
            if row["question_type"] not in H1B_QUESTION_TYPES:
                continue
            value = row[H1B_METRIC]
        else:
            raise ValueError(f"no read population for {hypothesis!r}")
        if read in out:
            raise UnpairedError(f"read {read} occurs more than once in one run")
        out[read] = (_value(read, value, row.get("output")), cluster, history)
    return Reads(out, frozenset(histories), schedules=frozenset(read_schedules))


def _value(read: str, value: Any, output: Any) -> float:
    """The registered value of a read: 0 for an invalid output; otherwise a real number in
    [0, 1]. A missing value on a read whose output is not `invalid`, or a value of another
    type or range, is an error of the input."""
    if output == "invalid":
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise InputShapeError(f"read {read}: the value {value!r} is not a number in [0, 1] "
                              f"(output {output!r})")
    return float(value)


def schedule_of(read_id: str, history: str) -> str:
    """The read schedule of a read of the controlled sequences: the token after the sequence ID
    in `<sequence>:<schedule>:r<nn>:q<n>@<version>`; an empty string when the read ID is not of
    that form."""
    prefix = f"{history}:"
    rest = read_id[len(prefix):] if read_id.startswith(prefix) else ""
    return rest.split(":")[0] if rest.count(":") >= 1 else ""


@_explicit
def judge_values(scores: Iterable[Mapping[str, Any]]) -> Reads:
    """Blind-judge accuracy per LoCoMo read of a judge score run. Protocol section 7: "An
    invalid output counts as wrong for every registered metric." and "A judgement whose own
    output cannot be parsed leaves the denominator and is counted." """
    out: dict[str, tuple[float, str, str]] = {}
    left_out, histories = set(), set()
    for row in scores:
        if JUDGE_METRIC not in row and "verdict" not in row:
            continue
        read = str(row["read_id"])
        history = read.split(":")[0]
        histories.add(history)
        if read in out or read in left_out:
            raise UnpairedError(f"read {read} occurs more than once in one run")
        if row.get("output") != "invalid" and row.get("verdict") == "invalid":
            left_out.add(read)
        else:
            out[read] = (_value(read, row.get(JUDGE_METRIC), row.get("output")), history,
                         history)
    if not out and not left_out:
        raise InputShapeError("not a judge score run: no record carries a verdict")
    return Reads(out, frozenset(histories), frozenset(left_out))


def read_rows(first: Reads, second: Reads, names: Sequence[str]) -> Rows:
    """Paired reads of two systems; the labels `first` and `second` keep the two values."""
    keys = pair_keys(first.values, second.values, names)
    a, b = first.values, second.values
    for k in keys:
        if a[k][1:] != b[k][1:]:
            raise UnpairedError(f"read {k}: cluster or history differs between {names[0]} "
                                f"{a[k][1:]} and {names[1]} {b[k][1:]}")
    if first.histories != second.histories:
        raise UnpairedError(
            f"the runs of {names[0]} and {names[1]} cover different histories",
            f"unpaired ({len(first.histories - second.histories)} histories only in "
            f"{names[0]}, {len(second.histories - first.histories)} only in {names[1]})")
    return Rows(tuple(keys), tuple(a[k][0] - b[k][0] for k in keys),
                tuple(a[k][1] for k in keys), first.histories,
                frozenset(a[k][1] for k in keys),
                {"first": tuple(a[k][0] for k in keys), "second": tuple(b[k][0] for k in keys),
                 "history": tuple(a[k][2] for k in keys)},
                {"mean": {names[0]: _mean([a[k][0] for k in keys]),
                          names[1]: _mean([b[k][0] for k in keys])}})


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


# ---------------------------------------------------------------------------------------------
# H2c: answer-stale events of the natural-staleness probe


@_explicit
def h2c_histories(histories: Iterable[Mapping[str, Any]], benchmark: str
                  ) -> dict[str, Mapping[str, Any]]:
    out: dict[str, Mapping[str, Any]] = {}
    for h in histories:
        if h["benchmark"] != benchmark:
            continue
        if str(h["history_id"]) in out:
            raise ValueError(f"history {h['history_id']} occurs more than once")
        out[str(h["history_id"])] = h
    return out


@_explicit
def h2c_events(events: Iterable[Mapping[str, Any]], histories: Iterable[str], benchmark: str,
               *, without_family: str | None = None, known: Iterable[str] | None = None
               ) -> tuple[Rows, dict[str, tuple[int, int]]]:
    """Rows (one per answer-stale event of `benchmark` in the given histories) and, per history,
    the counts (events of types C2, C3 or C4; all answer-stale events). Every history given is
    a cluster, also one without an answer-stale event. Events of other histories of the
    benchmark are left to the caller (other strata). `without_family` leaves out the events of
    one template family (the share without the count family). `known`: every history the run
    lists; an event of the benchmark whose history is not among them is an error."""
    counts: dict[str, list[int]] = {str(h): [0, 0] for h in histories}
    listed = None if known is None else {str(h) for h in known}
    keys, d, cluster = [], [], []
    for i, e in enumerate(events):
        if e["benchmark"] != benchmark:
            continue
        if listed is not None and str(e["history_id"]) not in listed:
            raise InputShapeError(f"event of history {e['history_id']}, which histories.jsonl "
                                  "does not list")
        if e["outcome"] != "answer":
            continue
        if without_family is not None and e["family"] == without_family:
            continue
        history = str(e["history_id"])
        if history not in counts:
            continue
        hit = e["type"] in H2C_TYPES
        counts[history][0] += hit
        counts[history][1] += 1
        keys.append(f"{history}|event{i}")
        d.append((1.0 if hit else 0.0) - H2C_THRESHOLD)
        cluster.append(history)
    names = frozenset(counts)
    rows = Rows(tuple(keys), tuple(d), tuple(cluster), names, names, {},
                {"answer_stale_events": len(keys),
                 "events_of_types_c2_c3_c4": sum(c[0] for c in counts.values()),
                 "histories_without_answer_stale_event":
                     sorted(h for h, c in counts.items() if not c[1])})
    return rows, {h: (c[0], c[1]) for h, c in counts.items()}


def session_clusters(sessions: Mapping[str, Sequence[str]]) -> dict[str, str]:
    """history -> cluster name, where histories that share at least one session ID are joined
    transitively (protocol section 7, "Overlapping histories"). `sessions`: history -> its
    session IDs. A cluster is named after its smallest history ID."""
    parent = {h: h for h in sessions}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    owner: dict[str, str] = {}
    for name in sorted(sessions):
        for session in sessions[name]:
            if session in owner:
                a, b = sorted((find(owner[session]), find(name)))
                parent[b] = a
            else:
                owner[session] = name
    return {h: find(h) for h in sessions}
