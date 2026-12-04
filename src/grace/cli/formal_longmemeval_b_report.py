"""E019 part B reporting: judged accuracy per system, paired differences against GRACE under both
judges, evidence recall and per-question-type values of the registered runs (user decisions of
2026-12-04, D012 Log (41)).

    # formal: the first registered runs of every cell under the formal run root
    uv run python -m grace.cli.formal_longmemeval_b_report tables [--out runs/E019/analysis/<new>]
    # dry run on a smoke root of the driver (development data; labelled smoke, not reported)
    uv run python -m grace.cli.formal_longmemeval_b_report tables --smoke \\
        --root runs/scratch/<root> --out runs/scratch/<new dir>

Not a run and no model call. It reads completed runs of `grace.cli.formal_longmemeval_b` and
writes `result.json` and `table.md` into `--out`, which must not exist and must lie under the runs
root (`runs/scratch/` with `--smoke`; otherwise outside it and outside the formal run root, where
a directory without `formal-run.json` would break the driver's attempt listing).

Which runs: for every system of `accuracy.yaml`, every reader the system is run with and every
budget it is run at, the first registered read or system run of the cell
(`formal_longmemeval_b.registered`: the first completed run without an infrastructure failure),
and of that run the first registered official judge run and its judge-score run, the first
registered blind judge run and its judge-score run, and the first registered evidence-score run.
Every run is checked as the driver checks a run another command builds on
(`formal_longmemeval_b.check_upstream`: experiment E019, committed code, the bound held-out data
and the 277 histories of the population, a formal run, the first registered of its cell); a read
run's ingest is checked by `check_ingest` (the ingest A-1 of part A for `grace` and
`grace-template`); a judge run must be the judge run of the read as it is now (`check_judge_run`,
which also checks the model of every official judge reply). A cell or one of its five
dependent runs without a registered run is listed as missing and the report is `formal-partial`.
A completed read or system attempt without post-run counts stops the report, as it stops the
driver. A formal report reads the formal run root only.

`tables`:

- per reader, system and budget: official-judge accuracy and blind-judge accuracy over the 277
  reads (an invalid output and `unknown` on an answerable question count as wrong; a judgement
  that cannot be parsed leaves the denominator and is counted: protocol section 2), with the
  per-question-type values and counts of each judge-score run's `metrics.json`, and the evidence
  metrics of the evidence-score run's `metrics.json` (overall and per type), copied;
- paired differences GRACE minus each other system with the same reader and budget, under each
  judge (reads paired strictly by read ID), with the registered 95% interval
  (`registered.bootstrap.mean_interval`: ratio bootstrap, clusters = instances (protocol section
  7: LongMemEval-S clusters by instance; one question per history, so the cluster of a read is
  its history), 10,000 resamples, seed 20261129). A system run at budget `full` is paired with
  GRACE at 1,024 of the same reader where that cell exists; the full-history runs of the two
  long-context readers have no GRACE cell and are reported without a pair. Descriptive: no
  verdict (part B has no hypothesis). D012 reading (24e): when the judgements left out
  (unparsable) differ between the two runs, the difference is not computed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shlex
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from grace.cli import formal_longmemeval_b as lb
from grace.cli import preregistration
from grace.cli.formal_locomo import POSTRUN
from grace.config.paths import shared_dir
from grace.eval.analysis.registered import bootstrap
from grace.eval.analysis.registered import rows as paired
from grace.eval.runner.harness import drive, rundir

REFERENCE = "grace"                                    # every paired difference is GRACE - X
FULL_REFERENCE_BUDGET = "1024"                         # the GRACE cell a `full` row is paired with
JUDGES = (("official", lb.OFFICIAL, "official-judge-accuracy"),
          ("blind", lb.BLIND, "judge-accuracy"))
JUDGE_OF = {short: judge for short, judge, _ in JUDGES}
EVIDENCE_METRICS = ("evidence_recall", "full_evidence_hit", "full_evidence_lenient",
                    "evidence_hit", "unsupported_answer")
COUNTS = ("value", "n_total", "n_scored", "n_invalid", "n_unknown", "n_judge_invalid")
NOT_RUN = [
    {"what": "budget full of the nine budgeted systems", "status": "not run",
     "record": "D012 Log decision (31)"},
    {"what": "full-history without prefix caching", "status": "not run",
     "record": "D012 Log decision (29): one run per long-context model, full-history-cached"},
    {"what": "the 125 held-out histories of the other three strata", "status": "not run",
     "record": "E019 Design (population of 277)"},
]


class ReportError(ValueError):
    """An input of the report is not one it may use."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle.read().split("\n") if line.strip()]


def _stamp() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


Key = tuple[str, str, str]                             # (reader, system, budget)


def label(key: Key) -> str:
    return ":".join(key)


# ---------------------------------------------------------------------------------------------
# Discovery


def cells(config: Mapping[str, Any]) -> list[Key]:
    """(reader, system, budget) of every read or system cell of the config, in config order."""
    return [(reader, system, str(budget))
            for system, spec in config["systems"].items()
            for reader in spec["readers"] for budget in spec["budgets"]]


def run_cell(config: Mapping[str, Any], reader: str, system: str, budget: str
             ) -> dict[str, Any]:
    """The cell of a read or system run as `formal_longmemeval_b.cell_of` reads it back."""
    spec = lb.system_spec(config, system)
    return {"stage": spec["stage"], "engine_config": spec["engine"],
            "model_config": lb.reader_spec(config, reader)["model"],
            "budget_tokens": lb.budget_of(config, system, budget)}


def first_registered(root: Path, cell: Mapping[str, Any]) -> tuple[Path | None, list[dict]]:
    """The first registered run of a cell. As the driver does (`check_attempts`), a completed
    ingest, read or system attempt without post-run counts stops the report: whether it is the
    registered run cannot be decided."""
    listed = lb.attempts(root, cell)
    uncounted = [a["run_id"] for a in listed if a.get("stage") in lb.COUNTED_STAGES
                 and a["status"] == "completed" and a.get("infrastructure_failure") is None]
    if uncounted:
        raise ReportError(f"completed attempts without {POSTRUN}: {', '.join(uncounted)}; "
                          "write their post-run counts first (formal_longmemeval_b postrun "
                          "--run)")
    first = [a for a in listed if lb.registered(a)][:1]
    return (Path(root) / lb.EXPERIMENT / first[0]["run_id"] if first else None), listed


def discover(root: Path, config: Mapping[str, Any]
             ) -> tuple[dict[Key, dict[str, Path | None]], dict[str, list], list[str]]:
    """Per cell the first registered run and its official judge, official judge score, blind
    judge, blind judge score and evidence-score runs (or None); every attempt listed; what is
    missing."""
    found: dict[Key, dict[str, Path | None]] = {}
    listing: dict[str, list] = {}
    missing: list[str] = []
    for key in cells(config):
        name = label(key)
        run, listing[name] = first_registered(root, run_cell(config, *key))
        if run is None:
            missing.append(name)
            continue
        chosen: dict[str, Path | None] = {"run": run}
        for short, judge, metric in JUDGES:
            judge_run, listing[f"{name}:{short}-judge"] = first_registered(
                root, {"stage": "judge", "judge": judge, "system_run": run.name})
            score = None
            if judge_run is not None:
                score, listing[f"{name}:{short}-score"] = first_registered(
                    root, {"stage": "score", "metric": metric, "system_run": run.name,
                           "judge_run": judge_run.name})
            chosen[f"{short}_judge"], chosen[f"{short}_score"] = judge_run, score
            if judge_run is None:
                missing.append(f"{name}:{short}-judge")
            elif score is None:
                missing.append(f"{name}:{short}-score")
        chosen["evidence"], listing[f"{name}:evidence"] = first_registered(
            root, {"stage": "score", "metric": "evidence", "system_run": run.name})
        if chosen["evidence"] is None:
            missing.append(f"{name}:evidence")
        found[key] = chosen
    return found, listing, missing


STAGES = {"run": ("read", "system"), "official_judge": ("judge",), "blind_judge": ("judge",),
          "official_score": ("score",), "blind_score": ("score",), "evidence": ("score",)}
FILES = {"run": ("predictions.jsonl",), "official_judge": (), "blind_judge": (),
         "official_score": ("scores.jsonl", "metrics.json"),
         "blind_score": ("scores.jsonl", "metrics.json"),
         "evidence": ("scores.jsonl", "metrics.json")}


def check_inputs(found: Mapping[Key, Mapping[str, Path | None]], config: Mapping[str, Any], *,
                 smoke: bool, root: Path) -> dict[str, dict]:
    """The driver's checks on every run used (module docstring); the record of each: SHA-256 of
    run.json and of the files read."""
    histories = None if smoke else lb.population(config)
    out = {}
    for key, chosen in sorted(found.items()):
        for kind, path in chosen.items():
            if path is None:
                continue
            try:
                run = lb.check_upstream(path, STAGES[kind], smoke=smoke, root=root,
                                        histories=histories if kind == "run" else None)
                if kind.endswith("_judge"):
                    lb.check_judge_run(path, chosen["run"], smoke=smoke, root=root)
                    wanted = JUDGE_OF[kind.split("_")[0]]
                    if lb._resolved(path).get("judge") != wanted:
                        raise lb.FormalRunError(f"{path}: not a run of the {wanted} judge")
                if kind == "run" and run.get("stage") == "read":
                    ingest = [u for u in run.get("upstream") or [] if u.get("stage") == "ingest"]
                    if len(ingest) != 1:
                        raise lb.FormalRunError(f"{path}: not one ingest upstream")
                    lb.check_ingest(Path(ingest[0]["path"]), config, key[1], key[0],
                                    smoke=smoke, root=root, histories=histories)
            except lb.FormalRunError as error:
                raise ReportError(f"{label(key)} {kind}: {error}") from None
            out[f"{label(key)}:{kind}"] = {
                "run_id": run["run_id"], "path": Path(path).resolve().as_posix(),
                "code_sha": run.get("code_sha"), "run_json_sha256": _sha256(path / "run.json"),
                "files_sha256": {f: _sha256(path / f) for f in FILES[kind]
                                 if (path / f).is_file()}}
    return out


# ---------------------------------------------------------------------------------------------
# Measures


def history_of(read_id: str) -> str:
    """The history of a LongMemEval-S read: the read ID is `<history>@<version>`."""
    history, sep, _ = str(read_id).rpartition("@")
    if not sep or not history:
        raise paired.InputShapeError(f"read {read_id!r} is not of the form <history>@<version>")
    return history


def judge_reads(scores: Iterable[Mapping[str, Any]], metric: str) -> paired.Reads:
    """Judged accuracy per read of a judge score run (`metric`: `official-judge-accuracy` or
    `judge-accuracy`). Protocol section 2: an invalid output counts as wrong; a judgement whose
    own output cannot be parsed (verdict `invalid` on an output that is not invalid) leaves the
    denominator and is counted. Cluster and history: the read's history (instances)."""
    out: dict[str, tuple[float, str, str]] = {}
    left_out, histories = set(), set()
    for row in scores:
        if "read_id" not in row or "output" not in row:
            raise paired.InputShapeError("a judge score record lacks read_id or output")
        read = str(row["read_id"])
        history = history_of(read)
        histories.add(history)
        if read in out or read in left_out:
            raise paired.UnpairedError(f"read {read} occurs more than once in one run")
        if row["output"] != "invalid" and row.get("verdict") == "invalid":
            left_out.add(read)
            continue
        if metric not in row:
            raise paired.InputShapeError(f"read {read}: no `{metric}` in the judge score "
                                         "record")
        out[read] = (paired._value(read, row[metric], row["output"]), history, history)
    if not out and not left_out:
        raise paired.InputShapeError("not a judge score run: no record")
    return paired.Reads(out, frozenset(histories), frozenset(left_out))


def copied(score_dir: Path, metrics: Sequence[str]) -> dict[str, dict[str, dict[str, Any]]]:
    """metric -> stratum (`all` or `question_type=<t>`) -> value and counts, from the score
    run's `metrics.json`."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for m in _json(Path(score_dir) / "metrics.json")["metrics"]:
        if m.get("metric") in metrics:
            out.setdefault(m["metric"], {})[m.get("stratum") or "all"] = {
                k: m.get(k) for k in COUNTS}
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


def reference_of(key: Key) -> Key | None:
    """The GRACE cell a cell is paired with: same reader and budget; a `full` row with GRACE at
    1,024 of the same reader. None for GRACE itself."""
    reader, system, budget = key
    if system == REFERENCE:
        return None
    return (reader, REFERENCE, FULL_REFERENCE_BUDGET if budget == "full" else budget)


def analyse(found: Mapping[Key, Mapping[str, Path | None]],
            population: Sequence[str] | None = None) -> dict[str, Any]:
    systems: dict[str, dict[str, Any]] = {}
    contrasts: dict[str, dict[str, Any]] = {}
    reads: dict[tuple[str, Key], paired.Reads] = {}
    for key, chosen in found.items():
        entry: dict[str, Any] = {"run": chosen["run"].name}
        for short, _, metric in JUDGES:
            score = chosen.get(f"{short}_score")
            if score is None:
                continue
            r = judge_reads(_jsonl(score / "scores.jsonl"), metric)
            if population is not None and r.histories != frozenset(population):
                raise ReportError(f"{label(key)} {short} score {score.name}: its reads cover "
                                  f"{len(r.histories)} histories, not the "
                                  f"{len(population)} of the population")
            reads[(short, key)] = r
            entry[short] = {"judge_run": chosen[f"{short}_judge"].name,
                            "score_run": score.name, "reads": len(r.values),
                            "left_out": len(r.left_out),
                            "mean": paired._mean([v[0] for v in r.values.values()]),
                            "copied": copied(score, (metric,)).get(metric, {})}
        if chosen.get("evidence") is not None:
            entry["evidence"] = {"score_run": chosen["evidence"].name,
                                 "copied": copied(chosen["evidence"], EVIDENCE_METRICS)}
        systems[label(key)] = entry
    for key in found:
        ref = reference_of(key)
        if ref is None:
            continue
        names = (f"{REFERENCE}@{ref[2]}", f"{key[1]}@{key[2]}")
        out: dict[str, Any] = {"reader": key[0], "first": names[0], "second": names[1],
                               "direction": "first - second"}
        if ref not in found:
            out["status"] = f"no pair: no registered {REFERENCE} run with this reader"
        else:
            for short, _, _ in JUDGES:
                a, b = reads.get((short, ref)), reads.get((short, key))
                out[short] = ({"status": "pending (judge score missing)"} if a is None
                              or b is None else judge_pair(a, b, names))
        contrasts[f"{key[0]}:{names[0]}-{names[1]}"] = out
    return {"systems": systems, "contrasts": contrasts}


# ---------------------------------------------------------------------------------------------
# Table


def _num(value: Any, digits: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _types(entry: Mapping[str, Any], short: str) -> str:
    strata = (entry.get(short) or {}).get("copied") or {}
    cells = [f"{name.split('=')[1]} {_num(v['value'])} ({v['n_total']})"
             for name, v in sorted(strata.items()) if name != "all"]
    return "; ".join(cells) or "n/a"


def _diff(c: Mapping[str, Any] | None) -> tuple[str, str]:
    if c is None:
        return "n/a", ""
    if c.get("status") != "computed":
        return str(c.get("status")), ""
    b = c["bootstrap"]
    return _num(b["value"]), f"[{_num(b['ci95'][0])}, {_num(b['ci95'][1])}]"


def render_table(result: Mapping[str, Any]) -> str:
    lines = [f"# E019 part B tables ({result['kind']})", ""]
    if result["kind"] != "formal":
        lines += [f"Not the final result: kind `{result['kind']}`; missing: "
                  f"{', '.join(result['missing']) or 'none'}.", ""]
    lines += ["## Judged accuracy per system (277 reads; invalid and `unknown` on an answerable "
              "question count as wrong)", "",
              "| Reader | System | Budget | Official | Left out | Blind | Left out | "
              "Evidence recall (scored) | Full-evidence hit |",
              "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, s in result["systems"].items():
        reader, system, budget = name.split(":")
        o, b = s.get("official") or {}, s.get("blind") or {}
        ev = ((s.get("evidence") or {}).get("copied") or {})
        rec = (ev.get("evidence_recall") or {}).get("all") or {}
        hit = (ev.get("full_evidence_hit") or {}).get("all") or {}
        lines.append(f"| {reader} | {system} | {budget} | {_num(o.get('mean'))} | "
                     f"{o.get('left_out', 'n/a')} | {_num(b.get('mean'))} | "
                     f"{b.get('left_out', 'n/a')} | {_num(rec.get('value'))} "
                     f"({rec.get('n_scored', 'n/a')}) | {_num(hit.get('value'))} |")
    lines += ["", "## Per question type (judge-score runs, copied)", "",
              "| Reader | System | Budget | Official | Blind |", "| --- | --- | --- | --- | --- |"]
    for name, s in result["systems"].items():
        reader, system, budget = name.split(":")
        lines.append(f"| {reader} | {system} | {budget} | {_types(s, 'official')} | "
                     f"{_types(s, 'blind')} |")
    lines += ["", f"## Paired differences {REFERENCE} minus system, same reader (95% cluster "
              "bootstrap over instances, 10,000 resamples, seed 20261129; descriptive, no "
              "verdict)", "",
              "| Reader | Contrast | Official difference | 95% interval | Blind difference | "
              "95% interval |", "| --- | --- | ---: | --- | ---: | --- |"]
    for c in result["contrasts"].values():
        if "status" in c:
            lines.append(f"| {c['reader']} | {c['first']} - {c['second']} | {c['status']} | | "
                         "| |")
            continue
        ov, oc = _diff(c.get("official"))
        bv, bc = _diff(c.get("blind"))
        lines.append(f"| {c['reader']} | {c['first']} - {c['second']} | {ov} | {oc} | {bv} | "
                     f"{bc} |")
    lines += ["", "Not run: " + "; ".join(f"{n['what']} ({n['record']})"
                                         for n in result["not_run"]), ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------
# Entry point


def resolve_out(args: argparse.Namespace, config: Mapping[str, Any], runs_root: Path) -> Path:
    scratch = runs_root / lb.SCRATCH
    if args.out is None:
        if args.smoke:
            raise ReportError(f"--smoke needs --out (a new directory under {scratch})")
        out = runs_root / lb.EXPERIMENT / "analysis" / f"{args.command}-{_stamp()}"
    else:
        out = Path(args.out).resolve()
    if out.exists():
        raise ReportError(f"{out} exists; results are never overwritten")
    if runs_root not in out.parents:
        raise ReportError(f"--out must lie under the runs root {runs_root}")
    if args.smoke != (scratch in out.parents):
        raise ReportError(f"--out of a {'smoke' if args.smoke else 'formal'} report must lie "
                          f"{'inside' if args.smoke else 'outside'} {scratch}")
    for formal_root in {lb.run_root(config, None).resolve(),
                        *([Path(args.root).resolve()] if args.root else [])}:
        if out == formal_root or formal_root in out.parents:
            raise ReportError(f"--out lies in the run root {formal_root}; the driver accepts "
                              "only its own run directories there")
    return out


def run(args: argparse.Namespace) -> dict[str, Any]:
    config_path = Path(args.accuracy)
    config = lb.load_accuracy(config_path)
    code = rundir.code_state()
    runs_root = shared_dir("runs_root").resolve()
    out = resolve_out(args, config, runs_root)
    if args.smoke:
        if args.root is None:
            raise ReportError("--smoke needs --root (a smoke root of the driver)")
        root = lb.run_root(config, Path(args.root))
        population = None
    else:
        if code.dirty:
            raise ReportError("the worktree has uncommitted or untracked files; a formal "
                              "report is made from committed code")
        if config_path.resolve() != lb.CONFIG.resolve():
            raise ReportError("a formal report reads the committed accuracy.yaml only")
        problems = preregistration.check_repo()
        if problems:
            raise ReportError("the preregistration check reports problems: "
                              + "; ".join(str(p) for p in problems[:5]))
        root = lb.run_root(config, None).resolve()
        if args.root is not None and Path(args.root).resolve() != root:
            raise ReportError(f"a formal report reads the formal run root {root} only")
        population = lb.population(config)
    found, listing, missing = discover(root, config)
    if not found:
        raise ReportError(f"no registered run under {root}")
    inputs = check_inputs(found, config, smoke=args.smoke, root=root)
    result: dict[str, Any] = {
        "experiment": lb.EXPERIMENT, "command_kind": args.command,
        "kind": "smoke" if args.smoke else ("formal-partial" if missing else "formal"),
        "out": out.as_posix(), "root": root.as_posix(), "missing": missing,
        "not_run": NOT_RUN, "inputs": inputs, "attempts": listing,
        "accuracy_config": {"path": drive.repo_relative(config_path.resolve()),
                            "sha256": _sha256(config_path)},
        "code_sha": code.sha, "code_dirty": code.dirty,
        "command": shlex.join([sys.executable, "-m", "grace.cli.formal_longmemeval_b_report",
                               *args.argv]),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bootstrap": {"routine": "grace.eval.analysis.registered.bootstrap.mean_interval",
                      "cluster": "instance (history)", "seed": bootstrap.SEED,
                      "resamples": bootstrap.RESAMPLES}}
    result.update(analyse(found, population))
    out.mkdir(parents=True)
    (out / "table.md").write_text(render_table(result), encoding="utf-8")
    (out / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n",
                                     encoding="utf-8")
    if args.smoke:
        (out / lb.SMOKE_FILE).write_text("Smoke report of grace.cli.formal_longmemeval_b_report "
                                         "on a smoke root. Not a formal analysis; no result of "
                                         "it is reported.\n", encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("tables")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--accuracy", type=Path, default=lb.CONFIG)
    p.add_argument("--root", type=Path, default=None,
                   help="run root (formal default: runs/E019/artifacts/<run_worker>)")
    p.add_argument("--smoke", action="store_true", help="a smoke root of the driver; labelled "
                                                         "smoke")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(argv)
    args.argv = argv
    try:
        result = run(args)
    except (ReportError, paired.UnpairedError, paired.InputShapeError,
            lb.FormalRunError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(f"{result['kind']} {args.command}: {len(result['inputs'])} runs, missing "
          f"{len(result['missing'])} -> {result['out']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
