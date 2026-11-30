"""E022, reader scale: the same systems with Qwen3-8B and Qwen3-32B as the reading model.

    uv run python -m grace.cli.reader_scale run --target locomo --system grace --reader qwen3-32b
    uv run python -m grace.cli.reader_scale score --target change-seq --run <system run dir>
    uv run python -m grace.cli.locomo_score --run <locomo run> --experiment E022 \\
        --run-root <runs_root>/E022/artifacts/w01-E022
    uv run python -m grace.cli.reader_scale compare --target locomo --manifest <yaml> \\
        --out <new dir under runs_root>

Config: `configs/experiments/E022-reader-scale.yaml` (`--config`). The reading model of a run is
the run's model (`ClientSettings`: model config and endpoint of the config's `readers` entry):
GRACE's planner and answering model and every baseline's answering model. GRACE's writer stays
its engine config's `writer_model`, reached at `servers.writer`.

- `run`: one system on one target with one reader, as the stage the config names for that pair:
  `read` from the named shared ingest (`stages.run_read`) or `system` (`drive.run_system`, with
  the target's inline benchmark config and histories when it has them).
- `score` (stage `score`): set match of a change-seq system run (`ablation_c.run_score`).
- `compare` (not a run): from a manifest `{"<system>@<reader>": <score run dir>}` (paths under
  the runs root), per arm accuracy with read-level and cluster intervals; paired differences
  reader vs reader per system and the reference system minus each baseline per reader; read-side
  tokens per read (U, A, planner share; logical, computed with reported cache, compute-weighted)
  from each upstream run's `calls.jsonl`. Written with the checksum of every input run.json to
  `<out>/summary.json`.

The same driver serves T037 (shared date rendering, `configs/experiments/T037-date-rendering.yaml`):
the experiment ID of every run and summary is the config's `experiment` (one of `EXPERIMENTS`).

Development data only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from statistics import mean
from typing import Any

import yaml

from grace.cli import ablation_c
from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.analysis.metrics import changeseq as metric
from grace.eval.analysis.metrics.align import read_jsonl
from grace.eval.datasets.benchmarks.base import BenchmarkConfig
from grace.eval.runner.harness import drive, rundir, stages
from grace.eval.runner.harness.drive import ClientSettings
from grace.llm.records import read_calls

EXPERIMENT = "E022"
EXPERIMENTS = ("E022", "T037")  # configs this driver runs: E022, and T037's development check
CONFIG = REPO_ROOT / "configs" / "experiments" / "E022-reader-scale.yaml"
REQUIRED = ("experiment", "seed", "budget", "run_root", "readers", "servers", "targets",
            "systems", "comparison")


def load_experiment(path: Path) -> dict[str, Any]:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in config]
    if missing:
        raise ValueError(f"{path}: missing {missing}")
    if config["experiment"] not in EXPERIMENTS:
        raise ValueError(f"{path}: experiment is {config['experiment']!r}, not one of "
                         f"{EXPERIMENTS}")
    return config


def runs_root() -> Path:
    return shared_dir("runs_root")


def plan(config: Mapping[str, Any], target: str, system: str) -> dict[str, Any]:
    """Stage, engine, budget and upstream of one system on one target."""
    if system not in config["systems"]:
        raise ValueError(f"unknown system {system!r}; systems are {sorted(config['systems'])}")
    spec = config["systems"][system]
    if target not in spec["targets"]:
        raise ValueError(f"{system} is not run on {target!r}")
    entry = spec["targets"][target]
    budget = spec.get("budget", config["budget"])
    return {"stage": entry["stage"], "engine": REPO_ROOT / spec["engine"],
            "budget": None if budget == "full" else int(budget),
            "upstream": entry.get("upstream"), "workers": int(entry.get("workers", 1))}


def client_for(config: Mapping[str, Any], reader: str) -> ClientSettings:
    if reader not in config["readers"]:
        raise ValueError(f"unknown reader {reader!r}; readers are {sorted(config['readers'])}")
    spec = config["readers"][reader]
    servers = config["servers"]
    return ClientSettings(spec["base_url"], REPO_ROOT / spec["model"], servers.get("embed"),
                          writer_url=servers.get("writer"))


def run(config: Mapping[str, Any], target: str, system: str, reader: str, *,
        client: ClientSettings | None = None, backend_factory=None, history_ids=None,
        out_root: Path | None = None, code: rundir.CodeState | None = None):
    """One run of `system` on `target` read by `reader`. `client` defaults to the reader's
    endpoint; tests pass `backend_factory` (and no client) instead."""
    p = plan(config, target, system)
    if client is None and backend_factory is None:
        client = client_for(config, reader)
    out_root = out_root or runs_root() / config["run_root"]
    seed = int(config["seed"])
    command = shlex.join(sys.argv)
    if p["stage"] == "read":
        upstream = Path(p["upstream"])
        if not upstream.is_absolute():
            upstream = runs_root() / upstream
        return stages.run_read(engine_config=p["engine"], upstream=upstream, budget=p["budget"],
                               experiment=config["experiment"], run_root=out_root, seed=seed,
                               history_ids=history_ids, client=client,
                               backend_factory=backend_factory, workers=p["workers"],
                               code=code, command=command)
    if p["stage"] != "system":
        raise ValueError(f"{system} on {target}: unknown stage {p['stage']!r}")
    t = config["targets"][target]
    kwargs: dict[str, Any] = {}
    if "config" in t:
        kwargs["benchmark_config"] = BenchmarkConfig.from_dict(t["config"])
    if "records" in t:
        kwargs["records"] = REPO_ROOT / t["records"]
    else:
        kwargs["benchmark"] = t["benchmark"]
    return drive.run_system(engine_config=p["engine"], budget=p["budget"],
                            experiment=config["experiment"], run_root=out_root,
                            split=t["split"],
                            seed=seed, history_ids=history_ids or t.get("histories"),
                            client=client, backend_factory=backend_factory, code=code,
                            command=command, **kwargs)


def score_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """The change-seq target in the shape `ablation_c.run_score` reads."""
    t = config["targets"]["change-seq"]
    return {"benchmark": {"config": t["config"], "split": t["split"]},
            "scoring": t["scoring"], "population": t["population"]}


# ---------------------------------------------------------------------------------------------
# Comparison (not a run)


def _completed(run_dir: Path, stages_: tuple[str, ...]) -> dict[str, Any]:
    data = json.loads((Path(run_dir) / "run.json").read_text(encoding="utf-8"))
    if data.get("status") != "completed" or data.get("stage") not in stages_:
        raise ValueError(f"{run_dir}: {data.get('stage')} run is {data.get('status')!r}")
    return data


JUDGE_METRIC = "judge-accuracy"


def values_of(target: str, score_dir: Path, population: Mapping[str, Any] | None
              ) -> tuple[dict[str, float], dict[str, str], dict[str, str], list[dict]]:
    """Per-read values, clusters and question types of one score run (LoCoMo F1: categories 1-4,
    invalid as 0; change-seq: the scored population). A judge score run (`grace.cli.judge_score`,
    rows with `judge-accuracy`) gives judge accuracy as its registered metric does: an `invalid`
    prediction counts as wrong (0; `invalid_policy: count_as_wrong`), a read with a judge-invalid
    verdict is left out (pairing reports it as dropped).
    Cluster: the part of the read ID before `:` (LoCoMo conversation; a LongMemEval-S read ID has
    no `:`, so each read is its own cluster)."""
    rows = read_jsonl(Path(score_dir) / "scores.jsonl")
    if any(JUDGE_METRIC in r for r in rows):
        rows = [r for r in rows if r.get("verdict") != "invalid"]
        values = {r["read_id"]: (0.0 if r.get("output") == "invalid" else float(r[JUDGE_METRIC]))
                  for r in rows}
        return values, {r: r.split(":")[0] for r in values}, {}, rows
    if target == "locomo":
        rows = [r for r in rows if "f1" in r]
        values = {r["read_id"]: (r["f1"] if r["f1"] is not None else 0.0) for r in rows}
        return values, {r: r.split(":")[0] for r in values}, {}, rows
    if population is None:
        raise ValueError(f"{target}: no population")
    rows = [r for r in rows if r["question_type"] in population["include_types"]]
    values = {r["read_id"]: r["value"] for r in rows}
    return (values, {r["read_id"]: r["family"] for r in rows},
            {r["read_id"]: r["question_type"] for r in rows}, rows)


def model_name(model: str) -> str:
    return model.split("@", 1)[0]


def read_cost(run_dir: Path, n_reads: int, weights: Mapping[str, float]) -> dict[str, Any]:
    """Tokens per read of one read or system run: U and A (read side) and W (system runs only),
    per call type; logical, computed (reported cached tokens) and compute-weighted logical."""
    by_type: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in read_calls(Path(run_dir) / "calls.jsonl"):
        if r.category not in ("W", "U", "A"):
            continue
        cell = by_type[(r.category, r.call_type)]
        w = float(weights.get(model_name(r.model), 1.0))
        cell["calls"] += 1
        cell["logical"] += r.input_tokens + r.output_tokens
        cell["computed"] += r.input_tokens - r.cached_input_tokens + r.output_tokens
        cell["weighted"] += w * (r.input_tokens + r.output_tokens)
        cell["input"] += r.input_tokens
        cell["cached"] += r.cached_input_tokens
        cell["output"] += r.output_tokens
    per_type = {f"{c}:{t}": {k: v / n_reads if k != "calls" else int(v) for k, v in cell.items()}
                for (c, t), cell in sorted(by_type.items())}
    totals: dict[str, dict[str, float]] = {}
    for cat in ("W", "U", "A"):
        cells = [cell for (c, _), cell in by_type.items() if c == cat]
        totals[cat] = {k: sum(cell[k] for cell in cells) / n_reads
                       for k in ("logical", "computed", "weighted")}
    read_side = {k: totals["U"][k] + totals["A"][k] for k in ("logical", "computed", "weighted")}
    return {"per_read": totals, "read_side_per_read": read_side,
            "planner_share_logical": (totals["U"]["logical"] / read_side["logical"]
                                      if read_side["logical"] else 0.0),
            "by_call_type": per_type}


def compare(config: Mapping[str, Any], target: str, score_dirs: Mapping[str, Path],
            out: Path, *, reads_of: str | None = None) -> dict[str, Any]:
    """Paired comparison over score runs. `reads_of` names one arm: every arm is then restricted
    to the reads that arm scores (e.g. the 67 LongMemEval-S main-text reads of the GRACE arms
    when the rrf arms read all 98 dev histories); the reads left out per arm are reported."""
    boot = config["comparison"]["bootstrap"]
    resamples, seed = int(boot["resamples"]), int(boot["seed"])
    population = config["targets"][target].get("population")
    weights = config["comparison"]["cost"]["weights"]
    values, clusters, arms, inputs = {}, {}, {}, {}
    qtypes: dict[str, str] = {}
    for arm, score_dir in score_dirs.items():
        system, reader = arm.split("@", 1)
        score_dir = Path(score_dir).resolve()
        score = _completed(score_dir, ("score",))
        up = Path(score["upstream"][0]["path"])
        up_run = _completed(up, ("system", "read"))
        resolved = yaml.safe_load((up / "resolved-config.yaml").read_text("utf-8"))
        model = resolved.get("model") or {}
        inputs[arm] = {"system": system, "reader": reader, "score_run": score["run_id"],
                       "upstream_run": up_run["run_id"], "upstream_stage": up_run["stage"],
                       "upstream_ingest": [u["run_id"] for u in up_run["upstream"]],
                       "engine_config": resolved.get("engine_config"),
                       "engine_sha256": _engine_sha(resolved.get("engine")),
                       "budget_tokens": resolved.get("budget_tokens"),
                       "model": model.get("served_name") if isinstance(model, dict) else None,
                       "code_sha": up_run["code_sha"], "code_dirty": up_run["code_dirty"],
                       "score_run_json_sha256": rundir.file_sha256(score_dir / "run.json"),
                       "upstream_run_json_sha256": rundir.file_sha256(up / "run.json")}
        v, c, q, rows = values_of(target, score_dir, population)
        rows_all = read_jsonl(score_dir / "scores.jsonl")
        inputs[arm]["n_score_rows"] = len(rows_all)
        inputs[arm]["verdicts"] = dict(Counter(str(r["verdict"]) for r in rows_all
                                               if "verdict" in r))
        values[arm], clusters[arm] = v, c
        qtypes.update(q)
        acc = metric.cluster_bootstrap(v, c, resamples=resamples, seed=seed)
        by_read = metric.cluster_bootstrap(v, {r: r for r in v}, resamples=resamples, seed=seed)
        arms[arm] = {"accuracy": acc["mean"], "read_ci95": by_read["ci95"],
                     "cluster_ci95": acc["ci95"], "n_reads": len(v),
                     "outputs": dict(Counter(r.get("output") for r in rows)),
                     "cost": read_cost(up, int(up_run["n_records"]), weights)}
        if target == "change-seq":
            arms[arm]["by_question_type"] = _by(v, qtypes)

    restricted: dict[str, Any] = {}
    if reads_of is not None:
        keep = set(values[reads_of])
        for arm in list(values):
            v = {r: x for r, x in values[arm].items() if r in keep}
            restricted[arm] = {"n_before": len(values[arm]), "n_after": len(v)}
            values[arm] = v
            arms[arm]["restricted"] = {**restricted[arm], "accuracy": mean(v.values()),
                                       "read_ci95": metric.cluster_bootstrap(
                                           v, {r: r for r in v}, resamples=resamples,
                                           seed=seed)["ci95"]}

    def paired(a: str, b: str, *, same_inputs: bool = False) -> dict[str, Any]:
        if same_inputs:
            check_same_inputs(inputs[a], inputs[b])
        common = sorted(set(values[a]) & set(values[b]))
        va = {r: values[a][r] for r in common}
        vb = {r: values[b][r] for r in common}
        read = metric.paired_bootstrap(va, vb, {r: r for r in common}, resamples=resamples,
                                       seed=seed)
        cluster = metric.paired_bootstrap(va, vb, {r: clusters[a][r] for r in common},
                                          resamples=resamples, seed=seed)
        entry = {"n_reads": len(common), "dropped_by_pairing": {a: len(values[a]) - len(common),
                                                                 b: len(values[b]) - len(common)},
                 "a": mean(va.values()), "b": mean(vb.values()),
                 "read": _slim(read), "cluster": _slim(cluster),
                 "per_cluster": cluster.get("per_cluster")}
        if target == "change-seq":
            entry["by_question_type"] = {
                q: {"n_reads": len(ids), "difference": mean(va[r] - vb[r] for r in ids)}
                for q in population["include_types"]
                if (ids := [r for r in common if qtypes.get(r) == q])}
        return entry

    pairs: dict[str, Any] = {}
    systems = sorted({a.split("@")[0] for a in values})
    readers = sorted({a.split("@")[1] for a in values})
    for hi, lo in config["comparison"]["reader_pairs"]:
        for s in systems:
            if f"{s}@{hi}" in values and f"{s}@{lo}" in values:
                pairs[f"{s}@{hi} - {s}@{lo}"] = paired(f"{s}@{hi}", f"{s}@{lo}",
                                                       same_inputs=True)
    ref = config["comparison"]["system_reference"]
    for r in readers:
        for s in systems:
            if s != ref and f"{ref}@{r}" in values and f"{s}@{r}" in values:
                pairs[f"{ref}@{r} - {s}@{r}"] = paired(f"{ref}@{r}", f"{s}@{r}")
    # Difference in differences: (ref - s) under reader hi minus (ref - s) under reader lo,
    # paired over the reads all four arms share.
    did: dict[str, Any] = {}
    for hi, lo in config["comparison"]["reader_pairs"]:
        for s in systems:
            names = [f"{ref}@{hi}", f"{s}@{hi}", f"{ref}@{lo}", f"{s}@{lo}"]
            if s == ref or any(n not in values for n in names):
                continue
            common = sorted(set.intersection(*(set(values[n]) for n in names)))
            d_hi = {r: values[names[0]][r] - values[names[1]][r] for r in common}
            d_lo = {r: values[names[2]][r] - values[names[3]][r] for r in common}
            did[f"({ref} - {s})@{hi} - ({ref} - {s})@{lo}"] = {
                "n_reads": len(common),
                "read": _slim(metric.paired_bootstrap(d_hi, d_lo, {r: r for r in common},
                                                      resamples=resamples, seed=seed)),
                "cluster": _slim(metric.paired_bootstrap(
                    d_hi, d_lo, {r: clusters[names[0]][r] for r in common},
                    resamples=resamples, seed=seed))}
    summary = {"experiment": config.get("experiment", EXPERIMENT), "target": target,
               "inputs": inputs, "arms": arms,
               "paired": pairs, "difference_in_differences": did, "bootstrap": boot,
               "reads_of": reads_of, "restricted": restricted,
               "population": population,
               "code_sha": rundir.code_state().sha, "command": shlex.join(sys.argv)}
    out.mkdir(parents=True, exist_ok=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    return summary


def _engine_sha(engine: Any) -> str | None:
    if engine is None:
        return None
    return hashlib.sha256(json.dumps(engine, sort_keys=True).encode("utf-8")).hexdigest()


def check_same_inputs(a: Mapping[str, Any], b: Mapping[str, Any]) -> None:
    """Arms of one system under two readers must share upstream ingest, engine config content
    and budget: only the reading model may differ."""
    for key in ("upstream_ingest", "engine_sha256", "budget_tokens"):
        if a.get(key) != b.get(key):
            raise ValueError(f"{a['system']}@{a['reader']} and {b['system']}@{b['reader']} "
                             f"differ in {key}: {a.get(key)!r} vs {b.get(key)!r}")


def _slim(paired: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in paired.items() if k not in ("per_cluster", "leave_one_cluster_out")}


def _by(values: Mapping[str, float], labels: Mapping[str, str]) -> dict[str, Any]:
    groups: dict[str, list[float]] = defaultdict(list)
    for r, v in values.items():
        groups[labels[r]].append(v)
    return {k: {"n_reads": len(g), "accuracy": mean(g)} for k, g in sorted(groups.items())}


# ---------------------------------------------------------------------------------------------
# Entry point


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run", help="one system on one target with one reader")
    p_run.add_argument("--config", type=Path, default=CONFIG)
    p_run.add_argument("--target", required=True)
    p_run.add_argument("--system", required=True)
    p_run.add_argument("--reader", required=True)
    p_run.add_argument("--history", action="append", default=None)
    p_run.add_argument("--run-root", type=Path, default=None)
    p_score = sub.add_parser("score", help="set match of a change-seq system run")
    p_score.add_argument("--config", type=Path, default=CONFIG)
    p_score.add_argument("--target", required=True, choices=["change-seq"])
    p_score.add_argument("--run", type=Path, required=True)
    p_score.add_argument("--run-root", type=Path, default=None)
    p_comp = sub.add_parser("compare", help="paired comparison over score runs (not a run)")
    p_comp.add_argument("--config", type=Path, default=CONFIG)
    p_comp.add_argument("--target", required=True,
                        choices=["locomo", "change-seq", "longmemeval-s"])
    p_comp.add_argument("--manifest", type=Path, required=True,
                        help="yaml {'<system>@<reader>': <score run dir under runs_root>}")
    p_comp.add_argument("--out", type=Path, required=True)
    p_comp.add_argument("--reads-of", default=None,
                        help="restrict every arm to the reads this arm scores")
    args = parser.parse_args(argv)
    config = load_experiment(args.config)
    if args.command == "run":
        result = run(config, args.target, args.system, args.reader, history_ids=args.history,
                     out_root=args.run_root)
        n = getattr(result, "n_records", getattr(result, "n_reads", 0))
        print(f"{result.run_id}: {result.status} ({n} records) -> {result.run_dir}")
        if result.failure:
            print(f"failure: {result.failure}")
        return 0 if result.status == "completed" else 1
    if args.command == "score":
        run_dir = ablation_c.run_score(score_config(config), args.config, args.run,
                                       command=shlex.join(sys.argv),
                                       out_root=args.run_root or runs_root() / config["run_root"],
                                       experiment=config["experiment"])
        print(f"{run_dir.name}: score -> {run_dir}")
        return 0
    manifest = yaml.safe_load(args.manifest.read_text(encoding="utf-8"))
    dirs = {k: (Path(v) if Path(v).is_absolute() else runs_root() / v)
            for k, v in manifest.items()}
    summary = compare(config, args.target, dirs, args.out, reads_of=args.reads_of)
    print(json.dumps({a: round(s["accuracy"], 4) for a, s in summary["arms"].items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
