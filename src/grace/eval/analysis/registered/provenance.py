"""What a run directory and the runs upstream of it record, checked against what is registered.

Only files of run directories are read: `run.json` and `resolved-config.yaml` of the run given
and of every run in its upstream graph. The registered values that live in frozen files (engine
configs, the staleness arms, the blind-judge config, the data manifests of the benchmark
configs) are passed in by the caller as `frozen`; without it the comparisons with frozen
content are listed as not verified.

Registered scope: every check below must pass, otherwise `PopulationError`. Development scope:
only the split, the benchmark and a recorded engine, budget or answering model that is not the
one of the input are errors; everything else that cannot be verified is listed under
`not_verified`.

Record shapes (those of the development runs; a formal driver must write the same):

- `run.json`: `run_id`, `stage`, `status`, `code_sha`, `code_dirty`, `data` (a list with
  `benchmark`, `split`, `manifest_sha256` per entry) and `upstream` (a list with `run_id`,
  `path`, `run_json_sha256` per entry).
- `resolved-config.yaml` of a `system` or `read` run: `engine_config` (path of the engine
  config), `engine` (the resolved engine block, equal to the frozen engine config),
  `budget_tokens`, `model.model_config` (the answering model), for an engine with a writer
  `model.writer.model_config`, and `engine_settings` (recorded and not compared with anything
  registered; the same in the paired runs of an analysis).
- `resolved-config.yaml` of an `ingest` run: `engine_config`, `engine`,
  `model.writer.model_config`.
- `resolved-config.yaml` of a `judge` run: `judge_config`, `judge_config_sha256`,
  `model_config`, `prompt_sha256`.
- `resolved-config.yaml` of a replay probe run (H2a, H2b): `arms_config`, `arms`, `schedule`,
  `views.state_speaker`; of a natural-staleness probe run (H2c): `arms_config`,
  `views.state_speaker`, `views.base_config`, `views.instantiation_threshold`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

SCOPES = ("registered", "development")
SPLIT = {"registered": "held-out", "development": "dev"}
SETTINGS = {"a": "configs/models/qwen3-32b.yaml", "b": "configs/models/qwen3-8b.yaml"}
WRITER_MODEL = "configs/models/qwen3-32b.yaml"
GRACE_ENGINE = "configs/engines/grace.yaml"
BUDGET_TOKENS = 1024
ARMS_CONFIG = "configs/views/staleness.yaml"
VIEWS_CONFIG = "configs/views/default.yaml"
JUDGE_CONFIG = "configs/judges/blind.yaml"
PROBE_SCHEDULE = "per_turn"
# Protocol sections 2 and 7: "the entity views bound to the user as state speaker
# (`state_speaker: user`, set by the config of E016 for this resident-view measurement only"
# (H2a, H2b); "instantiation threshold 1 and `state_speaker: null`" (H2c).
STATE_SPEAKER = {"replay": "user", "natural": None}
SYSTEM_STAGES = ("system", "read")
SYSTEM_KEYS = ("engine_config", "budget_tokens", "model_config")
ENGINE_SETTINGS_NOTE = "not compared (no frozen counterpart)"


class PopulationError(ValueError):
    """An input is not the registered population, or not of the scope asked for."""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def run_json(run_dir: Path) -> dict[str, Any]:
    path = Path(run_dir) / "run.json"
    if not path.is_file():
        raise FileNotFoundError(f"{run_dir}: not a run directory (no run.json)")
    return json.loads(path.read_text(encoding="utf-8"))


def resolved_config(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / "resolved-config.yaml"
    if not path.is_file():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _data_problem(data: Mapping[str, Any], scope: str, benchmark: str) -> str | None:
    entries = data.get("data") or []
    if not entries:
        return "run.json names no data"
    for entry in entries:
        if "split" not in entry or "benchmark" not in entry:
            return "a data entry of run.json has no split or no benchmark"
        if entry["split"] != SPLIT[scope]:
            return (f"scope {scope} accepts only the split {SPLIT[scope]!r}; this run names "
                    f"{entry['split']!r}")
        if entry["benchmark"] != benchmark:
            return (f"this input takes a run on {benchmark!r}; this run names "
                    f"{entry['benchmark']!r}")
    return None


def load_run(run_dir: Path, files: Sequence[str], scope: str, benchmark: str) -> dict[str, Any]:
    """`run.json` of a run directory and the checksums of the record files that will be read.
    Fails before any record is read unless every data entry of the run names the split of the
    scope (`held-out` or `dev`) and the benchmark of the input; in registered scope also when
    the run's code was dirty."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    run_dir = Path(run_dir).resolve()
    data = run_json(run_dir)
    problem = _data_problem(data, scope, benchmark)
    if problem:
        raise PopulationError(f"{run_dir}: {problem}")
    if scope == "registered" and data.get("code_dirty") is not False:
        raise PopulationError(f"{run_dir}: code_dirty is {data.get('code_dirty')!r}; a "
                              "registered analysis takes only runs of committed code")
    info = {"path": run_dir.as_posix(), "run_json_sha256": sha256(run_dir / "run.json"),
            **{k: data.get(k) for k in ("run_id", "experiment", "stage", "status", "code_sha",
                                        "code_dirty", "config_path", "config_sha256")},
            "data": [{k: d.get(k) for k in ("benchmark", "version", "split", "manifest_sha256")}
                     for d in data["data"]],
            "upstream": [{k: u.get(k) for k in ("run_id", "path", "run_json_sha256")}
                         for u in data.get("upstream") or []],
            "files": {}}
    if info["status"] == "completed":
        for name in files:
            if not (run_dir / name).is_file():
                raise FileNotFoundError(f"{run_dir}: completed run without {name}")
            info["files"][name] = sha256(run_dir / name)
    return info


class _Check:
    """Collects what could not be verified; in registered scope the first failure is an error.
    `mismatch` is an error in both scopes."""

    def __init__(self, scope: str, where: str) -> None:
        self.strict = scope == "registered"
        self.where = where
        self.not_verified: list[str] = []

    def fail(self, message: str) -> None:
        if self.strict:
            raise PopulationError(f"{self.where}: {message}")
        self.not_verified.append(message)

    def mismatch(self, message: str) -> None:
        raise PopulationError(f"{self.where}: {message}")

    def equal(self, name: str, recorded: Any, registered: Any, *, always: bool = False) -> None:
        """A recorded value must be the registered one; a value that is not recorded cannot be
        verified. `always`: a recorded value that differs is an error in both scopes."""
        if recorded is None and registered is not None:
            self.fail(f"{name} is not recorded (registered: {registered!r})")
        elif recorded != registered:
            (self.mismatch if always else self.fail)(
                f"{name} is {recorded!r}; registered for this input: {registered!r}")


def _writer(config: Mapping[str, Any]) -> Any:
    model = config.get("model")
    writer = model.get("writer") if isinstance(model, dict) else None
    return writer.get("model_config") if isinstance(writer, dict) else None


def _engine(check: _Check, node: str, config: Mapping[str, Any], frozen: Mapping[str, Any] | None,
            expected: str | None) -> None:
    """The engine a system, read or ingest run records: its config path, its resolved block
    against the frozen engine config (no parameter beyond or different from the registered
    ones), and the writer model of an engine that has a writer."""
    path = config.get("engine_config")
    if expected is not None:
        check.equal(f"{node}: engine_config", path, expected, always=True)
    elif path is None:
        check.fail(f"{node}: engine_config is not recorded")
    block = config.get("engine")
    engines = (frozen or {}).get("engines")
    if engines is None:
        check.fail(f"{node}: the engine block is not compared with the frozen engine config "
                   "(no frozen content given)")
        has_writer = _writer(config) is not None or bool((block or {}).get("writer_model"))
    elif path not in engines:
        check.fail(f"{node}: {path!r} is not a registered engine config")
        has_writer = False
    else:
        if block != engines[path]:
            keys = sorted(k for k in set(block or {}) | set(engines[path])
                          if (block or {}).get(k) != engines[path].get(k))
            check.fail(f"{node}: the resolved engine block differs from the frozen {path} "
                       f"in {keys}")
        has_writer = "writer_model" in engines[path]
    if has_writer:
        check.equal(f"{node}: model.writer.model_config", _writer(config), WRITER_MODEL)
        check.equal(f"{node}: engine.writer_model", (block or {}).get("writer_model"),
                    WRITER_MODEL)


def _judge(check: _Check, node: str, config: Mapping[str, Any], frozen: Mapping[str, Any] | None
           ) -> None:
    check.equal(f"{node}: judge_config", config.get("judge_config"), JUDGE_CONFIG)
    judge = (frozen or {}).get("judge")
    if judge is None:
        check.fail(f"{node}: the judge is not compared with the frozen {JUDGE_CONFIG} (no "
                   "frozen content given)")
        return
    check.equal(f"{node}: judge_config_sha256", config.get("judge_config_sha256"),
                judge["sha256"])
    check.equal(f"{node}: model_config", config.get("model_config"),
                judge["content"]["model"]["model_config"])
    check.equal(f"{node}: prompt_sha256", config.get("prompt_sha256"),
                judge["content"]["prompt_sha256"])


def verify_upstream(info: dict[str, Any], scope: str, benchmark: str, *,
                    system: Mapping[str, Any] | None = None,
                    frozen: Mapping[str, Any] | None = None, needs_upstream: bool = True
                    ) -> dict[str, Any]:
    """Walk the whole upstream graph of a run (score -> system or read -> ingest; judge).

    For every node: the run directory exists, its `run_id` is the one its downstream names, the
    SHA-256 of its `run.json` is the `run_json_sha256` its downstream recorded, it is completed,
    of committed code, on the split of the scope and on the benchmark of the input. By stage:

    - `system`, `read`: on every such node the engine config, the memory budget and the
      answering model of `system` (`engine_config`, `budget_tokens`, `model_config`); the
      engine block; the writer model. Without `system` (the upstream of a probe run) the engine
      must be the main configuration.
    - `ingest`: the engine block and the writer model; without `system` the main configuration.
    - `judge`: the blind-judge config (path, SHA-256, judge model config, prompt hash).

    Returns the nodes, the data manifests named anywhere in the graph and what could not be
    verified; sets `info["provenance"]`."""
    check = _Check(scope, info["path"])
    nodes: list[dict[str, Any]] = []
    manifests = {d.get("manifest_sha256") for d in info["data"]}
    seen: set[str] = set()
    pending = [(info["run_id"], u) for u in info["upstream"]]
    if needs_upstream and not pending:
        check.fail("the run names no upstream run")
    stages = set()
    while pending:
        downstream, named = pending.pop(0)
        node = f"upstream {named.get('run_id')} of {downstream}"
        path = Path(named["path"]) if named.get("path") else None
        if path is None or not (path / "run.json").is_file():
            check.fail(f"{node}: no run directory")
            continue
        recorded = sha256(path / "run.json")
        check.equal(f"{node}: SHA-256 of run.json", recorded, named.get("run_json_sha256"))
        if path.as_posix() in seen:
            continue
        seen.add(path.as_posix())
        data = run_json(path)
        check.equal(f"{node}: run_id", data.get("run_id"), named.get("run_id"))
        check.equal(f"{node}: status", data.get("status"), "completed")
        check.equal(f"{node}: code_dirty", data.get("code_dirty"), False)
        problem = _data_problem(data, scope, benchmark)
        if problem:
            check.mismatch(f"{node}: {problem}")
        manifests |= {d.get("manifest_sha256") for d in data["data"]}
        stage = data.get("stage")
        stages.add(stage)
        nodes.append({"run_id": data.get("run_id"), "stage": stage, "path": path.as_posix(),
                      "run_json_sha256": recorded, "code_sha": data.get("code_sha")})
        config = resolved_config(path)
        if stage in SYSTEM_STAGES:
            nodes[-1]["engine_settings"] = (config or {}).get("engine_settings")
            nodes[-1]["engine_settings_note"] = ENGINE_SETTINGS_NOTE
        if config is None:
            check.fail(f"{node}: no resolved-config.yaml")
        elif stage in SYSTEM_STAGES:
            if system is not None:
                model = config.get("model")
                answering = model.get("model_config") if isinstance(model, dict) else None
                check.equal(f"{node}: budget_tokens", config.get("budget_tokens"),
                            system["budget_tokens"], always=True)
                check.equal(f"{node}: model.model_config", answering, system["model_config"],
                            always=True)
            _engine(check, node, config, frozen,
                    system["engine_config"] if system else GRACE_ENGINE)
        elif stage == "ingest":
            _engine(check, node, config, frozen, None if system else GRACE_ENGINE)
        elif stage == "judge":
            _judge(check, node, config, frozen)
        else:
            check.fail(f"{node}: stage {stage!r} is not one this analysis knows how to verify")
        pending += [(data.get("run_id"), u) for u in data.get("upstream") or []]
    if system is not None and nodes and not stages & set(SYSTEM_STAGES):
        check.fail("no system or read run in the upstream graph")
    info["provenance"] = {"nodes": nodes, "data_manifests": sorted(m or "none" for m in manifests),
                          "expected_system": dict(system) if system else None,
                          "not_verified": check.not_verified}
    return info["provenance"]


def verify_engine_settings(runs: Sequence[Mapping[str, Any]], scope: str) -> None:
    """`engine_settings` of the system and read runs (decoding, rendering mode) have no frozen
    counterpart and are not compared with anything registered; they are recorded per node. The
    paired runs of an analysis must record the same ones."""
    found = [[n.get("engine_settings") for n in run["provenance"]["nodes"]
              if n["stage"] in SYSTEM_STAGES] for run in runs]
    flat = [settings for per_run in found for settings in per_run]
    if all(settings == flat[0] for settings in flat):
        return
    problem = ("engine_settings differ between the system runs of the paired runs "
               f"{', '.join(str(r['run_id']) for r in runs)}")
    if scope == "registered":
        raise PopulationError(problem)
    for run in runs:
        run["provenance"]["not_verified"].append(problem)


def verify_manifest(runs: Sequence[Mapping[str, Any]], scope: str, benchmark: str,
                    frozen: Mapping[str, Any] | None) -> None:
    """One data manifest across the runs of an analysis and their upstream graphs, equal to the
    value the benchmark config binds."""
    found = sorted({m for run in runs for m in run["provenance"]["data_manifests"]})
    bound = ((frozen or {}).get("manifests") or {}).get(benchmark)
    problems = []
    if len(found) != 1 or found == ["none"]:
        problems.append(f"the runs name the data manifests {found}; one is expected")
    if bound is None:
        problems.append(f"the benchmark config of {benchmark} binds no data manifest (or none "
                        "was given)")
    elif found != [bound]:
        problems.append(f"the runs name the data manifests {found}; the benchmark config of "
                        f"{benchmark} binds {bound}")
    for problem in problems:
        if scope == "registered":
            raise PopulationError(f"{', '.join(r['run_id'] for r in runs)}: {problem}")
        for run in runs:
            run["provenance"]["not_verified"].append(problem)


def verify_probe(info: dict[str, Any], scope: str, kind: str,
                 frozen: Mapping[str, Any] | None) -> dict[str, Any]:
    """What a probe run records about its own measurement: the staleness arms and the state
    speaker of the views (`kind` "replay": H2a, H2b; "natural": H2c). Adds to
    `info["provenance"]["not_verified"]`; an error in registered scope.

    For the natural-staleness probe only the path `arms_config` is required and the arms block
    is not compared: that probe runs a subset of the arms of `configs/views/staleness.yaml`
    under its own names (the development run E009 records five strategies, one of them named
    `filter`), so equality with the frozen block cannot hold."""
    check = _Check(scope, info["path"])
    config = resolved_config(Path(info["path"]))
    if config is None:
        check.fail("no resolved-config.yaml")
        config = {}
    check.equal("arms_config", config.get("arms_config"), ARMS_CONFIG)
    views = config.get("views") if isinstance(config.get("views"), dict) else {}
    if "state_speaker" not in views:
        check.fail("views.state_speaker is not recorded")
    else:
        check.equal("views.state_speaker", views["state_speaker"], STATE_SPEAKER[kind])
    if kind == "replay":
        check.equal("schedule", config.get("schedule"), PROBE_SCHEDULE)
        arms = (frozen or {}).get("staleness_arms")
        if arms is None:
            check.fail(f"the arms are not compared with the frozen {ARMS_CONFIG} (no frozen "
                       "content given)")
        elif config.get("arms") != arms:
            check.fail(f"the recorded arms differ from the frozen {ARMS_CONFIG}")
        nested = config.get("view_config")
        if isinstance(nested, dict) and nested.get("state_speaker") != STATE_SPEAKER[kind]:
            check.fail(f"view_config.state_speaker is {nested.get('state_speaker')!r}")
    else:
        check.equal("views.base_config", views.get("base_config"), VIEWS_CONFIG)
        check.equal("views.instantiation_threshold", views.get("instantiation_threshold"), 1)
    info["provenance"]["not_verified"] += check.not_verified
    return info["provenance"]
