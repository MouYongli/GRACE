"""E008 metrics: ablation A on extracted graphs, graph-level and end-to-end (event log).

Pure functions over files: the alignment of a writer graph to a gold sequence (E006's
claim-occurrence matching, `graph_sequences`), the end-to-end reflection test, and the summary of
an E008 probe run (`instances.jsonl`, `sequences.jsonl`, `alignment.jsonl`; written by
`grace.cli.ablation_a_extracted`). Nothing here imports the engine (structure.md, analysis rules);
E003's counting, bootstrap and rebuild pricing (`ablation_a`) are reused unchanged.

Definitions (experiment file, Design):

- graph level, per arm: E003's miss, carried and over-marked outcomes against re-query on the
  extracted graph (field `ref` and following);
- end to end: an instance is event-log stale when the generator's gold staleness of the gold
  binding over the interval is `answer` or `citation`; the served writer view after the read
  reflects the change (`reflects`) when the gold witness claims added in the interval are among the
  gold claims its witnesses map to and the removed ones are not (answer staleness), or the
  evidence messages added are cited and the removed ones are not (citation staleness). Not
  reflected = end-to-end miss; `q_reflects` (re-query of the writer view at r) false =
  extraction-induced; `q_reflects` true and `reflects` false = detection-induced.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from grace.eval.analysis.metrics import ablation_a as base
from grace.eval.analysis.metrics.graph import PredicateMatcher, WriterGraph
from grace.eval.analysis.metrics.graph_sequences import (
    gold_occurrences,
    match_occurrences,
    writer_occurrences,
)

ARM_FIELDS = ("ref", "decided", "flag", "checked", "maintained", "action", "missed", "carried",
              "over", "agree_answer", "agree_all", "agree_text", "reflects", "reflects_lenient")
STALE = base.STALE
TYPES = base.TYPES
TASK = re.compile(r"^k\d+$")
GOLD_CLAIM = re.compile(r"^c\d+$")
CAUSES = ("unbound", "add_unextracted", "add_not_in_view", "removal_not_reflected",
          "answer_evidence_only", "citation_not_reflected", "other")


# ---------------------------------------------------------------------------------------------
# Alignment (E006's matching; experiment file, Design, "Alignment")


def _majority(counter: Counter) -> Any:
    """Most frequent key; ties broken by the smallest key (deterministic)."""
    if not counter:
        return None
    top = max(counter.values())
    return min(k for k, v in counter.items() if v == top)


def align_sequence(sequence_dir: Path, graph: WriterGraph, bindings: Sequence[Mapping[str, Any]],
                   matcher: PredicateMatcher, representatives: Mapping[str, str],
                   exclude_task_subjects: Iterable[str] = ()) -> dict[str, Any]:
    """Claim map and binding map of one sequence.

    `bindings`: the gold bindings (`binding_id`, `template`, `subject`, `predicate`);
    `representatives`: writer entity -> its representative at the end of the sequence.
    Returns `claim_map` (writer claim -> gold claim, the majority), `claim_candidates` (writer
    claim -> every gold claim it was matched to, for the lenient diagnostic), `binding_map`
    (gold binding ID -> writer (subject, predicate or None), or None when unbound) and coverage
    counts."""
    gold, _ = gold_occurrences(sequence_dir)
    writer, _ = writer_occurrences(graph)
    pairs = match_occurrences(gold, writer, matcher)
    excluded = set(exclude_task_subjects)
    by_claim: dict[str, Counter] = defaultdict(Counter)
    by_pair: dict[tuple[str, str], Counter] = defaultdict(Counter)
    by_task: dict[str, Counter] = defaultdict(Counter)
    for i, j in pairs:
        g, w = gold[i], writer[j]
        claim = graph.claims[w["claim_id"]]
        subject = representatives.get(claim["subject"], claim["subject"])
        by_claim[w["claim_id"]][g["claim_id"]] += 1
        by_pair[(g["subject"], g["predicate"])][(subject, claim["predicate"])] += 1
        if TASK.match(str(g["subject"])) and subject not in excluded:
            by_task[g["subject"]][subject] += 1
    claim_map = {c: _majority(n) for c, n in sorted(by_claim.items())}
    binding_map: dict[str, Any] = {}
    support: dict[str, int] = {}
    for b in bindings:
        if b.get("predicate") is None:
            subject = _majority(by_task.get(b["subject"], Counter()))
            binding_map[b["binding_id"]] = None if subject is None else [subject, None]
            support[b["binding_id"]] = by_task.get(b["subject"], Counter()).get(subject, 0)
        else:
            pair = _majority(by_pair.get((b["subject"], b["predicate"]), Counter()))
            binding_map[b["binding_id"]] = None if pair is None else list(pair)
            counter = by_pair.get((b["subject"], b["predicate"]), Counter())
            support[b["binding_id"]] = counter.get(pair, 0)
            support[b["binding_id"] + ":all"] = sum(counter.values())
    gold_claims = {g["claim_id"] for g in gold}
    candidates = {c: sorted(n) for c, n in sorted(by_claim.items())}
    return {"claim_map": claim_map, "claim_candidates": candidates,
            "binding_map": binding_map, "support": support,
            "counts": {"gold_occurrences": len(gold), "writer_occurrences": len(writer),
                       "matched_pairs": len(pairs), "gold_claims": len(gold_claims),
                       "gold_claims_aligned": len(set(claim_map.values()) & gold_claims),
                       "writer_claims": len(graph.claims), "writer_claims_aligned": len(claim_map),
                       "writer_claims_multi_gold": sum(len(v) > 1 for v in candidates.values()),
                       "bindings": len(bindings),
                       "bindings_bound": sum(v is not None for v in binding_map.values())}}


# ---------------------------------------------------------------------------------------------
# End-to-end reflection


def gold_content(value: Mapping[str, Any]) -> tuple[frozenset[str], frozenset[tuple[str, str]]]:
    """(witness claim IDs, evidence pairs) of a gold staleness value (`ans`, `wit`, `ev`). A
    witness is a sorted list of the generator's attribution (`a<n>`) and claim (`c<n>`) IDs; the
    evidence of an answer is the messages of the claims in its witnesses, so an evidence pair is
    (claim of the answer's witnesses, message of the answer's evidence): an answer gaining a
    message another answer already cites changes the pairs (per-answer evidence, as the gold)."""
    evidence = {json.dumps(a): ms for a, ms in value["ev"]}
    claims: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    for a, ws in value["wit"]:
        cs = {x for w in ws for x in w if GOLD_CLAIM.match(x)}
        claims |= cs
        pairs |= {(c, m) for c in cs for m in evidence.get(json.dumps(a), ())}
    return frozenset(claims), frozenset(pairs)


def view_content(rows: Iterable[tuple[Iterable[str], Iterable[str]]],
                 claim_map: Mapping[str, str]) -> tuple[frozenset[str], frozenset[tuple]]:
    """(mapped gold claims, evidence pairs) of a writer view given per row its witness claims and
    evidence; writer claims without a gold counterpart drop out. Writer evidence IDs may carry a
    span (`m0039#char=0,19`); the message ID is the part before `#`."""
    claims: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    for row_claims, row_evidence in rows:
        cs = {claim_map[c] for c in row_claims if c in claim_map}
        claims |= cs
        pairs |= {(c, m.split("#", 1)[0]) for c in cs for m in row_evidence}
    return frozenset(claims), frozenset(pairs)


def view_content_lenient(rows: Iterable[tuple[Iterable[str], Iterable[str]]],
                         candidates: Mapping[str, Sequence[str]]
                         ) -> tuple[frozenset[str], frozenset[str]]:
    """Lenient diagnostic content of a writer view: every gold claim any of its witness claims was
    matched to (no majority collapse), and the messages its rows cite, aligned or not (no
    claim x message cross product)."""
    claims = frozenset(g for row_claims, _ in rows for c in row_claims
                       for g in candidates.get(c, ()))
    messages = frozenset(m.split("#", 1)[0] for _, ev in rows for m in ev)
    return claims, messages


def gold_change(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, frozenset]:
    w0, e0 = gold_content(before)
    w1, e1 = gold_content(after)
    return {"w_plus": w1 - w0, "w_minus": w0 - w1, "e_plus": e1 - e0, "e_minus": e0 - e1}


def reflects(level: str, change: Mapping[str, frozenset], mapped: frozenset[str],
             evidence: frozenset[tuple]) -> bool:
    """Whether a writer view with mapped gold claims `mapped` and evidence pairs `evidence`
    (`view_content`) reflects the gold change of an event-log-stale instance of level `level`."""
    if level == "answer" and (change["w_plus"] or change["w_minus"]):
        return change["w_plus"] <= mapped and not (change["w_minus"] & mapped)
    return change["e_plus"] <= evidence and not (change["e_minus"] & evidence)


def reflects_lenient(level: str, change: Mapping[str, frozenset], mapped: frozenset[str],
                     evidence: frozenset[tuple], lenient_claims: frozenset[str],
                     messages: frozenset[str]) -> bool:
    """The lenient diagnostic: additions through any matched gold claim, added evidence by
    message only; removals as the strict test (an upper bound of what the strict test misses)."""
    if level == "answer" and (change["w_plus"] or change["w_minus"]):
        return change["w_plus"] <= lenient_claims and not (change["w_minus"] & mapped)
    return {m for _, m in change["e_plus"]} <= messages and not (change["e_minus"] & evidence)


def cause(level: str, change: Mapping[str, frozenset], mapped_q: frozenset[str] | None,
          aligned_gold: frozenset[str]) -> str:
    """Why the re-query of the writer view does not reflect the change (first that applies)."""
    if mapped_q is None:
        return "unbound"
    if level == "answer" and (change["w_plus"] or change["w_minus"]):
        if change["w_plus"] - aligned_gold:
            return "add_unextracted"
        if not change["w_plus"] <= mapped_q:
            return "add_not_in_view"
        if change["w_minus"] & mapped_q:
            return "removal_not_reflected"
        return "other"
    if level == "answer":
        return "answer_evidence_only"   # answer-stale without a witness-claim change
    return "citation_not_reflected"


# ---------------------------------------------------------------------------------------------
# Summary


def arm_entry(row: Mapping[str, Any], arm: str) -> dict[str, Any] | None:
    values = row["arms"][arm]
    if values is None:
        return None
    if len(values) != len(ARM_FIELDS):
        raise ValueError(f"{row['history_id']} v{row['version']} {row['binding_id']} {arm}: "
                         f"{len(values)} fields, expected {len(ARM_FIELDS)}")
    return dict(zip(ARM_FIELDS, values, strict=True))


def _graph_entry(row: Mapping[str, Any], e: Mapping[str, Any]) -> dict[str, Any]:
    """An E003 `Tally` entry: `gold_before` is the event-log level (so `gold_disagree` counts
    instances where the extracted graph and the event log disagree on staleness), `gold_after` is
    stale when the served view does not reflect an event-log change."""
    served = row["gold"] if row["gold"] in STALE and not e["reflects"] else "none"
    return {**e, "gold_before": row["gold"], "gold_after": served}


class EndToEnd:
    """Per-sequence end-to-end counters of one arm in one stratum."""

    def __init__(self) -> None:
        self.by_seq: dict[str, Counter] = defaultdict(Counter)

    def add(self, seq: str, row: Mapping[str, Any], e: Mapping[str, Any] | None) -> None:
        level = row["gold"]
        if level not in STALE:
            return
        c = self.by_seq[seq]
        c["stale"] += 1
        c[f"stale_{level}"] += 1
        served = bool(e and e["reflects"])
        if not served:
            c["missed"] += 1
            c[f"missed_{level}"] += 1
            if not row["q_reflects"]:
                c["extraction"] += 1
                c[f"extraction_{level}"] += 1
                c[f"cause:{row['cause']}"] += 1
            else:
                c["detection"] += 1
                c[f"detection_{level}"] += 1
        elif not row["q_reflects"]:
            c["served_not_requery"] += 1
        c["unbound"] += not row["bound"]
        # diagnostics of the strict test (review of PR #205)
        if not served and not row["q_reflects"]:
            c["extraction_multi_gold"] += bool(row.get("q_multi"))
            c["extraction_unaligned_witness"] += bool(row.get("q_unaligned"))
            c["extraction_multi_or_unaligned"] += bool(row.get("q_multi") or
                                                       row.get("q_unaligned"))
        lenient = bool(e and e.get("reflects_lenient"))
        if not lenient:
            c["missed_lenient"] += 1
            c[f"missed_lenient_{level}"] += 1
            if not row.get("q_reflects_lenient"):
                c["extraction_lenient"] += 1

    def total(self) -> Counter:
        out: Counter = Counter()
        for c in self.by_seq.values():
            out.update(c)
        return out

    def series(self, key: str, seqs: Sequence[str]) -> dict[str, float]:
        return {s: float(self.by_seq[s][key]) if s in self.by_seq else 0.0 for s in seqs}


def _e2e_rates(t: EndToEnd, units: Mapping[str, Mapping[str, str]], boot: Mapping[str, Any],
               seqs: Sequence[str]) -> dict[str, Any]:
    total = t.total()
    ratios = {
        "miss_rate": ("missed", "stale"),
        "miss_rate_answer": ("missed_answer", "stale_answer"),
        "miss_rate_citation": ("missed_citation", "stale_citation"),
        "extraction_rate": ("extraction", "stale"),
        "detection_rate": ("detection", "stale"),
        "extraction_share": ("extraction", "missed"),
        "extraction_rate_answer": ("extraction_answer", "stale_answer"),
        "extraction_rate_citation": ("extraction_citation", "stale_citation"),
        "miss_rate_lenient": ("missed_lenient", "stale"),
        "extraction_rate_lenient": ("extraction_lenient", "stale"),
    }
    out: dict[str, Any] = {"counts": {k: int(v) for k, v in sorted(total.items())}}
    for name, (num, den) in ratios.items():
        out[name] = {u: base.ratio_bootstrap(t.series(num, seqs), t.series(den, seqs), cl,
                                             resamples=boot["resamples"], seed=boot["seed"])
                     for u, cl in units.items()}
    return out


def _paired(a: EndToEnd, b: EndToEnd, units: Mapping[str, Mapping[str, str]],
            boot: Mapping[str, Any], seqs: Sequence[str], key: str = "missed") -> dict[str, Any]:
    na, nb, den = a.series(key, seqs), b.series(key, seqs), a.series("stale", seqs)
    if den != b.series("stale", seqs):
        return {"same_stale_instances": False}
    diff = {s: na[s] - nb[s] for s in seqs}
    return {"same_stale_instances": True, "missed": [int(sum(na.values())),
                                                     int(sum(nb.values()))],
            "difference": {u: base.ratio_bootstrap(diff, den, cl, resamples=boot["resamples"],
                                                   seed=boot["seed"])
                           for u, cl in units.items()}}


def _subset_metrics(rows: Sequence[Mapping[str, Any]], arms: Sequence[str],
                    config: Mapping[str, Any], seqs: Sequence[str],
                    family: Mapping[str, str], *, detail: bool) -> dict[str, Any]:
    boot = config["comparison"]["bootstrap"]
    units = {"family": family, "sequence": {s: s for s in seqs}}
    family_only = {"family": family}
    graph = {a: base.Tally() for a in arms}
    e2e = {a: EndToEnd() for a in arms}
    e2e_type = {a: defaultdict(EndToEnd) for a in arms}
    e2e_template = {a: defaultdict(EndToEnd) for a in arms}
    e2e_family = {a: defaultdict(EndToEnd) for a in arms}
    graph_type = {a: defaultdict(base.Tally) for a in arms}
    confusion: Counter = Counter()
    confusion_type: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        seq = row["history_id"]
        ref_entry = arm_entry(row, config["reference_arm"])
        graph_level = ref_entry["ref"] if ref_entry else "unbound"
        confusion[f"{row['gold']}|{graph_level}"] += 1
        confusion_type[row["type"]][f"{row['gold']}|{graph_level}"] += 1
        for a in arms:
            e = arm_entry(row, a)
            e2e[a].add(seq, row, e)
            if detail:
                e2e_type[a][row["type"]].add(seq, row, e)
                e2e_template[a][row["template"]].add(seq, row, e)
                e2e_family[a][row["family"]].add(seq, row, e)
            if e is not None:
                graph[a].add(seq, _graph_entry(row, e))
                if detail:
                    graph_type[a][row["type"]].add(seq, _graph_entry(row, e))
    per_arm = {}
    for a in arms:
        entry = {"graph": base._rates(graph[a], units, boot, seqs, detail=detail),
                 "end_to_end": _e2e_rates(e2e[a], units, boot, seqs)}
        if detail:
            entry["graph_by_change_type"] = {
                k: base._rates(graph_type[a][k], family_only, boot, seqs, detail=False)
                for k in TYPES if k in graph_type[a]}
            entry["end_to_end_by_change_type"] = {
                k: _e2e_rates(e2e_type[a][k], family_only, boot, seqs)
                for k in TYPES if k in e2e_type[a]}
            entry["end_to_end_by_template"] = {
                k: _e2e_rates(e2e_template[a][k], family_only, boot, seqs)
                for k in sorted(e2e_template[a])}
            entry["end_to_end_by_family"] = {
                k: {"counts": {kk: int(v) for kk, v in sorted(e2e_family[a][k].total().items())}}
                for k in sorted(e2e_family[a])}
        per_arm[a] = entry
    sound = list(config["sound_arms"])
    violations = {a: int(graph[a].total()["missed"]) for a in sound if a in graph}
    narrowing = []
    for a, b in config["end_to_end"]["narrowing_contrasts"]:
        if a in e2e and b in e2e:
            narrowing.append({"a": a, "b": b, **_paired(e2e[a], e2e[b], units, boot, seqs),
                              "lenient": _paired(e2e[a], e2e[b], units, boot, seqs,
                                                 "missed_lenient")})
    narrowed = None
    if narrowing and all(n.get("same_stale_instances") for n in narrowing):
        uppers = [n["difference"]["family"]["ci95"][1] for n in narrowing
                  if n["difference"]["family"]]
        narrowed = any(u >= 0 for u in uppers) if uppers else None
    shared: Counter = Counter()
    for row in rows:
        if row["bound"]:
            shared[(row["history_id"], row["version"], row["view_id"])] += 1
    return {"instances": len(rows),
            "shared_writer_view_instances": sum(n for n in shared.values() if n > 1),
            "soundness": {"sound_arms": sound, "misses": violations,
                          "ok": all(v == 0 for v in violations.values())},
            "confusion_event_log_vs_graph": dict(sorted(confusion.items())),
            **({"confusion_by_change_type": {k: dict(sorted(v.items()))
                                             for k, v in sorted(confusion_type.items())}}
               if detail else {}),
            "narrowing": {"contrasts": narrowing, "narrowed": narrowed},
            "per_arm": per_arm}


def _d008(rows: Sequence[Mapping[str, Any]], config: Mapping[str, Any], seqs: Sequence[str],
          family: Mapping[str, str]) -> list[dict[str, Any]]:
    boot = config["comparison"]["bootstrap"]
    units = {"family": family, "sequence": {s: s for s in seqs}}
    arms = {a for pair in config["d008"]["contrasts"] for a in pair}
    tallies = {a: base.Tally() for a in arms}
    fresh: dict[str, set] = {a: set() for a in arms}
    seen: set[tuple] = set()
    for row in rows:
        if not row["bound"]:
            continue
        key = (row["history_id"], row["version"], row["view_id"])
        if key in seen:      # one instance per writer view (two gold bindings may share it)
            continue
        seen.add(key)
        for a in arms:
            e = arm_entry(row, a)
            tallies[a].add(row["history_id"], _graph_entry(row, e))
            if e["ref"] not in STALE:
                fresh[a].add(key)
    out = []
    for a, b in config["d008"]["contrasts"]:
        entry: dict[str, Any] = {"a": a, "b": b, "same_fresh_instances": fresh[a] == fresh[b],
                                 "fresh_instances": len(fresh[a])}
        if fresh[a] == fresh[b]:
            na, nb = tallies[a].series("over"), tallies[b].series("over")
            den = tallies[a].series("fresh")
            entry["over_marked"] = {a: int(sum(na.values())), b: int(sum(nb.values()))}
            entry["difference"] = {
                u: base.ratio_bootstrap({s: na.get(s, 0.0) - nb.get(s, 0.0) for s in seqs},
                                        {s: den.get(s, 0.0) for s in seqs}, cl,
                                        resamples=boot["resamples"], seed=boot["seed"])
                for u, cl in units.items()}
        out.append(entry)
    return out


def summarise(run_dir: Path, config: Mapping[str, Any], e005_dir: Path) -> dict[str, Any]:
    run_dir = Path(run_dir)
    rows = base.read_jsonl(run_dir / "instances.jsonl")
    seq_rows = base.read_jsonl(run_dir / "sequences.jsonl")
    alignment = base.read_jsonl(run_dir / "alignment.jsonl")
    if not rows:
        raise ValueError(f"{run_dir}: no instances")
    arms = list(rows[0]["arms"])
    family = {r["history_id"]: r["family"] for r in rows}
    seqs = sorted(family)
    main = _subset_metrics(rows, arms, config, seqs, family, detail=True)
    sensitivity = {}
    for name in ("s1", "s2"):
        kept = [r for r in rows if not r[name]]
        sensitivity[name] = {"dropped_instances": len(rows) - len(kept),
                             **_subset_metrics(kept, arms, config, seqs, family, detail=False)}
    coverage: Counter = Counter()
    for a in alignment:
        coverage.update(a["counts"])
    gold_disagree = sum(r["gold"] != r["gold_log"] for r in rows)
    cost = base.e005_render_cost(e005_dir)
    return base._rounded({
        "experiment": "E008",
        "run_id": json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["run_id"],
        "schedule": rows[0]["schedule"], "sequences": len(seqs),
        "families": sorted(set(family.values())), "arms": arms,
        "bound_instances": sum(r["bound"] for r in rows),
        "event_log_check": {"gold_value_vs_labels_disagree": gold_disagree},
        "alignment": {"totals": dict(sorted(coverage.items())),
                      "gold_claims_aligned_rate": coverage["gold_claims_aligned"]
                      / max(coverage["gold_claims"], 1),
                      "bindings_bound_rate": coverage["bindings_bound"]
                      / max(coverage["bindings"], 1)},
        **main,
        "sensitivity": sensitivity,
        "d008": _d008(rows, config, seqs, family),
        "rebuild_cost": {"e005": cost,
                         "arms": base.rebuild_cost(seq_rows, arms, cost["tokens_per_unit"])},
    })


def write_metrics(run_dir: Path, config: Mapping[str, Any], e005_dir: Path,
                  extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    metrics = summarise(run_dir, config, e005_dir)
    if extra:
        metrics.update(extra)
    (Path(run_dir) / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metrics
