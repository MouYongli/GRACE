"""T037 development check: LoCoMo F1 by category and the answer date forms, per arm and paired.

    uv run python -m grace.cli.date_rendering strata --manifest <yaml> --out <new dir>
    uv run python -m grace.cli.date_rendering outputs --manifest <yaml> --reads-of <arm> \
        --out <new dir>

The manifest is the one of `grace.cli.reader_scale compare` (`{"<system>@<label>": <LoCoMo score
run dir under runs_root>}`), with T037 arms labelled `<reader>` and E022 arms `<reader>-e022`.
Writes `<out>/summary.json` (not a run):

- per arm: F1 overall and per category (1 multi-hop, 2 temporal, 3 open-domain, 4 single-hop;
  invalid predictions count 0, as the registered metric), outputs per category, and among the
  answers to category-2 questions how many contain an ISO date (`2023-05-08`) and how many a
  natural date (`8 May 2023`, `May 8, 2023`, `May 2023`), and how many are only a relative
  phrase (`yesterday`, `last week`, `4 years ago`; no year);
- paired differences per category, read-level 95% percentile bootstrap (resamples and seed of the
  config's `comparison.bootstrap`): T037 - E022 for the same system and reader, the reference
  system minus each baseline under each label, and every extra pair `--pair A=B` (A - B).

`outputs` (any benchmark, no scoring): from a manifest `{"<system>@<label>": <read or system run
dir>}`, the output counts (answer / unknown / invalid / ...) per arm over the reads of the arm
`--reads-of`, and for every T037 arm the number of reads whose output and prediction are identical
to its `-e022` arm. Used for LongMemEval-S before the judge pass.

Categories come from the gold of the LoCoMo development split (`load_split`, manifest checks).
Development data only.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

import yaml

from grace.cli import reader_scale as rs
from grace.eval.analysis.metrics import changeseq as metric
from grace.eval.analysis.metrics.align import read_jsonl
from grace.eval.datasets.benchmarks.splits import load_split
from grace.eval.runner.harness import rundir

CONFIG = rs.REPO_ROOT / "configs" / "experiments" / "T037-date-rendering.yaml"
CATEGORIES = ("1", "2", "3", "4")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NATURAL_DATE = re.compile(
    r"\b(\d{1,2} (January|February|March|April|May|June|July|August|September|October|November|"
    r"December)|(January|February|March|April|May|June|July|August|September|October|November|"
    r"December)( \d{1,2},?)? \d{4})\b")
RELATIVE = re.compile(r"\b(yesterday|today|tomorrow|last|next|ago|this (week|month|year|weekend)|"
                      r"recently)\b", re.IGNORECASE)
YEAR = re.compile(r"\d{4}")


def categories(split: str = "dev") -> dict[str, str]:
    """Task ID -> LoCoMo category of the development split's gold."""
    records = load_split("locomo", split)
    return {g.task_id: str(g.labels["category"]) for g in records.gold}


def arm_values(score_dir: Path) -> tuple[dict[str, float], dict[str, str], dict[str, Any]]:
    """F1 per read (categories 1-4; invalid = 0), outputs, and the upstream predictions."""
    rows = [r for r in read_jsonl(Path(score_dir) / "scores.jsonl") if "f1" in r]
    values = {r["read_id"]: (r["f1"] if r["f1"] is not None else 0.0) for r in rows}
    outputs = {r["read_id"]: r.get("output") for r in rows}
    score = json.loads((Path(score_dir) / "run.json").read_text(encoding="utf-8"))
    up = Path(score["upstream"][0]["path"])
    predictions = {p["read_id"]: p for p in read_jsonl(up / "predictions.jsonl")}
    return values, outputs, {"score_run": score["run_id"], "upstream_run": up.name,
                             "predictions": predictions}


def task_of(read_id: str) -> str:
    return read_id.split("@", 1)[0]


def strata(config: dict[str, Any], dirs: dict[str, Path], out: Path,
           category_of: dict[str, str] | None = None,
           extra_pairs: list[tuple[str, str]] = ()) -> dict[str, Any]:
    boot = config["comparison"]["bootstrap"]
    resamples, seed = int(boot["resamples"]), int(boot["seed"])
    category_of = category_of if category_of is not None else categories()
    values, arms = {}, {}
    for arm, score_dir in dirs.items():
        v, outputs, info = arm_values(score_dir)
        cat = {r: category_of[task_of(r)] for r in v}
        values[arm] = (v, cat)
        per_cat = {}
        for c in CATEGORIES:
            ids = [r for r in v if cat[r] == c]
            per_cat[c] = {"n_reads": len(ids), "f1": mean(v[r] for r in ids) if ids else None,
                          "outputs": dict(Counter(outputs[r] for r in ids))}
        answers = [str(info["predictions"][r].get("prediction") or "") for r in v
                   if cat[r] == "2" and outputs[r] == "answer"]
        arms[arm] = {"score_run": info["score_run"], "upstream_run": info["upstream_run"],
                     "f1": mean(v.values()), "n_reads": len(v),
                     "outputs": dict(Counter(outputs.values())), "by_category": per_cat,
                     "temporal_answers": {"n": len(answers),
                                          "iso_date": sum(bool(ISO_DATE.search(a))
                                                          for a in answers),
                                          "natural_date": sum(bool(NATURAL_DATE.search(a))
                                                              for a in answers),
                                          "relative_only": sum(bool(RELATIVE.search(a))
                                                               and not YEAR.search(a)
                                                               for a in answers)}}

    def paired(a: str, b: str) -> dict[str, Any]:
        va, ca = values[a]
        vb, _ = values[b]
        common = sorted(set(va) & set(vb))
        entry = {"n_reads": len(common)}
        for c in (None, *CATEGORIES):
            ids = [r for r in common if c is None or ca[r] == c]
            if not ids:
                continue
            p = metric.paired_bootstrap({r: va[r] for r in ids}, {r: vb[r] for r in ids},
                                        {r: r for r in ids}, resamples=resamples, seed=seed)
            entry["all" if c is None else f"category={c}"] = {
                "n_reads": len(ids), "a": mean(va[r] for r in ids),
                "b": mean(vb[r] for r in ids), "difference": p["difference"],
                "read_ci95": p["ci95"], "a_better": p["a_only_correct"],
                "b_better": p["b_only_correct"]}
        return entry

    pairs: dict[str, Any] = {}
    for a, b in extra_pairs:  # `--pair A=B`: any two arms of the manifest, A - B
        pairs[f"{a} - {b}"] = paired(a, b)
    for arm in values:
        system, label = arm.split("@", 1)
        if f"{arm}-e022" in values:
            pairs[f"{arm} - {arm}-e022"] = paired(arm, f"{arm}-e022")
    ref = config["comparison"]["system_reference"]
    labels = sorted({a.split("@", 1)[1] for a in values})
    for label in labels:
        for arm in values:
            system, lab = arm.split("@", 1)
            if lab == label and system != ref and f"{ref}@{label}" in values:
                pairs[f"{ref}@{label} - {arm}"] = paired(f"{ref}@{label}", arm)
    summary = {"task": "T037", "arms": arms, "paired": pairs, "bootstrap": boot,
               "inputs": {a: str(d) for a, d in dirs.items()},
               "code_sha": rundir.code_state().sha, "command": shlex.join(sys.argv)}
    out.mkdir(parents=True, exist_ok=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    return summary


def outputs(dirs: dict[str, Path], reads_of: str, out: Path) -> dict[str, Any]:
    preds = {arm: {p["read_id"]: p for p in read_jsonl(Path(d) / "predictions.jsonl")}
             for arm, d in dirs.items()}
    keep = sorted(preds[reads_of])
    arms: dict[str, Any] = {}
    for arm, d in dirs.items():
        p = preds[arm]
        missing = [r for r in keep if r not in p]
        if missing:
            raise ValueError(f"{arm}: {len(missing)} reads of {reads_of} missing")
        run = json.loads((Path(d) / "run.json").read_text(encoding="utf-8"))
        arms[arm] = {"run": run["run_id"], "n_reads": len(keep),
                     "outputs": dict(Counter(p[r]["output"] for r in keep))}
        old = preds.get(f"{arm}-e022")
        if old is not None:
            arms[arm]["identical_to_e022"] = sum(
                p[r]["output"] == old[r]["output"]
                and p[r].get("prediction") == old[r].get("prediction") for r in keep)
    summary = {"task": "T037", "reads_of": reads_of, "arms": arms,
               "inputs": {a: str(d) for a, d in dirs.items()},
               "code_sha": rundir.code_state().sha, "command": shlex.join(sys.argv)}
    out.mkdir(parents=True, exist_ok=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("strata", help="LoCoMo F1 by category, paired (not a run)")
    p.add_argument("--config", type=Path, default=CONFIG)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pair", action="append", default=[],
                   help="extra paired difference A - B of two manifest arms, as A=B")
    o = sub.add_parser("outputs", help="output counts per arm, no scoring (not a run)")
    o.add_argument("--manifest", type=Path, required=True)
    o.add_argument("--reads-of", required=True)
    o.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = yaml.safe_load(args.manifest.read_text(encoding="utf-8"))
    dirs = {k: (Path(v) if Path(v).is_absolute() else rs.runs_root() / v)
            for k, v in manifest.items()}
    if args.command == "outputs":
        summary = outputs(dirs, args.reads_of, args.out)
        print(json.dumps(summary["arms"], indent=2))
        return 0
    config = rs.load_experiment(args.config)
    summary = strata(config, dirs, args.out,
                     extra_pairs=[tuple(x.split("=", 1)) for x in args.pair])
    print(json.dumps({a: {"f1": round(s["f1"], 4),
                          "temporal": round(s["by_category"]["2"]["f1"] or 0, 4)}
                      for a, s in summary["arms"].items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
