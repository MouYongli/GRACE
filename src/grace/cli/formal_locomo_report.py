"""E018 reporting: paired-bootstrap tables against GRACE, per-category means, the view hit rate,
and the cost analysis of the registered runs (user decisions of 2026-12-04, D012 Log (38)).

    # formal: the first registered runs of every cell under the formal run root
    uv run python -m grace.cli.formal_locomo_report tables [--out runs/E018/analysis/tables-<UTC>]
    uv run python -m grace.cli.formal_locomo_report cost --config <cost config> \\
        [--out runs/E018/analysis/cost-<UTC>]
    # dry run on a smoke root of the driver (development data; labelled smoke, not reported)
    uv run python -m grace.cli.formal_locomo_report tables --smoke --root runs/scratch/<root> \\
        --out runs/scratch/<new dir>

Not a run and no model call. It reads completed runs of `grace.cli.formal_locomo` and writes
into `--out`, which must not exist and must lie under the runs root (`runs/scratch/` with
`--smoke`; otherwise outside it and outside the formal run root, where a directory without
`formal-run.json` would break the driver's attempt listing).

Which runs: for every model setting ((a) reader `qwen3-32b`, (b) reader `qwen3-8b`), every
system of `accuracy.yaml` and every budget the system is run at, the first registered read or
system run of the cell (`formal_locomo.registered`: the first completed run without an
infrastructure failure), and of that run the first registered F1 score run and, when a judge
run and its judge score run exist, the first registered of each. Every run is checked as the
driver checks a run another command builds on (`formal_locomo.check_upstream`: experiment
E018, committed code, the bound held-out data, a formal run, the first registered of its cell).
A cell without a registered run is listed as missing; a report with a missing cell is of kind
`formal-partial`. A completed read or system attempt without post-run counts stops the report,
as it stops the driver. A formal report reads the formal run root only.

`tables` writes `result.json` and `table.md`:

- per setting and system: token-F1 over the registered H1a population (categories 1 to 4; an
  invalid output counts 0; `rows.read_values`), the per-category values and counts of the score
  run's `metrics.json`, and the blind-judge accuracy when a judge score run exists;
- paired differences GRACE minus each other system in the same setting (H1a population, the
  reads paired strictly by read ID: `rows.read_rows`), with the registered 95% interval
  (`registered.bootstrap.mean_interval`: ratio bootstrap, clusters = conversations, 10,000
  resamples, seed 20261129). Descriptive: no verdict (the hypothesis tests are those of
  `grace.cli.registered_analysis`). Judge pairs follow D012 reading (24e): when the
  judgements left out (unparsable) differ between the two runs, the difference is not computed;
- the view hit rate of every run whose engine config has views (`params.views` set; the read
  trace writes an empty `view_hits` for every other engine, which is shown as "no views"):
  reads with at least one view among the included context, views shown, distinct views, per
  conversation, and token-F1 of reads with and without a view hit (descriptive).

A judge run and a judge score run are expected for every cell except the channel-ablation arms
(`NOT_JUDGED`); until cell 14 has run they are listed as missing, the report is `formal-partial`
and the tables show the judge column as "pending".

`cost` builds one manifest per setting (every registered read or system run with its F1 score
run, paths relative to the runs root) and runs `grace.cli.quality_cost` on each, with the cost
config (its `cost`, `metrics` and `models` blocks have the shape of the E014 config). A read run
carries its ingest run as upstream, so the shared GRACE ingest is counted in full in each
setting. The `probe` accounting takes its runs from the cost config
(`cost.cache_imputation.probe`: `CALL_TYPES: SETTING:SYSTEM[:ingest]`, a registered run named
by its cell, or the ingest run it reads from), not from the command line. The output is written
to `<out>.partial` and renamed to `--out` only when both settings have succeeded.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shlex
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from grace.cli import formal_locomo as fm
from grace.cli import preregistration, quality_cost
from grace.config.paths import shared_dir
from grace.eval.analysis.registered import bootstrap
from grace.eval.analysis.registered import rows as paired
from grace.eval.runner.harness import drive, rundir

SETTINGS = (("a", "qwen3-32b"), ("b", "qwen3-8b"))     # protocol section 3; no primary
REFERENCE = "grace"                                    # every paired difference is GRACE - X
REFERENCE_BUDGET = "1024"
CATEGORIES = tuple(f"category={c}" for c in paired.H1A_CATEGORIES)
COST_CONFIG = fm.CONFIG_DIR / "cost.yaml"
# Systems with no blind judge planned: the part 2 channel-ablation arms (D012 Log (38); cell 14
# judges the runs of part 1 only). Every other cell expects a judge and a judge score run.
NOT_JUDGED = ("grace-no-bm25", "grace-no-dense", "grace-no-graph-channel", "grace-no-graph")
NOT_RUN = [
    {"what": "budgets 256, 512 and full of the budgeted systems", "status": "not run",
     "record": "D012 Log (36) (i)"},
    {"what": "full-history without prefix caching", "status": "not run",
     "record": "D012 Log (37); its uncached cost is the logical ledger (c = 1) of "
               "full-history-cached"},
]


class ReportError(ValueError):
    """An input of the report is not one it may use."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _stamp() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------------------------------------
# Discovery


def cells(config: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """(setting, system, budget) of every read or system cell of the config, in config order."""
    out = []
    for setting, _ in SETTINGS:
        for system, spec in config["systems"].items():
            out += [(setting, system, str(b)) for b in spec["budgets"]]
    return out


def reader_of(setting: str) -> str:
    return dict(SETTINGS)[setting]


def run_cell(config: Mapping[str, Any], setting: str, system: str, budget: str
             ) -> dict[str, Any]:
    """The cell of a read or system run as `formal_locomo.cell_of` reads it back."""
    spec = fm.system_spec(config, system)
    return {"stage": spec["stage"], "engine_config": spec["engine"],
            "model_config": fm.reader_spec(config, reader_of(setting))["model"],
            "budget_tokens": fm.budget_of(config, system, budget)}


def first_registered(root: Path, cell: Mapping[str, Any]) -> tuple[Path | None, list[dict]]:
    """The first registered run of a cell. As the driver does (`check_attempts`), a completed
    ingest, read or system attempt without post-run counts stops the report: whether it is the
    registered run cannot be decided."""
    listed = fm.attempts(root, cell)
    uncounted = [a["run_id"] for a in listed if a.get("stage") in fm.COUNTED_STAGES
                 and a["status"] == "completed" and a.get("infrastructure_failure") is None]
    if uncounted:
        raise ReportError(f"completed attempts without {fm.POSTRUN}: {', '.join(uncounted)}; "
                          "write their post-run counts first (formal_locomo postrun --run)")
    first = [a for a in listed if fm.registered(a)][:1]
    return (Path(root) / fm.EXPERIMENT / first[0]["run_id"] if first else None), listed


def discover(root: Path, config: Mapping[str, Any]) -> tuple[dict[tuple[str, str, str], dict],
                                                              dict[str, list], list[str]]:
    """Per cell the first registered run, its F1 score run, judge run and judge score run (or
    None); every attempt listed; what is missing: a cell without a registered run or F1 score
    run, and, for a system with a judge planned (not in `NOT_JUDGED`), its judge or judge score
    run (pending until cell 14 has run)."""
    found: dict[tuple[str, str, str], dict] = {}
    listing: dict[str, list] = {}
    missing = []
    for key in cells(config):
        label = ":".join(key)
        run, listing[label] = first_registered(root, run_cell(config, *key))
        if run is None:
            missing.append(label)
            continue
        run_id = run.name
        score, listing[f"{label}:score"] = first_registered(
            root, {"stage": "score", "metric": "f1", "system_run": run_id})
        if score is None:
            missing.append(f"{label}:score")
            continue
        judge, listing[f"{label}:judge"] = first_registered(
            root, {"stage": "judge", "system_run": run_id})
        judge_score = None
        if judge is not None:
            judge_score, listing[f"{label}:judge-score"] = first_registered(
                root, {"stage": "score", "metric": "judge-accuracy", "system_run": run_id,
                       "judge_run": judge.name})
        if key[1] not in NOT_JUDGED:
            if judge is None:
                missing.append(f"{label}:judge")
            elif judge_score is None:
                missing.append(f"{label}:judge-score")
        found[key] = {"run": run, "score": score, "judge": judge, "judge_score": judge_score}
    return found, listing, missing


def check_inputs(found: Mapping[tuple[str, str, str], dict], *, smoke: bool, root: Path
                 ) -> dict[str, dict]:
    """The driver's checks on every run used: each is a formal run of E018 and the first
    registered of its cell (`check_upstream`); a read run's ingest upstream is the first
    registered run of its cell; a judge run is the judge run of the read as it is now
    (`check_judge_run`). The record of each: SHA-256 of run.json and of the files read."""
    stages = {"run": ("read", "system"), "score": ("score",), "judge": ("judge",),
              "judge_score": ("score",)}
    files = {"run": ("traces/read.jsonl",), "score": ("scores.jsonl", "metrics.json"),
             "judge": (), "judge_score": ("scores.jsonl",)}
    out = {}
    for key, chosen in sorted(found.items()):
        for kind, path in chosen.items():
            if path is None:
                continue
            try:
                run = fm.check_upstream(path, stages[kind], smoke=smoke, root=root)
                if kind == "judge":
                    fm.check_judge_run(path, chosen["run"], smoke=smoke, root=root)
                for u in run.get("upstream") or [] if kind == "run" else []:
                    if u.get("stage") == "ingest":
                        fm.check_upstream(Path(u["path"]), ("ingest",), smoke=smoke, root=root)
            except fm.FormalRunError as error:
                raise ReportError(f"{':'.join(key)} {kind}: {error}") from None
            out[f"{':'.join(key)}:{kind}"] = {
                "run_id": run["run_id"], "path": Path(path).resolve().as_posix(),
                "code_sha": run.get("code_sha"), "run_json_sha256": _sha256(path / "run.json"),
                "files_sha256": {f: _sha256(path / f) for f in files[kind]
                                 if (path / f).is_file()}}
    return out


# ---------------------------------------------------------------------------------------------
# Measures


def category_values(score_dir: Path) -> dict[str, dict[str, Any]]:
    """The score run's overall and per-category token-F1 with counts (`metrics.json`)."""
    out = {}
    for m in _json(Path(score_dir) / "metrics.json")["metrics"]:
        if m.get("metric") != paired.H1A_METRIC:
            continue
        name = m.get("stratum") or "all"
        out[name] = {k: m.get(k) for k in ("value", "n_total", "n_invalid", "n_unknown")}
    return out


def interval(rows: paired.Rows) -> dict[str, Any]:
    if not rows.keys:
        return {"status": "no row"}
    return {"status": "computed", "rows": len(rows.keys), "clusters": len(rows.clusters),
            "mean": rows.detail["mean"],
            "bootstrap": bootstrap.mean_interval(rows.keys, rows.d, rows.cluster,
                                                 rows.clusters)}


def judge_pair(first: paired.Reads, second: paired.Reads, names: Sequence[str]
               ) -> dict[str, Any]:
    """D012 reading (24e): no paired difference when the judgements left out differ."""
    if first.left_out != second.left_out:
        return {"status": "paired difference not computed",
                "reads_left_out_for_one_system_only": len(first.left_out ^ second.left_out)}
    return interval(paired.read_rows(first, second, names))


def has_views(engine_config: str) -> bool:
    """Whether an engine config has views (`params.views` set): only then is a view hit
    possible. The read trace writes `view_hits` for every engine, empty without views."""
    config = fm._yaml(fm.REPO_ROOT / engine_config)
    return bool((config.get("params") or {}).get("views"))


def view_hits(run_dir: Path, f1: Mapping[str, float] | None = None) -> dict[str, Any] | None:
    """Reads whose included context shows at least one stored view (`view_hits` of the read
    trace). None for a run whose engine config has no views (`has_views`); an error when the
    engine has views and a read trace lacks `view_hits`."""
    engine = fm._resolved(Path(run_dir)).get("engine_config")
    if not engine or not has_views(engine):
        return None
    traces = fm._jsonl(Path(run_dir) / "traces" / "read.jsonl")
    if not traces or any("view_hits" not in t for t in traces):
        raise ReportError(f"{run_dir}: an engine with views whose read traces lack view_hits")
    per_history: dict[str, list[int]] = {}
    shown: Counter[str] = Counter()
    with_hit, without_hit = [], []
    for t in traces:
        hits = list(t["view_hits"])
        counts = per_history.setdefault(str(t["history_id"]), [0, 0])
        counts[0] += 1
        counts[1] += bool(hits)
        shown.update(hits)
        if f1 is not None and t["read_id"] in f1:
            (with_hit if hits else without_hit).append(f1[t["read_id"]])
    reads = len(traces)
    hit = sum(c[1] for c in per_history.values())
    out: dict[str, Any] = {
        "reads": reads, "reads_with_view_hit": hit, "rate": hit / reads,
        "views_shown": sum(shown.values()), "distinct_views": len(shown),
        "per_history": {h: {"reads": c[0], "reads_with_view_hit": c[1], "rate": c[1] / c[0]}
                        for h, c in sorted(per_history.items())}}
    if f1 is not None:
        out["f1_with_view_hit"] = {"reads": len(with_hit), "mean": paired._mean(with_hit)}
        out["f1_without_view_hit"] = {"reads": len(without_hit),
                                      "mean": paired._mean(without_hit)}
    return out


def analyse(found: Mapping[tuple[str, str, str], dict]) -> dict[str, Any]:
    systems: dict[str, dict[str, Any]] = {}
    contrasts: dict[str, dict[str, Any]] = {}
    f1_reads, judged = {}, {}
    for key, chosen in found.items():
        scores = fm._jsonl(chosen["score"] / "scores.jsonl")
        f1_reads[key] = paired.read_values(scores, "H1a")
        if chosen["judge_score"] is not None:
            judged[key] = paired.judge_values(fm._jsonl(chosen["judge_score"] / "scores.jsonl"))
        entry: dict[str, Any] = {
            "run": chosen["run"].name, "score": chosen["score"].name,
            "f1": {"reads": len(f1_reads[key].values),
                   "mean": paired._mean([v[0] for v in f1_reads[key].values.values()])},
            "categories": category_values(chosen["score"]),
            "view_hits": view_hits(chosen["run"],
                                   {r: v[0] for r, v in f1_reads[key].values.items()})}
        if key in judged:
            j = judged[key]
            entry["judge"] = {"judge_run": chosen["judge"].name,
                              "judge_score": chosen["judge_score"].name,
                              "reads": len(j.values), "left_out": len(j.left_out),
                              "mean": paired._mean([v[0] for v in j.values.values()])}
        systems[":".join(key)] = entry
    for (setting, system, budget) in found:
        ref = (setting, REFERENCE, REFERENCE_BUDGET)
        if system == REFERENCE or ref not in found:
            continue
        names = (f"{REFERENCE}@{REFERENCE_BUDGET}", f"{system}@{budget}")
        out = {"setting": setting, "first": names[0], "second": names[1],
               "direction": "first - second",
               "f1": interval(paired.read_rows(f1_reads[ref], f1_reads[(setting, system,
                                                                       budget)], names))}
        if ref in judged and (setting, system, budget) in judged:
            out["judge"] = judge_pair(judged[ref], judged[(setting, system, budget)], names)
        contrasts[f"{setting}:{names[0]}-{names[1]}"] = out
    return {"systems": systems, "contrasts": contrasts}


def _num(value: Any, digits: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def render_table(result: Mapping[str, Any]) -> str:
    lines = [f"# E018 tables ({result['kind']})", ""]
    if result["kind"] != "formal":
        lines += [f"Not the final result: kind `{result['kind']}`; missing: "
                  f"{', '.join(result['missing']) or 'none'}.", ""]
    lines += ["## Token-F1 and blind-judge accuracy per system (H1a population)", "",
              "| Setting | System | Budget | Reads | F1 | " + " | ".join(CATEGORIES)
              + " | Judge | View hit rate |",
              "| --- | --- | --- | ---: | ---: | " + " | ".join("---:" for _ in CATEGORIES)
              + " | ---: | ---: |"]
    for label, s in result["systems"].items():
        setting, system, budget = label.split(":")
        cats = [_num((s["categories"].get(c) or {}).get("value")) for c in CATEGORIES]
        judge = (_num(s["judge"]["mean"]) if "judge" in s
                 else "not planned" if system in NOT_JUDGED else "pending")
        hits = (f"{s['view_hits']['rate']:.3f} ({s['view_hits']['reads_with_view_hit']})"
                if s["view_hits"] else "no views")
        lines.append(f"| ({setting}) | {system} | {budget} | {s['f1']['reads']} | "
                     f"{_num(s['f1']['mean'])} | {' | '.join(cats)} | {judge} | {hits} |")
    lines += ["", f"## Paired differences {REFERENCE} minus system, same setting "
              "(95% cluster bootstrap over conversations; descriptive, no verdict)", "",
              "| Setting | Contrast | Reads | F1 difference | 95% interval | Judge difference "
              "| 95% interval |", "| --- | --- | ---: | ---: | --- | ---: | --- |"]
    for c in result["contrasts"].values():
        f1 = c["f1"]
        judge = c.get("judge")
        if judge is None:
            second = c["second"].split("@")[0]
            j_val, j_ci = ("not planned" if second in NOT_JUDGED else "pending"), ""
        elif judge["status"] != "computed":
            j_val, j_ci = judge["status"], ""
        else:
            j_val = _num(judge["bootstrap"]["value"])
            j_ci = "[{}, {}]".format(*(_num(v) for v in judge["bootstrap"]["ci95"]))
        if f1["status"] != "computed":
            lines.append(f"| ({c['setting']}) | {c['first']} - {c['second']} | 0 | "
                         f"{f1['status']} | | {j_val} | {j_ci} |")
            continue
        b = f1["bootstrap"]
        lines.append(f"| ({c['setting']}) | {c['first']} - {c['second']} | {f1['rows']} | "
                     f"{_num(b['value'])} | [{_num(b['ci95'][0])}, {_num(b['ci95'][1])}] | "
                     f"{j_val} | {j_ci} |")
    lines += ["", "Not run: " + "; ".join(f"{n['what']} ({n['record']})"
                                         for n in result["not_run"]), ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------
# Cost


def cost_manifest(found: Mapping[tuple[str, str, str], dict], setting: str, runs_root: Path
                  ) -> dict[str, Any]:
    entries = []
    for (s, system, budget), chosen in found.items():
        if s != setting:
            continue
        entries.append({"system": system, "budget": budget,
                        "runs": [chosen["run"].resolve().relative_to(runs_root).as_posix()],
                        "scores": [chosen["score"].resolve().relative_to(runs_root).as_posix()]})
    return {"target": f"locomo-held-out-{setting}", "entries": entries}


def probe_arg(spec: str, found: Mapping[tuple[str, str, str], dict]) -> str:
    """`CALL_TYPES=SETTING:SYSTEM[:ingest]` -> the `--probe` argument of `quality_cost`: the
    registered run of the cell, or with `:ingest` the ingest run it reads from (Mem0's
    extraction calls are made at ingest)."""
    types, sep, label = spec.partition("=")
    setting, _, rest = label.partition(":")
    system, _, part = rest.partition(":")
    key = next((k for k in found if k[:2] == (setting, system)), None)
    if not sep or not types or key is None or part not in ("", "ingest"):
        raise ReportError(f"--probe {spec!r}: expected CALL_TYPES=SETTING:SYSTEM[:ingest] of a "
                          "registered run")
    run = found[key]["run"]
    if part == "ingest":
        upstream = [u for u in _json(run / "run.json").get("upstream") or []
                    if u.get("stage") == "ingest"]
        if len(upstream) != 1:
            raise ReportError(f"--probe {spec!r}: {run.name} has no single ingest upstream")
        run = Path(upstream[0]["path"])
    return f"{types}={run.resolve().as_posix()}"


def check_cost_config(config: Mapping[str, Any]) -> None:
    missing = [k for k in ("cost", "metrics", "models") if k not in config]
    if missing:
        raise ReportError(f"cost config: missing {missing}")
    probe = config["cost"].get("cache_imputation", {}).get("probe")
    if probe is not None and not (isinstance(probe, Mapping) and all(
            isinstance(v, str) for v in probe.values())):
        raise ReportError("cost config: cache_imputation.probe maps call types to "
                          "SETTING:SYSTEM[:ingest]")
    if config.get("experiment") != fm.EXPERIMENT:
        raise ReportError(f"cost config: experiment is not {fm.EXPERIMENT}")


def run_cost(args: argparse.Namespace, found: Mapping[tuple[str, str, str], dict], out: Path,
             runs_root: Path) -> dict[str, Any]:
    config_path = Path(args.config).resolve()
    config = fm._yaml(config_path)
    check_cost_config(config)
    specs = [f"{types}={label}" for types, label in
             (config["cost"]["cache_imputation"].get("probe") or {}).items()]
    probes = []
    for spec in specs:
        probes += ["--probe", probe_arg(spec, found)]
    work = out.with_name(out.name + ".partial")
    if work.exists():
        raise ReportError(f"{work} exists (an earlier failed cost report); remove it first")
    work.mkdir(parents=True)
    done = {}
    for setting, _ in SETTINGS:
        if not any(k[0] == setting for k in found):
            continue
        manifest = work / f"manifest-{setting}.yaml"
        manifest.write_text(yaml.safe_dump(cost_manifest(found, setting, runs_root),
                                           sort_keys=False), encoding="utf-8")
        argv = ["--config", config_path.as_posix(), "--manifest", manifest.as_posix(),
                "--out", (work / setting).as_posix(), *probes,
                *(["--counter", args.counter] if args.counter else [])]
        try:
            code = quality_cost.main(argv)
        except SystemExit as stop:
            raise ReportError(f"quality_cost stopped for setting ({setting}): {stop}; the "
                              f"partial output stays in {work}") from None
        if code != 0:
            raise ReportError(f"quality_cost failed for setting ({setting}); the partial "
                              f"output stays in {work}")
        done[setting] = {"manifest": manifest.name, "out": setting,
                         "manifest_sha256": _sha256(manifest)}
    work.rename(out)
    return {"settings": done, "config": {"path": drive.repo_relative(config_path),
                                         "sha256": _sha256(config_path)},
            "probes": specs}


# ---------------------------------------------------------------------------------------------
# Entry point


def resolve_out(args: argparse.Namespace, config: Mapping[str, Any], runs_root: Path) -> Path:
    scratch = runs_root / fm.SCRATCH
    if args.out is None:
        if args.smoke:
            raise ReportError(f"--smoke needs --out (a new directory under {scratch})")
        out = runs_root / fm.EXPERIMENT / "analysis" / f"{args.command}-{_stamp()}"
    else:
        out = Path(args.out).resolve()
    if out.exists():
        raise ReportError(f"{out} exists; results are never overwritten")
    if runs_root not in out.parents:
        raise ReportError(f"--out must lie under the runs root {runs_root}")
    if args.smoke != (scratch in out.parents):
        raise ReportError(f"--out of a {'smoke' if args.smoke else 'formal'} report must lie "
                          f"{'inside' if args.smoke else 'outside'} {scratch}")
    for formal_root in {fm.run_root(config, None).resolve(),
                        *([Path(args.root).resolve()] if args.root else [])}:
        if out == formal_root or formal_root in out.parents:
            raise ReportError(f"--out lies in the run root {formal_root}; the driver accepts "
                              "only its own run directories there")
    return out


def run(args: argparse.Namespace) -> dict[str, Any]:
    config_path = Path(args.accuracy)
    config = fm.load_accuracy(config_path)
    code = rundir.code_state()
    runs_root = shared_dir("runs_root").resolve()
    out = resolve_out(args, config, runs_root)
    if args.smoke:
        if args.root is None:
            raise ReportError("--smoke needs --root (a smoke root of the driver)")
        root = fm.run_root(config, Path(args.root))
    else:
        if code.dirty:
            raise ReportError("the worktree has uncommitted or untracked files; a formal "
                              "report is made from committed code")
        if config_path.resolve() != fm.CONFIGS["accuracy"].resolve():
            raise ReportError("a formal report reads the committed accuracy.yaml only")
        if args.command == "cost" and Path(args.config).resolve() != COST_CONFIG.resolve():
            raise ReportError(f"a formal cost report reads {drive.repo_relative(COST_CONFIG)}")
        problems = preregistration.check_repo()
        if problems:
            raise ReportError("the preregistration check reports problems: "
                              + "; ".join(str(p) for p in problems[:5]))
        root = fm.run_root(config, None).resolve()
        if args.root is not None and Path(args.root).resolve() != root:
            raise ReportError(f"a formal report reads the formal run root {root} only")
    found, listing, missing = discover(root, config)
    if args.command == "cost":                 # the cost analysis reads no judge record
        missing = [m for m in missing if not m.endswith((":judge", ":judge-score"))]
    if not found:
        raise ReportError(f"no registered run under {root}")
    inputs = check_inputs(found, smoke=args.smoke, root=root)
    result: dict[str, Any] = {
        "experiment": fm.EXPERIMENT, "command_kind": args.command,
        "kind": "smoke" if args.smoke else ("formal-partial" if missing else "formal"),
        "out": out.as_posix(), "root": root.as_posix(), "missing": missing,
        "not_run": NOT_RUN, "inputs": inputs, "attempts": listing,
        "accuracy_config": {"path": drive.repo_relative(config_path.resolve()),
                            "sha256": _sha256(config_path)},
        "code_sha": code.sha, "code_dirty": code.dirty,
        "command": shlex.join([sys.executable, "-m", "grace.cli.formal_locomo_report",
                               *args.argv]),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if args.command == "tables":
        result["bootstrap"] = {"routine": "grace.eval.analysis.registered.bootstrap."
                                          "mean_interval", "cluster": "conversation",
                               "seed": bootstrap.SEED, "resamples": bootstrap.RESAMPLES}
        result.update(analyse(found))
        out.mkdir(parents=True)
        (out / "table.md").write_text(render_table(result), encoding="utf-8")
    else:
        result["cost"] = run_cost(args, found, out, runs_root)
    (out / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n",
                                     encoding="utf-8")
    if args.smoke:
        (out / fm.SMOKE_FILE).write_text("Smoke report of grace.cli.formal_locomo_report on a "
                                         "smoke root. Not a formal analysis; no result of it is "
                                         "reported.\n", encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("tables", "cost"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, default=None)
        p.add_argument("--accuracy", type=Path, default=fm.CONFIGS["accuracy"])
        p.add_argument("--root", type=Path, default=None,
                       help="run root (formal default: runs/E018/artifacts/<run_worker>)")
        p.add_argument("--smoke", action="store_true",
                       help="a smoke root of the driver; labelled smoke")
        if name == "cost":
            p.add_argument("--config", type=Path, default=COST_CONFIG)
            p.add_argument("--counter", default=None, help=argparse.SUPPRESS)
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(argv)
    args.argv = argv
    try:
        result = run(args)
    except (ReportError, paired.UnpairedError, paired.InputShapeError,
            fm.FormalRunError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(f"{result['kind']} {args.command}: {len(result['inputs'])} runs, missing "
          f"{len(result['missing'])} -> {result['out']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
