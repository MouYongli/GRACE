"""E018, the formal run on LoCoMo (preregistration protocol, section 8).

    uv run python -m grace.cli.formal_locomo ingest --system grace --compute "<reservation>"
    uv run python -m grace.cli.formal_locomo read --system grace --reader qwen3-32b \\
        --budget 1024 --ingest <ingest run> --compute "<reservation>"
    uv run python -m grace.cli.formal_locomo run --system rrf --reader qwen3-8b --budget 1024 \\
        --compute "<reservation>"
    uv run python -m grace.cli.formal_locomo score --run <read or system run>
    uv run python -m grace.cli.formal_locomo evidence-score --run <read or system run>
    uv run python -m grace.cli.formal_locomo judge --run <read or system run> \\
        --judge-url <blind-judge server> --gpus <its GPUs> --compute "<reservation>"
    uv run python -m grace.cli.formal_locomo judge-score --run <read or system run> \\
        --judge-run <judge run>
    uv run python -m grace.cli.formal_locomo staleness --ingest <ingest run of grace>
    uv run python -m grace.cli.formal_locomo stream --system grace --reader qwen3-8b \\
        --compute "<reservation>"

An entry point only: it adds no measurement. Every command calls the function of the
development driver that produced the LoCoMo development evidence, with the E018 configs under
`configs/experiments/E018/`:

- `ingest`: `grace.eval.runner.harness.stages.run_ingest` (what `drive.py --stage ingest` calls;
  E007, E014), config `accuracy.yaml`;
- `read`, `run`: `grace.cli.reader_scale.run`, stage `read` on the named ingest run or stage
  `system` (E022, T037), config `accuracy.yaml`;
- `score`: `grace.cli.locomo_score` (the registered token-F1); `evidence-score`:
  `grace.cli.evidence_score` (E013);
- `judge`: `grace.cli.run.judge` with `configs/judges/blind.yaml`; `judge-score`:
  `grace.cli.judge_score`;
- `staleness`: `grace.cli.staleness.measure` (E009), config `staleness.yaml`;
- `stream`: `grace.eval.runner.harness.drive.run_system` on the streaming schedule with the state
  probe (T031: `drive.py --schedule streaming --state-probe`), config `accuracy.yaml`,
  section `streaming` (part 2; D012 Log (38)). Its cell is the system run's cell plus
  `schedule: streaming`, so it is never an attempt of an end-of-history cell.

So the records have the shape of the development runs (`run.json`, `resolved-config.yaml`,
`predictions.jsonl`, `scores.jsonl`, `judgements.jsonl`, `events.jsonl`, `histories.jsonl`),
which is what the registered analysis (`grace.cli.registered_analysis`) reads. No existing file
is changed. What is done here, because the development drivers fix it in module state:

- the experiment of every record and run directory is `E018`; the natural-staleness driver
  keeps its experiments in a table (`staleness.EXPERIMENTS`), which gets the entry `E018` (a
  copy of E009's) for the duration of one call, in this process only;
- `reader_scale.run` takes a config mapping; the driver builds it for one cell (system, reader,
  budget, and for a read the ingest run given on the command line) from `accuracy.yaml`;
- the development drivers record `sys.argv` as the command; it is set to the command line of
  this entry point for the duration of the call.

A formal run reads the held-out split of the frozen binding `configs/benchmarks/locomo.yaml`
and is written under `runs/E018/artifacts/<run_worker>/`. Before anything is created, a formal
command

- refuses a worktree with uncommitted or untracked files, a config outside the repository,
  and a tree in which `grace.cli.preregistration check` reports a problem;
- requires `--compute` (the reservation of `runs/compute.yaml`) for every command that calls a
  model server (`ingest`, `read`, `run`, `judge`); the other commands are CPU only;
- refuses `--fake-backend` and `--history`: a formal run covers the eight conversations;
- checks the run a command builds on (the ingest run of a `read` or `staleness`, the read or
  system run of a score or judge command, the judge run of `judge-score`): experiment E018,
  completed, committed code, the bound held-out data, a formal run of this entry point (its
  `formal-run.json`), not a smoke run, lying in the run root and the first registered run of
  its cell there (so nothing is built on an additional attempt, and the reads of both model
  settings and the staleness probe sit on the same ingest run). For a `read`: the ingest run
  is of the engine config the system reads from (its own; `accuracy.yaml` names the one
  exception), with a `write_side` identical to the one the read run will record; an ingest
  that calls the run's model (`ingest: per-reader`) was made with the reader of the read; a
  shared ingest made no call on the run's model. For `staleness`: the ingest run of the main
  configuration;
- lists the earlier runs of the same cell in the run root and refuses when there is one, unless
  `--another-attempt "<reason>"` is given. A run is repeated only after an infrastructure
  failure (protocol section 7); the first registered run is the one reported (below). A directory
  that holds a `formal-run.json` and no records counts as an attempt of the cell it names;
- for a command that calls a server (also in smoke mode, unless `--fake-backend`): asks every
  endpoint it will use (the run's model, the writer, the embedding server, the judge) for its
  model list (`GET <base_url>/models`, no model call) and refuses unless each answers and
  serves the expected name.

The number of histories processed in parallel (`workers`) and of parallel judge calls
(`judge.workers`) are fixed in `accuracy.yaml`; there is no command-line option for them.

Every formal run directory gets a file `formal-run.json` when it is created: the command, the
cell, the compute reservation, the earlier attempts found and the reason of another attempt.
The harness records are not altered.

After a command that writes or reads with a model (`ingest`, `read`, `run`) returns, the driver
counts from the run's own records what D012 reading (26) needs and writes the counts to
`formal-postrun.json` next to the sidecar (also in a smoke run), and prints them: the write-side
calls (ledger category `W`, and embedding calls triggered by a write) whose every transport
attempt failed, the failed attempts, the invalid outputs, and the units the GRACE writer gave up
(`snapshot/<history>/writer/writer.json`, `failures` at or above the writer's
`max_unit_failures`). A run is an infrastructure failure under reading (26) if and only if a
write-side call (writer or embedding) failed all its transport attempts (a call cut off by the
end of the ledger included); a failed server check refuses the command before the run exists.
Such a run is not registered and is rerun with the attempt listed. Invalid outputs are part of
the registered procedure and never ground a rerun; the units given up are recorded as
information, with how many of them had a call that failed in transport (the writer adds to a
unit's `failures` only when a call failed all its transport attempts; an invalid output splits
the unit and a single message that stays invalid is committed empty without touching
`failures`). The baselines keep no record of a given-up message (the harness model stops after
a transport failure and the engine skips the message); for them the transport-failed calls of
the ledger are that record. A `read` run gives up no writer work: the harness fails a read run in
which a read or the final `finish()` commits write-side work (`stages`, read stage), and every
ingest ends with `finish()`, which retries or gives up every pending unit; its counts are
written all the same and show no write-side call. A system run (`run`) writes inside the run
(the embeddings of `rrf`) and is counted the same way. The read-side calls are counted alongside
and are not covered by reading (26). No result is read.

D012 reading (32), fixed after the runs of part 1a: in a read or system run started after it, a
read-side call (planning, repair, answering, embedding at read) that failed all its transport
attempts also makes the run an infrastructure failure (`postrun_verdict`; the counts are those
of `postrun_counts`, unchanged, which the E019 part B driver reuses). The runs of part 1a keep
the `formal-postrun.json` written when they ended (reading 26; none of them had a read-side call
that failed in transport) and are never counted again: the `postrun --run <dir>` command writes
the counts of a completed formal E018 run that has none, and refuses one that has them, one
that is not a formal E018 run, and a read or system run started before reading (32)
(`READING_32_FROM`, the time of the commit that fixed it). The registered run of a cell
is its first completed run that, for an ingest, read or system run, has its post-run counts
without an infrastructure failure; an upstream run must be that run, a further run of a cell
with a registered run needs `--another-attempt`, and a new run of a cell is refused while a
completed earlier attempt of an ingest, read or system cell has no post-run counts. A command
whose run is an infrastructure failure exits with status 1.

`--smoke-root DIR` is the dry run of the same code path on development data: the split is the
development split of the same binding, the run is written under `DIR`, which must lie outside
the run directories of every node (under the runs root only `runs/scratch/` is accepted; the
score commands of the development drivers require it under the runs root), and a file
`SMOKE.txt`, written when the run directory is created, says so. With
`--fake-backend` the model stages run on the harness's fake backend (no server, no model call;
record shapes only). A smoke run is not a formal run and no result of it is reported. Without
`--smoke-root` a split that is not held-out is refused, and with it a held-out run is.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import shlex
import sys
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from grace.cli import (
    evidence_score,
    judge_score,
    locomo_score,
    preregistration,
    reader_scale,
    staleness,
)
from grace.cli.run import judge as judge_stage
from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.datasets.benchmarks import locomo
from grace.eval.runner.harness import drive, rundir, stages
from grace.eval.runner.harness.models import FakeBackend

EXPERIMENT = "E018"
CONFIG_DIR = REPO_ROOT / "configs" / "experiments" / "E018"
CONFIGS = {"accuracy": CONFIG_DIR / "accuracy.yaml", "staleness": CONFIG_DIR / "staleness.yaml"}
BENCHMARK = "locomo"
BOUND_CONFIG = "configs/benchmarks/locomo.yaml"       # the only binding of a formal run
GRACE_ENGINE = "configs/engines/grace.yaml"           # the main configuration (H2c upstream)
STALENESS_SOURCE = "E009"                             # whose procedure `staleness` repeats
STALENESS_CONFIG = "configs/experiments/E009-natural-staleness-distribution.yaml"
SIDECAR = "formal-run.json"
POSTRUN = "formal-postrun.json"
SMOKE_FILE = "SMOKE.txt"
SMOKE_NOTE = ("Smoke run of grace.cli.formal_locomo on development data (dry run of the E018 "
              "code path). Not a formal run; no result of it is reported.\n")
CPU = "none (CPU only)"
MODEL_COMMANDS = ("ingest", "read", "run", "judge", "stream")   # they call a model server
COUNTED_COMMANDS = ("ingest", "read", "run", "stream")          # post-run counts (26), (32)
COUNTED_STAGES = ("ingest", "read", "system")         # their stages
READING_32_STAGES = ("read", "system")                # read-side failures count (reading 32)
# D012 reading (32) was committed at 1d30cec (2026-12-02T18:38:35Z); it covers read and system
# runs started after it, and the runs started before keep the verdict of reading (26).
READING_32_FROM = "2026-12-02T18:38:35Z"
WRITER_STATE = "writer.json"                          # the GRACE writer state per history
ACCURACY_KEYS = ("experiment", "seed", "run_worker", "benchmark", "budgets", "readers",
                 "servers", "workers", "judge", "shared_ingest_reader", "systems")
SCRATCH = "scratch"                                   # the area of the runs root for dry runs
NO_RECORDS = "no records"                             # an attempt that left only its sidecar
STREAMING = "streaming"                               # the cell key of a streaming run
SCORE_KINDS = {"score": "f1", "evidence-score": "evidence", "judge-score": "judge-accuracy"}


class FormalRunError(ValueError):
    """The config, the run root or an upstream run is not one a formal (or a smoke) run of E018
    may use."""


def _yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _run_json(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / "run.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _resolved(run_dir: Path) -> dict[str, Any]:
    path = Path(run_dir) / "resolved-config.yaml"
    return (_yaml(path) or {}) if path.is_file() else {}


# ---------------------------------------------------------------------------------------------
# Configs


def load_accuracy(path: Path = CONFIGS["accuracy"]) -> dict[str, Any]:
    """`accuracy.yaml`, checked: the experiment, the bound benchmark config, budgets that are
    memory levels of `configs/common/budgets.yaml`, and systems that name what they need."""
    config = _yaml(path)
    missing = [k for k in ACCURACY_KEYS if k not in config]
    if missing:
        raise FormalRunError(f"{path}: missing {missing}")
    if config["experiment"] != EXPERIMENT:
        raise FormalRunError(f"{path}: experiment must be {EXPERIMENT}")
    bench = config["benchmark"]
    if bench["name"] != BENCHMARK or bench["config"] != BOUND_CONFIG:
        raise FormalRunError(f"{path}: {EXPERIMENT} reads {BENCHMARK} through {BOUND_CONFIG}")
    counts = ((bound().get("splits") or {}).get(bench["split"]) or {}).get("counts") or {}
    if bench["expected"] != {k: counts.get(k) for k in bench["expected"]}:
        raise FormalRunError(f"{path}: the expected counts {bench['expected']} are not those "
                             f"of the split {bench['split']!r} of {BOUND_CONFIG}")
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
        mode = spec.get("ingest")
        if isinstance(mode, Mapping):
            other = config["systems"].get(mode.get("of"))
            if set(mode) != {"of"} or other is None or other.get("ingest") != "shared":
                raise FormalRunError(f"{path}: {name}: `ingest: {{of: <system>}}` names a "
                                     "system with a shared ingest")
        elif mode not in (None, "shared", "per-reader"):
            raise FormalRunError(f"{path}: {name}: unknown ingest mode {mode!r}")
    if config["shared_ingest_reader"] not in config["readers"]:
        raise FormalRunError(f"{path}: shared_ingest_reader is not a reader")
    check_streaming(config, path)
    return config


def check_streaming(config: Mapping[str, Any], path: Path) -> None:
    """The `streaming` section: the frozen streaming schedule of the binding, a budget of each
    system's, systems and readers of the config."""
    spec = config.get("streaming")
    if spec is None:
        return
    keys = {"schedule", "budget", "state_probe", "snapshot", "systems"}
    if not isinstance(spec, Mapping) or set(spec) != keys:
        raise FormalRunError(f"{path}: streaming needs exactly the keys {sorted(keys)}")
    if spec.get("schedule") != locomo.STREAMING_SCHEDULE:
        raise FormalRunError(f"{path}: streaming.schedule must be {locomo.STREAMING_SCHEDULE}")
    for system, readers in (spec.get("systems") or {}).items():
        if system not in config["systems"]:
            raise FormalRunError(f"{path}: streaming system {system!r} is not a system")
        if spec["budget"] not in config["systems"][system]["budgets"]:
            raise FormalRunError(f"{path}: streaming budget {spec['budget']} is not a budget of "
                                 f"{system}")
        if not readers or any(r not in config["readers"] for r in readers):
            raise FormalRunError(f"{path}: streaming readers of {system} are not readers")


def streaming_spec(config: Mapping[str, Any], system: str, reader: str) -> dict[str, Any]:
    spec = config.get("streaming")
    if spec is None:
        raise FormalRunError("the config has no `streaming` section")
    check_streaming(config, Path("accuracy.yaml"))
    if reader not in (spec.get("systems") or {}).get(system, []):
        raise FormalRunError(f"{system} with {reader} is not a streaming cell; the cells are "
                             f"{spec.get('systems')}")
    return spec


def bound() -> dict[str, Any]:
    return _yaml(REPO_ROOT / BOUND_CONFIG)


def split_for(config: Mapping[str, Any], *, smoke: bool) -> str:
    """The split a run reads: held-out for a formal run, development for a smoke run; the kind
    is the one the frozen binding gives the split."""
    name = config["benchmark"]["smoke_split" if smoke else "split"]
    spec = (bound().get("splits") or {}).get(name)
    kind = spec["kind"] if spec else None
    if kind != ("development" if smoke else "held-out"):
        raise FormalRunError(f"a {'smoke' if smoke else 'formal'} run of {EXPERIMENT} does not "
                             f"read the split {name!r} of kind {kind!r}")
    return name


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


def budget_of(config: Mapping[str, Any], system: str, budget: str) -> int | None:
    """`--budget` as the harness takes it (None for `full`); it must be a budget of the system."""
    value: Any = "full" if budget == "full" else int(budget)
    if value not in system_spec(config, system)["budgets"]:
        raise FormalRunError(f"{system} is not run at budget {budget}; its budgets are "
                             f"{system_spec(config, system)['budgets']}")
    return None if value == "full" else value


def ingest_plan(config: Mapping[str, Any], system: str, reader: str | None
                ) -> dict[str, Any]:
    """Of the ingest run a system reads from: the system that owns it, its engine config, its
    mode (`shared` or `per-reader`) and the reader that is the run's model."""
    spec = system_spec(config, system)
    if spec["stage"] != "read":
        raise FormalRunError(f"{system} has no ingest run: its stage is {spec['stage']!r}")
    owner = spec["ingest"]["of"] if isinstance(spec["ingest"], Mapping) else system
    mode = config["systems"][owner]["ingest"]
    if mode == "per-reader":
        if reader is None:
            raise FormalRunError(f"the ingest of {owner} calls the run's model: give --reader")
        reader_spec(config, reader)
    return {"owner": owner, "engine": config["systems"][owner]["engine"], "mode": mode,
            "reader": reader if mode == "per-reader" else config["shared_ingest_reader"]}


def client_for(config: Mapping[str, Any], reader: str, urls: Mapping[str, str | None]
               ) -> drive.ClientSettings:
    """The endpoints of one run: the reader's and the servers of the config, or the ones given
    on the command line (`--reader-url`, `--writer-url`, `--embed-url`: another server of the
    same model)."""
    spec = reader_spec(config, reader)
    return drive.ClientSettings(
        urls.get("reader") or spec["base_url"], REPO_ROOT / spec["model"],
        urls.get("embed") or config["servers"]["embed"],
        writer_url=urls.get("writer") or config["servers"]["writer"])


def reader_scale_config(config: Mapping[str, Any], system: str, reader: str,
                        budget: int | None, split: str, upstream: Path | None,
                        urls: Mapping[str, str | None]) -> dict[str, Any]:
    """The config mapping `reader_scale.run` takes, for one cell."""
    spec = system_spec(config, system)
    read = reader_spec(config, reader)
    entry: dict[str, Any] = {"stage": spec["stage"], "workers": int(config["workers"])}
    if upstream is not None:
        entry["upstream"] = Path(upstream).resolve().as_posix()
    return {"experiment": EXPERIMENT, "seed": int(config["seed"]),
            "budget": "full" if budget is None else budget,
            "run_root": f"{EXPERIMENT}/artifacts/{config['run_worker']}",
            "readers": {reader: {"model": read["model"],
                                 "base_url": urls.get("reader") or read["base_url"]}},
            "servers": {"writer": urls.get("writer") or config["servers"]["writer"],
                        "embed": urls.get("embed") or config["servers"]["embed"]},
            "targets": {BENCHMARK: {"benchmark": BENCHMARK, "split": split}},
            "systems": {system: {"engine": spec["engine"], "targets": {BENCHMARK: entry}}}}


def load_staleness(path: Path = CONFIGS["staleness"], *, smoke: bool = False) -> dict[str, Any]:
    """`staleness.yaml` as `staleness.measure` reads it; `smoke` replaces the split by the
    development split of the frozen procedure config."""
    config = _yaml(path)
    if config.get("experiment") != EXPERIMENT:
        raise FormalRunError(f"{path}: experiment must be {EXPERIMENT}")
    missing = [k for k in staleness.EXPERIMENTS[STALENESS_SOURCE]["keys"] if k not in config]
    if missing:
        raise FormalRunError(f"{path}: missing {missing}")
    if list(config["benchmarks"]) != [BENCHMARK]:
        raise FormalRunError(f"{path}: {EXPERIMENT} measures {BENCHMARK} only")
    if smoke:
        source = _yaml(REPO_ROOT / STALENESS_CONFIG)
        config["benchmarks"][BENCHMARK]["split"] = source["benchmarks"][BENCHMARK]["split"]
    name = config["benchmarks"][BENCHMARK]["split"]
    kind = ((bound().get("splits") or {}).get(name) or {}).get("kind")
    if kind != ("development" if smoke else "held-out"):
        raise FormalRunError(f"a {'smoke' if smoke else 'formal'} run of {EXPERIMENT} does not "
                             f"read the split {name!r} of kind {kind!r}")
    return config


# ---------------------------------------------------------------------------------------------
# Run root, cells and attempts


def home() -> Path:
    return (shared_dir("runs_root") / EXPERIMENT).resolve()


def run_root(config: Mapping[str, Any], smoke_root: Path | None) -> Path:
    """Where the run directories go: `runs/E018/artifacts/<run_worker>`, or the smoke root,
    which must lie outside the run directories of every node: under the runs root only the
    scratch area `runs/scratch/` is accepted."""
    if smoke_root is not None:
        root = Path(smoke_root).resolve()
        runs = shared_dir("runs_root").resolve()
        if root == runs or (runs in root.parents
                            and root.relative_to(runs).parts[0] != SCRATCH):
            raise FormalRunError(f"a smoke run is not written under {runs} outside its scratch "
                                 f"area {runs / SCRATCH}")
        return root
    root = home() / "artifacts" / config["run_worker"]
    if home() not in root.resolve().parents:
        raise FormalRunError(f"a formal run of {EXPERIMENT} is written under {home()}, "
                             f"not {root}")
    return root


def cell_of(run_dir: Path) -> dict[str, Any] | None:
    """What a run directory under the run root is a run of, from its own records: the stage and
    what identifies the cell. A formal run directory that has its `formal-run.json` and not
    (yet) both records is an attempt of the cell its sidecar names. None for a directory
    without records and without a sidecar."""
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
        cell = {"stage": stage, "engine_config": config.get("engine_config"),
                "model_config": model.get("model_config"),
                "budget_tokens": config.get("budget_tokens")}
        if stage == "system" and config.get("read_tasks") == locomo.STREAMING_SCHEDULE:
            cell["schedule"] = STREAMING
        return cell
    if stage == "judge":
        return {"stage": "judge", "system_run": config.get("upstream_run")}
    if stage == "score":
        if "judge" in config:
            return {"stage": "score", "metric": "judge-accuracy",
                    "system_run": config.get("system_run"),
                    "judge_run": config.get("judge_run")}
        if config.get("scorer") == "grace.cli.evidence_score":
            return {"stage": "score", "metric": "evidence",
                    "system_run": config.get("upstream_run")}
        return {"stage": "score", "metric": "f1", "system_run": config.get("system_run")}
    if stage == "probe":
        return {"stage": "probe", "measurement": "natural-staleness",
                "benchmark": config.get("benchmark")}
    return {"stage": stage}


def wanted_cell(args: argparse.Namespace, config: Mapping[str, Any]) -> dict[str, Any]:
    """The cell of the command, in the form `cell_of` reads back from a run directory."""
    command = args.command
    if command == "ingest":
        plan = ingest_plan(config, args.system, args.reader)
        if plan["owner"] != args.system:
            raise FormalRunError(f"{args.system} reads the ingest of {plan['owner']}; it has "
                                 "no ingest run of its own")
        if plan["mode"] == "shared" and args.reader not in (None, plan["reader"]):
            raise FormalRunError(f"the ingest of {args.system} is shared by the two model "
                                 f"settings and is made with {plan['reader']}; omit --reader")
        return {"stage": "ingest", "engine_config": plan["engine"],
                "model_config": reader_spec(config, plan["reader"])["model"]}
    if command == "stream":
        spec = streaming_spec(config, args.system, args.reader)
        return {"stage": "system", "engine_config": system_spec(config, args.system)["engine"],
                "model_config": reader_spec(config, args.reader)["model"],
                "budget_tokens": int(spec["budget"]), "schedule": STREAMING}
    if command in ("read", "run"):
        spec = system_spec(config, args.system)
        stage = "read" if command == "read" else "system"
        if spec["stage"] != stage:
            raise FormalRunError(f"{args.system} is run with the command "
                                 f"`{'read' if spec['stage'] == 'read' else 'run'}`")
        return {"stage": stage, "engine_config": spec["engine"],
                "model_config": reader_spec(config, args.reader)["model"],
                "budget_tokens": budget_of(config, args.system, args.budget)}
    system = (_run_json(args.run) or {}).get("run_id") if command != "staleness" else None
    if command == "judge":
        return {"stage": "judge", "system_run": system}
    if command == "judge-score":
        return {"stage": "score", "metric": "judge-accuracy", "system_run": system,
                "judge_run": (_run_json(args.judge_run) or {}).get("run_id")}
    if command in SCORE_KINDS:
        return {"stage": "score", "metric": SCORE_KINDS[command], "system_run": system}
    return {"stage": "probe", "measurement": "natural-staleness", "benchmark": BENCHMARK}


def attempts(root: Path, cell: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The runs of `cell` under the run root, oldest first: run ID, start, status, failure."""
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
    # Run IDs start with their creation second; two attempts of the same second are ordered by
    # `started_at` of run.json and then by the time the sidecar was written (ns).
    found.sort(key=lambda a: (_stamp(a["run_id"]), a["started_at"] or "", a["_created"],
                              a["run_id"]))
    for a in found:
        del a["_created"]
    return found


def _stamp(run_id: str) -> str:
    """The creation second of a run ID `<experiment>-<YYYYmmddTHHMMSSZ>-<hex>`."""
    parts = run_id.split("-")
    return parts[1] if len(parts) == 3 else run_id


def _postrun(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / POSTRUN
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def registered(attempt: Mapping[str, Any]) -> bool:
    """A completed run; an ingest, read or system run also needs its post-run counts without an
    infrastructure failure (D012 readings 26 and 32)."""
    if attempt["status"] != "completed":
        return False
    if attempt.get("stage") in COUNTED_STAGES:
        return attempt.get("infrastructure_failure") is False
    return True


def check_attempts(earlier: list[dict[str, Any]], reason: str | None) -> None:
    for a in earlier:
        infra = (" (infrastructure failure, D012 Log readings 26 and 32: not registered)"
                 if a.get("infrastructure_failure") else "")
        print(f"earlier attempt: {a['run_id']} started {a['started_at']} status {a['status']}"
              + (f" ({a['failure']})" if a.get("failure") else "") + infra)
    uncounted = [a for a in earlier if a.get("stage") in COUNTED_STAGES
                 and a["status"] == "completed" and a.get("infrastructure_failure") is None]
    if uncounted:
        raise FormalRunError(
            f"completed attempts of this cell without {POSTRUN}: "
            + ", ".join(a["run_id"] for a in uncounted) + ". Write their post-run counts "
            "first: python -m grace.cli.formal_locomo postrun --run <run dir>")
    if any(registered(a) for a in earlier) and not reason:
        raise FormalRunError("a registered run of this cell exists; the first registered run "
                             "is the one reported. A further run needs --another-attempt "
                             "\"<reason>\" and is reported as additional")
    if earlier and not reason:
        raise FormalRunError("earlier attempts of this cell exist and none is registered; a "
                             "rerun is allowed only after an infrastructure failure (D012 Log "
                             "readings 26 and 32): pass --another-attempt \"<reason>\"")


# ---------------------------------------------------------------------------------------------
# Upstream checks


def check_upstream(run_dir: Path, wanted: tuple[str, ...], *, smoke: bool,
                   root: Path | None = None) -> dict[str, Any]:
    """The run a command builds on. Formal: a completed formal E018 run of one of the stages
    `wanted`, of committed code, on the bound held-out data, lying in the run root `root` and
    the first registered run of its cell there (`registered`: nothing is built on an
    additional attempt, and all runs that read from a cell read from the same run). Smoke: a
    completed run of one of these stages on a development split (never a held-out run)."""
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
        checks += [
            (f"experiment is not {EXPERIMENT}", run.get("experiment") == EXPERIMENT),
            ("code_dirty is not false", run.get("code_dirty") is False),
            (f"data {data} is not the bound held-out data {expected}", data == expected),
            ("a smoke run", not (run_dir / SMOKE_FILE).exists()),
            (f"no {SIDECAR}: not a formal run of this entry point",
             (run_dir / SIDECAR).is_file())]
        if root is None:
            raise ValueError("a formal upstream check needs the run root")
        inside = run_dir.resolve().parent == (Path(root) / EXPERIMENT).resolve()
        checks.append((f"not a run directory of the run root {Path(root) / EXPERIMENT}", inside))
        if inside:
            done = [a["run_id"] for a in attempts(root, cell_of(run_dir) or {})
                    if registered(a)]
            checks.append((f"not the first registered run of its cell, which is {done[:1]}: "
                           "the first completed run without an infrastructure failure is the "
                           "registered one", done[:1] == [run.get("run_id")]))
    problems = [name for name, ok in checks if not ok]
    if problems:
        raise FormalRunError(f"{run_dir}: " + "; ".join(problems))
    return run


def calls_on_run_model(ingest_dir: Path) -> int:
    """Number of calls of an ingest run that went to the run's model (not to the writer of the
    engine config, not to the embedding server)."""
    label = (_resolved(ingest_dir).get("model") or {}).get("label")
    count = 0
    with (Path(ingest_dir) / "calls.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip() and json.loads(line).get("model") == label:
                count += 1
    return count


def check_ingest(ingest_dir: Path, config: Mapping[str, Any], system: str, reader: str, *,
                 smoke: bool, fake: bool = False, root: Path | None = None) -> None:
    """The ingest run a read run of `system` with `reader` sits on (module docstring)."""
    check_upstream(ingest_dir, ("ingest",), smoke=smoke, root=root)
    plan = ingest_plan(config, system, reader)
    resolved = _resolved(ingest_dir)
    problems = []
    if resolved.get("engine_config") != plan["engine"]:
        problems.append(f"its engine config is {resolved.get('engine_config')!r}; {system} "
                        f"reads from an ingest of {plan['engine']!r}")
    engine = system_spec(config, system)["engine"]
    if plan["owner"] == system and resolved.get("write_side") != stages.write_side(
            drive.load_engine_config(REPO_ROOT / engine)):
        problems.append(f"its write_side is not the one {engine} fixes")
    if not fake:
        model = (resolved.get("model") or {}).get("model_config")
        wanted = reader_spec(config, plan["reader"])["model"]
        if model != wanted:
            problems.append(f"its model is {model!r}; "
                            + (f"the ingest of {plan['owner']} calls the run's model and the "
                               f"read uses {wanted!r}" if plan["mode"] == "per-reader" else
                               f"a shared ingest is made with {wanted!r}"))
        if plan["mode"] == "shared" and (n := calls_on_run_model(Path(ingest_dir))):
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


def check_main_ingest(ingest_dir: Path, *, smoke: bool, root: Path | None = None) -> None:
    """H2c is measured on the graphs of the frozen writer in the main configuration."""
    check_upstream(ingest_dir, ("ingest",), smoke=smoke, root=root)
    engine = _resolved(ingest_dir).get("engine_config")
    if engine != GRACE_ENGINE:
        raise FormalRunError(f"{ingest_dir}: its engine config is {engine!r}; the staleness "
                             f"probe takes the ingest run of {GRACE_ENGINE}")


# ---------------------------------------------------------------------------------------------
# Servers


def served_models(base_url: str, timeout: float = 10.0) -> list[str]:
    """The model IDs an OpenAI-compatible server lists at `GET <base_url>/models`. Not a model
    call: nothing is generated."""
    with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=timeout) as reply:
        return [m.get("id") for m in json.loads(reply.read().decode("utf-8")).get("data") or []]


def endpoints(args: argparse.Namespace, config: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """(role, base URL, served name) of every server the command will use: the run's model, the
    writer of an engine that has one (not for a read, which never calls it), the embedding
    server of an engine that embeds, or the judge."""
    if args.command == "judge":
        spec = _yaml(REPO_ROOT / config["judge"]["config"])["model"]
        return [("judge", args.judge_url, spec["served_name"])]
    if args.command == "ingest":
        plan = ingest_plan(config, args.system, args.reader)
        reader, engine_path = plan["reader"], plan["engine"]
    else:
        reader, engine_path = args.reader, system_spec(config, args.system)["engine"]
    client = client_for(config, reader, {"reader": args.reader_url, "writer": args.writer_url,
                                         "embed": args.embed_url})
    engine = drive.load_engine_config(REPO_ROOT / engine_path)
    out = [("reader", client.base_url, _yaml(client.model_config)["served_name"])]
    if "writer_model" in engine and args.command != "read":
        writer = client.writer_info(engine)
        out.append(("writer", writer["base_url"], writer["served_name"]))
    if "embedding" in engine:
        out.append(("embedding", client.embed_url, engine["embedding"]["served_name"]))
    return out


def check_servers(wanted: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
    """Every endpoint answers `GET /models` and serves the expected name; otherwise the command
    is refused before a run directory exists. Returns what was found, for the sidecar."""
    found, problems = [], []
    for role, url, name in wanted:
        try:
            models = served_models(url)
        except (OSError, ValueError, urllib.error.URLError) as error:
            problems.append(f"the {role} server at {url} does not answer ({error})")
            continue
        if name not in models:
            problems.append(f"the {role} server at {url} serves {models}, not {name!r}")
        found.append({"role": role, "base_url": url, "served_name": name, "models": models})
    if problems:
        raise FormalRunError("; ".join(problems))
    return found


# ---------------------------------------------------------------------------------------------
# Post-run counts (D012 reading 26)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not Path(path).is_file():
        return []
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def write_side(row: Mapping[str, Any]) -> bool:
    """A call of the write side: ledger category `W` (extraction, vocabulary, rendering,
    summaries, external write calls) or an embedding call triggered by a write."""
    return row.get("category") == "W" or (row.get("call_type") == "embed"
                                          and row.get("trigger") == "write")


def logical_calls(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The ledger rows grouped into client calls: the attempts 1, 2, ... of one call follow each
    other in the stream of its history, read, call type and model, and a call ends with its first
    attempt that is not `failed` (an answer, valid or not) or when the next call starts."""
    open_calls: dict[tuple, list[dict[str, Any]]] = {}
    calls: list[list[dict[str, Any]]] = []
    for row in rows:
        key = (row.get("history_id"), row.get("read_id"), row.get("call_type"), row.get("model"))
        current = open_calls.get(key)
        if current is None or int(row.get("attempt") or 1) == 1:
            current = []
            calls.append(current)
        current.append(row)
        open_calls[key] = current
        if row.get("status") != "failed":
            open_calls.pop(key)
    return calls


def _exhausted(calls: list[list[dict[str, Any]]]) -> list[list[dict[str, Any]]]:
    """The calls whose every attempt failed in transport (a call cut off by the end of the
    ledger included)."""
    return [c for c in calls if all(r.get("status") == "failed" for r in c)]


def _side(rows: list[dict[str, Any]]) -> dict[str, Any]:
    calls = logical_calls(rows)
    exhausted = _exhausted(calls)
    by_kind: dict[str, int] = {}
    for c in exhausted:
        kind = f"{c[0].get('call_type')} {c[0].get('model')}"
        by_kind[kind] = by_kind.get(kind, 0) + 1
    return {"calls": len(calls), "attempts": len(rows),
            "failed_attempts": sum(1 for r in rows if r.get("status") == "failed"),
            "transport_failed_calls": len(exhausted),
            "transport_failed_by_kind": dict(sorted(by_kind.items())),
            "invalid_outputs": sum(1 for r in rows if r.get("status") == "invalid_output")}


def writer_limit(run_dir: Path) -> int | None:
    """`max_unit_failures` of the GRACE writer the run used (None for an engine without one)."""
    params = ((_resolved(run_dir).get("engine") or {}).get("params") or {})
    if not params.get("writer"):
        return None
    return int((_yaml(REPO_ROOT / params["writer"]) or {}).get("max_unit_failures", 2))


def units_given_up(run_dir: Path, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Information, not a verdict: the units the GRACE writer committed empty after
    `max_unit_failures` failed calls, from the writer state of every history in the run's
    snapshot, and how many of them had at least one call that failed in transport. None when
    the run has no writer state (a baseline, or a run that saves no snapshot).

    Attribution: `writer.json` keys a unit's failures by the unit's first version; an extraction
    call records the unit's last version (`extract.WriterInput.version`). A transport-failed
    extraction call of history h at version v belongs to the unit of h whose first version is
    the largest key of `failures` at or below v, because every such call adds to the failures
    of its unit. A call that has no key at or below its version is counted as not attributed."""
    states = sorted(Path(run_dir).glob(f"snapshot/*/writer/{WRITER_STATE}"))
    if not states:
        return None
    limit = writer_limit(run_dir)
    limit = 2 if limit is None else limit
    failed: dict[str, list[int]] = {}
    for call in _exhausted(logical_calls([r for r in rows if r.get("call_type") == "extract"])):
        failed.setdefault(call[0].get("history_id"), []).append(int(call[0].get("version") or 0))
    by_history, unattributed = {}, 0
    for path in states:
        history = path.parents[1].name
        failures = {int(k): int(n) for k, n in
                    (json.loads(path.read_text(encoding="utf-8")).get("failures") or {}).items()}
        calls_of: dict[int, int] = {}
        for version in failed.get(history, []):
            keys = [k for k in failures if k <= version]
            if keys:
                calls_of[max(keys)] = calls_of.get(max(keys), 0) + 1
            else:
                unattributed += 1
        units = [{"first_version": k, "failures": n,
                  "transport_failed_calls": calls_of.get(k, 0)}
                 for k, n in sorted(failures.items()) if n >= limit]
        by_history[history] = {"units_with_failed_calls": len(failures), "given_up": units}
    unattributed += sum(len(v) for h, v in failed.items() if h not in by_history)
    given = [u for h in by_history.values() for u in h["given_up"]]
    return {"max_unit_failures": limit, "histories": len(by_history),
            "given_up": len(given),
            "given_up_with_transport_failure": sum(1 for u in given
                                                   if u["transport_failed_calls"]),
            "units_with_failed_calls": sum(h["units_with_failed_calls"]
                                           for h in by_history.values()),
            "transport_failed_extract_calls_not_attributed": unattributed,
            "attribution": "history and unit first version (writer.json failures key); the "
                           "extraction call records the unit's last version",
            "by_history": by_history}


def postrun_counts(run_dir: Path) -> dict[str, Any]:
    """What reading (26) asks of a run that writes, from its own records (module docstring).
    The verdict rests on the transport failures of write-side calls only; units given up and
    invalid outputs are information (an invalid output is part of the procedure)."""
    rows = _jsonl(Path(run_dir) / "calls.jsonl")
    write = _side([r for r in rows if write_side(r)])
    read = _side([r for r in rows if not write_side(r)])
    write["at_read"] = sum(1 for r in rows if write_side(r) and r.get("trigger") == "read")
    given_up = units_given_up(run_dir, rows)
    reasons = []
    if write["transport_failed_calls"]:
        reasons.append(f"{write['transport_failed_calls']} write-side call(s) failed all their "
                       "transport attempts")
    run = _run_json(run_dir) or {}
    return {"reading": "D012 (26)", "run_id": run.get("run_id"), "status": run.get("status"),
            "server_check": "passed before the run directory was created (servers in "
                            f"{SIDECAR}; a failed check refuses the command)",
            "write_side": write, "units_given_up": given_up, "read_side": read,
            "infrastructure_failure": bool(reasons), "reasons": reasons}


def reading_32_applies(run: Mapping[str, Any]) -> bool:
    """A read or system run started after reading (32) (a run without a start time is taken as
    a new one). ISO times of the harness (`...Z`) compare as strings."""
    started = run.get("started_at")
    return (run.get("stage") in READING_32_STAGES
            and (started is None or str(started) >= READING_32_FROM))


def postrun_verdict(run_dir: Path) -> dict[str, Any]:
    """The counts of `postrun_counts` with the verdict of D012 reading (26) and, for a read or
    system run, reading (32): a read-side call that failed all its transport attempts makes the
    run an infrastructure failure too (in the harness a planning or answering call that fails
    every attempt does not stop the read: the planner takes its fallback demand and the answer
    becomes an `invalid` prediction, so without this rule such a read would be registered)."""
    counts = postrun_counts(run_dir)
    if reading_32_applies(_run_json(run_dir) or {}):
        counts["reading"] = "D012 (26) and (32)"
        failed = counts["read_side"]["transport_failed_calls"]
        if failed:
            counts["reasons"].append(f"{failed} read-side call(s) failed all their transport "
                                     "attempts (D012 reading 32)")
            counts["infrastructure_failure"] = True
    return counts


def report_postrun(run_dir: Path) -> dict[str, Any]:
    """Write `formal-postrun.json` into the run directory and print the counts."""
    counts = postrun_verdict(run_dir)
    (Path(run_dir) / POSTRUN).write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    w, g = counts["write_side"], counts["units_given_up"]
    print(f"write side: {w['calls']} calls, {w['failed_attempts']} failed attempts, "
          f"{w['transport_failed_calls']} calls failed in transport, {w['invalid_outputs']} "
          f"invalid outputs, {w['at_read']} at read; units given up: "
          + ("no writer state" if g is None else f"{g['given_up']} (limit "
             f"{g['max_unit_failures']}; {g['given_up_with_transport_failure']} with a call "
             f"failed in transport; information only)"))
    r = counts["read_side"]
    covered = ("covered by reading 32" if counts["reading"] == "D012 (26) and (32)"
               else "not covered by reading 26")
    print(f"read side ({covered}): {r['calls']} calls, "
          f"{r['transport_failed_calls']} failed in transport, {r['invalid_outputs']} invalid "
          "outputs")
    print(f"infrastructure failure under {counts['reading']}: "
          + ("yes: " + "; ".join(counts["reasons"]) + " (not registered; rerun with "
             "--another-attempt)" if counts["infrastructure_failure"] else "no"))
    return counts


# ---------------------------------------------------------------------------------------------
# The calls


@contextlib.contextmanager
def marked_run_dirs(smoke: bool, sidecar: Mapping[str, Any] | None) -> Iterator[list[Path]]:
    """Every run directory created during the call gets its marker at creation: `SMOKE.txt` for
    a smoke run, `formal-run.json` for a formal run. Yields the directories."""
    created: list[Path] = []
    original = rundir.create

    def create(parent: Path, experiment: str, run_id: str | None = None) -> Path:
        path = original(parent, experiment, run_id)
        if smoke:
            (path / SMOKE_FILE).write_text(SMOKE_NOTE, encoding="utf-8")
        else:
            (path / SIDECAR).write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
        created.append(path)
        return path

    rundir.create = create
    try:
        yield created
    finally:
        rundir.create = original


@contextlib.contextmanager
def recorded_command(line: str) -> Iterator[None]:
    """The development drivers record `sys.argv` as the command of a run."""
    saved, sys.argv = sys.argv, shlex.split(line)
    try:
        yield
    finally:
        sys.argv = saved


@contextlib.contextmanager
def staleness_as_e018(config: Mapping[str, Any], root: Path) -> Iterator[None]:
    """For the duration of one call: `grace.cli.staleness` knows the experiment E018 with the
    config keys and upstream kinds of E009, reads the config given, and writes under `root`."""
    saved = staleness.load_experiment, staleness.run_root
    staleness.EXPERIMENTS[EXPERIMENT] = dict(staleness.EXPERIMENTS[STALENESS_SOURCE])
    staleness.load_experiment = lambda path: json.loads(json.dumps(config))
    staleness.run_root = lambda config=None: Path(root)
    try:
        yield
    finally:
        staleness.load_experiment, staleness.run_root = saved
        del staleness.EXPERIMENTS[EXPERIMENT]


def fake_backend(caching: bool) -> FakeBackend:
    return FakeBackend(prefix_caching=caching)


def execute(args: argparse.Namespace, config: Mapping[str, Any], root: Path, line: str, *,
            smoke: bool, created: list[Path]) -> tuple[Path | None, str | None, str | None]:
    """Run the command; the run directory, its status and its failure."""
    command = args.command
    fake = getattr(args, "fake_backend", False)
    urls = {"reader": getattr(args, "reader_url", None),
            "writer": getattr(args, "writer_url", None),
            "embed": getattr(args, "embed_url", None)}
    histories = getattr(args, "history", None)
    if command == "ingest":
        plan = ingest_plan(config, args.system, args.reader)
        result = stages.run_ingest(
            engine_config=REPO_ROOT / plan["engine"], experiment=EXPERIMENT, run_root=root,
            benchmark=BENCHMARK, split=split_for(config, smoke=smoke), seed=int(config["seed"]),
            history_ids=histories, command=line, workers=int(config["workers"]),
            client=None if fake else client_for(config, plan["reader"], urls),
            backend_factory=fake_backend if fake else None)
        return result.run_dir, result.status, result.failure
    if command in ("read", "run"):
        mapping = reader_scale_config(
            config, args.system, args.reader, budget_of(config, args.system, args.budget),
            split_for(config, smoke=smoke), getattr(args, "ingest", None), urls)
        result = reader_scale.run(mapping, BENCHMARK, args.system, args.reader,
                                  history_ids=histories, out_root=root,
                                  backend_factory=fake_backend if fake else None)
        return result.run_dir, result.status, result.failure
    if command == "stream":
        spec = streaming_spec(config, args.system, args.reader)
        result = drive.run_system(
            engine_config=REPO_ROOT / system_spec(config, args.system)["engine"],
            budget=int(spec["budget"]), experiment=EXPERIMENT, run_root=root,
            benchmark=BENCHMARK, split=split_for(config, smoke=smoke),
            schedule=STREAMING, seed=int(config["seed"]), history_ids=histories,
            client=None if fake else client_for(config, args.reader, urls),
            backend_factory=fake_backend if fake else None, command=line,
            state_probe=bool(spec["state_probe"]), snapshot=bool(spec["snapshot"]))
        return result.run_dir, result.status, result.failure
    if command == "staleness":
        resolved = load_staleness(args.config, smoke=smoke)
        with staleness_as_e018(resolved, root):
            run_dir = staleness.measure(args.config, [args.ingest], processes=args.processes,
                                        command=line, label=args.label)
        written = _run_json(run_dir) or {}
        return run_dir, written.get("status"), written.get("failure")
    common = ["--run", str(args.run), "--experiment", EXPERIMENT, "--run-root", str(root)]
    if command == "score":
        locomo_score.main(common)
    elif command == "evidence-score":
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
    parser = argparse.ArgumentParser(prog="grace.cli.formal_locomo",
                                     description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, part: str = "accuracy") -> argparse.ArgumentParser:
        p = sub.add_parser(name)
        p.set_defaults(part=part)
        p.add_argument("--config", type=Path, default=CONFIGS[part])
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
                           help="the completed E018 ingest run the read sits on")
    st = model_command("stream")
    st.add_argument("--reader", required=True)
    for name in ("score", "evidence-score"):
        command(name).add_argument("--run", type=Path, required=True,
                                   help="the completed E018 read or system run")
    j = command("judge")
    j.add_argument("--run", type=Path, required=True, help="the completed E018 read or system run")
    j.add_argument("--judge-url", required=True, help="the blind-judge server")
    j.add_argument("--gpus", required=True, help="GPUs of the judge server (recorded)")
    j.add_argument("--server-args", default=None)
    js = command("judge-score")
    js.add_argument("--run", type=Path, required=True)
    js.add_argument("--judge-run", type=Path, required=True)
    pr = sub.add_parser("postrun", help="write the post-run counts of a run that has none")
    pr.add_argument("--run", type=Path, required=True)
    s = command("staleness", "staleness")
    s.add_argument("--ingest", type=Path, required=True,
                   help="the completed E018 ingest run of the main configuration")
    s.add_argument("--processes", type=int, default=None)
    s.add_argument("--label", default="graphs as extracted (no correction)")
    args = parser.parse_args(argv)
    line = " ".join(["python", "-m", "grace.cli.formal_locomo",
                     *(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))])
    if args.command == "postrun":
        run = _run_json(args.run) or {}
        if run.get("stage") not in COUNTED_STAGES:
            raise FormalRunError(f"{args.run}: not an ingest, read or system run")
        if (run.get("experiment") != EXPERIMENT or run.get("status") != "completed"
                or not (Path(args.run) / SIDECAR).is_file()
                or (Path(args.run) / SMOKE_FILE).exists()):
            raise FormalRunError(f"{args.run}: not a completed formal {EXPERIMENT} run")
        if run.get("stage") in READING_32_STAGES and not reading_32_applies(run):
            raise FormalRunError(f"{args.run}: started before D012 reading (32) "
                                 f"({READING_32_FROM}); its counts are not written again")
        if (Path(args.run) / POSTRUN).exists():
            raise FormalRunError(f"{args.run}: has its {POSTRUN} already; the counts written "
                                 "when a run ended are not replaced")
        return 1 if report_postrun(args.run)["infrastructure_failure"] else 0
    smoke = args.smoke_root is not None
    command_name = args.command
    fake = getattr(args, "fake_backend", False)
    compute = args.compute or (None if command_name in MODEL_COMMANDS else CPU)
    config = (load_staleness(args.config, smoke=smoke) if args.part == "staleness"
              else load_accuracy(args.config))
    root = run_root(config, args.smoke_root)
    if args.part == "accuracy":
        split_for(config, smoke=smoke)
    sidecar = None
    if not smoke:
        code = rundir.code_state()
        if code.dirty:
            raise FormalRunError("the worktree has uncommitted or untracked files; a formal "
                                 "run is made from committed code")
        if REPO_ROOT.resolve() not in Path(args.config).resolve().parents:
            raise FormalRunError(f"{args.config}: a formal run reads a config committed in "
                                 "the repository")
        if fake or getattr(args, "history", None):
            raise FormalRunError("--fake-backend and --history are for smoke runs; a formal "
                                 "run covers the eight held-out conversations on the servers")
        if compute is None:
            raise FormalRunError(f"a formal {command_name} needs --compute, the reservation "
                                 "of runs/compute.yaml it uses")
        problems = preregistration.check_repo()
        if problems:
            raise FormalRunError("the preregistration check reports problems: "
                                 + "; ".join(str(p) for p in problems[:5]))
    cell = wanted_cell(args, config)
    if command_name == "read":
        check_ingest(args.ingest, config, args.system, args.reader, smoke=smoke, fake=fake,
                     root=root)
    elif command_name == "staleness":
        check_main_ingest(args.ingest, smoke=smoke, root=root)
    elif command_name in ("score", "evidence-score", "judge", "judge-score"):
        check_upstream(args.run, ("read", "system"), smoke=smoke, root=root)
        if command_name == "judge-score":
            check_judge_run(args.judge_run, args.run, smoke=smoke, root=root)
    earlier = []
    if not smoke:
        earlier = attempts(root, cell)
        check_attempts(earlier, args.another_attempt)
    servers = (check_servers(endpoints(args, config))
               if command_name in MODEL_COMMANDS and not fake else [])
    if not smoke:
        sidecar = {"experiment": EXPERIMENT, "command": line, "cell": cell, "compute": compute,
                   "code_sha": code.sha, "servers": servers, "earlier_attempts": earlier,
                   "another_attempt_reason": args.another_attempt}
    with marked_run_dirs(smoke, sidecar) as created, recorded_command(line):
        run_dir, status, failure = execute(args, config, root, line, smoke=smoke,
                                           created=created)
    infrastructure = False
    if command_name in COUNTED_COMMANDS and run_dir is not None:
        infrastructure = report_postrun(run_dir)["infrastructure_failure"]
    print(f"{run_dir}: {status}" + (f" ({failure})" if failure else "")
          + (" (infrastructure failure: not registered)" if infrastructure else "")
          + (" (smoke run, not a formal run)" if smoke else ""))
    return 0 if status == "completed" and not infrastructure else 1


if __name__ == "__main__":
    raise SystemExit(main())
