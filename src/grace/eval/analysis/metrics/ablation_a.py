"""E003 metrics: misses, over-marking, agreement and rebuild cost of the staleness arms.

Pure functions over the files of an E003 probe run (`instances.jsonl`, `sequences.jsonl`; written
by `grace.cli.ablation_a`) and of the E005 llm-arm system run whose render tokens price a
rebuild (`calls.jsonl`, `views/view_events.jsonl`). Nothing here imports the engine
(structure.md, analysis rules).

Per arm (definitions in the experiment file and `grace.cli.ablation_a`):

- miss rate: missed / stale instances, carried instances excluded, overall and for answer and
  citation staleness separately; exposure: share of all instances whose served view was stale
  (carried included);
- over-marking rate: over-marked / fresh instances; the flag rate (fresh instances the arm
  flagged before any confirmation) is reported beside it;
- both by change type of the interval (C1..C7, `none`, `mixed`) and by focus macro;
- agreement with the full-rebuild arm after the read (answer fingerprint, all fingerprints, text);
- the end-to-end reference: instances where the generator's gold staleness disagrees with the
  re-query reference (finding F1 of T019), and served views stale against the event log;
- rebuilds, citation repairs, re-query checks and units rendered; LLM rebuild tokens = units
  rendered x E005's mean tokens per rendered unit (template serialisation: 0).

Intervals: percentile cluster bootstrap of a ratio of sums, clusters = template families (D002)
or sequences (sensitivity). The D008 contrasts are paired: the difference of over-marked counts
over the same fresh instances, resampled by the same clusters.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

ARM_FIELDS = ("ref", "gold_before", "gold_after", "decided", "flag", "checked", "maintained",
              "action", "missed", "carried", "over", "agree_answer", "agree_all", "agree_text")
TYPES = ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "none", "mixed")
STALE = ("answer", "citation")
REBUILDS = ("full_rebuild", "local_rebuild")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def arm_entry(row: Mapping[str, Any], arm: str) -> dict[str, Any]:
    values = row["arms"][arm]
    if len(values) != len(ARM_FIELDS):
        raise ValueError(f"{row['history_id']} v{row['version']} {row['view_id']} {arm}: "
                         f"{len(values)} fields, expected {len(ARM_FIELDS)}")
    return dict(zip(ARM_FIELDS, values, strict=True))


# ---------------------------------------------------------------------------------------------
# Bootstrap


def _quantile(values: Sequence[float], q: float) -> float:
    pos = q * (len(values) - 1)
    low = int(pos)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (pos - low)


def ratio_bootstrap(num: Mapping[str, float], den: Mapping[str, float],
                    clusters: Mapping[str, str], *, resamples: int, seed: int
                    ) -> dict[str, Any] | None:
    """sum(num) / sum(den) over units (sequences), with a 95% percentile interval from resampling
    clusters of units with replacement. None when the denominator is 0."""
    total = sum(den.values())
    if not total:
        return None
    cn: dict[str, float] = defaultdict(float)
    cd: dict[str, float] = defaultdict(float)
    for unit, d in den.items():
        cn[clusters[unit]] += num.get(unit, 0.0)
        cd[clusters[unit]] += d
    names = sorted(cd)
    rng = random.Random(seed)
    stats = []
    for _ in range(resamples):
        draw = [rng.choice(names) for _ in names]
        d = sum(cd[c] for c in draw)
        if d:
            stats.append(sum(cn[c] for c in draw) / d)
    stats.sort()
    return {"value": sum(num.get(u, 0.0) for u in den) / total,
            "ci95": [_quantile(stats, 0.025), _quantile(stats, 0.975)],
            "numerator": sum(num.get(u, 0.0) for u in den), "denominator": total,
            "n_clusters": len(names), "resamples": resamples, "seed": seed}


def _rounded(x: Any) -> Any:
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, dict):
        return {k: _rounded(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_rounded(v) for v in x]
    return x


# ---------------------------------------------------------------------------------------------
# Counting


class Tally:
    """Per-sequence counters of one arm in one stratum."""

    KEYS = ("instances", "stale", "stale_answer", "stale_citation", "carried", "missed",
            "missed_new", "missed_new_answer", "missed_new_citation", "level_missed", "fresh",
            "over", "flagged_fresh", "checked", "served_stale", "served_stale_answer",
            "agree_answer", "agree_all", "agree_text", "gold_stale", "gold_disagree",
            "served_stale_gold")

    def __init__(self) -> None:
        self.by_seq: dict[str, Counter] = defaultdict(Counter)

    def add(self, seq: str, e: Mapping[str, Any]) -> None:
        c = self.by_seq[seq]
        c["instances"] += 1
        stale = e["ref"] in STALE
        if stale:
            c["stale"] += 1
            c[f"stale_{e['ref']}"] += 1
            if e["carried"]:
                c["carried"] += 1
            else:
                c[f"new_{e['ref']}"] += 1
            if e["missed"]:
                c["missed"] += 1
                c["served_stale"] += 1
                if e["ref"] == "answer":
                    c["served_stale_answer"] += 1
                if not e["carried"]:
                    c["missed_new"] += 1
                    c[f"missed_new_{e['ref']}"] += 1
                if e["maintained"]:
                    c["level_missed"] += 1
        else:
            c["fresh"] += 1
            c["over"] += bool(e["over"])
            c["flagged_fresh"] += e["flag"] != "none"
        c["checked"] += bool(e["checked"])
        c["agree_answer"] += bool(e["agree_answer"])
        c["agree_all"] += bool(e["agree_all"])
        c["agree_text"] += bool(e["agree_text"])
        c["gold_stale"] += e["gold_before"] in STALE
        c["gold_disagree"] += e["gold_before"] != e["ref"]
        c["served_stale_gold"] += e["gold_after"] in STALE

    def total(self) -> Counter:
        out: Counter = Counter()
        for c in self.by_seq.values():
            out.update(c)
        return out

    def series(self, key: str) -> dict[str, float]:
        return {s: float(c[key]) for s, c in self.by_seq.items()}


def _rates(t: Tally, units: Mapping[str, Mapping[str, str]], boot: Mapping[str, Any],
           sequences: Iterable[str], *, detail: bool = True) -> dict[str, Any]:
    """Counts and rates with intervals; `units`: unit name -> (sequence -> cluster)."""
    seqs = list(sequences)
    total = t.total()

    def series(key: str) -> dict[str, float]:
        s = t.series(key)
        return {q: s.get(q, 0.0) for q in seqs}

    def stale_new() -> dict[str, float]:
        a, b = series("stale"), series("carried")
        return {q: a[q] - b[q] for q in seqs}

    def new_level(level: str) -> dict[str, float]:
        return series(f"new_{level}")

    ratios = {
        "miss_rate": (series("missed_new"), stale_new()),
        "miss_rate_answer": (series("missed_new_answer"), new_level("answer")),
        "miss_rate_citation": (series("missed_new_citation"), new_level("citation")),
        "over_marking_rate": (series("over"), series("fresh")),
    }
    if detail:
        ratios.update({
            "flag_rate": (series("flagged_fresh"), series("fresh")),
            "exposure": (series("served_stale"), series("instances")),
            "exposure_answer": (series("served_stale_answer"), series("instances")),
            "agreement_answer": (series("agree_answer"), series("instances")),
            "agreement_all": (series("agree_all"), series("instances")),
            "agreement_text": (series("agree_text"), series("instances")),
            "end_to_end_served_stale": (series("served_stale_gold"), series("instances")),
        })
    out: dict[str, Any] = {"counts": {k: int(total[k]) for k in
                                      (*Tally.KEYS, "new_answer", "new_citation")}}
    for name, (num, den) in ratios.items():
        out[name] = {unit: ratio_bootstrap(num, den, clusters, resamples=boot["resamples"],
                                           seed=boot["seed"])
                     for unit, clusters in units.items()}
    return out


# ---------------------------------------------------------------------------------------------
# Rebuild cost


def e005_render_cost(run_dir: Path) -> dict[str, Any]:
    """Mean LLM tokens per render call and per rendered unit of an E005 llm-arm system run."""
    run_dir = Path(run_dir)
    run_json = run_dir / "run.json"
    status = json.loads(run_json.read_text(encoding="utf-8"))
    if status["status"] != "completed":
        raise ValueError(f"{run_dir}: E005 run is {status['status']}")
    calls = [c for c in read_jsonl(run_dir / "calls.jsonl")
             if c["call_type"] == "render" and c["status"] == "ok"]
    units = sum(e["units_rendered"] for e in read_jsonl(run_dir / "views" / "view_events.jsonl"))
    inp = sum(c["input_tokens"] for c in calls)
    outp = sum(c["output_tokens"] for c in calls)
    if not calls or not units:
        raise ValueError(f"{run_dir}: no render calls or no rendered units")
    return {"run_id": status["run_id"], "path": run_dir.resolve().as_posix(),
            "run_json_sha256": hashlib.sha256(run_json.read_bytes()).hexdigest(),
            "render_calls": len(calls), "input_tokens": inp, "output_tokens": outp,
            "units_rendered": units, "tokens_per_call": (inp + outp) / len(calls),
            "tokens_per_unit": (inp + outp) / units}


def rebuild_cost(sequences: Sequence[Mapping[str, Any]], arms: Sequence[str],
                 tokens_per_unit: float) -> dict[str, Any]:
    out = {}
    for arm in arms:
        rows = [s for s in sequences if s["arm"] == arm]
        events: Counter = Counter()
        units: Counter = Counter()
        checks = oracle = 0
        for s in rows:
            oracle += s.get("oracle_repairs", 0)
            events.update(s["events_by_action"])
            units.update(s["units_by_action"])
            checks += s["strategy_summary"]["checks"]
        rendered = sum(units.values())
        out[arm] = {"events_by_action": dict(sorted(events.items())),
                    "units_by_action": dict(sorted(units.items())),
                    "rebuilds": sum(events[a] for a in REBUILDS),
                    "full_rebuilds": events["full_rebuild"],
                    "local_rebuilds": events["local_rebuild"],
                    "citation_repairs": events["citation_repair"],
                    "requery_checks": checks, "units_rendered": rendered,
                    "oracle_repairs_not_counted": oracle,
                    "llm_tokens_template": 0,
                    "llm_tokens_estimated": rendered * tokens_per_unit,
                    "per_sequence_llm_tokens_estimated": rendered * tokens_per_unit
                    / max(len(rows), 1)}
    return out


# ---------------------------------------------------------------------------------------------
# Summary


def summarise(run_dir: Path, config: Mapping[str, Any], e005_dir: Path) -> dict[str, Any]:
    run_dir = Path(run_dir)
    rows = read_jsonl(run_dir / "instances.jsonl")
    seq_rows = read_jsonl(run_dir / "sequences.jsonl")
    if not rows:
        raise ValueError(f"{run_dir}: no instances")
    arms = list(rows[0]["arms"])
    boot = config["comparison"]["bootstrap"]
    family = {r["history_id"]: r["family"] for r in rows}
    seqs = sorted(family)
    units = {"family": family, "sequence": {s: s for s in seqs}}
    overall = {a: Tally() for a in arms}
    by_type = {a: defaultdict(Tally) for a in arms}
    by_macro = {a: defaultdict(Tally) for a in arms}
    by_template = {a: defaultdict(Tally) for a in arms}
    fresh_keys: dict[str, set] = {a: set() for a in arms}
    mixed_types: Counter = Counter()
    for row in rows:
        seq = row["history_id"]
        if row["type"] == "mixed":
            mixed_types["+".join(row["types"])] += 1
        for a in arms:
            e = arm_entry(row, a)
            overall[a].add(seq, e)
            by_type[a][row["type"]].add(seq, e)
            by_macro[a][row["macro"]].add(seq, e)
            by_template[a][row["template"]].add(seq, e)
            if e["ref"] not in STALE:
                fresh_keys[a].add((seq, row["version"], row["view_id"]))
    family_only = {"family": family}
    per_arm = {}
    for a in arms:
        per_arm[a] = {
            "overall": _rates(overall[a], units, boot, seqs),
            "by_change_type": {k: _rates(by_type[a][k], family_only, boot, seqs, detail=False)
                               for k in TYPES if k in by_type[a]},
            "by_macro": {k: _rates(by_macro[a][k], family_only, boot, seqs, detail=False)
                         for k in sorted(by_macro[a])},
            "by_template": {k: _rates(by_template[a][k], family_only, boot, seqs, detail=False)
                            for k in sorted(by_template[a])},
        }
    sound = list(config["sound_arms"])
    violations = {a: int(overall[a].total()["missed"]) for a in sound if a in overall}
    contrasts = []
    for a, b in config["d008"]["contrasts"]:
        same = fresh_keys[a] == fresh_keys[b]
        entry: dict[str, Any] = {"a": a, "b": b, "same_fresh_instances": same,
                                 "fresh_instances": len(fresh_keys[a])}
        if same:
            na, nb, den = (overall[a].series("over"), overall[b].series("over"),
                           overall[a].series("fresh"))
            diff = {s: na.get(s, 0.0) - nb.get(s, 0.0) for s in seqs}
            den = {s: den.get(s, 0.0) for s in seqs}
            entry["over_marked"] = {a: int(sum(na.values())), b: int(sum(nb.values()))}
            entry["difference"] = {u: ratio_bootstrap(diff, den, cl,
                                                      resamples=boot["resamples"],
                                                      seed=boot["seed"])
                                   for u, cl in units.items()}
            entry["by_change_type"] = {}
            for k in TYPES:
                ta, tb = by_type[a].get(k), by_type[b].get(k)
                if ta is None or not ta.total()["fresh"]:
                    continue
                da, db, dd = ta.series("over"), tb.series("over"), ta.series("fresh")
                entry["by_change_type"][k] = ratio_bootstrap(
                    {s: da.get(s, 0.0) - db.get(s, 0.0) for s in seqs},
                    {s: dd.get(s, 0.0) for s in seqs}, family,
                    resamples=boot["resamples"], seed=boot["seed"])
        contrasts.append(entry)
    da, db = config["d008"]["decision_contrast"]
    decision = next(c for c in contrasts if (c["a"], c["b"]) == (da, db))
    if decision.get("difference"):
        upper = decision["difference"]["family"]["ci95"][1]
        overturn: dict[str, Any] = {"contrast": f"{da} - {db}", "upper_ci95_family": upper,
                                    "overturned": upper >= 0}
    else:
        overturn = {"contrast": f"{da} - {db}", "overturned": None,
                    "reason": "fresh instances differ between the arms"}
    cost = e005_render_cost(e005_dir)
    return _rounded({
        "experiment": "E003",
        "run_id": json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["run_id"],
        "schedule": rows[0]["schedule"],
        "sequences": len(seqs), "families": sorted(set(family.values())),
        "instances": len(rows), "arms": arms,
        "mixed_type_sets": dict(mixed_types.most_common()),
        "soundness": {"sound_arms": sound, "misses": violations,
                      "ok": all(v == 0 for v in violations.values())},
        "per_arm": per_arm,
        "d008": {"contrasts": contrasts, "overturn_test": overturn},
        "rebuild_cost": {"e005": cost,
                         "arms": rebuild_cost(seq_rows, arms, cost["tokens_per_unit"])},
    })


def write_metrics(run_dir: Path, config: Mapping[str, Any], e005_dir: Path) -> dict[str, Any]:
    metrics = summarise(run_dir, config, e005_dir)
    (Path(run_dir) / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metrics
