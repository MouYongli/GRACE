"""E017 reporting: paired differences between the MultiWOZ cells, the share of the guard gain
obtained by the tag, and stale-value use (experiment file "Coverage of the reporting code").

    # formal: the first registered score run of every cell under the formal run root
    uv run python -m grace.cli.formal_multiwoz_report [--root runs/E017/artifacts/m01-E017] \\
        [--out runs/E017/analysis/report-<UTC timestamp>] [--workers 16]
    # dry run on development score runs (labelled; not reported)
    uv run python -m grace.cli.formal_multiwoz_report --smoke --out runs/scratch/<new dir> \\
        --score b:grace=<score run> --score b:overwrite=<score run> ...

Not a run and no model call: it reads completed score runs of `grace.cli.formal_multiwoz score`
(T028 `cmd_score`) and the system or read runs they name, and writes two files into `--out`,
which must not exist and must lie under the runs root (`runs/scratch/` for `--smoke`; outside it
and outside the formal run root otherwise, where a directory without `formal-run.json` would
break the driver; default `runs/E017/analysis/report-<UTC timestamp>`):

- `result.json`: per model setting and cell the item counts and micro and macro means of every
  metric; every paired difference with its 95% interval and sensitivity analyses; the share of
  the guard gain obtained by the tag; stale-value use; what is not run and what is a supplement;
  the inputs (every score run and every upstream run with the SHA-256 of `run.json` and of every
  file read), the data manifests, the config and its SHA-256, the bootstrap routine, seed and
  resamples, the code SHA and whether the worktree was dirty, the command;
- `table.md`: the tables (`grace.eval.analysis.metrics.multiwoz_paired.render_table`).

What is computed (decisions of the user of 2026-12-02, E017 Log and D012 Log (33); config
`configs/experiments/E017/multiwoz.yaml`, `analysis`):

- Item values of every cell from its predictions, scored by the T028 definitions
  (`grace.cli.multiwoz.score_values`, unchanged) against 2.4, 2.2 and 2.1 (the gold of the split,
  loaded through `load_split`, which checks the manifests) and against the derived offer-turn
  gold `2.4-current-choice` that the score run wrote (`derived-gold.jsonl`; it must be the same
  in every cell). Invalid output counts as wrong. The micro mean of every metric must equal the
  value in the score run's `summary.json`, or the analysis stops.
- The registered metrics of `configs/common/scorers.yaml#multiwoz`: `paired_correct` and
  `retained` (primary), `choice_correct`, `paired_correct_conflict`, JGA and slot F1 per
  annotation, all with the T006 `values_match` rule; the four offer-turn metrics again with exact
  match (`-exact`, sensitivity); the strata `conflict`, `response` and `domain` of `retained` and
  `paired_correct` (descriptive).
- Stale-value use as defined in E011 (`grace.cli.ablation_b.mw_values`, metric
  `offer_overwrite|conflict=true`: on retention items whose original value conflicts with the
  offer, the predicted slot holds the offered value; lower is better; an invalid output holds
  no value and counts as no stale use, as in E011). Descriptive, not registered.
- Paired differences a - b per setting (`CONTRASTS`): GRACE against every other system; the
  guard, representation and time contrasts of the 2 x 2 x 2 design; the tag gain; every arm
  against the never-write rule; and, as a supplement with no verdict, the guard projection of
  the slot rows (C16) against the two other projections. Interval: the registered routine
  (`ratio_bootstrap` of `grace.eval.analysis.metrics.ablation_a`), clusters = dialogues, the
  config's resamples and seed (they must equal the registered 10,000 and 20261129). An item that
  one cell scores and the other does not stops the analysis.
- The share of the guard gain obtained by the tag (plan 4.2; E011): (tagged - rrf) /
  (grace - graph-noguard-bi), per setting, descriptive.

Not run, and listed as such: the budgets 256, 512 and `full` of the budgeted systems and
over-marking on per-turn reads (D012 Log (33) (i), (ii)).

A formal analysis needs a clean worktree, the committed config and a passing preregistration
check; it takes, for every cell of the config, the first registered score run under `--root`
(the rule of the driver: the first completed attempt counts), checks it and its upstream runs as
the driver checks the inputs of a score (experiment E017, committed code, the bound held-out
data, a formal run that is the first registered of its cell, `run.json` checksums as recorded)
and requires every cell to hold the 1,000 test dialogues. A cell without a registered score run
is listed as missing and its comparisons as not available; such a report is of kind
`formal-partial` and `table.md` says that it is not the final result.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import multiprocessing
import shlex
import sys
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from grace.cli import ablation_b, multiwoz, preregistration
from grace.cli import formal_multiwoz as fm
from grace.config.paths import shared_dir
from grace.eval.analysis.metrics import multiwoz_paired as mp
from grace.eval.analysis.metrics.align import align, read_jsonl
from grace.eval.analysis.registered import bootstrap as registered_bootstrap
from grace.eval.datasets.benchmarks.splits import load_split
from grace.eval.runner.harness import drive, rundir

ANN_D = multiwoz.ANN_D
ANNOTATIONS = multiwoz.ANNOTATIONS
STALE = "offer_overwrite|conflict=true"
STALE_DEFINITION = "e011-offer-overwrite-conflict"
OFFER = ("paired_correct", "retained", "choice_correct", "paired_correct_conflict")
PRIMARY = [f"paired_correct|{ANN_D}", f"retained|{ANN_D}"]
PRIMARY_EXACT = [f"paired_correct-exact|{ANN_D}", f"retained-exact|{ANN_D}"]
FURTHER = [f"choice_correct|{ANN_D}", f"paired_correct_conflict|{ANN_D}",
           *(f"jga|{a}" for a in ANNOTATIONS), *(f"slot-f1|{a}" for a in ANNOTATIONS)]
FURTHER_EXACT = [f"choice_correct-exact|{ANN_D}", f"paired_correct_conflict-exact|{ANN_D}"]
STRATA_OF = (f"retained|{ANN_D}|", f"paired_correct|{ANN_D}|")
TABLE = [*PRIMARY, *PRIMARY_EXACT, f"choice_correct|{ANN_D}", "jga|2.4", "slot-f1|2.4"]
SHARE_METRICS = [*PRIMARY, *PRIMARY_EXACT, *FURTHER, STALE]
NOT_REPORTED = ("jga-lenient|",)      # written by the T028 score, not a registered metric
TOLERANCE = 1e-9

NOT_RUN = [
    {"what": "budgets 256, 512 and full of the budgeted systems (C1-C10)", "status": "not run",
     "record": "decision (1) of the user 2026-12-02; D012 Log (33) (i)"},
    {"what": "over-marking on per-turn reads", "status": "not run",
     "record": "decision (8) of the user 2026-12-02; D012 Log (33) (ii); config "
               "analysis.over_marking: not-run"},
    {"what": "projection of the claim graph onto the official slots", "status": "not run",
     "record": "decision (2) of the user 2026-12-02: the frozen answer readout only"},
    {"what": "second, labelled GRACE run as a writer-variance reference", "status": "not run",
     "record": "decision (4) of the user 2026-12-02"},
]
SUPPLEMENT = ["guard-projection (C16): the attribution guard as a projection of the slot rows; "
              "run in both settings as a supplement, labelled as such, reported with no verdict "
              "(decision (5) of the user 2026-12-02; D012 Log (33) (iii))"]


class ReportError(ValueError):
    """An input of the report is not one it may use."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------
# Systems and contrasts


def systems_order(config: Mapping[str, Any]) -> list[str]:
    """Every scored system of the config (the slot rows are an ingest and are not scored)."""
    return [name for name, spec in config["systems"].items() if spec["kind"] != "rows"]


def supplement_systems(config: Mapping[str, Any]) -> list[str]:
    return [name for name, spec in config["systems"].items() if spec.get("supplement")]


def contrasts(config: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """label "a - b" -> a, b, the families it belongs to and whether it is a supplement."""
    arm = {spec["arm"]: name for name, spec in config["systems"].items() if "arm" in spec}
    systems = systems_order(config)
    supplement = set(supplement_systems(config))
    policy = {spec.get("policy"): name for name, spec in config["systems"].items()
              if spec["kind"] == "projection"}
    main = arm["graph-guard-bi"]
    never = policy["user-only"]
    pairs: list[tuple[str, str, str]] = []
    pairs += [(main, s, "GRACE - each system") for s in systems
              if s != main and s not in supplement]
    for rep in ("graph", "slots"):
        for time in ("bi", "single"):
            pairs.append((arm[f"{rep}-guard-{time}"], arm[f"{rep}-noguard-{time}"],
                          "guard on - off"))
    for guard in ("guard", "noguard"):
        for time in ("bi", "single"):
            pairs.append((arm[f"graph-{guard}-{time}"], arm[f"slots-{guard}-{time}"],
                          "graph - slots"))
    for rep in ("graph", "slots"):
        for guard in ("guard", "noguard"):
            pairs.append((arm[f"{rep}-{guard}-bi"], arm[f"{rep}-{guard}-single"],
                          "bi-temporal - single time"))
    pairs.append((arm["tagged"], arm["rrf"], "tag gain"))
    pairs += [(arm[a], never, "arm - never-write rule")
              for a in ("graph-guard-bi", "graph-noguard-bi", "graph-guard-single",
                        "graph-noguard-single", "slots-guard-bi", "slots-noguard-bi",
                        "slots-guard-single", "slots-noguard-single")]
    for s in sorted(supplement):
        pairs += [(s, policy["overwrite"], "supplement: guard projection"),
                  (s, never, "supplement: guard projection")]
    out: dict[str, dict[str, Any]] = {}
    for a, b, family in pairs:
        entry = out.setdefault(f"{a} - {b}", {"a": a, "b": b, "families": [],
                                               "supplement": a in supplement or b in supplement})
        if family not in entry["families"]:
            entry["families"].append(family)
    return out


def share_arms(config: Mapping[str, Any]) -> dict[str, str]:
    arm = {spec["arm"]: name for name, spec in config["systems"].items() if "arm" in spec}
    return {"tag_on": arm["tagged"], "tag_off": arm["rrf"], "guard_on": arm["graph-guard-bi"],
            "guard_off": arm["graph-noguard-bi"]}


# ---------------------------------------------------------------------------------------------
# Inputs


def default_out(runs_root: Path) -> Path:
    """`runs/E017/analysis/report-<UTC timestamp>`: outside every formal run root."""
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    return runs_root / fm.EXPERIMENT / "analysis" / f"report-{stamp}"


def check_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """The `analysis` block as decided, with the registered seed and resamples."""
    a = config["analysis"]
    problems = []
    if a.get("bootstrap") != "ratio_bootstrap":
        problems.append(f"bootstrap {a.get('bootstrap')!r} is not ratio_bootstrap")
    if int(a.get("bootstrap_seed")) != registered_bootstrap.SEED:
        problems.append(f"seed {a.get('bootstrap_seed')} is not {registered_bootstrap.SEED}")
    if int(a.get("resamples")) != registered_bootstrap.RESAMPLES:
        problems.append(f"resamples {a.get('resamples')} is not "
                        f"{registered_bootstrap.RESAMPLES}")
    if a.get("stale_value") != STALE_DEFINITION:
        problems.append(f"stale_value {a.get('stale_value')!r} is not {STALE_DEFINITION}")
    if a.get("over_marking") != "not-run":
        problems.append("over_marking is not `not-run`; this report has no over-marking code")
    if len(config["budgets"] or []) != 1:
        problems.append(f"budgets {config['budgets']}: the report covers one budget level")
    if problems:
        raise ReportError("config analysis: " + "; ".join(problems))
    return {"resamples": int(a["resamples"]), "seed": int(a["bootstrap_seed"])}


def _upstream_record(u: Mapping[str, Any]) -> dict[str, Any]:
    path = Path(u["path"])
    if not (path / "run.json").is_file():
        raise ReportError(f"upstream {u['run_id']}: no run.json at {path}")
    digest = _sha256(path / "run.json")
    if digest != u["run_json_sha256"]:
        raise ReportError(f"upstream {u['run_id']}: run.json has SHA-256 {digest}, the score "
                          f"run recorded {u['run_json_sha256']}")
    run = _json(path / "run.json")
    if run.get("run_id") != u["run_id"]:
        raise ReportError(f"{path}: run.json names {run.get('run_id')}, not {u['run_id']}")
    return {"run_id": u["run_id"], "stage": run.get("stage"), "path": path.as_posix(),
            "run_json_sha256": digest, "code_sha": run.get("code_sha"), "seed": run.get("seed"),
            "predictions_sha256": _sha256(path / "predictions.jsonl"),
            "resolved_config_sha256": _sha256(path / "resolved-config.yaml")}


def score_input(score_dir: Path, *, smoke: bool, root: Path | None,
                cell: Mapping[str, Any] | None,
                config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Check a score run and the runs it names; its records and file checksums."""
    score_dir = Path(score_dir).resolve()
    run = _json(score_dir / "run.json")
    kinds = {name: spec["kind"] for name, spec in fm.bound()["splits"].items()}
    checks = [(f"stage is {run.get('stage')!r}, not score", run.get("stage") == "score"),
              (f"status is {run.get('status')!r}", run.get("status") == "completed")]
    data = {(d.get("benchmark"), str(d.get("version")), d.get("split"), d.get("manifest_sha256"))
            for d in run.get("data") or []}
    if smoke:
        checks.append((f"data {sorted(data)} is not a development split", bool(data) and all(
            kinds.get(s) == "development" for _, _, s, _ in data)))
    else:
        sidecar = fm._sidecar(score_dir) or {}
        checks += [(f"experiment is not {fm.EXPERIMENT}", run.get("experiment") == fm.EXPERIMENT),
                   ("code_dirty is not false", run.get("code_dirty") is False),
                   ("not the bound held-out data", data == fm.expected_data("held-out")),
                   ("a smoke run", not (score_dir / fm.SMOKE_FILE).exists()),
                   (f"its {fm.SIDECAR} names the cell {sidecar.get('cell')}, not {cell}",
                    sidecar.get("cell") == cell)]
    problems = [name for name, ok in checks if not ok]
    if problems:
        raise ReportError(f"{score_dir}: " + "; ".join(problems))
    upstream = [_upstream_record(u) for u in run["upstream"]]
    if not smoke:
        # the checks of the driver's score command: every run is a first registered formal run
        # of one cell, all its shards once, the 1,000 test dialogues; that cell is the score's
        try:
            upstream_cell = fm.check_score_inputs([Path(u["path"]) for u in upstream], config,
                                                  smoke=False, root=root)
        except fm.FormalRunError as error:
            raise ReportError(f"{score_dir}: {error}") from None
        if upstream_cell != cell:
            raise ReportError(f"{score_dir}: its upstream runs are of the cell {upstream_cell}, "
                              f"not {cell}")
    files = {name: _sha256(score_dir / name) for name in
             ("run.json", "summary.json", "derived-gold.jsonl", "resolved-config.yaml")}
    if (score_dir / fm.SIDECAR).is_file():
        files[fm.SIDECAR] = _sha256(score_dir / fm.SIDECAR)
    histories: list[str] = []
    for u in upstream:
        histories += list(fm._yaml(Path(u["path"]) / "resolved-config.yaml").get("histories")
                          or [])
    if len(set(histories)) != len(histories):
        raise ReportError(f"{score_dir}: a dialogue is in more than one upstream run")
    return {"run_id": run["run_id"], "path": score_dir.as_posix(), "code_sha": run["code_sha"],
            "code_dirty": run.get("code_dirty"), "seed": run.get("seed"),
            "data": run.get("data"), "split": sorted({s for _, _, s, _ in data}),
            "files_sha256": files, "upstream": upstream, "histories": sorted(histories)}


def discover(root: Path, config: Mapping[str, Any]) -> tuple[dict[tuple[str, str], Path],
                                                              dict[str, list], list[str]]:
    """The first registered score run of every cell of the config under the formal run root;
    every attempt of every cell; the cells without one."""
    found: dict[tuple[str, str], Path] = {}
    attempts: dict[str, list] = {}
    missing = []
    for setting in sorted(config["settings"]):
        for system in systems_order(config):
            listed = fm.attempts(root, cell_of(config, setting, system))
            attempts[f"{setting}:{system}"] = listed
            first = [a for a in listed if fm.registered(a)][:1]
            if first:
                found[(setting, system)] = Path(root) / fm.EXPERIMENT / first[0]["run_id"]
            else:
                missing.append(f"{setting}:{system}")
    return found, attempts, missing


def cell_of(config: Mapping[str, Any], setting: str, system: str) -> dict[str, Any]:
    spec = config["systems"][system]
    cell: dict[str, Any] = {"stage": "score", "system": system, "setting": setting}
    if spec["kind"] == "engine":
        cell["budget"] = str(spec.get("budget") or config["budgets"][0])
    return cell


def load_records(split: str, histories: Iterable[str]) -> tuple[list, list, list]:
    """Read tasks, messages and gold (2.4, 2.2, 2.1) of the dialogues, through `load_split`,
    which checks the manifests (the score runs read the same)."""
    wanted = set(histories)
    records = load_split(multiwoz.BENCHMARK, split)
    tasks = [t.to_record() for t in records.schedules["read_tasks.jsonl"]
             if t.history_id in wanted]
    messages = [m.to_record() for m in records.messages if m.history_id in wanted]
    gold = [g.to_record() for g in records.gold if g.history_id in wanted]
    return tasks, messages, gold


# ---------------------------------------------------------------------------------------------
# Item values


def cell_items(predictions: list[dict], tasks: list[dict], messages: list[dict],
               gold: list[dict], derived: Mapping[str, dict]) -> dict[str, dict[str, dict]]:
    """metric -> values (invalid output as 0), clusters, outputs: the T028 definitions and
    E011's stale-value use."""
    aligned = align(tasks, messages, gold, predictions)
    gold_by_ann = {ann: {g["task_id"]: g for g in gold if g["annotation"] == ann}
                   for ann in ANNOTATIONS}
    items: dict[str, dict[str, dict]] = {}
    for metric, m in multiwoz.score_values(aligned, gold_by_ann, derived).items():
        if metric.startswith(NOT_REPORTED):
            continue
        items[metric] = {
            "values": {k: 0.0 if m["outputs"][k] == "invalid" else float(v)
                       for k, v in m["values"].items()},
            "clusters": dict(m["cluster"]), "outputs": dict(m["outputs"])}
    stale = [r for r in ablation_b.mw_values(aligned, gold_by_ann, derived)
             if r["metric"] == STALE]
    items[STALE] = {"values": {r["key"]: float(r["value"]) for r in stale},
                    "clusters": {r["key"]: r["cluster"] for r in stale},
                    "outputs": {r["key"]: r["output"] for r in stale}}
    return items


def verify_against_summary(items: Mapping[str, dict], summary: Mapping[str, Any],
                           name: str) -> int:
    """Every metric's micro mean and count equal those of the score run's `summary.json`."""
    checked = 0
    for metric, m in items.items():
        if metric == STALE:
            continue
        s = summary.get(metric)
        if s is None:
            raise ReportError(f"{name}: {metric} is not in the score run's summary.json")
        n = len(m["values"])
        value = sum(m["values"].values()) / n if n else None
        if s["n"] != n or (value is None) != (s["value"] is None) or (
                value is not None and abs(value - s["value"]) > TOLERANCE):
            raise ReportError(f"{name}: {metric} recomputed {value} over {n} items, the score "
                              f"run has {s['value']} over {s['n']}")
        checked += 1
    return checked


def metric_list(items: Mapping[str, dict]) -> list[str]:
    strata = sorted(m for m in items if m.startswith(STRATA_OF))
    return [*PRIMARY, *PRIMARY_EXACT, *FURTHER, *FURTHER_EXACT, *strata, STALE]


# ---------------------------------------------------------------------------------------------
# Jobs (run in worker processes; results do not depend on the number of workers)


def _job(job: tuple) -> tuple[tuple, dict[str, Any]]:
    kind, key, args, boot = job
    if kind == "diff":
        a, b = args
        return key, mp.paired_difference(a["values"], b["values"], a["clusters"], b["clusters"],
                                         outputs_a=a["outputs"], outputs_b=b["outputs"], **boot)
    if kind == "share":
        arms = args
        return key, mp.guard_share(*(x["values"] for x in arms),
                                   [x["clusters"] for x in arms], **boot)
    m = args
    return key, mp.cell_summary(m["values"], m["clusters"], m["outputs"], interval=True, **boot)


def run_jobs(jobs: list[tuple], workers: int) -> dict[tuple, dict[str, Any]]:
    if workers <= 1:
        return dict(_job(j) for j in jobs)
    with ProcessPoolExecutor(max_workers=workers,
                             mp_context=multiprocessing.get_context("spawn")) as pool:
        return dict(pool.map(_job, jobs, chunksize=1))


# ---------------------------------------------------------------------------------------------
# Analysis


def analyse(config: Mapping[str, Any], inputs: Mapping[tuple[str, str], dict[str, Any]],
            items: Mapping[tuple[str, str], Mapping[str, dict]], boot: Mapping[str, int],
            workers: int) -> dict[str, Any]:
    """Cells, contrasts, guard share and stale-value use from the item values of every cell."""
    settings = sorted({s for s, _ in inputs})
    cells: dict[str, dict[str, Any]] = {s: {} for s in settings}
    jobs: list[tuple] = []
    for (setting, system), m in sorted(items.items()):
        cells[setting][system] = {"metrics": {
            metric: mp.cell_summary(v["values"], v["clusters"], v["outputs"])
            for metric, v in sorted(m.items()) if metric != STALE}}
        jobs.append(("cell", (setting, system), m[STALE], dict(boot)))
    table: dict[str, dict[str, Any]] = {s: {} for s in settings}
    for setting in settings:
        for label, c in contrasts(config).items():
            entry = {**c, "metrics": {}}
            table[setting][label] = entry
            ka, kb = (setting, c["a"]), (setting, c["b"])
            if ka not in items or kb not in items:
                entry["status"] = "not available (cell missing)"
                continue
            names = metric_list(items[ka])
            if set(names) != set(metric_list(items[kb])):
                raise mp.UnpairedError(f"{setting}: {label}: the cells have different strata: "
                                       f"{sorted(set(names) ^ set(metric_list(items[kb])))}")
            for metric in names:
                jobs.append(("diff", (setting, label, metric),
                             (items[ka][metric], items[kb][metric]), dict(boot)))
    share: dict[str, dict[str, Any]] = {}
    arms = share_arms(config)
    for setting in settings:
        keys = {role: (setting, system) for role, system in arms.items()}
        entry = {"tag": f"{arms['tag_on']} - {arms['tag_off']}",
                 "guard": f"{arms['guard_on']} - {arms['guard_off']}", "metrics": {}}
        share[setting] = entry
        if any(k not in items for k in keys.values()):
            entry["status"] = "not available (cell missing)"
            continue
        for metric in SHARE_METRICS:
            jobs.append(("share", (setting, metric),
                         tuple(items[keys[r]][metric]
                               for r in ("tag_on", "tag_off", "guard_on", "guard_off")),
                         dict(boot)))
    results = run_jobs(jobs, workers)
    for (kind, key, _, _) in jobs:
        res = results[key]
        if kind == "cell":
            setting, system = key
            cells[setting][system]["metrics"][STALE] = res
        elif kind == "diff":
            setting, label, metric = key
            table[setting][label]["metrics"][metric] = res
        else:
            setting, metric = key
            share[setting]["metrics"][metric] = res
    return {"cells": cells, "contrasts": table, "guard_share": share}


def run(args: argparse.Namespace) -> dict[str, Any]:
    config_path = Path(args.config)
    config = fm.load_config(config_path)
    boot = check_config(config)
    code = rundir.code_state()
    runs_root = shared_dir("runs_root").resolve()
    scratch = runs_root / fm.SCRATCH
    if args.out is None:
        if args.smoke:
            raise ReportError("--smoke needs --out (a new directory under "
                              f"{scratch})")
        out = default_out(runs_root)
    else:
        out = Path(args.out).resolve()
    if out.exists():
        raise ReportError(f"{out} exists; results are never overwritten")
    if runs_root not in out.parents:
        raise ReportError(f"--out must lie under the runs root {runs_root}")
    if args.smoke != (scratch in out.parents):
        raise ReportError(f"--out of a {'smoke' if args.smoke else 'formal'} report must lie "
                          f"{'inside' if args.smoke else 'outside'} {scratch}")
    # a directory in a formal run root without formal-run.json breaks every later driver
    # command (fm.attempts), so the report never writes there
    for formal_root in {fm.run_root(config, None).resolve(),
                        *([Path(args.root).resolve()] if args.root else [])}:
        if out == formal_root or formal_root in out.parents:
            raise ReportError(f"--out lies in the formal run root {formal_root}; the driver "
                              "accepts only its own run directories there")
    attempts: dict[str, list] = {}
    missing: list[str] = []
    if args.smoke:
        if args.root is not None or not args.score:
            raise ReportError("--smoke takes --score SETTING:SYSTEM=DIR, not --root")
        chosen = {}
        for spec in args.score:
            label, _, path = spec.partition("=")
            setting, _, system = label.partition(":")
            if setting not in config["settings"] or system not in systems_order(config):
                raise ReportError(f"--score {spec}: unknown setting or system")
            if (setting, system) in chosen:
                raise ReportError(f"--score {label} given twice")
            chosen[(setting, system)] = Path(path)
        root = None
    else:
        if args.score:
            raise ReportError("--score is for --smoke; a formal report takes the first "
                              "registered score run of every cell under --root")
        if code.dirty:
            raise ReportError("the worktree has uncommitted or untracked files; a formal "
                              "report is made from committed code")
        if config_path.resolve() != fm.CONFIG.resolve():
            raise ReportError(f"a formal report reads the committed config "
                              f"{drive.repo_relative(fm.CONFIG)} only")
        problems = preregistration.check_repo()
        if problems:
            raise ReportError("the preregistration check reports problems: "
                              + "; ".join(str(p) for p in problems[:5]))
        root = Path(args.root).resolve() if args.root else fm.run_root(config, None)
        chosen, attempts, missing = discover(root, config)
    inputs = {key: score_input(path, smoke=args.smoke, root=root,
                               cell=None if args.smoke else cell_of(config, *key), config=config)
              for key, path in sorted(chosen.items())}
    if not inputs:
        raise ReportError("no score run to report")
    splits = {tuple(i["split"]) for i in inputs.values()}
    if len(splits) != 1 or len(next(iter(splits))) != 1:
        raise ReportError(f"the score runs are of different splits: {sorted(splits)}")
    split = next(iter(splits))[0]
    histories = {tuple(i["histories"]) for i in inputs.values()}
    if len(histories) != 1:
        raise ReportError("the cells do not hold the same dialogues; their items cannot pair")
    hist = list(next(iter(histories)))
    if not args.smoke:
        expected = fm.split_histories(split)
        if sorted(hist) != sorted(expected):
            raise ReportError(f"the cells hold {len(hist)} dialogues, not the "
                              f"{len(expected)} of the split")
    data = {json.dumps(i["data"], sort_keys=True) for i in inputs.values()}
    if len(data) != 1:
        raise ReportError("the score runs name different data")
    derived_by_cell = {}
    for key, i in inputs.items():
        rows = read_jsonl(Path(i["path"]) / "derived-gold.jsonl")
        derived_by_cell[key] = {r["task_id"]: r for r in rows}
    first = next(iter(derived_by_cell.values()))
    if any(d != first for d in derived_by_cell.values()):
        raise ReportError("the score runs wrote different derived gold (derived-gold.jsonl)")
    tasks, messages, gold = load_records(split, hist)
    items: dict[tuple[str, str], dict[str, dict]] = {}
    for key, i in inputs.items():
        predictions = []
        for u in i["upstream"]:
            predictions += read_jsonl(Path(u["path"]) / "predictions.jsonl")
        items[key] = cell_items(predictions, tasks, messages, gold, first)
        i["verified_metrics"] = verify_against_summary(
            items[key], _json(Path(i["path"]) / "summary.json"), f"{key[0]}:{key[1]}")
    analysis = analyse(config, inputs, items, boot, args.workers)
    result = {
        "experiment": fm.EXPERIMENT,
        "kind": "smoke" if args.smoke else ("formal-partial" if missing else "formal"),
        "out": out.as_posix(),
        "split": split, "n_dialogues": len(hist), "n_reads": len(tasks),
        "data": json.loads(next(iter(data))),
        "config": {"path": drive.repo_relative(config_path.resolve()),
                   "sha256": _sha256(config_path), "analysis": dict(config["analysis"]),
                   "budgets": config["budgets"]},
        "bootstrap": {"routine": "grace.eval.analysis.metrics.ablation_a.ratio_bootstrap",
                      "interval": "95% percentile, interpolated (ablation_a._quantile)",
                      "cluster": "dialogue", "unit": "item (numerator a - b, denominator 1)",
                      **boot},
        "metrics": {"primary": PRIMARY, "primary_exact": PRIMARY_EXACT, "further": FURTHER,
                    "further_exact": FURTHER_EXACT, "table": TABLE, "strata_of": list(STRATA_OF),
                    "small_stratum": mp.SMALL},
        "stale_value": {"metric": STALE, "definition": STALE_DEFINITION, "direction": "lower",
                        "code": "grace.cli.ablation_b.mw_values", "registered": False},
        "systems_order": systems_order(config), "supplement_systems": supplement_systems(config),
        "not_run": NOT_RUN, "supplement": SUPPLEMENT, "missing_cells": missing,
        "inputs": {f"{s}:{n}": {k: v for k, v in i.items() if k != "histories"}
                   for (s, n), i in inputs.items()},
        "attempts": attempts, **analysis,
        "code_sha": code.sha, "code_dirty": code.dirty,
        "command": shlex.join([sys.executable, "-m", "grace.cli.formal_multiwoz_report",
                               *args.argv]),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    out.mkdir(parents=True)
    (out / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n",
                                     encoding="utf-8")
    (out / "table.md").write_text(mp.render_table(result), encoding="utf-8")
    if args.smoke:
        (out / fm.SMOKE_FILE).write_text("Smoke report of grace.cli.formal_multiwoz_report on "
                                         "development runs. Not a formal analysis; no result "
                                         "of it is reported.\n", encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=None,
                        help="new directory; default for a formal report: "
                             "runs/E017/analysis/report-<UTC timestamp>")
    parser.add_argument("--config", type=Path, default=fm.CONFIG)
    parser.add_argument("--root", type=Path, default=None,
                        help="formal run root (default: runs/E017/artifacts/<run_worker>)")
    parser.add_argument("--smoke", action="store_true",
                        help="development score runs given with --score; labelled smoke")
    parser.add_argument("--score", action="append", default=[],
                        metavar="SETTING:SYSTEM=DIR", help="with --smoke: a score run")
    parser.add_argument("--workers", type=int, default=8,
                        help="processes for the bootstraps (no effect on the values)")
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(argv)
    args.argv = argv
    try:
        result = run(args)
    except (ReportError, mp.UnpairedError, fm.FormalRunError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(f"{result['kind']} report: {len(result['inputs'])} cells, "
          f"{sum(len(c) for c in result['contrasts'].values())} contrasts -> {result['out']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
