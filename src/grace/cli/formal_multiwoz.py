"""E017, the formal run on MultiWOZ (preregistration protocol, sections 3, 4, 6, 7 and 8).

    uv run python -m grace.cli.formal_multiwoz system --system grace --setting b --budget 256 \\
        --shard 1 --base-url <run's model> --writer-url <Qwen3-32B> --embed-url <embeddings> \\
        --compute "<reservation>"           # setting (a): no --writer-url (the run's model)
    uv run python -m grace.cli.formal_multiwoz reactod --setting b --base-url <run's model> \\
        --compute "<reservation>"
    uv run python -m grace.cli.formal_multiwoz rows --setting b --base-url <run's model> \\
        --compute "<reservation>"
    uv run python -m grace.cli.formal_multiwoz project --system overwrite --rows <rows run>
    uv run python -m grace.cli.formal_multiwoz score --run <run> [--run <run> ...]
    uv run python -m grace.cli.formal_multiwoz postrun --run <run>

An entry point only: it adds no measurement. Every command calls the function that produced the
MultiWOZ development evidence, with the E017 config `configs/experiments/E017/multiwoz.yaml`:

- `system`: `grace.eval.runner.harness.drive.run_system`, the harness system stage that
  `grace.cli.ablation_b system` (E011; E007 final writer round) calls for the arms of ablation B
  and `grace.cli.pilot system` (E001 cell full-cached) calls for direct state output. Reads are
  every user turn of the split (`read_tasks.jsonl`), each on the prefix of the dialogue only;
- `reactod`, `rows`, `project`, `score`: `grace.cli.multiwoz` (T028) `cmd_reactod`, `cmd_rows`,
  `cmd_project` and `cmd_score`.

So the records have the shape of the development runs (`run.json`, `resolved-config.yaml`,
`predictions.jsonl`, `contexts.jsonl`, `changesets.jsonl`, `calls.jsonl`; for a score run
`summary.json`, `metrics.json`, `derived-gold.jsonl`). What is done here, because the
development drivers fix it in module state:

- the experiment of every record and run directory is `E017` (`grace.cli.multiwoz` names its
  experiment in the module constant `EXPERIMENT`, which is set for the duration of one call, in
  this process only);
- the development drivers record `sys.argv` (the harness) or the command given (T028) as the
  command; both are the command line of this entry point;
- the T028 commands take an argument namespace; it is built here from the config: the split,
  the seed, the workers, the model of the setting, no sample in a formal run.

A formal run reads the held-out split of the frozen binding `configs/benchmarks/multiwoz.yaml`
(the 1,000 test dialogues; their IDs come from the official list file the binding names, and the
loader checks the manifests and the record counts) and is written under
`runs/E017/artifacts/<run_worker>/E017/`. Before anything is created, a formal command

- refuses a worktree with uncommitted or untracked files, a config other than the committed
  `configs/experiments/E017/multiwoz.yaml`, and a tree in which `grace.cli.preregistration
  check` reports a problem;
- refuses a cell whose value the config leaves open (`null`, or a system marked `open`): the
  open points of the experiment file are decided and recorded before the run;
- requires `--compute` (the reservation of `runs/compute.yaml`) for every command that calls a
  model server (`system`, `reactod`, `rows`); the other commands are CPU only;
- refuses `--fake-backend`, `--history` and `--sample`: a formal run covers the 1,000 dialogues;
- for an engine system takes `--shard k` of the config's `shards` (shards partition the sorted
  dialogue IDs); ReacTOD and the slot rows are one run each;
- checks the runs a command builds on (the rows run of a projection; the runs of a score):
  experiment E017, completed, committed code, the bound held-out data (the three manifests), a
  formal run of this entry point (its `formal-run.json`), not a smoke run, lying in the run root
  and the first registered run of its cell there (completed and, for a command that calls a
  model, not an infrastructure failure by its post-run counts). A score takes the runs of one
  cell: one run, or every shard of an engine system exactly once, and together they hold the
  1,000 dialogues;
- lists the earlier runs of the same cell in the run root and refuses when there is one, unless
  `--another-attempt "<reason>"` is given. A run is repeated only after an infrastructure
  failure (protocol section 7; D012 Log readings 26 and 32); the first registered run is the
  one that counts. A run directory of the root without `formal-run.json` is an error;
- refuses a run of a cell while a completed earlier attempt of a command that calls a model
  has no `formal-postrun.json` (write it with `postrun --run <run dir>`), as the E019 part B
  driver does;
- for a command that calls a server (also in smoke mode, unless `--fake-backend`): asks every
  endpoint it will use (the run's model; the writer and the embedding server of an engine that
  has them) for its model list (`GET <base_url>/models`, no model call) and refuses unless each
  answers and serves the expected name. The writer endpoint is the one the harness will call
  (`ClientSettings.writer_info`): in setting (a) the writer Qwen3-32B is the run's model and is
  reached at `--base-url`, so `--writer-url` is refused there; in setting (b) it is required.

Every formal run directory gets `formal-run.json` when it is created: the command, the cell,
the config and its SHA-256, the compute reservation, the servers found, the earlier attempts and
the reason of another attempt. The harness records are not altered.

After a command that calls a model returns, the post-run counts are written to
`formal-postrun.json` next to the sidecar and printed (`postrun_counts`, from the run's own
records; no result is read). They are the counts of the E019 part B driver
(`grace.cli.formal_longmemeval_b.postrun_counts`), by stage:

- D012 Log reading (26), every run that calls a model: a write-side call (the GRACE writer, the
  slot-row extractor, embeddings of a write) that failed all its transport attempts makes the
  run an infrastructure failure;
- D012 Log reading (32), every system run (the engine systems, direct state output, ReacTOD; no
  E017 run exists before that reading): a read-side call (planning, repair, answering, embedding
  at read, a ReacTOD call) that failed all its transport attempts does too. In the harness such
  a call does not stop the read (the planner takes its fallback demand, an answer becomes an
  `invalid` prediction), so without this count the run would complete and be registered. The
  slot rows (`rows`, stage `ingest`) make write-side calls only and stay under reading (26).

An infrastructure failure is not registered and is rerun with the attempt listed
(`--another-attempt`). Invalid outputs are part of the registered procedure. The units the
GRACE writer gave up are information. `postrun --run <run dir>` writes the counts of an existing
run (for example one whose process ended before they were written).

A direct state output run records the serving condition the config requires (`serving` of the
system: prefix caching, cached prompt tokens reported; `scripts/serve-model.sh` starts every
server with both) in `resolved-config.yaml` (`model.serving`), as `grace.cli.pilot` does for
E001; its post-run counts also give the cached input tokens the server reported, and a run in
which the server reported none is flagged (the cost record would then be incomplete; the
answers do not depend on it).

`--smoke-root DIR` is the dry run of the same code path on development data: the split is the
config's `smoke_split`, the run is written under `DIR`, which must lie outside the run
directories of every node (under the runs root only `runs/scratch/` is accepted), and a file
`SMOKE.txt`, written when the run directory is created, says so. An engine system takes its
dialogues from `--history` and its budget from `--budget` (any registered level); ReacTOD and
the slot rows take a seeded sample (`--sample N`, `--sample-seed`). With `--fake-backend` the
model stages run on the fake backend (no server, no model call; record shapes only). A smoke run
is not a formal run and no result of it is reported. Without `--smoke-root` a split that is not
held-out is refused, and with it a held-out run is.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import shlex
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

from grace.cli import formal_locomo, multiwoz, preregistration
from grace.config.paths import REPO_ROOT, project_root, shared_dir
from grace.eval.datasets.benchmarks import multiwoz_offers as mo
from grace.eval.datasets.benchmarks.base import BenchmarkConfig
from grace.eval.runner.harness import drive, rundir
from grace.eval.runner.harness.drive import ClientSettings

EXPERIMENT = "E017"
BENCHMARK = "multiwoz"
CONFIG = REPO_ROOT / "configs" / "experiments" / "E017" / "multiwoz.yaml"
BOUND_CONFIG = "configs/benchmarks/multiwoz.yaml"      # the only binding of a formal run
SIDECAR = "formal-run.json"
POSTRUN = formal_locomo.POSTRUN                         # formal-postrun.json
SMOKE_FILE = "SMOKE.txt"
SMOKE_NOTE = ("Smoke run of grace.cli.formal_multiwoz on development data (dry run of the E017 "
              "code path). Not a formal run; no result of it is reported.\n")
SCRATCH = "scratch"                                    # the area of the runs root for dry runs
CPU = "none (CPU only)"
MODEL_COMMANDS = ("system", "reactod", "rows")         # they call a model server
KINDS = {"system": "engine", "reactod": "reactod", "rows": "rows", "project": "projection"}
LEVELS = ("256", "512", "1024", "full")                # configs/common/budgets.yaml
CONFIG_KEYS = ("experiment", "seed", "run_worker", "benchmark", "settings", "writer", "budgets",
               "systems", "shards", "workers", "analysis")


class FormalRunError(ValueError):
    """The config, the run root or an upstream run is not one a formal (or smoke) run may use."""


def _yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _run_json(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / "run.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _sidecar(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / SIDECAR
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


# ---------------------------------------------------------------------------------------------
# Config, split, cells


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    config = _yaml(path)
    if not isinstance(config, Mapping):
        raise FormalRunError(f"{path}: not a mapping")
    if missing := [k for k in CONFIG_KEYS if k not in config]:
        raise FormalRunError(f"{path}: missing {missing}")
    if config["experiment"] != EXPERIMENT:
        raise FormalRunError(f"{path}: experiment must be {EXPERIMENT}")
    if config["benchmark"]["config"] != BOUND_CONFIG:
        raise FormalRunError(f"{path}: the binding of {EXPERIMENT} is {BOUND_CONFIG}")
    if sorted(config["settings"]) != ["a", "b"]:
        raise FormalRunError(f"{path}: the model settings are a and b (protocol section 3)")
    for name, spec in config["systems"].items():
        kind = spec.get("kind")
        if kind not in KINDS.values():
            raise FormalRunError(f"{path}: system {name!r} has kind {kind!r}")
        if kind == "engine" and not (REPO_ROOT / spec["engine"]).is_file():
            raise FormalRunError(f"{path}: system {name!r}: no engine config {spec['engine']}")
        if kind == "projection":
            rows = config["systems"].get(spec.get("rows"), {})
            if rows.get("kind") != "rows" or spec.get("policy") not in multiwoz.mw.POLICIES:
                raise FormalRunError(f"{path}: projection {name!r} needs a rows system and one "
                                     f"of the policies {multiwoz.mw.POLICIES}")
    budgets = config["budgets"]
    if budgets is not None and any(str(b) not in LEVELS for b in budgets):
        raise FormalRunError(f"{path}: budgets must be levels of {LEVELS}")
    return dict(config)


def bound() -> dict[str, Any]:
    return _yaml(REPO_ROOT / BOUND_CONFIG)


def split_for(config: Mapping[str, Any], *, smoke: bool) -> str:
    """The split a run reads, and its kind checked against the mode."""
    split = config["benchmark"]["smoke_split" if smoke else "split"]
    kind = (bound()["splits"].get(split) or {}).get("kind")
    if kind != ("development" if smoke else "held-out"):
        raise FormalRunError(f"a {'smoke' if smoke else 'formal'} run of {EXPERIMENT} does not "
                             f"read a split of kind {kind!r}")
    return split


def split_histories(split: str) -> list[str]:
    """The sorted dialogue IDs of a split, from the official list file the binding names (the
    file names only; the loader checks the manifests and counts when the run reads the data)."""
    binding = BenchmarkConfig.from_dict(bound())
    spec = binding.splits[split]
    return mo.split_ids(binding.source_dir(project_root(), binding.version),
                        spec.history_list_file)


def shard_of(histories: Sequence[str], shard: int, shards: int) -> list[str]:
    """Shard k of n (k from 1): the IDs at the positions k-1, k-1+n, ... of the sorted list."""
    if not 1 <= shard <= shards:
        raise FormalRunError(f"shard {shard} is not one of 1..{shards}")
    return sorted(histories)[shard - 1::shards]


def system_spec(config: Mapping[str, Any], system: str, command: str) -> dict[str, Any]:
    spec = config["systems"].get(system)
    if spec is None:
        raise FormalRunError(f"unknown system {system!r}; one of {sorted(config['systems'])}")
    if spec["kind"] != KINDS[command]:
        raise FormalRunError(f"system {system!r} is of kind {spec['kind']!r}; the command "
                             f"{command!r} runs kind {KINDS[command]!r}")
    return dict(spec)


def system_of_kind(config: Mapping[str, Any], kind: str) -> str:
    (name,) = [n for n, s in config["systems"].items() if s["kind"] == kind]
    return name


def budget_for(config: Mapping[str, Any], spec: Mapping[str, Any], budget: str | None, *,
               smoke: bool) -> str:
    """The budget of an engine cell, as a level string. A system with its own budget (direct
    state output: `full`) takes that one; the others take one of the config's budgets, which
    a formal run refuses while they are open (null). A smoke run takes any registered level."""
    if spec.get("budget") is not None:
        fixed = str(spec["budget"])
        if budget is not None and str(budget) != fixed:
            raise FormalRunError(f"this system runs at budget {fixed} only")
        return fixed
    if budget is None:
        raise FormalRunError("--budget is required for this system")
    if str(budget) not in LEVELS:
        raise FormalRunError(f"budget {budget!r} is not a registered level {LEVELS}")
    if not smoke:
        if config["budgets"] is None:
            raise FormalRunError("the budgets of E017 are an open point (config `budgets: "
                                 "null`); a formal run waits for the recorded decision")
        if str(budget) not in [str(b) for b in config["budgets"]]:
            raise FormalRunError(f"budget {budget} is not one of the config's {config['budgets']}")
    return str(budget)


def wanted_cell(args: argparse.Namespace, config: Mapping[str, Any]) -> dict[str, Any]:
    """The cell of a model or projection command, as recorded in `formal-run.json`."""
    if args.command == "system":
        spec = system_spec(config, args.system, "system")
        return {"stage": "system", "system": args.system, "setting": args.setting,
                "budget": budget_for(config, spec, args.budget, smoke=args.smoke_root is not None),
                "shard": f"{args.shard}/{int(config['shards'])}" if args.shard else None}
    if args.command in ("reactod", "rows"):
        name = system_of_kind(config, KINDS[args.command])
        return {"stage": "system" if args.command == "reactod" else "ingest", "system": name,
                "setting": args.setting}
    if args.command == "project":
        system_spec(config, args.system, "project")
        sidecar = _sidecar(args.rows) or {}
        return {"stage": "read", "system": args.system,
                "setting": (sidecar.get("cell") or {}).get("setting")}
    raise ValueError(args.command)


def score_cell(upstream_cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The cell of a score: the scored cell without its shard."""
    first = {k: v for k, v in upstream_cells[0].items() if k not in ("stage", "shard")}
    return {"stage": "score", **first}


def check_open(config: Mapping[str, Any], cell: Mapping[str, Any]) -> None:
    spec = config["systems"].get(cell.get("system"), {})
    if spec.get("open"):
        raise FormalRunError(f"system {cell['system']!r} is an open point of E017 (config "
                             "`open: true`); a formal run waits for the recorded decision")


# ---------------------------------------------------------------------------------------------
# Run root and attempts


def home() -> Path:
    return (shared_dir("runs_root") / EXPERIMENT).resolve()


def run_root(config: Mapping[str, Any], smoke_root: Path | None) -> Path:
    """`runs/E017/artifacts/<run_worker>`, or the smoke root, which must lie outside the run
    directories of every node: under the runs root only `runs/scratch/` is accepted."""
    if smoke_root is not None:
        root = Path(smoke_root).resolve()
        runs = shared_dir("runs_root").resolve()
        if root == runs or (runs in root.parents
                            and root.relative_to(runs).parts[0] != SCRATCH):
            raise FormalRunError(f"a smoke run is not written under {runs} outside its scratch "
                                 f"area {runs / SCRATCH}")
        return root
    return home() / "artifacts" / config["run_worker"]


def _postrun(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / POSTRUN
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


COUNTED_STAGES = ("ingest", "system")                  # the stages of a command calling a model


def postrun_counts(run_dir: Path, stage: str) -> dict[str, Any]:
    """The post-run counts of an E017 run (module docstring), as the E019 part B driver
    (`grace.cli.formal_longmemeval_b.postrun_counts`) takes them: those of D012 reading (26)
    (`formal_locomo.postrun_counts`) and, for a system run, D012 reading (32): a read-side call
    that failed all its transport attempts also makes the run an infrastructure failure. No E017
    run exists before reading (32), so it applies to every system run of this driver. The cached
    input tokens of the run are given as information."""
    counts = formal_locomo.postrun_counts(run_dir)
    counts["reading"] = "D012 (26) and (32)" if stage == "system" else "D012 (26)"
    read = counts["read_side"]["transport_failed_calls"]
    if stage == "system" and read:
        counts["reasons"].append(f"{read} read-side call(s) failed all their transport "
                                 "attempts (D012 reading 32)")
        counts["infrastructure_failure"] = True
    path = Path(run_dir) / "calls.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()] if path.is_file() else []
    counts["cached_input_tokens"] = sum(int(r.get("cached_input_tokens") or 0) for r in rows)
    return counts


def report_postrun(run_dir: Path, stage: str) -> dict[str, Any]:
    """Write `formal-postrun.json` and print the counts and the verdict."""
    counts = postrun_counts(run_dir, stage)
    (Path(run_dir) / POSTRUN).write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    w, r, g = counts["write_side"], counts["read_side"], counts["units_given_up"]
    print(f"write side: {w['calls']} calls, {w['failed_attempts']} failed attempts, "
          f"{w['transport_failed_calls']} calls failed in transport, {w['invalid_outputs']} "
          f"invalid outputs; units given up: "
          + ("no writer state" if g is None else f"{g['given_up']} (information only)"))
    print(f"read side: {r['calls']} calls, {r['failed_attempts']} failed attempts, "
          f"{r['transport_failed_calls']} calls failed in transport, {r['invalid_outputs']} "
          f"invalid outputs; cached input tokens reported: {counts['cached_input_tokens']}")
    print(f"infrastructure failure under {counts['reading']}: "
          + ("yes: " + "; ".join(counts["reasons"]) + " (not registered; rerun with "
             "--another-attempt)" if counts["infrastructure_failure"] else "no"))
    return counts


def check_serving(run_dir: Path, counts: Mapping[str, Any]) -> None:
    """A run that records a serving condition with cached prompt tokens reported, in which the
    server reported none: flagged (the cost record is incomplete; the answers are unaffected)."""
    resolved = _yaml(Path(run_dir) / "resolved-config.yaml") or {}
    serving = (resolved.get("model") or {}).get("serving") or {}
    if serving.get("prompt_tokens_details") and not counts.get("cached_input_tokens"):
        print("warning: the config requires a server that reports cached prompt tokens, and "
              "this run's calls report none; check the server's flags (scripts/serve-model.sh) "
              "before the run is used for cost")


def registered(attempt: Mapping[str, Any]) -> bool:
    """Completed and, for a command that calls a model, not an infrastructure failure by its
    post-run counts (D012 Log readings 26 and 32). A model run without counts is not
    registered."""
    if attempt["status"] != "completed":
        return False
    if attempt["cell"].get("stage") in COUNTED_STAGES:
        return attempt["infrastructure_failure"] is False
    return True


def attempts(root: Path, cell: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The runs of `cell` under the run root, oldest first; the cell of a run is the one its
    `formal-run.json` records."""
    found = []
    where = Path(root) / EXPERIMENT
    for run_dir in sorted(p for p in where.iterdir() if p.is_dir()) if where.is_dir() else []:
        sidecar = _sidecar(run_dir)
        if sidecar is None:
            raise FormalRunError(f"{run_dir}: a run directory of the formal run root without "
                                 f"{SIDECAR}; it cannot be assigned to a cell")
        if sidecar.get("cell") != dict(cell):
            continue
        run = _run_json(run_dir) or {}
        counts = _postrun(run_dir)
        found.append({"run_id": run.get("run_id", run_dir.name),
                      "started_at": run.get("started_at"),
                      "status": run.get("status") or "no records", "failure": run.get("failure"),
                      "cell": dict(cell),
                      "infrastructure_failure": (counts or {}).get("infrastructure_failure")})
    return sorted(found, key=lambda a: (a["run_id"].split("-")[1] if a["run_id"].count("-") == 2
                                        else a["run_id"], a["started_at"] or "", a["run_id"]))


def check_attempts(earlier: list[dict[str, Any]], reason: str | None) -> None:
    for a in earlier:
        infra = (" (infrastructure failure, D012 Log readings 26 and 32)"
                 if a.get("infrastructure_failure") else "")
        print(f"earlier attempt: {a['run_id']} started {a['started_at']} status {a['status']}"
              + (f" ({a['failure']})" if a.get("failure") else "") + infra)
    uncounted = [a for a in earlier if a["cell"].get("stage") in COUNTED_STAGES
                 and a["status"] == "completed" and a.get("infrastructure_failure") is None]
    if uncounted:
        raise FormalRunError(
            f"completed attempts of this cell without {POSTRUN}: "
            + ", ".join(a["run_id"] for a in uncounted) + ". Write their post-run counts "
            "first: python -m grace.cli.formal_multiwoz postrun --run <run dir>")
    if any(registered(a) for a in earlier) and not reason:
        raise FormalRunError("a registered run of this cell exists; the first registered run is "
                             "the one that counts. A further run needs --another-attempt "
                             "\"<reason>\" and is reported as additional")
    if earlier and not reason:
        raise FormalRunError("earlier attempts of this cell exist and none is registered; a "
                             "rerun is allowed only after an infrastructure failure (D012 Log "
                             "readings 26 and 32) or as the integration owner decides: pass "
                             "--another-attempt \"<reason>\"")


# ---------------------------------------------------------------------------------------------
# Upstream checks


def expected_data(split: str) -> set[tuple[str, str, str, str]]:
    binding = bound()
    manifests = {binding["version"]: binding["manifest_sha256"], **binding["extra_manifests"]}
    return {(BENCHMARK, str(v), split, sha) for v, sha in manifests.items()}


def check_upstream(run_dir: Path, stages: tuple[str, ...], *, smoke: bool,
                   root: Path | None = None) -> dict[str, Any]:
    """A run a command builds on. Formal: a completed formal E017 run of one of `stages`, of
    committed code, on the bound held-out data, lying in the run root and the first registered
    run of its cell there. Smoke: a completed run of one of `stages` on a development split.
    Returns its sidecar (formal) or an empty mapping (smoke)."""
    run_dir = Path(run_dir)
    run = _run_json(run_dir)
    if run is None:
        raise FormalRunError(f"{run_dir}: not a run directory")
    kinds = {name: spec["kind"] for name, spec in bound()["splits"].items()}
    data = {(d.get("benchmark"), str(d.get("version")), d.get("split"), d.get("manifest_sha256"))
            for d in run.get("data") or []}
    checks = [(f"stage is {run.get('stage')!r}, not one of {stages}", run.get("stage") in stages),
              ("status is not completed", run.get("status") == "completed")]
    sidecar: dict[str, Any] = {}
    if smoke:
        checks.append((f"data {sorted(data)} is not a development split of {BENCHMARK}",
                       bool(data) and all(b == BENCHMARK and kinds.get(s) == "development"
                                          for b, _, s, _ in data)))
    else:
        if root is None:
            raise ValueError("a formal upstream check needs the run root")
        sidecar = _sidecar(run_dir) or {}
        checks += [
            (f"experiment is not {EXPERIMENT}", run.get("experiment") == EXPERIMENT),
            ("code_dirty is not false", run.get("code_dirty") is False),
            (f"data {sorted(data)} is not the bound held-out data",
             data == expected_data("held-out")),
            ("a smoke run", not (run_dir / SMOKE_FILE).exists()),
            (f"no {SIDECAR}: not a formal run of this entry point", bool(sidecar))]
        inside = run_dir.resolve().parent == (Path(root) / EXPERIMENT).resolve()
        checks.append((f"not a run directory of the run root {Path(root) / EXPERIMENT}", inside))
        if inside and sidecar:
            first = [a["run_id"] for a in attempts(root, sidecar["cell"]) if registered(a)][:1]
            checks.append((f"not the first registered run of its cell, which is {first}: the "
                           "first registered run is the one that counts",
                           first == [run.get("run_id")]))
    problems = [name for name, ok in checks if not ok]
    if problems:
        raise FormalRunError(f"{run_dir}: " + "; ".join(problems))
    return sidecar


def check_score_inputs(runs: Sequence[Path], config: Mapping[str, Any], *, smoke: bool,
                       root: Path) -> dict[str, Any] | None:
    """The runs of one score: one cell (every shard of an engine system exactly once), holding
    every dialogue of the held-out split once. Returns the score cell (formal) or None."""
    sidecars = [check_upstream(r, ("system", "read"), smoke=smoke, root=root) for r in runs]
    histories: list[str] = []
    for r in runs:
        histories += list((_yaml(Path(r) / "resolved-config.yaml") or {}).get("histories") or [])
    if repeated := sorted(h for h, n in Counter(histories).items() if n > 1):
        raise FormalRunError(f"{len(repeated)} dialogues are in more than one run, e.g. "
                             f"{repeated[:3]}")
    if smoke:
        return None
    cells = [s["cell"] for s in sidecars]
    unsharded = [{k: v for k, v in c.items() if k != "shard"} for c in cells]
    if any(c != unsharded[0] for c in unsharded):
        raise FormalRunError(f"the runs are of different cells: {unsharded}")
    shards = sorted(c.get("shard") for c in cells if c.get("shard"))
    if shards:
        n = int(config["shards"])
        if shards != sorted(f"{k}/{n}" for k in range(1, n + 1)):
            raise FormalRunError(f"an engine system is scored on all its {n} shards once; got "
                                 f"{shards}")
    elif len(runs) != 1:
        raise FormalRunError("a run that is not sharded is scored alone")
    split = config["benchmark"]["split"]
    if set(histories) != set(split_histories(split)):
        raise FormalRunError(f"the runs hold {len(set(histories))} dialogues, not the "
                             f"{config['benchmark']['expected']['histories']} of the split")
    return score_cell(cells)


# ---------------------------------------------------------------------------------------------
# Servers


def setting_model(config: Mapping[str, Any], setting: str) -> Path:
    if setting not in config["settings"]:
        raise FormalRunError(f"unknown model setting {setting!r}; one of "
                             f"{sorted(config['settings'])}")
    return REPO_ROOT / config["settings"][setting]["model"]


def client_settings(args: argparse.Namespace, config: Mapping[str, Any]) -> ClientSettings:
    """The client of a system run, as the harness gets it: the run's model, the embedding
    server, the writer endpoint, and for a system with a `serving` entry (direct state output)
    the serving condition recorded in `resolved-config.yaml` (`model.serving`)."""
    spec = system_spec(config, args.system, "system")
    serving = spec.get("serving")
    return ClientSettings(args.base_url, setting_model(config, args.setting), args.embed_url,
                          serving=dict(serving) if serving else None, writer_url=args.writer_url)


def endpoints(args: argparse.Namespace, config: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """(role, base URL, served name) of every server the command will use: the run's model; for
    an engine system also the writer and the embedding server when the engine has them. The
    writer endpoint is the one the harness calls (`ClientSettings.writer_info`, as
    `formal_locomo.endpoints` takes it): the run's server when the writer is the run's model
    (setting a), where a separate `--writer-url` is refused, else `--writer-url`."""
    model = _yaml(setting_model(config, args.setting))
    out = [("run model", args.base_url, model["served_name"])]
    if args.command == "system":
        spec = system_spec(config, args.system, "system")
        engine = drive.load_engine_config(REPO_ROOT / spec["engine"])
        if "writer_model" in engine:
            if engine["writer_model"] != config["writer"]:
                raise FormalRunError(f"{spec['engine']}: writer {engine['writer_model']} is not "
                                     f"{config['writer']}")
            same = (REPO_ROOT / engine["writer_model"]).resolve() == \
                setting_model(config, args.setting).resolve()
            if same and args.writer_url:
                raise FormalRunError(f"in setting {args.setting} the writer {config['writer']} is "
                                     "the run's model and is called at --base-url; omit "
                                     "--writer-url")
            try:
                writer = client_settings(args, config).writer_info(engine)
            except ValueError as error:
                raise FormalRunError(str(error)) from None
            out.append(("writer", writer["base_url"], writer["served_name"]))
        elif args.writer_url:
            raise FormalRunError(f"{spec['engine']} has no writer; omit --writer-url")
        if "embedding" in engine:
            if not args.embed_url:
                raise FormalRunError(f"{spec['engine']} embeds: pass --embed-url")
            out.append(("embedding", args.embed_url, engine["embedding"]["served_name"]))
    return out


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
def as_e017(line: str) -> Iterator[None]:
    """For the duration of one call: `grace.cli.multiwoz` records the experiment E017, and the
    harness records this entry point's command line (it records `sys.argv`)."""
    saved_experiment, saved_argv = multiwoz.EXPERIMENT, sys.argv
    multiwoz.EXPERIMENT, sys.argv = EXPERIMENT, shlex.split(line)
    try:
        yield
    finally:
        multiwoz.EXPERIMENT, sys.argv = saved_experiment, saved_argv


def _last_run(created: list[Path]) -> tuple[Path | None, str | None, str | None]:
    if not created:
        return None, None, None
    run = _run_json(created[-1]) or {}
    return created[-1], run.get("status"), run.get("failure")


def execute(args: argparse.Namespace, config: Mapping[str, Any], root: Path, line: str, *,
            split: str, histories: list[str] | None, budget: str | None,
            created: list[Path]) -> tuple[Path | None, str | None, str | None]:
    """Run the command; its run directory, status and failure."""
    fake = args.fake_backend
    seed = int(config["seed"])
    try:
        if args.command == "system":
            spec = system_spec(config, args.system, "system")
            client = None if fake else client_settings(args, config)
            result = drive.run_system(
                engine_config=REPO_ROOT / spec["engine"], benchmark=BENCHMARK, split=split,
                budget=None if budget == "full" else int(budget), experiment=EXPERIMENT,
                run_root=root, seed=seed, history_ids=histories, client=client, command=line)
            return result.run_dir, result.status, result.failure
        if args.command in ("reactod", "rows"):
            ns = SimpleNamespace(
                split=split, sample=args.sample, sample_seed=args.sample_seed, seed=seed,
                workers=int(config["workers"]), backend="fake" if fake else "client",
                base_url=args.base_url, model_config=setting_model(config, args.setting),
                out=root)
            handler = multiwoz.cmd_reactod if args.command == "reactod" else multiwoz.cmd_rows
            handler(ns, line)
        elif args.command == "project":
            spec = system_spec(config, args.system, "project")
            multiwoz.cmd_project(SimpleNamespace(upstream=str(args.rows), policy=spec["policy"],
                                                 out=root), line)
        else:
            multiwoz.cmd_score(SimpleNamespace(upstream=[str(r) for r in args.run], out=root),
                               line)
    except Exception:
        if not created:
            raise
        print(f"{created[-1]}: the call raised; its record says "
              f"{(_run_json(created[-1]) or {}).get('failure')}")
    return _last_run(created)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.formal_multiwoz",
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
        p.set_defaults(fake_backend=False, history=None, sample=None, sample_seed=28,
                       base_url=None, writer_url=None, embed_url=None, setting=None,
                       budget=None, shard=None, system=None)
        return p

    def model_command(name: str) -> argparse.ArgumentParser:
        p = command(name)
        p.add_argument("--setting", required=True, choices=("a", "b"),
                       help="model setting of protocol section 3")
        p.add_argument("--base-url", default=None, help="server of the setting's model")
        p.add_argument("--fake-backend", action="store_true",
                       help="smoke runs only: the fake backend, no model call")
        return p

    s = model_command("system")
    s.add_argument("--system", required=True)
    s.add_argument("--budget", default=None, help="memory budget: 256, 512, 1024 or full")
    s.add_argument("--shard", type=int, default=None, help="formal: 1..n, n = shards of config")
    s.add_argument("--writer-url", default=None, help="the writer (Qwen3-32B)")
    s.add_argument("--embed-url", default=None, help="the embedding server")
    s.add_argument("--history", action="append", default=None,
                   help="smoke runs only: the development dialogues to read")
    for name in ("reactod", "rows"):
        r = model_command(name)
        r.add_argument("--sample", type=int, default=None,
                       help="smoke runs only: a seeded sample of N development dialogues")
        r.add_argument("--sample-seed", type=int, default=28)
    p = command("project")
    p.add_argument("--system", required=True, help="a projection system of the config")
    p.add_argument("--rows", type=Path, required=True, help="the completed E017 rows run")
    sc = command("score")
    sc.add_argument("--run", type=Path, action="append", required=True,
                    help="a completed run of the cell; repeat for every shard")
    pr = sub.add_parser("postrun", help="write the post-run counts of an existing run")
    pr.add_argument("--run", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "postrun":
        stage = (_run_json(args.run) or {}).get("stage")
        if stage not in COUNTED_STAGES:
            raise FormalRunError(f"{args.run}: not a run that calls a model (stage {stage!r})")
        counts = report_postrun(args.run, stage)
        check_serving(args.run, counts)
        return 1 if counts["infrastructure_failure"] else 0
    line = " ".join(["python", "-m", "grace.cli.formal_multiwoz",
                     *(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))])
    smoke = args.smoke_root is not None
    name = args.command
    compute = args.compute or (None if name in MODEL_COMMANDS else CPU)
    config = load_config(args.config)
    root = run_root(config, args.smoke_root)
    split = split_for(config, smoke=smoke)
    if name in MODEL_COMMANDS and not args.fake_backend and not args.base_url:
        raise FormalRunError("--base-url (the server of the setting's model) is required")
    code = None
    if not smoke:
        code = rundir.code_state()
        if code.dirty:
            raise FormalRunError("the worktree has uncommitted or untracked files; a formal "
                                 "run is made from committed code")
        if Path(args.config).resolve() != CONFIG.resolve():
            raise FormalRunError(f"{args.config}: a formal run reads the committed config "
                                 f"{drive.repo_relative(CONFIG)} only")
        if args.fake_backend or args.history or args.sample is not None:
            raise FormalRunError("--fake-backend, --history and --sample are for smoke runs; a "
                                 "formal run covers the 1,000 test dialogues on the servers")
        if compute is None:
            raise FormalRunError(f"a formal {name} needs --compute, the reservation of "
                                 "runs/compute.yaml it uses")
        if name == "system" and args.shard is None:
            raise FormalRunError(f"a formal system run takes --shard 1..{config['shards']}")
        problems = preregistration.check_repo()
        if problems:
            raise FormalRunError("the preregistration check reports problems: "
                                 + "; ".join(str(p) for p in problems[:5]))
    elif name == "system" and not args.history:
        raise FormalRunError("a smoke system run takes --history (development dialogues)")
    elif name == "system" and args.shard is not None:
        raise FormalRunError("a smoke system run takes --history, not --shard")
    elif name in ("reactod", "rows") and args.sample is None:
        raise FormalRunError(f"a smoke {name} run takes --sample N")

    histories, budget = None, None
    if name == "system":
        spec = system_spec(config, args.system, "system")
        budget = budget_for(config, spec, args.budget, smoke=smoke)
        if smoke:
            histories = list(args.history)
        else:
            ids = split_histories(split)
            if len(ids) != int(config["benchmark"]["expected"]["histories"]):
                raise FormalRunError(f"the split lists {len(ids)} dialogues, not "
                                     f"{config['benchmark']['expected']['histories']}")
            histories = shard_of(ids, args.shard, int(config["shards"]))
    cell = None
    if name == "project":
        check_upstream(args.rows, ("ingest",), smoke=smoke, root=root)
        if not smoke:
            cell = wanted_cell(args, config)
    elif name == "score":
        cell = check_score_inputs(args.run, config, smoke=smoke, root=root)
    elif not smoke:
        cell = wanted_cell(args, config)
    earlier: list[dict[str, Any]] = []
    if not smoke:
        check_open(config, cell)
        earlier = attempts(root, cell)
        check_attempts(earlier, args.another_attempt)
    servers = []
    if name in MODEL_COMMANDS and not args.fake_backend:
        try:
            servers = formal_locomo.check_servers(endpoints(args, config))
        except formal_locomo.FormalRunError as error:
            raise FormalRunError(str(error)) from None
    sidecar = None
    if not smoke:
        sidecar = {"experiment": EXPERIMENT, "command": line, "cell": cell, "compute": compute,
                   "code_sha": code.sha,
                   "config": {"path": drive.repo_relative(args.config),
                              "sha256": _sha256(args.config)},
                   "histories": len(histories) if histories is not None else None,
                   "servers": servers, "earlier_attempts": earlier,
                   "another_attempt_reason": args.another_attempt}
    with marked_run_dirs(smoke, sidecar) as created, as_e017(line):
        run_dir, status, failure = execute(args, config, root, line, split=split,
                                           histories=histories, budget=budget, created=created)
    infrastructure = False
    if name in MODEL_COMMANDS and run_dir is not None:
        stage = (_run_json(run_dir) or {}).get("stage") or ("ingest" if name == "rows"
                                                            else "system")
        counts = report_postrun(run_dir, stage)
        check_serving(run_dir, counts)
        infrastructure = counts["infrastructure_failure"]
    print(f"{run_dir}: {status}" + (f" ({failure})" if failure else "")
          + (" (infrastructure failure: not registered)" if infrastructure else "")
          + (" (smoke run, not a formal run)" if smoke else ""))
    return 0 if status == "completed" and not infrastructure else 1


if __name__ == "__main__":
    raise SystemExit(main())
