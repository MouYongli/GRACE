"""E015, ablation F: vocabulary policies of the writer (files only).

Readouts of writer runs under the arms of ablation F (frozen vocabulary with aliases, inline local
extension, local extension with the vocabulary-maintenance call of T032). Everything here reads
run files (writer states, change sets, call ledgers, update records, gold graphs of the controlled
sequences); nothing imports engine code (structure.md).

- **Frozen vocabularies** (`build_frozen_vocabularies`): the alias tables of the frozen arms, built
  from the writer-added predicates of earlier development ingests by a mechanical lexical rule
  (`alias_key`), so that no hand choice and no evaluation readout enters them.
- **Schema growth** (`schema_growth`): distinct predicates per history over time, from a writer
  state (`writer.json`) and the history length.
- **Write cost** (`write_cost`): writer and maintenance tokens per history (ledger category W).
- **Maintenance calls** (`maintenance_summary`, `trigger_precision`): outcomes of the calls and
  the share of calls that committed a merge judged to join truly equivalent expressions.
- **Linking on controlled sequences** (`linking`): on anchor-matched claim occurrences (same
  message, object and subject as a gold occurrence; E006's matcher), the share whose predicate is
  equivalent to the gold predicate, and the share of repeat occurrences of a gold predicate that
  land on the same writer predicate as its first occurrence.
- **Intervals** (`ratio_bootstrap`, `paired_ratio_bootstrap`, `paired_mean_bootstrap`):
  percentile bootstrap over clusters (histories, sequences or families).
"""

from __future__ import annotations

import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

# ---------------------------------------------------------------------------------------------
# Frozen vocabularies

_TOKEN = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
AUXILIARIES = frozenset({"has", "have", "is", "are", "does"})


def name_tokens(name: str) -> list[str]:
    """Lower-case tokens of a lowerCamelCase predicate name (`hasHobby` -> has, hobby)."""
    return [t.lower() for t in _TOKEN.findall(name)]


def _stem(token: str) -> str:
    """Third-person and plural `s` only: lives -> live, hobbies -> hobby; tense is kept
    (lived stays lived), because a past-tense name is not the same claim as a present one."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def alias_key(name: str) -> tuple[str, ...]:
    """The lexical key of the alias rule: tokens, a leading auxiliary (has, is, ...) dropped
    when other tokens remain, each token without a third-person or plural `s`. Two names with
    the same key are treated as the same predicate (`livesIn`, `liveIn`; `hasHobby`, `hobbies`)."""
    tokens = name_tokens(name)
    if len(tokens) > 1 and tokens[0] in AUXILIARIES:
        tokens = tokens[1:]
    return tuple(_stem(t) for t in tokens)


def added_counts(states: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per writer-added predicate name over many writer states: `histories` (states that added
    it), `uses` (accepted items on it) and `exclusive` (how often the writer proposed it single
    and multi). Seed predicates (never in `added`) are not counted."""
    out: dict[str, dict[str, Any]] = {}
    for state in states:
        vocabulary = state["vocabulary"]
        uses = vocabulary.get("uses", {})
        for item in vocabulary.get("added", ()):
            entry = out.setdefault(item["name"], {"histories": 0, "uses": 0,
                                                  "exclusive": Counter()})
            entry["histories"] += 1
            entry["uses"] += int(uses.get(item["name"], 0))
            entry["exclusive"][bool(item["exclusive"])] += 1
    return out


def build_frozen_vocabularies(states: Sequence[Mapping[str, Any]],
                              seed: Mapping[str, Any], *, core_size: int,
                              min_histories: int) -> dict[str, Any]:
    """The two frozen vocabularies of ablation F from the writer states of earlier ingests.

    `seed` is the seed predicate table (`{version, predicates: {name: {exclusive}}, aliases}`).

    - `seed_aliases`: the seed predicates and seed aliases, plus every writer-added name used in
      at least `min_histories` histories whose `alias_key` equals the key of a seed predicate.
    - `core_aliases`: the seed plus a frozen core of the most widespread writer-added names
      (by histories, then uses, then name), one per alias key, until the vocabulary holds
      `core_size` predicates; each core predicate takes the exclusivity the writer proposed most
      often (ties: multi-valued, the side that never supersedes). Every other name used in at
      least `min_histories` histories whose key equals the key of a vocabulary predicate becomes
      an alias of it.

    Returns both tables in the predicate-file shape, plus a construction record."""
    counts = added_counts(states)
    seed_preds = dict(seed["predicates"])
    seed_aliases = dict(seed.get("aliases") or {})
    order = sorted(counts, key=lambda n: (-counts[n]["histories"], -counts[n]["uses"], n))
    frequent = [n for n in order if counts[n]["histories"] >= min_histories]

    def aliases_into(predicates: Mapping[str, Any]) -> dict[str, str]:
        by_key = {alias_key(p): p for p in predicates}
        out = {}
        for name in frequent:
            target = by_key.get(alias_key(name))
            if target is not None and name not in predicates:
                out[name] = target
        return out

    seed_extra = aliases_into(seed_preds)
    core: dict[str, dict[str, bool]] = dict(seed_preds)
    keys = {alias_key(p) for p in core}
    for name in order:
        if len(core) >= core_size:
            break
        key = alias_key(name)
        if key in keys or name in core:
            continue
        ex = counts[name]["exclusive"]
        core[name] = {"exclusive": ex[True] > ex[False]}
        keys.add(key)
    core_extra = aliases_into(core)
    record = {
        "states": len(states), "added_names": len(counts), "min_histories": min_histories,
        "frequent_names": len(frequent), "core_size": core_size,
        "core_added": [n for n in core if n not in seed_preds],
        "seed_rule_aliases": seed_extra, "core_rule_aliases": core_extra,
        "counts": {n: {"histories": counts[n]["histories"], "uses": counts[n]["uses"]}
                   for n in core if n in counts},
    }
    return {
        "seed_aliases": {"predicates": seed_preds, "aliases": {**seed_aliases, **seed_extra}},
        "core_aliases": {"predicates": core, "aliases": {**seed_aliases, **core_extra}},
        "record": record,
    }


# ---------------------------------------------------------------------------------------------
# Schema growth and write cost


def schema_growth(state: Mapping[str, Any], n_messages: int,
                  points: Sequence[float] = (0.25, 0.5, 0.75, 1.0)) -> dict[str, Any]:
    """Schema growth of one history from its writer state.

    `added_at`: predicates the history added (inline or by the maintenance call) by the given
    fractions of its messages; `aliases_at`: aliases the call committed; `distinct_used`:
    predicates with at least one accepted item at the end (seed predicates included);
    `accepted_items`: accepted claim items."""
    vocabulary = state["vocabulary"]
    added = vocabulary.get("added", ())
    aliases = vocabulary.get("aliases", ())
    uses = vocabulary.get("uses", {})

    def upto(items, fraction):
        limit = fraction * n_messages
        return sum(1 for i in items if i["version"] <= limit)

    return {
        "n_messages": n_messages,
        "added": len(added),
        "added_at": {f"{p:g}": upto(added, p) for p in points},
        "aliases": len(aliases),
        "aliases_at": {f"{p:g}": upto(aliases, p) for p in points},
        "splits": len(vocabulary.get("splits", ())),
        "distinct_used": sum(1 for v in uses.values() if v),
        "accepted_items": sum(int(v) for v in uses.values()),
    }


W_CALL_TYPES = ("extract", "vocabulary")


def write_cost(calls: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per history: input and output tokens and calls of the write path (call types `extract`
    and `vocabulary`; ledger category W), split by call type."""
    out: dict[str, dict[str, Any]] = defaultdict(lambda: {"input": 0, "output": 0, "calls": 0,
                                                          "by_type": {}})
    for c in calls:
        kind = c.get("call_type")
        if kind not in W_CALL_TYPES:
            continue
        h = out[c["history_id"]]
        t = h["by_type"].setdefault(kind, {"input": 0, "output": 0, "calls": 0})
        for d in (h, t):
            d["input"] += int(c.get("input_tokens") or 0)
            d["output"] += int(c.get("output_tokens") or 0)
            d["calls"] += 1
    return {k: dict(v) for k, v in sorted(out.items())}


# Near-synonym clusters named in D011 (from inspection of the shared ingests). A held-back check
# only: nothing in E015 is built or tuned on them.
D011_CLUSTERS = {
    "plans": ("plansToExplore", "plansToVisit", "plansToTry", "wantsToTry"),
    "injury": ("hasInjury", "injury", "hadAccident"),
    "visits": ("visited", "wentTo", "attended"),
    "interests": ("hasHobby", "hasInterest", "isInterestedIn", "likes"),
}


def cluster_fragmentation(states: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Per D011 cluster: histories that use at least one member (accepted items, after alias
    resolution) and the mean number of distinct members they use (1 = no fragmentation)."""
    out = {}
    states = list(states)
    for name, members in D011_CLUSTERS.items():
        used = []
        for s in states:
            uses = s["vocabulary"].get("uses", {})
            k = sum(1 for m in members if uses.get(m))
            if k:
                used.append(k)
        out[name] = {"histories": len(used),
                     "mean_distinct": sum(used) / len(used) if used else None}
    return out


# ---------------------------------------------------------------------------------------------
# Maintenance calls

MERGE_KINDS = ("alias",)


def maintenance_calls(states: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Every maintenance call record of the given writer states, in history order."""
    out = []
    for state in states:
        out += list((state.get("vocabulary_maintenance") or {}).get("calls", ()))
    return out


def merge_pairs(call: Mapping[str, Any]) -> list[tuple[str, str]]:
    """(expression, existing predicate) pairs a committed call merged: an `alias` proposal
    joins the candidate to an existing predicate. A `new` proposal under another name and a
    split join the candidate only to a predicate created by the same call, so they merge no
    existing expressions; they are counted, not judged."""
    if call.get("outcome") != "committed":
        return []
    proposal = call.get("proposal") or {}
    if proposal.get("kind") == "alias":
        return [(call["candidate"]["normalised"] or call["candidate"]["predicate"],
                 str(call.get("used")))]
    return []


def maintenance_summary(calls: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    kinds = Counter()
    for c in calls:
        if c.get("outcome") == "committed":
            kinds[(c.get("proposal") or {}).get("kind")] += 1
    return {
        "calls": len(calls),
        "by_trigger": dict(sorted(Counter(c.get("trigger") for c in calls).items())),
        "by_outcome": dict(sorted(Counter(c.get("outcome") for c in calls).items())),
        "committed_by_kind": dict(sorted(kinds.items())),
        "rejected_reasons": dict(sorted(Counter(
            str(c.get("reason")).split(":")[0] for c in calls
            if c.get("outcome") == "rejected").items())),
        "input_tokens": sum(int(c.get("input_tokens") or 0) for c in calls),
        "output_tokens": sum(int(c.get("output_tokens") or 0) for c in calls),
    }


def trigger_precision(calls: Sequence[Mapping[str, Any]],
                      verdicts: Mapping[tuple[str, int, str, str], str]) -> dict[str, Any]:
    """Share of calls whose committed proposal merged truly equivalent expressions.

    `verdicts` maps (history_id, version, expression, target) of every merge pair to `same`,
    `different` or `invalid` (how they were judged is the caller's: the E006 predicate judge on
    the candidate's quote, or gold predicates on the controlled sequences)."""
    merges = same = 0
    for c in calls:
        pairs = merge_pairs(c)
        if not pairs:
            continue
        merges += 1
        if all(verdicts[(c["history_id"], int(c["version"]), e, t)] == "same" for e, t in pairs):
            same += 1
    n = len(calls)
    return {"calls": n, "merges": merges, "merges_same": same,
            "precision": same / n if n else None,
            "merge_precision": same / merges if merges else None}


# ---------------------------------------------------------------------------------------------
# Linking on controlled sequences


def linking(pairs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Linking readouts over anchor-matched pairs of one or more sequences.

    Each pair: `sequence`, `message_id` (ordered within a sequence), `gold_predicate`,
    `writer_predicate`, `equivalent` (the writer predicate denotes the gold one, E006's
    predicate matcher). `gold`: equivalent pairs / pairs. `consistency`: per (sequence, gold
    predicate), the occurrences after the first anchor-matched one, and how many of them are on
    the writer predicate of that first occurrence."""
    n = sum(1 for _ in pairs)
    eq = sum(1 for p in pairs if p["equivalent"])
    first: dict[tuple[str, str], str] = {}
    repeats = same = 0
    for p in sorted(pairs, key=lambda p: (p["sequence"], p["message_id"])):
        key = (p["sequence"], p["gold_predicate"])
        if key not in first:
            first[key] = p["writer_predicate"]
            continue
        repeats += 1
        same += p["writer_predicate"] == first[key]
    return {"anchor_pairs": n, "equivalent": eq, "gold": eq / n if n else None,
            "repeats": repeats, "repeats_same": same,
            "consistency": same / repeats if repeats else None,
            "gold_predicates": len(first)}


# ---------------------------------------------------------------------------------------------
# Intervals


def _percentile(stats: list[float]) -> list[float]:
    stats = sorted(stats)
    return [stats[int(0.025 * (len(stats) - 1))], stats[int(0.975 * (len(stats) - 1))]]


def ratio_bootstrap(num: Mapping[str, float], den: Mapping[str, float], *,
                    resamples: int = 10_000, seed: int = 0) -> dict[str, Any]:
    """Pooled ratio sum(num) / sum(den) over clusters, with a percentile interval of resampled
    clusters (draws with an empty denominator are skipped)."""
    names = sorted(den)
    total = sum(den.values())
    value = sum(num.get(c, 0) for c in names) / total if total else None
    rng = random.Random(seed)
    stats = []
    for _ in range(resamples):
        draw = [rng.choice(names) for _ in names]
        d = sum(den[c] for c in draw)
        if d:
            stats.append(sum(num.get(c, 0) for c in draw) / d)
    return {"value": value, "ci95": _percentile(stats) if stats else None,
            "clusters": len(names)}


def paired_ratio_bootstrap(a: tuple[Mapping[str, float], Mapping[str, float]],
                           b: tuple[Mapping[str, float], Mapping[str, float]], *,
                           resamples: int = 10_000, seed: int = 0,
                           stat: Callable[[float, float], float] | None = None
                           ) -> dict[str, Any]:
    """Difference of pooled ratios a - b over the same clusters (the same draw for both arms).
    Each side is (numerators, denominators) per cluster."""
    names = sorted(set(a[1]) | set(b[1]))

    def ratio(side, draw):
        d = sum(side[1].get(c, 0) for c in draw)
        return sum(side[0].get(c, 0) for c in draw) / d if d else None

    point_a, point_b = ratio(a, names), ratio(b, names)
    rng = random.Random(seed)
    stats = []
    for _ in range(resamples):
        draw = [rng.choice(names) for _ in names]
        ra, rb = ratio(a, draw), ratio(b, draw)
        if ra is not None and rb is not None:
            stats.append(ra - rb)
    return {"a": point_a, "b": point_b,
            "difference": (point_a - point_b) if None not in (point_a, point_b) else None,
            "ci95": _percentile(stats) if stats else None, "clusters": len(names)}


def paired_mean_bootstrap(a: Mapping[str, float], b: Mapping[str, float], *,
                          resamples: int = 10_000, seed: int = 0) -> dict[str, Any]:
    """Mean of per-unit differences a - b over the units both have (histories), with a
    percentile interval of resampled units."""
    units = sorted(set(a) & set(b))
    diffs = [a[u] - b[u] for u in units]
    if not units:
        return {"n": 0, "a": None, "b": None, "difference": None, "ci95": None}
    rng = random.Random(seed)
    stats = []
    for _ in range(resamples):
        draw = [rng.choice(diffs) for _ in diffs]
        stats.append(sum(draw) / len(draw))
    return {"n": len(units), "a": sum(a[u] for u in units) / len(units),
            "b": sum(b[u] for u in units) / len(units),
            "difference": sum(diffs) / len(diffs), "ci95": _percentile(stats)}


def pooled_f1(counts: Mapping[str, Mapping[str, int]], level: str, draw: Sequence[str]
              ) -> float | None:
    """Micro F1 over the drawn sequences from per-sequence counts (`gold`, `writer`, level)."""
    m = sum(counts[s][level] for s in draw)
    w = sum(counts[s]["writer"] for s in draw)
    g = sum(counts[s]["gold"] for s in draw)
    if not w or not g:
        return None
    p, r = m / w, m / g
    return 2 * p * r / (p + r) if p + r else 0.0


def f1_bootstrap(counts: Mapping[str, Mapping[str, int]], clusters: Mapping[str, str],
                 level: str, *, other: Mapping[str, Mapping[str, int]] | None = None,
                 resamples: int = 10_000, seed: int = 0) -> dict[str, Any]:
    """Micro F1 of `counts` (or the difference to `other` over the same sequences) with a
    percentile interval of resampled clusters of sequences."""
    groups: dict[str, list[str]] = defaultdict(list)
    for s in sorted(counts):
        groups[clusters[s]].append(s)
    names = sorted(groups)

    def value(draw_clusters):
        seqs = [s for c in draw_clusters for s in groups[c]]
        fa = pooled_f1(counts, level, seqs)
        if other is None:
            return fa
        fb = pooled_f1(other, level, seqs)
        return None if fa is None or fb is None else fa - fb

    rng = random.Random(seed)
    stats = [v for _ in range(resamples)
             if (v := value([rng.choice(names) for _ in names])) is not None]
    return {"value": value(names), "ci95": _percentile(stats) if stats else None,
            "clusters": len(names)}
