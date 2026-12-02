"""E019, the formal run on LongMemEval-S, part B: the accuracy comparison (no hypothesis;
preregistration protocol, sections 3, 4, 5, 7, 8 and 11; D012 Log decisions 29 to 31).

    uv run python -m grace.cli.formal_longmemeval_b ingest --system grace-slots --compute "<r>"
    uv run python -m grace.cli.formal_longmemeval_b ingest --system mem0 --reader qwen3-8b \\
        --compute "<reservation>"
    uv run python -m grace.cli.formal_longmemeval_b read --system grace --reader qwen3-32b \\
        --budget 1024 --ingest <ingest run> --compute "<reservation>"
    uv run python -m grace.cli.formal_longmemeval_b run --system rrf --reader qwen3-8b \\
        --budget 1024 --compute "<reservation>"
    uv run python -m grace.cli.formal_longmemeval_b run --system full-history-cached \\
        --reader qwen3.5-27b --budget full --reader-url <server> --compute "<reservation>"
    uv run python -m grace.cli.formal_longmemeval_b judge --run <read or system run> \\
        --judge-url <blind-judge server> --gpus <its GPUs> --compute "<reservation>"
    uv run python -m grace.cli.formal_longmemeval_b official-judge --run <read or system run> \\
        --price <input,cached_input,output USD per 1M> --price-source "<where, when>" \\
        --max-usd <total for E019>
    uv run python -m grace.cli.formal_longmemeval_b judge-score --run <run> --judge-run <judge run>
    uv run python -m grace.cli.formal_longmemeval_b evidence-score --run <read or system run>

Part A (the writer pass of the main configuration and the natural-staleness probe, H2c) has its
own entry point, `grace.cli.formal_longmemeval`; its registered ingest A-1 is the write side of
`grace` and `grace-template` here. This entry point adds no measurement. Every command calls the
function of the development driver that produced the development evidence, with
`configs/experiments/E019/accuracy.yaml`:

- `ingest`: `grace.eval.runner.harness.stages.run_ingest` (E007, E014: `drive.py --stage ingest`);
- `read`, `run`: `grace.cli.reader_scale.run`, stage `read` on the named ingest run or stage
  `system` (E022, T037);
- `judge`: `grace.cli.run.judge` with `configs/judges/blind.yaml` (local vLLM judge);
- `official-judge`: `grace.cli.run.judge.run_judge` with the official LongMemEval judge
  (`grace.eval.analysis.judging.official.longmemeval_judge`, `configs/judges/
  longmemeval-official.yaml`, Azure OpenAI; D012 decision 30). This command is new reporting
  code (protocol section 11): the judge function, the stage and the spend guard existed and are
  called unchanged; what is new is that they are put together here for the official templates;
- `judge-score`: `grace.cli.judge_score` (the registered judged metrics of the judge of the judge
  run: `judge-accuracy` for the blind judge, `official-judge-accuracy` for the official one);
- `evidence-score`: `grace.cli.evidence_score` (E013).

What is done here, because the development drivers fix it in module state:

- the experiment of every record and run directory is `E019`;
- `reader_scale.run` takes a config mapping; the driver builds it for one cell;
- the development drivers record `sys.argv` as the command; it is set to the command line of
  this entry point for the duration of the call;
- D012 decision (29): for a system whose entry in the config has `engine_params` (full history),
  the loader of engine configs returns the frozen file with these keys of `params` replaced, for
  the duration of the call (`window_tokens` and `prompt_reserve_tokens`: the window of the
  long-context model instead of that of Qwen3-8B). The frozen file is not changed; the values the
  run used are in its `resolved-config.yaml` (`engine`) and in `formal-run.json`
  (`engine_params`). A disclosed deviation from the frozen engine block.

A formal run reads the held-out split of `configs/benchmarks/longmemeval-s.yaml`, restricted to
the 277 histories of the committed list (the population of part A), and is written under
`runs/E019/artifacts/<run_worker>/`. Before anything is created, a formal command

- refuses a worktree with uncommitted or untracked files, a config outside the repository, a
  tree in which `grace.cli.preregistration check` reports a problem, and a list file whose
  SHA-256 is not the one of the config;
- requires `--compute` for every command that calls a local model server (`ingest`, `read`,
  `run`, `judge`); `official-judge` calls Azure OpenAI and needs `--price`, `--price-source` and
  `--max-usd` instead, and its three environment variables (checked for presence only; their
  values are never printed or recorded);
- refuses `--fake-backend` and `--history`: a formal run covers the 277 histories;
- checks the run a command builds on: experiment E019, completed, committed code, the bound
  held-out data, the 277 histories exactly, a formal run of this entry point (its
  `formal-run.json`), not a smoke run, lying in the run root and the first registered run of its
  cell there (completed and, for a run that writes or reads with a model, not an infrastructure
  failure by its post-run counts). For a `read`: the ingest run is of the engine config the
  system reads from, with a `write_side` identical to the one the system's engine fixes; a
  per-reader ingest was made with the reader of the read; a shared ingest made no call on the
  run's model. A read of `grace` or `grace-template` sits on the ingest A-1 of part A, named in
  the config (`part_a.run`), which must pass the checks of part A
  (`formal_longmemeval.check_ingest_runs`: its run root, its cell, its post-run counts, the first
  registered run of its cell, engine `grace.yaml`, writer Qwen3-32B, the 277 histories);
- lists the earlier runs of the same cell in the run root and refuses when there is one, unless
  `--another-attempt "<reason>"` is given (protocol section 7, D012 Log reading 26);
- for a command that calls a local server (also in smoke mode, unless `--fake-backend`): asks
  every endpoint for its model list (`GET <base_url>/models`, no model call) and refuses unless
  each answers and serves exactly the expected name; the writer must have a window
  (`max_model_len`) of at least 32,768 tokens and a long-context reader at least the
  `window_tokens` the run uses.

After `ingest`, `read` and `run`, the post-run counts of D012 reading (26) are written to
`formal-postrun.json` and printed, with the code of the E018 driver (`formal_locomo.
postrun_counts`): a run is an infrastructure failure if and only if a write-side call (writer or
embedding) failed all its transport attempts; such a run is not registered and is rerun with the
attempt listed. Read-side calls are counted apart. No result is read.

`official-judge` sums the spend of the earlier official judge runs in the run root (from their
`judge-usage.jsonl` and the prices they recorded) and caps this run at `--max-usd` minus that
sum; the run stops when the cap is reached or projected (`SpendGuard`). The price is given on
the command line because it must be read again before the run (D012 decision 30).

`--smoke-root DIR` is the dry run of the same code path on development data: the split is the
development split of the same binding, the run is written under `DIR`, which must lie outside
the run directories of every node (under the runs root only `runs/scratch/` and the development
areas `runs/E019/artifacts/<name>-dev/` are accepted), and a file `SMOKE.txt`, written when the
run directory is created, says so. With `--fake-backend` the model stages run on the harness's
fake backend. A smoke run is not a formal run and no result of it is reported. Without
`--smoke-root` a split that is not held-out is refused, and with it a held-out run is.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import os
import shlex
import sys
import urllib.request
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from grace.cli import (
    evidence_score,
    formal_longmemeval,
    judge_score,
    preregistration,
    reader_scale,
)
from grace.cli.formal_locomo import (
    POSTRUN,
    _stamp,
    fake_backend,
    recorded_command,
    report_postrun,
)
from grace.cli.run import judge as judge_stage
from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.runner.harness import drive, rundir, stages

EXPERIMENT = "E019"
CONFIG = REPO_ROOT / "configs" / "experiments" / "E019" / "accuracy.yaml"
BENCHMARK = "longmemeval-s"
BOUND_CONFIG = "configs/benchmarks/longmemeval-s.yaml"
SIDECAR = "formal-run.json"
SMOKE_FILE = "SMOKE.txt"
SMOKE_NOTE = ("Smoke run of grace.cli.formal_longmemeval_b on development data (dry run of the "
              "E019 part B code path). Not a formal run; no result of it is reported.\n")
HISTORIES_COPY = "longmemeval-histories.txt"
CPU = "none (CPU only)"
AZURE = "none (Azure OpenAI, no local GPU)"
MODEL_COMMANDS = ("ingest", "read", "run", "judge")     # they call a local model server
COUNTED_COMMANDS = ("ingest", "read", "run")            # post-run counts of reading (26)
SCRATCH = "scratch"
DEV_SUFFIX = "-dev"                                     # runs/E019/artifacts/<name>-dev
NO_RECORDS = "no records"
WRITER_WINDOW_MIN = formal_longmemeval.WRITER_WINDOW_MIN
ENGINE_PARAM_KEYS = {"window_tokens", "prompt_reserve_tokens"}
ACCURACY_KEYS = ("experiment", "seed", "run_worker", "benchmark", "population", "budgets",
                 "readers", "servers", "workers", "judge", "official_judge",
                 "shared_ingest_reader", "part_a", "systems")
PROMPTS = REPO_ROOT / "configs" / "common" / "prompts.yaml"
OFFICIAL = "longmemeval-official"
BLIND = "blind"


class FormalRunError(ValueError):
    """The config, the run root or an upstream run is not one a formal (or a smoke) run of E019
    part B may use."""


def _yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _run_json(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / "run.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _resolved(run_dir: Path) -> dict[str, Any]:
    path = Path(run_dir) / "resolved-config.yaml"
    return (_yaml(path) or {}) if path.is_file() else {}


def bound() -> dict[str, Any]:
    return _yaml(REPO_ROOT / BOUND_CONFIG)


# ---------------------------------------------------------------------------------------------
# Config


def load_accuracy(path: Path = CONFIG) -> dict[str, Any]:
    """`accuracy.yaml`, checked: the experiment, the bound benchmark config, budgets that are
    memory levels, readers of each system, and engine parameters only where D012 (29) allows
    them."""
    config = _yaml(path)
    missing = [k for k in ACCURACY_KEYS if k not in config]
    if missing:
        raise FormalRunError(f"{path}: missing {missing}")
    if config["experiment"] != EXPERIMENT:
        raise FormalRunError(f"{path}: experiment must be {EXPERIMENT}")
    bench = config["benchmark"]
    if bench["name"] != BENCHMARK or bench["config"] != BOUND_CONFIG:
        raise FormalRunError(f"{path}: {EXPERIMENT} reads {BENCHMARK} through {BOUND_CONFIG}")
    levels = drive.budgets()["answer"]["memory_levels"]
    for name, spec in config["systems"].items():
        unknown = [b for b in spec["budgets"] if b not in levels or b not in config["budgets"]]
        if unknown:
            raise FormalRunError(f"{path}: {name}: budgets {unknown} are not memory levels")
        if spec["stage"] not in ("read", "system"):
            raise FormalRunError(f"{path}: {name}: unknown stage {spec['stage']!r}")
        if (spec["stage"] == "read") != ("ingest" in spec):
            raise FormalRunError(f"{path}: {name}: `ingest` goes with stage read, and only "
                                 "with it")
        if spec.get("ingest") not in (None, "part-a", "shared", "per-reader"):
            raise FormalRunError(f"{path}: {name}: unknown ingest mode {spec['ingest']!r}")
        if not spec.get("readers") or set(spec["readers"]) - set(config["readers"]):
            raise FormalRunError(f"{path}: {name}: its readers must be readers of the config")
        params = spec.get("engine_params")
        if params is not None:
            if set(params) - ENGINE_PARAM_KEYS or spec["stage"] != "system":
                raise FormalRunError(f"{path}: {name}: engine_params may set only "
                                     f"{sorted(ENGINE_PARAM_KEYS)}, of a system run (D012 29)")
            engine = drive.load_engine_config(REPO_ROOT / spec["engine"])
            if engine["engine"] != "raw" or set(params) - set(engine["params"]):
                raise FormalRunError(f"{path}: {name}: engine_params replace keys of the raw "
                                     "engine's params only")
    if config["shared_ingest_reader"] not in config["readers"]:
        raise FormalRunError(f"{path}: shared_ingest_reader is not a reader")
    if config["part_a"]["config"] != drive.repo_relative(
            formal_longmemeval.CONFIG):
        raise FormalRunError(f"{path}: part_a.config is not the config of part A")
    part_a = _yaml(REPO_ROOT / config["part_a"]["config"])
    if {k: config["population"][k] for k in ("histories", "histories_sha256", "expected")} != {
            k: part_a["population"][k] for k in ("histories", "histories_sha256", "expected")}:
        raise FormalRunError(f"{path}: the population is not the one of part A")
    return config


def split_for(config: Mapping[str, Any], *, smoke: bool) -> str:
    name = config["benchmark"]["smoke_split" if smoke else "split"]
    spec = (bound().get("splits") or {}).get(name)
    kind = spec["kind"] if spec else None
    if kind != ("development" if smoke else "held-out"):
        raise FormalRunError(f"a {'smoke' if smoke else 'formal'} run of {EXPERIMENT} does not "
                             f"read the split {name!r} of kind {kind!r}")
    return name


def population(config: Mapping[str, Any]) -> list[str]:
    """The 277 histories of the committed list, checked against the SHA-256 of the config and
    against the held-out IDs of the binding."""
    spec = config["population"]
    path = REPO_ROOT / spec["histories"]
    digest = formal_longmemeval._sha256(path)
    if digest != spec["histories_sha256"]:
        raise FormalRunError(f"{spec['histories']}: SHA-256 {digest} is not the one of the "
                             "config")
    histories = formal_longmemeval.read_list(path)
    held_out = set(bound()["splits"]["held-out"]["histories"])
    if len(set(histories)) != int(spec["expected"]) or set(histories) - held_out:
        raise FormalRunError(f"{spec['histories']}: not {spec['expected']} distinct held-out IDs")
    return histories


def system_spec(config: Mapping[str, Any], system: str) -> dict[str, Any]:
    if system not in config["systems"]:
        raise FormalRunError(f"unknown system {system!r}; systems are "
                             f"{sorted(config['systems'])}")
    return config["systems"][system]


def reader_spec(config: Mapping[str, Any], reader: str) -> dict[str, Any]:
    if reader not in config["readers"]:
        raise FormalRunError(f"unknown reader {reader!r}; readers are "
                             f"{sorted(config['readers'])}")
    return config["readers"][reader]


def check_reader(config: Mapping[str, Any], system: str, reader: str) -> None:
    reader_spec(config, reader)
    if reader not in system_spec(config, system)["readers"]:
        raise FormalRunError(f"{system} is not run with {reader} (D012 decision 31); its readers "
                             f"are {system_spec(config, system)['readers']}")


def budget_of(config: Mapping[str, Any], system: str, budget: str) -> int | None:
    """`--budget` as the harness takes it (None for `full`); it must be a budget of the system."""
    value: Any = "full" if budget == "full" else int(budget)
    if value not in system_spec(config, system)["budgets"]:
        raise FormalRunError(f"{system} is not run at budget {budget} (D012 decision 31); its "
                             f"budgets are {system_spec(config, system)['budgets']}")
    return None if value == "full" else value


def ingest_plan(config: Mapping[str, Any], system: str, reader: str | None) -> dict[str, Any]:
    """Of the ingest run a system reads from: its engine config, its mode (`part-a`, `shared`
    or `per-reader`) and the reader that is the run's model."""
    spec = system_spec(config, system)
    if spec["stage"] != "read":
        raise FormalRunError(f"{system} has no ingest run: its stage is {spec['stage']!r}")
    mode = spec["ingest"]
    if mode == "part-a":
        engine = _yaml(REPO_ROOT / config["part_a"]["config"])["ingest"]["engine"]
        return {"engine": engine, "mode": mode, "reader": config["shared_ingest_reader"]}
    if mode == "per-reader":
        if reader is None:
            raise FormalRunError(f"the ingest of {system} calls the run's model: give --reader")
        check_reader(config, system, reader)
    return {"engine": spec["engine"], "mode": mode,
            "reader": reader if mode == "per-reader" else config["shared_ingest_reader"]}


def reader_url(config: Mapping[str, Any], reader: str, given: str | None) -> str:
    url = given or reader_spec(config, reader)["base_url"]
    if not url:
        raise FormalRunError(f"{reader} has no server in the config: give --reader-url")
    return url


def client_for(config: Mapping[str, Any], reader: str, urls: Mapping[str, str | None]
               ) -> drive.ClientSettings:
    return drive.ClientSettings(
        reader_url(config, reader, urls.get("reader")), REPO_ROOT / reader_spec(config, reader)
        ["model"], urls.get("embed") or config["servers"]["embed"],
        writer_url=urls.get("writer") or config["servers"]["writer"])


def reader_scale_config(config: Mapping[str, Any], system: str, reader: str,
                        budget: int | None, split: str, upstream: Path | None,
                        urls: Mapping[str, str | None]) -> dict[str, Any]:
    """The config mapping `reader_scale.run` takes, for one cell."""
    spec = system_spec(config, system)
    entry: dict[str, Any] = {"stage": spec["stage"], "workers": int(config["workers"]["read"])}
    if upstream is not None:
        entry["upstream"] = Path(upstream).resolve().as_posix()
    return {"experiment": EXPERIMENT, "seed": int(config["seed"]),
            "budget": "full" if budget is None else budget,
            "run_root": f"{EXPERIMENT}/artifacts/{config['run_worker']}",
            "readers": {reader: {"model": reader_spec(config, reader)["model"],
                                 "base_url": reader_url(config, reader, urls.get("reader"))}},
            "servers": {"writer": urls.get("writer") or config["servers"]["writer"],
                        "embed": urls.get("embed") or config["servers"]["embed"]},
            "targets": {BENCHMARK: {"benchmark": BENCHMARK, "split": split}},
            "systems": {system: {"engine": spec["engine"], "targets": {BENCHMARK: entry}}}}


def engine_params(config: Mapping[str, Any], system: str) -> dict[str, Any] | None:
    params = system_spec(config, system).get("engine_params")
    return dict(params) if params else None


@contextlib.contextmanager
def engine_overrides(config: Mapping[str, Any], system: str) -> Iterator[None]:
    """D012 decision (29): while the call runs, the engine config of `system` is loaded with the
    keys of its `engine_params` replaced; every other engine config is loaded as it is."""
    params = engine_params(config, system)
    if not params:
        yield
        return
    target = (REPO_ROOT / system_spec(config, system)["engine"]).resolve()
    original = drive.load_engine_config

    def load(path: Path) -> dict[str, Any]:
        loaded = original(path)
        if Path(path).resolve() == target:
            loaded = copy.deepcopy(loaded)
            loaded["params"].update(params)
        return loaded

    saved_stages = stages.load_engine_config
    drive.load_engine_config = load
    stages.load_engine_config = load
    try:
        yield
    finally:
        drive.load_engine_config = original
        stages.load_engine_config = saved_stages


# ---------------------------------------------------------------------------------------------
# Run root, cells and attempts


def home() -> Path:
    return (shared_dir("runs_root") / EXPERIMENT).resolve()


def run_root(config: Mapping[str, Any], smoke_root: Path | None) -> Path:
    """`runs/E019/artifacts/<run_worker>`, or the smoke root: outside the runs root, or under
    `runs/scratch/`, or under a development area `runs/E019/artifacts/<name>-dev/`."""
    if smoke_root is not None:
        root = Path(smoke_root).resolve()
        runs = shared_dir("runs_root").resolve()
        if root == runs or runs in root.parents:
            parts = root.relative_to(runs).parts
            dev = (len(parts) >= 3 and parts[:2] == (EXPERIMENT, "artifacts")
                   and parts[2].endswith(DEV_SUFFIX))
            if not (parts and parts[0] == SCRATCH) and not dev:
                raise FormalRunError(f"a smoke run is not written under {runs} outside "
                                     f"{runs / SCRATCH} and {home() / 'artifacts'}/<name>"
                                     f"{DEV_SUFFIX}")
        return root
    root = home() / "artifacts" / config["run_worker"]
    if root.name.endswith(DEV_SUFFIX):
        raise FormalRunError(f"run_worker {config['run_worker']!r} names a development area")
    return root


def judge_metric(judge: str | None) -> str:
    return "official-judge-accuracy" if judge == OFFICIAL else "judge-accuracy"


def cell_of(run_dir: Path) -> dict[str, Any] | None:
    """What a run directory is a run of, from its own records; a directory with its sidecar and
    without both records is an attempt of the cell its sidecar names."""
    run = _run_json(run_dir)
    if run is None or not (Path(run_dir) / "resolved-config.yaml").is_file():
        sidecar = Path(run_dir) / SIDECAR
        if sidecar.is_file():
            return json.loads(sidecar.read_text(encoding="utf-8")).get("cell")
        return None
    config = _resolved(run_dir)
    stage = run.get("stage")
    model = config.get("model") if isinstance(config.get("model"), dict) else {}
    if stage == "ingest":
        return {"stage": "ingest", "engine_config": config.get("engine_config"),
                "model_config": model.get("model_config")}
    if stage in ("read", "system"):
        return {"stage": stage, "engine_config": config.get("engine_config"),
                "model_config": model.get("model_config"),
                "budget_tokens": config.get("budget_tokens")}
    if stage == "judge":
        return {"stage": "judge", "judge": config.get("judge"),
                "system_run": config.get("upstream_run")}
    if stage == "score":
        if "judge" in config:
            return {"stage": "score", "metric": judge_metric(config.get("judge")),
                    "system_run": config.get("system_run"), "judge_run": config.get("judge_run")}
        if config.get("scorer") == "grace.cli.evidence_score":
            return {"stage": "score", "metric": "evidence",
                    "system_run": config.get("upstream_run")}
    return {"stage": stage}


def wanted_cell(args: argparse.Namespace, config: Mapping[str, Any]) -> dict[str, Any]:
    """The cell of the command, in the form `cell_of` reads back from a run directory."""
    command = args.command
    if command == "ingest":
        plan = ingest_plan(config, args.system, args.reader)
        if plan["mode"] == "part-a":
            raise FormalRunError(f"{args.system} reads the ingest A-1 of part A "
                                 "(grace.cli.formal_longmemeval); it has no ingest run here")
        if plan["mode"] == "shared" and args.reader not in (None, plan["reader"]):
            raise FormalRunError(f"the ingest of {args.system} is shared by the two model "
                                 f"settings and is made with {plan['reader']}; omit --reader")
        return {"stage": "ingest", "engine_config": plan["engine"],
                "model_config": reader_spec(config, plan["reader"])["model"]}
    if command in ("read", "run"):
        spec = system_spec(config, args.system)
        stage = "read" if command == "read" else "system"
        if spec["stage"] != stage:
            raise FormalRunError(f"{args.system} is run with the command "
                                 f"`{'read' if spec['stage'] == 'read' else 'run'}`")
        check_reader(config, args.system, args.reader)
        return {"stage": stage, "engine_config": spec["engine"],
                "model_config": reader_spec(config, args.reader)["model"],
                "budget_tokens": budget_of(config, args.system, args.budget)}
    system = (_run_json(args.run) or {}).get("run_id")
    if command in ("judge", "official-judge"):
        return {"stage": "judge", "judge": OFFICIAL if command == "official-judge" else BLIND,
                "system_run": system}
    if command == "judge-score":
        judge = _resolved(args.judge_run).get("judge")
        return {"stage": "score", "metric": judge_metric(judge), "system_run": system,
                "judge_run": (_run_json(args.judge_run) or {}).get("run_id")}
    return {"stage": "score", "metric": "evidence", "system_run": system}


def _postrun(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / POSTRUN
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def registered(attempt: Mapping[str, Any]) -> bool:
    """A completed run; a run that writes or reads with a model also needs its post-run counts
    without an infrastructure failure (D012 reading 26)."""
    if attempt["status"] != "completed":
        return False
    if attempt["stage"] in ("ingest", "read", "system"):
        return attempt["infrastructure_failure"] is False
    return True


def attempts(root: Path, cell: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The runs of `cell` under the run root, oldest first."""
    found = []
    where = Path(root) / EXPERIMENT
    for run_dir in sorted(p for p in where.iterdir() if p.is_dir()) if where.is_dir() else []:
        if cell_of(run_dir) != dict(cell):
            continue
        run = _run_json(run_dir) or {}
        sidecar = run_dir / SIDECAR
        counts = _postrun(run_dir)
        found.append({"run_id": run.get("run_id") or run_dir.name,
                      "started_at": run.get("started_at"),
                      "status": run.get("status") or NO_RECORDS, "failure": run.get("failure"),
                      "stage": cell.get("stage"),
                      "infrastructure_failure": (counts or {}).get("infrastructure_failure"),
                      "_created": sidecar.stat().st_mtime_ns if sidecar.is_file() else 0})
    found.sort(key=lambda a: (_stamp(a["run_id"]), a["started_at"] or "", a["_created"],
                              a["run_id"]))
    for a in found:
        del a["_created"]
    return found


def check_attempts(earlier: list[dict[str, Any]], reason: str | None) -> None:
    for a in earlier:
        infra = (" (infrastructure failure, D012 Log reading 26)"
                 if a.get("infrastructure_failure") else "")
        print(f"earlier attempt: {a['run_id']} started {a['started_at']} status {a['status']}"
              + (f" ({a['failure']})" if a.get("failure") else "") + infra)
    if any(registered(a) for a in earlier) and not reason:
        raise FormalRunError("a registered run of this cell exists; the first registered run "
                             "is the one reported. A further run needs --another-attempt "
                             "\"<reason>\" and is reported as additional")
    if earlier and not reason:
        raise FormalRunError("earlier attempts of this cell exist and none is registered; a "
                             "rerun is allowed only after an infrastructure failure (D012 Log "
                             "reading 26) or as the integration owner decides: pass "
                             "--another-attempt \"<reason>\"")


# ---------------------------------------------------------------------------------------------
# Upstream checks


def check_upstream(run_dir: Path, wanted: tuple[str, ...], *, smoke: bool,
                   root: Path | None = None, histories: list[str] | None = None
                   ) -> dict[str, Any]:
    """The run a command builds on (module docstring). Smoke: a completed run of one of these
    stages on a development split (never a held-out run)."""
    run_dir = Path(run_dir)
    run = _run_json(run_dir)
    if run is None:
        raise FormalRunError(f"{run_dir}: not a run directory")
    binding = bound()
    kinds = {name: spec["kind"] for name, spec in binding["splits"].items()}
    data = [(d.get("benchmark"), d.get("split"), d.get("manifest_sha256"))
            for d in run.get("data") or []]
    checks = [(f"stage is {run.get('stage')!r}, not one of {wanted}", run.get("stage") in wanted),
              ("status is not completed", run.get("status") == "completed")]
    if smoke:
        checks.append((f"data {data} is not a development split of {BENCHMARK}", bool(data) and all(
            b == BENCHMARK and kinds.get(s) == "development" for b, s, _ in data)))
    else:
        expected = [(BENCHMARK, "held-out", binding["manifest_sha256"])]
        held = sorted(_resolved(run_dir).get("histories") or [])
        checks += [
            (f"experiment is not {EXPERIMENT}", run.get("experiment") == EXPERIMENT),
            ("code_dirty is not false", run.get("code_dirty") is False),
            (f"data {data} is not the bound held-out data {expected}", data == expected),
            ("a smoke run", not (run_dir / SMOKE_FILE).exists()),
            (f"no {SIDECAR}: not a formal run of this entry point",
             (run_dir / SIDECAR).is_file())]
        if histories is not None:
            checks.append((f"its {len(held)} histories are not the {len(histories)} of the list",
                           held == sorted(histories)))
        if root is None:
            raise ValueError("a formal upstream check needs the run root")
        inside = run_dir.resolve().parent == (Path(root) / EXPERIMENT).resolve()
        checks.append((f"not a run directory of the run root {Path(root) / EXPERIMENT}", inside))
        if inside:
            first = [a["run_id"] for a in attempts(root, cell_of(run_dir) or {})
                     if registered(a)][:1]
            checks.append((f"not the first registered run of its cell, which is {first}",
                           first == [run.get("run_id")]))
    problems = [name for name, ok in checks if not ok]
    if problems:
        raise FormalRunError(f"{run_dir}: " + "; ".join(problems))
    return run


def calls_on_run_model(ingest_dir: Path) -> int:
    label = (_resolved(ingest_dir).get("model") or {}).get("label")
    path = Path(ingest_dir) / "calls.jsonl"
    if not path.is_file():
        return 0
    with path.open(encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip() and json.loads(line).get("model") == label)


def part_a_run(config: Mapping[str, Any]) -> Path:
    return (shared_dir("runs_root") / config["part_a"]["run"]).resolve()


def check_ingest(ingest_dir: Path, config: Mapping[str, Any], system: str, reader: str, *,
                 smoke: bool, fake: bool = False, root: Path | None = None,
                 histories: list[str] | None = None) -> None:
    """The ingest run a read run of `system` with `reader` sits on (module docstring)."""
    plan = ingest_plan(config, system, reader)
    ingest_dir = Path(ingest_dir)
    if plan["mode"] == "part-a" and not smoke:
        if ingest_dir.resolve() != part_a_run(config):
            raise FormalRunError(f"{ingest_dir}: {system} reads the ingest A-1 of part A, "
                                 f"{part_a_run(config)}")
        part_a = formal_longmemeval.resolve(_yaml(REPO_ROOT / config["part_a"]["config"]),
                                            smoke=False)
        try:
            formal_longmemeval.check_ingest_runs([ingest_dir], part_a, histories or [],
                                                 ingest_dir.parents[1])
        except formal_longmemeval.FormalRunError as error:
            raise FormalRunError(f"the ingest of part A: {error}") from error
    elif plan["mode"] == "part-a":
        check_upstream(ingest_dir, ("ingest",), smoke=True)
    else:
        check_upstream(ingest_dir, ("ingest",), smoke=smoke, root=root, histories=histories)
    resolved = _resolved(ingest_dir)
    problems = []
    if resolved.get("engine_config") != plan["engine"]:
        problems.append(f"its engine config is {resolved.get('engine_config')!r}; {system} "
                        f"reads from an ingest of {plan['engine']!r}")
    own = system_spec(config, system)["engine"]
    if own == plan["engine"] and resolved.get("write_side") != stages.write_side(
            drive.load_engine_config(REPO_ROOT / own)):
        problems.append(f"its write_side is not the one {own} fixes")
    if not fake:
        model = (resolved.get("model") or {}).get("model_config")
        wanted = reader_spec(config, plan["reader"])["model"]
        if model != wanted:
            problems.append(f"its model is {model!r}; "
                            + (f"the ingest of {system} calls the run's model and the read "
                               f"uses {wanted!r}" if plan["mode"] == "per-reader" else
                               f"a shared ingest is made with {wanted!r}"))
        if plan["mode"] != "per-reader" and (n := calls_on_run_model(ingest_dir)):
            problems.append(f"{n} of its calls went to the run's model: it cannot be shared "
                            "by the two model settings")
    if problems:
        raise FormalRunError(f"{ingest_dir}: " + "; ".join(problems))


def check_judge_run(judge_dir: Path, run_dir: Path, *, smoke: bool,
                    root: Path | None = None) -> None:
    check_upstream(judge_dir, ("judge",), smoke=smoke, root=root)
    named = [(u.get("run_id"), u.get("run_json_sha256"))
             for u in (_run_json(judge_dir) or {}).get("upstream") or []]
    run = _run_json(run_dir) or {}
    if named != [(run.get("run_id"), rundir.file_sha256(Path(run_dir) / "run.json"))]:
        raise FormalRunError(f"{judge_dir}: not the judge run of {run.get('run_id')} as it is "
                             "now")
    if _resolved(judge_dir).get("judge") not in (BLIND, OFFICIAL):
        raise FormalRunError(f"{judge_dir}: not a run of the blind or the official judge")


# ---------------------------------------------------------------------------------------------
# Servers


def served_models(base_url: str, timeout: float = 10.0) -> list[dict[str, Any]]:
    """The entries of `GET <base_url>/models` (id, max_model_len). Not a model call."""
    with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=timeout) as reply:
        data = json.loads(reply.read().decode("utf-8")).get("data") or []
    return [{"id": m.get("id"), "max_model_len": m.get("max_model_len")}
            for m in data if isinstance(m, dict)]


def endpoints(args: argparse.Namespace, config: Mapping[str, Any]
              ) -> list[tuple[str, str, str, int | None]]:
    """(role, base URL, served name, smallest window) of every local server the command will
    use: the run's model, the writer of an engine that has one (not for a read), the embedding
    server of an engine that embeds, or the blind judge."""
    if args.command == "judge":
        spec = _yaml(REPO_ROOT / config["judge"]["config"])["model"]
        return [("judge", args.judge_url, spec["served_name"], None)]
    if args.command == "ingest":
        plan = ingest_plan(config, args.system, args.reader)
        reader, engine_path = plan["reader"], plan["engine"]
    else:
        reader, engine_path = args.reader, system_spec(config, args.system)["engine"]
    client = client_for(config, reader, {"reader": args.reader_url, "writer": args.writer_url,
                                         "embed": args.embed_url})
    engine = drive.load_engine_config(REPO_ROOT / engine_path)
    window = (engine_params(config, args.system) or {}).get("window_tokens") \
        if args.command == "run" else None
    out = [("reader", client.base_url, _yaml(client.model_config)["served_name"], window)]
    if "writer_model" in engine and args.command != "read":
        writer = client.writer_info(engine)
        out.append(("writer", writer["base_url"], writer["served_name"], WRITER_WINDOW_MIN))
    if "embedding" in engine:
        out.append(("embedding", client.embed_url, engine["embedding"]["served_name"], None))
    return out


def check_servers(wanted: list[tuple[str, str, str, int | None]]) -> list[dict[str, Any]]:
    """Every endpoint answers `GET /models`, serves exactly the expected name and, where a
    window is required, has a `max_model_len` at least that large; otherwise the command is
    refused before a run directory exists."""
    found, problems = [], []
    for role, url, name, window in wanted:
        try:
            models = served_models(url)
        except (OSError, ValueError) as error:
            problems.append(f"the {role} server at {url} does not answer ({error})")
            continue
        ids = [m["id"] for m in models]
        if ids != [name]:
            problems.append(f"the {role} server at {url} serves {ids}, not [{name!r}]")
        elif window is not None and not (isinstance(models[0]["max_model_len"], int)
                                         and models[0]["max_model_len"] >= window):
            problems.append(f"the {role} server at {url} has max_model_len "
                            f"{models[0]['max_model_len']!r}; at least {window} is required")
        found.append({"role": role, "base_url": url, "served_name": name, "models": models,
                      "window_required": window})
    if problems:
        raise FormalRunError("; ".join(problems))
    return found


# ---------------------------------------------------------------------------------------------
# Official judge (D012 decision 30)


def parse_prices(text: str) -> dict[str, float]:
    values = [float(x) for x in text.split(",")]
    if len(values) != 3 or min(values) < 0:
        raise FormalRunError("--price takes input,cached_input,output in USD per million tokens")
    return dict(zip(("input", "cached_input", "output"), values, strict=True))


def official_config(config: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The official judge config, checked: its name, parse rule, and every template's pin in
    the prompt registry; returns it with the loaded prompts by template."""
    from grace.eval.analysis.judging.official import TEMPLATES
    from grace.llm.prompts import load_pinned

    jc = _yaml(REPO_ROOT / config["official_judge"]["config"])
    if jc.get("judge") != OFFICIAL or jc.get("parse") != "contains_yes":
        raise FormalRunError("the official judge config is not that of the official judge")
    if set(jc["prompts"]) != set(TEMPLATES):
        raise FormalRunError(f"the official judge config names {sorted(jc['prompts'])}, not the "
                             f"templates {sorted(TEMPLATES)}")
    prompts = {}
    for template, spec in jc["prompts"].items():
        prompt = load_pinned(spec["prompt"], PROMPTS)
        if prompt.sha256 != spec["sha256"]:
            raise FormalRunError(f"{spec['prompt']}: SHA-256 differs from the judge config")
        prompts[template] = prompt
    return jc, prompts


def credentials_present(jc: Mapping[str, Any], environ: Mapping[str, str] = os.environ
                        ) -> list[str]:
    """The names of the environment variables of the judge's model block that are not set.
    Only presence is tested; no value is read into a record or printed."""
    spec = jc["model"]
    return [spec[k] for k in ("base_url_env", "deployment_env", "api_key_env")
            if not environ.get(spec[k])]


def official_spend(root: Path) -> float:
    """Spend of the earlier official judge runs under the run root, from their server usage and
    the prices they recorded."""
    total = 0.0
    where = Path(root) / EXPERIMENT
    for run_dir in sorted(p for p in where.iterdir() if p.is_dir()) if where.is_dir() else []:
        resolved = _resolved(run_dir)
        if resolved.get("stage") != "judge" or resolved.get("judge") != OFFICIAL:
            continue
        prices = resolved.get("price_usd_per_mtok") or {}
        usage = run_dir / judge_stage.USAGE_FILE
        if not usage.is_file():
            continue
        for row in judge_stage.read_jsonl(usage):
            total += judge_stage.usd(row, prices)
    return total


def run_official_judge(run_dir: Path, config: Mapping[str, Any], root: Path, *,
                       prices: Mapping[str, float], cap_usd: float, price_source: str,
                       max_usd: float, spent_before: float, command: str,
                       environ: Mapping[str, str] = os.environ, post=None,
                       limit: int | None = None):
    """One judge run of the official judge over one read or system run."""
    from grace.eval.analysis.judging.official import longmemeval_judge
    from grace.llm.client import ChatClient, http_post
    from grace.llm.tokens import HFTokenCounter

    jc, prompts = official_config(config)
    endpoint = judge_stage.remote_endpoint(jc["model"], environ)
    decoding = dict(jc["decoding"])
    proxy = REPO_ROOT / config["official_judge"]["proxy_counter"]
    counter = judge_stage.LockedCounter(HFTokenCounter.from_model_config(proxy))
    attempts_ = int(drive.budgets()["pipeline"]["transport_attempts"])
    usage = judge_stage.UsageTransport(post or http_post)
    resolved = _resolved(run_dir)
    annotation = judge_stage.judged_annotation(resolved["benchmark"], jc["judge"])
    tasks, gold, data, slug = judge_stage.upstream_inputs(Path(run_dir), annotation)
    predictions = judge_stage.read_jsonl(Path(run_dir) / "predictions.jsonl")
    planned = len(judge_stage.judgeable(predictions, tasks))
    planned = planned if limit is None else min(planned, limit)
    guard = judge_stage.SpendGuard(cap_usd, planned, prices)
    base = {"judge_config": config["official_judge"]["config"],
            "judge_config_sha256": rundir.file_sha256(REPO_ROOT / config["official_judge"]
                                                      ["config"]),
            "judge_model": "model", "model": dict(jc["model"]),
            "prompts": {t: {"prompt": p.name, "sha256": p.sha256} for t, p in prompts.items()},
            "parse": jc["parse"], "decoding": decoding, "max_attempts": attempts_,
            "input_token_counter": f"{counter.name} (proxy; the remote judge's own count is in "
                                   f"{judge_stage.USAGE_FILE})",
            "price_usd_per_mtok": dict(prices), "price_source": price_source,
            "max_usd_total": max_usd, "spent_before_usd": round(spent_before, 6),
            "cap_usd": round(cap_usd, 6), "benchmark": slug, "annotation": annotation}
    return judge_stage.run_judge(
        Path(run_dir), run_root=root, experiment=EXPERIMENT, judge_name=jc["judge"],
        make_judge=lambda client: longmemeval_judge(jc["judge"], client, prompts, decoding),
        make_client=lambda ledger: ChatClient(endpoint, ledger, counter, max_attempts=attempts_,
                                              transport=usage),
        usage=usage, tasks=tasks, gold=gold, data=data, resolved=base,
        config_path=config["official_judge"]["config"], seed=int(decoding.get("seed", 0)),
        workers=int(config["official_judge"]["workers"]), guard=guard, limit=limit,
        command=command), guard


# ---------------------------------------------------------------------------------------------
# The calls


@contextlib.contextmanager
def marked_run_dirs(smoke: bool, sidecar: Mapping[str, Any] | None,
                    copies: Mapping[str, Path]) -> Iterator[list[Path]]:
    """Every run directory created during the call gets its marker at creation: `SMOKE.txt` for
    a smoke run, `formal-run.json` and a copy of the list for a formal run."""
    created: list[Path] = []
    original = rundir.create

    def create(parent: Path, experiment: str, run_id: str | None = None) -> Path:
        path = original(parent, experiment, run_id)
        if smoke:
            (path / SMOKE_FILE).write_text(SMOKE_NOTE, encoding="utf-8")
        else:
            (path / SIDECAR).write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
            for name, source in copies.items():
                (path / name).write_bytes(Path(source).read_bytes())
        created.append(path)
        return path

    rundir.create = create
    try:
        yield created
    finally:
        rundir.create = original


def execute(args: argparse.Namespace, config: Mapping[str, Any], root: Path, line: str, *,
            smoke: bool, created: list[Path], history_ids: list[str] | None,
            official: Mapping[str, Any] | None
            ) -> tuple[Path | None, str | None, str | None]:
    command = args.command
    fake = getattr(args, "fake_backend", False)
    urls = {"reader": getattr(args, "reader_url", None),
            "writer": getattr(args, "writer_url", None),
            "embed": getattr(args, "embed_url", None)}
    if command == "ingest":
        plan = ingest_plan(config, args.system, args.reader)
        result = stages.run_ingest(
            engine_config=REPO_ROOT / plan["engine"], experiment=EXPERIMENT, run_root=root,
            benchmark=BENCHMARK, split=split_for(config, smoke=smoke), seed=int(config["seed"]),
            history_ids=history_ids, command=line, workers=int(config["workers"]["ingest"]),
            client=None if fake else client_for(config, plan["reader"], urls),
            backend_factory=fake_backend if fake else None)
        return result.run_dir, result.status, result.failure
    if command in ("read", "run"):
        mapping = reader_scale_config(
            config, args.system, args.reader, budget_of(config, args.system, args.budget),
            split_for(config, smoke=smoke), getattr(args, "ingest", None),
            {**urls, "reader": urls["reader"] or ("http://unused.invalid/v1" if fake else None)})
        with engine_overrides(config, args.system):
            result = reader_scale.run(mapping, BENCHMARK, args.system, args.reader,
                                      history_ids=history_ids, out_root=root,
                                      backend_factory=fake_backend if fake else None)
        return result.run_dir, result.status, result.failure
    if command == "official-judge":
        result, guard = run_official_judge(
            args.run, config, root, prices=official["prices"], cap_usd=official["cap_usd"],
            price_source=args.price_source, max_usd=args.max_usd,
            spent_before=official["spent_before"], command=line, limit=args.limit)
        if result is None:
            return None, None, "nothing to judge"
        print(f"official judge: spend of this run USD {guard.spent:.4f}; of E019 so far USD "
              f"{official['spent_before'] + guard.spent:.4f} of {args.max_usd}")
        return result.run_dir, result.status, result.failure
    common = ["--run", str(args.run), "--experiment", EXPERIMENT, "--run-root", str(root)]
    if command == "evidence-score":
        evidence_score.main(common)
    elif command == "judge-score":
        judge_score.main([*common, "--judge-run", str(args.judge_run)])
    else:
        judge_stage.main([str(args.run), "--base-url", args.judge_url, "--gpus", args.gpus,
                          "--run-root", str(root), "--experiment", EXPERIMENT,
                          "--judge-config", str(REPO_ROOT / config["judge"]["config"]),
                          "--workers", str(int(config["judge"]["workers"])),
                          *(["--server-args", args.server_args] if args.server_args else [])])
    if not created:
        return None, None, "no run directory was created"
    written = _run_json(created[-1]) or {}
    return created[-1], written.get("status"), written.get("failure")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.formal_longmemeval_b",
                                     description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name)
        p.add_argument("--config", type=Path, default=CONFIG)
        p.add_argument("--smoke-root", type=Path, default=None,
                       help="dry run on development data, written under this directory")
        p.add_argument("--compute", default=None,
                       help="reservation of runs/compute.yaml used by the run")
        p.add_argument("--another-attempt", default=None, metavar="REASON",
                       help="why this cell is run again (infrastructure failure only)")
        return p

    def model_command(name: str) -> argparse.ArgumentParser:
        p = command(name)
        p.add_argument("--system", required=True)
        p.add_argument("--reader-url", default=None, help="another server of the reader's model")
        p.add_argument("--writer-url", default=None, help="another server of the writer's model")
        p.add_argument("--embed-url", default=None, help="another embedding server")
        p.add_argument("--fake-backend", action="store_true",
                       help="smoke runs only: the harness's fake backend, no model call")
        p.add_argument("--history", action="append", default=None,
                       help="smoke runs only: limit the run to these histories")
        return p

    i = model_command("ingest")
    i.add_argument("--reader", default=None,
                   help="the run's model, for a system whose ingest calls it (per-reader)")
    for name in ("read", "run"):
        r = model_command(name)
        r.add_argument("--reader", required=True)
        r.add_argument("--budget", required=True, help="memory budget in tokens, or `full`")
        if name == "read":
            r.add_argument("--ingest", type=Path, required=True,
                           help="the completed ingest run the read sits on")
    command("evidence-score").add_argument("--run", type=Path, required=True)
    j = command("judge")
    j.add_argument("--run", type=Path, required=True, help="the completed read or system run")
    j.add_argument("--judge-url", required=True, help="the blind-judge server")
    j.add_argument("--gpus", required=True, help="GPUs of the judge server (recorded)")
    j.add_argument("--server-args", default=None)
    o = command("official-judge")
    o.add_argument("--run", type=Path, required=True, help="the completed read or system run")
    o.add_argument("--price", required=True,
                   help="input,cached_input,output in USD per million tokens, read again "
                        "before the run (D012 decision 30)")
    o.add_argument("--price-source", required=True,
                   help="where and when the price was read (recorded)")
    o.add_argument("--max-usd", type=float, required=True,
                   help="the cap of all official judge runs of E019 together (USD)")
    o.add_argument("--limit", type=int, default=None,
                   help="smoke runs only: judge at most this many predictions")
    js = command("judge-score")
    js.add_argument("--run", type=Path, required=True)
    js.add_argument("--judge-run", type=Path, required=True)
    args = parser.parse_args(argv)
    line = " ".join(["python", "-m", "grace.cli.formal_longmemeval_b",
                     *(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))])
    smoke = args.smoke_root is not None
    name = args.command
    fake = getattr(args, "fake_backend", False)
    compute = args.compute or (None if name in MODEL_COMMANDS else
                               AZURE if name == "official-judge" else CPU)
    config = load_accuracy(args.config)
    root = run_root(config, args.smoke_root)
    split_for(config, smoke=smoke)
    histories, sidecar, copies = None, None, {}
    if not smoke:
        code = rundir.code_state()
        if code.dirty:
            raise FormalRunError("the worktree has uncommitted or untracked files; a formal "
                                 "run is made from committed code")
        if REPO_ROOT.resolve() not in Path(args.config).resolve().parents:
            raise FormalRunError(f"{args.config}: a formal run reads a config committed in "
                                 "the repository")
        if fake or getattr(args, "history", None) or getattr(args, "limit", None) is not None:
            raise FormalRunError("--fake-backend, --history and --limit are for smoke runs; a "
                                 "formal run covers the 277 histories on the servers")
        if compute is None:
            raise FormalRunError(f"a formal {name} needs --compute, the reservation of "
                                 "runs/compute.yaml it uses")
        problems = preregistration.check_repo()
        if problems:
            raise FormalRunError("the preregistration check reports problems: "
                                 + "; ".join(str(p) for p in problems[:5]))
        histories = population(config)
        copies = {HISTORIES_COPY: REPO_ROOT / config["population"]["histories"]}
    cell = wanted_cell(args, config)
    if name == "read":
        check_ingest(args.ingest, config, args.system, args.reader, smoke=smoke, fake=fake,
                     root=root, histories=histories)
    elif name in ("evidence-score", "judge", "official-judge", "judge-score"):
        check_upstream(args.run, ("read", "system"), smoke=smoke, root=root, histories=histories)
        if name == "judge-score":
            check_judge_run(args.judge_run, args.run, smoke=smoke, root=root)
    official = None
    if name == "official-judge":
        jc, _ = official_config(config)
        if missing := credentials_present(jc):
            raise FormalRunError(f"environment variables not set: {', '.join(missing)} (the "
                                 "user sets them; they are never read from a file)")
        prices = parse_prices(args.price)
        spent = official_spend(root)
        if spent >= args.max_usd:
            raise FormalRunError(f"the official judge runs under {root} spent USD {spent:.4f}; "
                                 f"the cap --max-usd {args.max_usd} is reached")
        official = {"prices": prices, "spent_before": spent, "cap_usd": args.max_usd - spent}
    earlier = []
    if not smoke:
        earlier = attempts(root, cell)
        check_attempts(earlier, args.another_attempt)
    servers = (check_servers(endpoints(args, config))
               if name in MODEL_COMMANDS and not fake else [])
    history_ids = getattr(args, "history", None)
    if not smoke and name in ("ingest", "run"):
        history_ids = histories
    if not smoke:
        sidecar = {"experiment": EXPERIMENT, "command": line, "cell": cell, "compute": compute,
                   "code_sha": code.sha, "config": {
                       "path": drive.repo_relative(args.config),
                       "sha256": formal_longmemeval._sha256(args.config)},
                   "population": {"path": config["population"]["histories"],
                                  "sha256": config["population"]["histories_sha256"],
                                  "histories": len(histories)},
                   "workers": config["workers"], "servers": servers,
                   "engine_params": (engine_params(config, args.system)
                                     if name == "run" else None),
                   "engine_params_reason": ("D012 Log decision (29): the window of the "
                                            "long-context model; the frozen engine config is "
                                            "unchanged" if name == "run"
                                            and engine_params(config, args.system) else None),
                   "official_judge": ({"price_usd_per_mtok": official["prices"],
                                       "price_source": args.price_source,
                                       "max_usd_total": args.max_usd,
                                       "spent_before_usd": official["spent_before"]}
                                      if official else None),
                   "earlier_attempts": earlier, "another_attempt_reason": args.another_attempt}
    with marked_run_dirs(smoke, sidecar, copies) as created, recorded_command(line):
        run_dir, status, failure = execute(args, config, root, line, smoke=smoke,
                                           created=created, history_ids=history_ids,
                                           official=official)
    infrastructure = False
    if name in COUNTED_COMMANDS and run_dir is not None:
        infrastructure = report_postrun(run_dir)["infrastructure_failure"]
    print(f"{run_dir}: {status}" + (f" ({failure})" if failure else "")
          + (" (infrastructure failure: not registered)" if infrastructure else "")
          + (" (smoke run, not a formal run)" if smoke else ""))
    return 0 if status == "completed" and not infrastructure else 1


if __name__ == "__main__":
    raise SystemExit(main())
