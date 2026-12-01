"""E016, the formal run on the controlled sequences (preregistration protocol, section 8).

    uv run python -m grace.cli.formal_controlled gold-probe --schedule per_turn
    uv run python -m grace.cli.formal_controlled ingest --base-url <Qwen3-8B> \\
        --embed-url <embeddings> --writer-url <Qwen3-32B>
    uv run python -m grace.cli.formal_controlled extracted-probe --ingest <ingest run> \\
        --schedule per_turn --judge-url <Qwen3-8B> --compute "<reservation>"
    uv run python -m grace.cli.formal_controlled run --system grace --reader qwen3-8b
    uv run python -m grace.cli.formal_controlled score --run <system run>

An entry point only: it adds no measurement. Every command calls the function of the development
driver whose procedure the protocol tells E016 to repeat, with the E016 config of the same shape
under `configs/experiments/E016/`:

- `gold-probe`: `grace.cli.ablation_a.run_probe` (E003), config `gold.yaml`;
- `ingest`, `extracted-probe`: `grace.cli.ablation_a_extracted.run_ingest` and `run_probe`
  (E008), config `extracted.yaml`;
- `run`, `score`: `grace.cli.reader_scale.run` and `grace.cli.ablation_c.run_score` (the
  development comparison of T037 and E022), config `accuracy.yaml`.

So the records have the shape of the development runs (`run.json`, `resolved-config.yaml`,
`instances.jsonl`, `sequences.jsonl`, `metrics.json`, `scores.jsonl`), which is what the
registered analysis (`grace.cli.registered_analysis`) reads. Two known properties of the probe
records follow from the tagged analysis code, which this entry point does not change:
`metrics.json` of a probe run says `"experiment": "E003"` (gold) or `"E008"` (extracted), a
literal of `eval/analysis/metrics/ablation_a.py` and `ablation_a_extracted.py`, and its
`rebuild_cost` uses the token rate of the development run E005 named in the config. `run.json`
and `resolved-config.yaml` say E016; the registered analysis does not read `metrics.json`.

Two things are done here, because
the development drivers fix them in module constants and in their config loaders:

- the experiment of every record and run directory is `E016` (the drivers' `EXPERIMENT`
  constants are set for the duration of one call, in this process only; worker processes do not
  read them);
- the benchmark binding a config names by path (`configs/benchmarks/change-seq.yaml`, the bound
  config) is read and passed as the inline benchmark config the drivers take, with the split the
  config names; `accuracy.yaml` names its histories by a rule (`{density: 10, expected: 300}`),
  which is resolved to the sequence IDs of that split (`<family>-rho10-L<length>-<index>`).

A formal run reads a held-out split through the bound benchmark config and is written under
`runs/E016/` (the run root the config names). Before anything is created, a formal command

- refuses a worktree with uncommitted or untracked files;
- requires `--compute` (the reservation of `runs/compute.yaml`, or `none (CPU only)` for the gold
  probe, which may omit it) and, for `extracted-probe`, `--judge-url`;
- lists the earlier runs of the same cell in the run root (gold or extracted probe and schedule;
  ingest; engine, reader and budget of a system run; the system run of a score run) and refuses
  when one of them is completed, unless `--another-attempt "<reason>"` is given. A run is
  repeated only after an infrastructure failure (protocol section 7); the first completed run
  is the registered one;
- for `score`, checks the system run: experiment E016, completed, committed code, the bound
  held-out data, not a smoke run.

Every formal run directory gets a file `formal-run.json` when it is created: the command, the
cell, the compute reservation, the earlier attempts found and the reason of another attempt.
The harness records are not altered.

`--smoke-root DIR` is the dry run of the same code path on development data: the data binding
of the E016 config is replaced by the development binding of the frozen procedure config (E003,
E008 or T037), the run is written under `DIR`, which must lie outside `runs/E016/`, and a file
`SMOKE.txt`, written when the run directory is created, says so. A smoke run is not a formal
run and no result of it is reported. Without `--smoke-root` a split that is not held-out is
refused, and with it a held-out split is.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import re
import shlex
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from grace.cli import ablation_a, ablation_a_extracted, ablation_c, reader_scale
from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.runner.harness import rundir

EXPERIMENT = "E016"
CONFIG_DIR = REPO_ROOT / "configs" / "experiments" / "E016"
CONFIGS = {"gold": CONFIG_DIR / "gold.yaml", "extracted": CONFIG_DIR / "extracted.yaml",
           "accuracy": CONFIG_DIR / "accuracy.yaml"}
# The frozen procedure configs whose development binding a smoke run takes.
SMOKE_SOURCE = {"gold": "configs/experiments/E003-ablation-a-gold.yaml",
                "extracted": "configs/experiments/E008-ablation-a-extracted.yaml",
                "accuracy": "configs/experiments/T037-date-rendering.yaml"}
BINDING_KEYS = ("benchmark", "version", "data_root", "manifest_sha256", "extra_manifests",
                "adapter", "splits")
BOUND_CONFIG = "configs/benchmarks/change-seq.yaml"   # the only binding of a formal run
SIDECAR = "formal-run.json"
SMOKE_FILE = "SMOKE.txt"
TARGET = "change-seq"
SEQUENCE_ID = re.compile(r"^(?P<family>.+)-rho(?P<density>\d+)-L\d+-\d+$")
SMOKE_NOTE = ("Smoke run of grace.cli.formal_controlled on development data (dry run of the E016 "
              "code path). Not a formal run; no result of it is reported.\n")


class FormalRunError(ValueError):
    """The config or the run root is not one a formal (or a smoke) run of E016 may use."""


def _yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def binding(ref: Any) -> dict[str, Any]:
    """The inline benchmark config of a `config:` entry: a mapping as it stands, or the content
    of the benchmark config file a repository path names (binding keys only)."""
    if isinstance(ref, Mapping):
        return dict(ref)
    if not isinstance(ref, str):
        raise FormalRunError(f"benchmark config must be a mapping or a repository path: {ref!r}")
    raw = _yaml(REPO_ROOT / ref)
    return {k: raw[k] for k in BINDING_KEYS if raw.get(k) is not None}


def split_kind(inline: Mapping[str, Any], split: str) -> str:
    spec = (inline.get("splits") or {}).get(split)
    if spec is None:
        raise FormalRunError(f"the benchmark config has no split {split!r}")
    return spec["kind"]


def histories_by_rule(rule: Any, inline: Mapping[str, Any], split: str) -> list[str]:
    """`{density: D, expected: N}` -> the sorted sequence IDs of the split at revision density D;
    a list is returned as it stands. Any other count than N is an error."""
    if isinstance(rule, list):
        return list(rule)
    if not isinstance(rule, Mapping) or set(rule) != {"density", "expected"}:
        raise FormalRunError(f"histories must be a list or {{density, expected}}: {rule!r}")
    chosen = []
    for sid in sorted(inline["splits"][split]["histories"]):
        match = SEQUENCE_ID.match(sid)
        if match is None:
            raise FormalRunError(f"{sid!r} is not a sequence ID of the generator")
        if int(match["density"]) == int(rule["density"]):
            chosen.append(sid)
    if len(chosen) != int(rule["expected"]):
        raise FormalRunError(f"{len(chosen)} sequences at density {rule['density']}; "
                             f"the config expects {rule['expected']}")
    return chosen


def resolve(part: str, config: Mapping[str, Any], *, smoke: bool) -> dict[str, Any]:
    """The config the development driver takes: the binding inline, the histories listed.
    `smoke` replaces the data binding by the development binding of the frozen procedure
    config. The split kind must match the mode (held-out for a formal run, development for a
    smoke run)."""
    config = copy.deepcopy(dict(config))
    if config.get("experiment") != EXPERIMENT:
        raise FormalRunError(f"experiment must be {EXPERIMENT}")
    source = _yaml(REPO_ROOT / SMOKE_SOURCE[part]) if smoke else None
    named = (config["targets"][TARGET] if part == "accuracy" else config["benchmark"])["config"]
    if not smoke and named != BOUND_CONFIG:
        raise FormalRunError(f"a formal run of {EXPERIMENT} takes the binding {BOUND_CONFIG!r}, "
                             f"not {named!r}")
    if part == "accuracy":
        target = config["targets"][TARGET]
        if smoke:
            dev = source["targets"][TARGET]
            target.update(split=dev["split"], config=dev["config"], histories=dev["histories"])
        target["config"] = binding(target["config"])
        target["histories"] = histories_by_rule(target["histories"], target["config"],
                                                target["split"])
        inline, split = target["config"], target["split"]
    else:
        if smoke:
            config["benchmark"] = copy.deepcopy(source["benchmark"])
        config["benchmark"]["config"] = binding(config["benchmark"]["config"])
        inline, split = config["benchmark"]["config"], config["benchmark"]["split"]
    kind = split_kind(inline, split)
    if kind != ("development" if smoke else "held-out"):
        raise FormalRunError(f"a {'smoke' if smoke else 'formal'} run of {EXPERIMENT} does not "
                             f"read a split of kind {kind!r}")
    return config


def formal_root(sub: str) -> Path:
    return shared_dir("runs_root") / sub


def run_root(part: str, config: Mapping[str, Any], smoke_root: Path | None) -> Path:
    """Where the run directories go: the config's run root under `runs/E016/`, or the smoke
    root, which must lie outside `runs/E016/`."""
    home = (shared_dir("runs_root") / EXPERIMENT).resolve()
    if smoke_root is not None:
        root = Path(smoke_root).resolve()
        if root == home or home in root.parents:
            raise FormalRunError(f"a smoke run is not written under {home}")
        return root
    if part == "accuracy":
        root = formal_root(config["run_root"])
    else:
        root = home / "artifacts" / config["run_worker"]
    if home not in root.resolve().parents:
        raise FormalRunError(f"a formal run of {EXPERIMENT} is written under {home}, not {root}")
    return root


@contextlib.contextmanager
def as_e016(part: str, *, smoke: bool) -> Iterator[None]:
    """For the duration of one call: the development driver of `part` records the experiment
    E016 and its config loader returns the resolved config (`resolve`)."""
    module = {"gold": ablation_a, "extracted": ablation_a_extracted,
              "accuracy": reader_scale}[part]
    constant = "EXPERIMENTS" if part == "accuracy" else "EXPERIMENT"
    saved = getattr(module, constant), module.load_experiment
    setattr(module, constant, (EXPERIMENT,) if part == "accuracy" else EXPERIMENT)
    original = saved[1]

    def load_experiment(path: Path) -> dict[str, Any]:
        return resolve(part, original(path), smoke=smoke)

    module.load_experiment = load_experiment
    try:
        yield
    finally:
        setattr(module, constant, saved[0])
        module.load_experiment = saved[1]


def _run_json(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / "run.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def cell_of(run_dir: Path) -> dict[str, Any] | None:
    """What a run directory under the run root is a run of, from its own records: the stage and
    what identifies the cell (see the module docstring). None for a directory without records."""
    run = _run_json(run_dir)
    resolved = Path(run_dir) / "resolved-config.yaml"
    if run is None or not resolved.is_file():
        return None
    config = _yaml(resolved) or {}
    stage, upstream = run.get("stage"), run.get("upstream") or []
    if stage == "probe":
        return {"stage": "probe", "graphs": "extracted" if upstream else "gold",
                "schedule": config.get("schedule")}
    if stage == "ingest":
        return {"stage": "ingest", "engine_config": config.get("engine_config")}
    if stage == "system":
        return {"stage": "system", "engine_config": config.get("engine_config"),
                "model_config": (config.get("model") or {}).get("model_config"),
                "budget_tokens": config.get("budget_tokens")}
    if stage == "score":
        return {"stage": "score", "system_run": config.get("upstream_system")}
    return {"stage": stage}


def wanted_cell(args: argparse.Namespace, config: Mapping[str, Any]) -> dict[str, Any]:
    """The cell of the command, in the form `cell_of` reads back from a run directory."""
    if args.command == "gold-probe":
        return {"stage": "probe", "graphs": "gold", "schedule": args.schedule}
    if args.command == "extracted-probe":
        return {"stage": "probe", "graphs": "extracted", "schedule": args.schedule}
    if args.command == "ingest":
        return {"stage": "ingest", "engine_config": config["ingest"]["engine"]}
    if args.command == "run":
        plan = reader_scale.plan(config, TARGET, args.system)
        if args.reader not in config["readers"]:
            raise FormalRunError(f"unknown reader {args.reader!r}")
        return {"stage": "system", "engine_config": config["systems"][args.system]["engine"],
                "model_config": config["readers"][args.reader]["model"],
                "budget_tokens": plan["budget"]}
    system = _run_json(args.run)
    return {"stage": "score", "system_run": system["run_id"] if system else None}


def attempts(root: Path, cell: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The runs of `cell` under the run root, oldest first: run ID, start, status, failure."""
    found = []
    home = Path(root) / EXPERIMENT
    for run_dir in sorted(p for p in home.iterdir() if p.is_dir()) if home.is_dir() else []:
        if cell_of(run_dir) != dict(cell):
            continue
        run = _run_json(run_dir) or {}
        found.append({"run_id": run.get("run_id"), "started_at": run.get("started_at"),
                      "status": run.get("status"), "failure": run.get("failure")})
    return sorted(found, key=lambda a: (a["started_at"] or "", a["run_id"] or ""))


def check_attempts(earlier: list[dict[str, Any]], reason: str | None) -> None:
    for a in earlier:
        print(f"earlier attempt: {a['run_id']} started {a['started_at']} status {a['status']}"
              + (f" ({a['failure']})" if a.get("failure") else ""))
    if any(a["status"] == "completed" for a in earlier) and not reason:
        raise FormalRunError("a completed run of this cell exists; the first completed run is "
                             "the registered one. A further run needs --another-attempt "
                             "\"<reason>\" and is reported as additional")
    if earlier and not any(a["status"] == "completed" for a in earlier) and not reason:
        raise FormalRunError("earlier attempts of this cell exist and none completed; a rerun "
                             "is allowed only after an infrastructure failure: pass "
                             "--another-attempt \"<reason>\"")


def check_system_run(system_dir: Path) -> None:
    """A formal score run takes a formal system run of E016 on the bound held-out data."""
    system_dir = Path(system_dir)
    run = _run_json(system_dir)
    if run is None:
        raise FormalRunError(f"{system_dir}: not a run directory")
    if (system_dir / SMOKE_FILE).exists():
        raise FormalRunError(f"{system_dir}: a smoke run is not scored as a formal run")
    bound = _yaml(REPO_ROOT / BOUND_CONFIG)
    expected = [("change-seq", "held-out", bound["manifest_sha256"])]
    data = [(d.get("benchmark"), d.get("split"), d.get("manifest_sha256"))
            for d in run.get("data") or []]
    problems = [name for name, ok in (
        ("experiment is not E016", run.get("experiment") == EXPERIMENT),
        ("stage is not system", run.get("stage") == "system"),
        ("status is not completed", run.get("status") == "completed"),
        ("code_dirty is not false", run.get("code_dirty") is False),
        (f"data {data} is not the bound held-out data {expected}", data == expected)) if not ok]
    if problems:
        raise FormalRunError(f"{system_dir}: " + "; ".join(problems))


@contextlib.contextmanager
def marked_run_dirs(smoke: bool, sidecar: Mapping[str, Any] | None) -> Iterator[list[Path]]:
    """Every run directory the harness creates during the call gets its marker at creation:
    `SMOKE.txt` for a smoke run, `formal-run.json` for a formal run. Yields the directories."""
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.formal_controlled",
                                     description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, part: str) -> argparse.ArgumentParser:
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

    g = command("gold-probe", "gold")
    g.add_argument("--schedule", choices=ablation_a.SCHEDULES, required=True)
    g.add_argument("--processes", type=int, default=None)
    i = command("ingest", "extracted")
    i.add_argument("--base-url", required=True)
    i.add_argument("--embed-url", required=True)
    i.add_argument("--writer-url", required=True)
    i.add_argument("--workers", type=int, default=None)
    e = command("extracted-probe", "extracted")
    e.add_argument("--ingest", type=Path, required=True, help="the completed E016 ingest run")
    e.add_argument("--schedule", choices=ablation_a_extracted.SCHEDULES, required=True)
    e.add_argument("--judge-url", default=None)
    e.add_argument("--processes", type=int, default=None)
    r = command("run", "accuracy")
    r.add_argument("--system", required=True)
    r.add_argument("--reader", required=True)
    s = command("score", "accuracy")
    s.add_argument("--run", type=Path, required=True, help="the completed E016 system run")
    args = parser.parse_args(argv)
    line = " ".join(["python", "-m", "grace.cli.formal_controlled",
                     *(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))])
    smoke = args.smoke_root is not None
    part = args.part
    compute = args.compute or ("none (CPU only)" if args.command in ("gold-probe", "score")
                               else None)
    failure = None
    with as_e016(part, smoke=smoke):
        module = {"gold": ablation_a, "extracted": ablation_a_extracted,
                  "accuracy": reader_scale}[part]
        config = module.load_experiment(args.config)
        root = run_root(part, config, args.smoke_root)
        sidecar = None
        if not smoke:
            code = rundir.code_state()
            if code.dirty:
                raise FormalRunError("the worktree has uncommitted or untracked files; a formal "
                                     "run is made from committed code")
            if compute is None:
                raise FormalRunError(f"a formal {args.command} needs --compute, the reservation "
                                     "of runs/compute.yaml it uses")
            if args.command == "extracted-probe" and not args.judge_url:
                raise FormalRunError("a formal extracted-probe needs --judge-url")
            if args.command == "score":
                check_system_run(args.run)
            cell = wanted_cell(args, config)
            earlier = attempts(root, cell)
            check_attempts(earlier, args.another_attempt)
            sidecar = {"experiment": EXPERIMENT, "command": line, "cell": cell,
                       "compute": compute, "code_sha": code.sha, "earlier_attempts": earlier,
                       "another_attempt_reason": args.another_attempt}
        with marked_run_dirs(smoke, sidecar):
            if args.command == "gold-probe":
                run_dir, status = ablation_a.run_probe(args.config, args.schedule, root=root,
                                                       processes=args.processes, command=line)
            elif args.command == "ingest":
                result = ablation_a_extracted.run_ingest(
                    args.config, base_url=args.base_url, embed_url=args.embed_url,
                    writer_url=args.writer_url, workers=args.workers, command=line, root=root)
                run_dir, status, failure = result.run_dir, result.status, result.failure
            elif args.command == "extracted-probe":
                run_dir, status = ablation_a_extracted.run_probe(
                    args.config, args.ingest, args.schedule, judge_url=args.judge_url,
                    root=root, processes=args.processes, command=line, compute=compute)
            elif args.command == "run":
                saved, sys.argv = sys.argv, shlex.split(line)   # the harness records sys.argv
                try:
                    result = reader_scale.run(config, TARGET, args.system, args.reader,
                                              out_root=root)
                finally:
                    sys.argv = saved
                run_dir, status, failure = result.run_dir, result.status, result.failure
            else:
                run_dir = ablation_c.run_score(reader_scale.score_config(config), args.config,
                                               args.run, command=line, out_root=root,
                                               experiment=EXPERIMENT)
                written = _run_json(run_dir) or {}
                status, failure = written.get("status"), written.get("failure")
    if failure is None and status != "completed":
        failure = (_run_json(run_dir) or {}).get("failure")
    print(f"{run_dir}: {status}" + (f" ({failure})" if failure else "")
          + (" (smoke run, not a formal run)" if smoke else ""))
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
