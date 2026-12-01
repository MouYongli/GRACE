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
  `budget_tokens`, `model.model_config` (the answering model), `write_side` (the write side
  the run reads from or writes), and the writer model of an engine with a writer: a `system`
  run records `model.writer.model_config`, a `read` run `write_side.writer_model`.
  `engine_settings`, `seed`, `model.decoding`, `model.thinking` and `answer_max_tokens` are
  recorded in the output and not compared with anything registered. A `read` run also
  records `upstream_ingest` (`run_id`, `engine_config`, optionally `manifest_sha256`), which
  must name the ingest run directly upstream of it.
- `resolved-config.yaml` of an `ingest` run: `engine_config`, `engine`, `write_side`, and the
  snapshot manifest `snapshot/manifest.json` when the read run records its SHA-256, and the
  writer model under `model.writer.model_config` (harness ingest) or, without a `model` block
  (replay of stored change sets), under `write_side.writer_model`. An ingest run must be the
  write side of the run that reads from it (same `engine_config`, same `write_side`), and
  every `read` run names at least one ingest run.
- `resolved-config.yaml` of a `judge` run: `judge_config`, `judge_config_sha256`,
  `model_config`, `prompt_sha256`.
- `resolved-config.yaml` of a replay probe run (H2a, H2b): `arms_config`, `arms`, `schedule`,
  `views.state_speaker`; of a natural-staleness probe run (H2c): `strategies`,
  `views.state_speaker`, `views.base_config`, `views.instantiation_threshold`.

Disclosed limit: nothing ties a run directory to the runs root of the project. The paths are
those the caller gives and those the `upstream` entries of the runs name (resolved and
recorded); what is verified is what the files at these paths record.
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
NOT_COMPARED_NOTE = "not compared (no frozen counterpart)"
# The strategies of the natural-staleness probe, as its tagged code hard-codes them
# (`STRATEGIES` of `src/grace/eval/runner/probes/natural_staleness.py`:
#     "used_claims": ("used_claims", {"watch_mentions": False}),
#     "used_claims_patterns": ("used_claims_patterns",
#                              {"watch_mentions": False, "local_filters": True}),
#     "claim_pattern_filters": ("claim_pattern_push", {"local_filters": True}),
#     "predicate_level": ("predicate_level", {}),
#     "filter": ("claim_pattern_push", {"local_filters": False}),
# ) and as `grace.cli.staleness` writes them into the resolved config of a probe run
# (`"strategies": {k: {"strategy": s, **o} for k, (s, o) in ns.STRATEGIES.items()}`).
NATURAL_STRATEGIES = {
    "used_claims": {"strategy": "used_claims", "watch_mentions": False},
    "used_claims_patterns": {"strategy": "used_claims_patterns", "watch_mentions": False,
                             "local_filters": True},
    "claim_pattern_filters": {"strategy": "claim_pattern_push", "local_filters": True},
    "predicate_level": {"strategy": "predicate_level"},
    "filter": {"strategy": "claim_pattern_push", "local_filters": False},
}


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
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise PopulationError(f"{path}: not valid YAML: {error}") from error
    if config is None:
        return {}
    if not isinstance(config, dict):
        raise PopulationError(f"{path}: the resolved config is not a mapping")
    return config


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


def load_run(run_dir: Path, files: Sequence[str], scope: str, benchmark: str,
             stage: str | None = None) -> dict[str, Any]:
    """`run.json` of a run directory and the checksums of the record files that will be read.
    Fails before any record is read unless every data entry of the run names the split of the
    scope (`held-out` or `dev`) and the benchmark of the input, and the run is of the `stage`
    the input takes (`score` or `probe`, as the development runs record it); in registered
    scope also when the run's code was dirty."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    run_dir = Path(run_dir).resolve()
    data = run_json(run_dir)
    problem = _data_problem(data, scope, benchmark)
    if problem:
        raise PopulationError(f"{run_dir}: {problem}")
    if stage is not None and data.get("stage") != stage:
        raise PopulationError(f"{run_dir}: this input takes a {stage!r} run; this run is of "
                              f"stage {data.get('stage')!r}")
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
        elif (recorded is not registered) if isinstance(registered, bool) else (
                recorded != registered):
            (self.mismatch if always else self.fail)(
                f"{name} is {recorded!r}; registered for this input: {registered!r}")


def _block(config: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = config.get(key)
    return value if isinstance(value, dict) else {}


def _writer(check: _Check, node: str, stage: str, config: Mapping[str, Any]) -> None:
    """The writer model of a node whose engine has a writer, where the stage records it.

    A `system` run and an ingest run of the harness call the writer and record its endpoint
    under `model.writer` (`model.writer.model_config`). A `read` run never calls the writer:
    the harness builds its port without the writer's endpoint and records the write side it
    reads from under `write_side` (`write_side.writer_model`). An ingest run that replays
    stored change sets (`grace.cli.replay_views`) has no `model` block and records
    `write_side.writer_model` too."""
    if stage == "read" or (stage == "ingest" and not _block(config, "model")):
        check.equal(f"{node}: write_side.writer_model",
                    _block(config, "write_side").get("writer_model"), WRITER_MODEL)
    else:
        check.equal(f"{node}: model.writer.model_config",
                    _block(_block(config, "model"), "writer").get("model_config"), WRITER_MODEL)


def _engine(check: _Check, node: str, stage: str, config: Mapping[str, Any],
            frozen: Mapping[str, Any] | None, expected: str | None) -> None:
    """The engine a system, read or ingest run records: its config path, its resolved block
    against the frozen engine config (no parameter beyond or different from the registered
    ones), and the writer model of an engine that has a writer."""
    path = config.get("engine_config")
    if expected is not None:
        check.equal(f"{node}: engine_config", path, expected, always=True)
    elif path is None:
        check.fail(f"{node}: engine_config is not recorded")
    block = _block(config, "engine")
    engines = (frozen or {}).get("engines")
    if engines is None:
        check.fail(f"{node}: the engine block is not compared with the frozen engine config "
                   "(no frozen content given)")
        has_writer = bool(block.get("writer_model"))
    elif path not in engines:
        check.fail(f"{node}: {path!r} is not a registered engine config")
        has_writer = False
    else:
        if block != engines[path]:
            keys = sorted(k for k in set(block) | set(engines[path])
                          if block.get(k) != engines[path].get(k))
            check.fail(f"{node}: the resolved engine block differs from the frozen {path} "
                       f"in {keys}")
        has_writer = "writer_model" in engines[path]
    if has_writer:
        check.equal(f"{node}: engine.writer_model", block.get("writer_model"), WRITER_MODEL)
        _writer(check, node, stage, config)


def _write_side(check: _Check, node: str, config: Mapping[str, Any], downstream: str,
                below: Mapping[str, Any]) -> None:
    """An ingest run must be the write side of the run that reads from it: the same engine
    config and the same `write_side` block (the block the harness derives from the engine
    config on both sides: writer, writer model, resident views, dense index, extension and the
    hashes of the write-side files). Both comparisons are made: the write-side block alone
    does not tell two engines apart that differ only on the read side."""
    check.equal(f"{node}: engine_config (the engine of {downstream}, which reads from it)",
                config.get("engine_config"), below.get("engine_config"))
    mine, theirs = config.get("write_side"), below.get("write_side")
    if mine is None or theirs is None:
        check.fail(f"{node}: write_side is not recorded by the run or by {downstream}")
    elif not isinstance(mine, dict) or not isinstance(theirs, dict):
        raise PopulationError(f"{check.where}: {node}: write_side of the run or of "
                              f"{downstream} is not a mapping")
    elif mine != theirs:
        keys = sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))
        check.fail(f"{node}: its write_side differs from the one {downstream} recorded, in "
                   f"{keys}")


def _named_ingest(check: _Check, node: str, path: Path, data: Mapping[str, Any],
                  config: Mapping[str, Any], downstream: str, below: Mapping[str, Any]) -> None:
    """A read run records the ingest run it read from under `upstream_ingest`: its run ID, its
    engine config and the SHA-256 of its snapshot manifest (`snapshot/manifest.json`). They
    must be those of the ingest run verified here."""
    named = below.get("upstream_ingest")
    if not isinstance(named, dict):
        check.fail(f"{node}: {downstream} records no upstream_ingest")
        return
    check.equal(f"{node}: upstream_ingest.run_id of {downstream}", named.get("run_id"),
                data.get("run_id"))
    check.equal(f"{node}: upstream_ingest.engine_config of {downstream}",
                named.get("engine_config"), config.get("engine_config"))
    if named.get("manifest_sha256") is not None:
        snapshot = path / "snapshot" / "manifest.json"
        check.equal(f"{node}: upstream_ingest.manifest_sha256 of {downstream}",
                    named["manifest_sha256"],
                    sha256(snapshot) if snapshot.is_file() else "no snapshot/manifest.json")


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

    For every node: the run directory exists (the path is resolved and recorded), its `run_id`
    is the one its downstream names, the SHA-256 of its `run.json` is the `run_json_sha256` its
    downstream recorded, it is completed, of committed code, on the split of the scope and on
    the benchmark of the input. By stage:

    - `system`, `read`: on every such node the engine config, the memory budget and the
      answering model of `system` (`engine_config`, `budget_tokens`, `model_config`); the
      engine block; the writer model. Without `system` (the upstream of a probe run) the engine
      must be the main configuration.
    - `ingest`: the engine block and the writer model; without `system` the main configuration.
      Behind a system, read or ingest run it must be that run's write side (`_write_side`),
      and every read run must have one.
    - `judge`: the blind-judge config (path, SHA-256, judge model config, prompt hash).

    Returns the nodes, the data manifests named anywhere in the graph and what could not be
    verified; sets `info["provenance"]`."""
    check = _Check(scope, info["path"])
    nodes: list[dict[str, Any]] = []
    manifests = {d.get("manifest_sha256") for d in info["data"]}
    seen: set[str] = set()
    pending = [(info["run_id"], info.get("stage"), {}, u) for u in info["upstream"]]
    if needs_upstream and not pending:
        check.fail("the run names no upstream run")
    stages = set()
    reads: dict[str, bool] = {}          # read run -> an ingest run directly behind it
    while pending:
        downstream, below_stage, below, named = pending.pop(0)
        node = f"upstream {named.get('run_id')} of {downstream}"
        path = Path(named["path"]).resolve() if named.get("path") else None
        if path is None or not (path / "run.json").is_file():
            check.fail(f"{node}: no run directory")
            continue
        recorded = sha256(path / "run.json")
        check.equal(f"{node}: SHA-256 of run.json", recorded, named.get("run_json_sha256"))
        data = run_json(path)
        stage = data.get("stage")
        config = resolved_config(path)
        if stage == "ingest" and below_stage in (*SYSTEM_STAGES, "ingest"):
            _write_side(check, node, config or {}, str(downstream), below)
            if below_stage == "read":
                reads[str(downstream)] = True
                _named_ingest(check, node, path, data, config or {}, str(downstream), below)
        if path.as_posix() in seen:
            continue
        seen.add(path.as_posix())
        check.equal(f"{node}: run_id", data.get("run_id"), named.get("run_id"))
        check.equal(f"{node}: status", data.get("status"), "completed")
        check.equal(f"{node}: code_dirty", data.get("code_dirty"), False)
        problem = _data_problem(data, scope, benchmark)
        if problem:
            check.mismatch(f"{node}: {problem}")
        manifests |= {d.get("manifest_sha256") for d in data["data"]}
        stages.add(stage)
        nodes.append({"run_id": data.get("run_id"), "stage": stage, "path": path.as_posix(),
                      "run_json_sha256": recorded, "code_sha": data.get("code_sha")})
        if stage in SYSTEM_STAGES:
            model = _block(config or {}, "model")
            nodes[-1]["not_compared"] = {
                "engine_settings": (config or {}).get("engine_settings"),
                "seed": (config or {}).get("seed"), "decoding": model.get("decoding"),
                "thinking": model.get("thinking"),
                "answer_max_tokens": (config or {}).get("answer_max_tokens")}
            nodes[-1]["not_compared_note"] = NOT_COMPARED_NOTE
        if stage == "read":
            reads.setdefault(str(data.get("run_id")), False)
        if config is None:
            check.fail(f"{node}: no resolved-config.yaml")
        elif stage in SYSTEM_STAGES:
            if system is not None:
                check.equal(f"{node}: budget_tokens", config.get("budget_tokens"),
                            system["budget_tokens"], always=True)
                check.equal(f"{node}: model.model_config",
                            _block(config, "model").get("model_config"),
                            system["model_config"], always=True)
            _engine(check, node, stage, config, frozen,
                    system["engine_config"] if system else GRACE_ENGINE)
        elif stage == "ingest":
            _engine(check, node, stage, config, frozen, None if system else GRACE_ENGINE)
        elif stage == "judge":
            _judge(check, node, config, frozen)
        else:
            check.fail(f"{node}: stage {stage!r} is not one this analysis knows how to verify")
        pending += [(data.get("run_id"), stage, config or {}, u)
                    for u in data.get("upstream") or []]
    if system is not None and nodes and not stages & set(SYSTEM_STAGES):
        check.fail("no system or read run in the upstream graph")
    for run_id in sorted(r for r, found in reads.items() if not found):
        check.fail(f"read run {run_id} names no ingest run upstream")
    info["provenance"] = {"nodes": nodes, "data_manifests": sorted(m or "none" for m in manifests),
                          "expected_system": dict(system) if system else None,
                          "not_verified": check.not_verified}
    return info["provenance"]


def settings_of_paired_runs(runs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Whether the system and read runs of the paired runs of an analysis record the same
    values for what is recorded and not compared with anything registered (`engine_settings`,
    `seed`, `model.decoding`, `model.thinking`, `answer_max_tokens`). Different engines
    legitimately record different engine settings (or none). Information only: nothing is
    refused."""
    found = [n["not_compared"] for run in runs for n in run["provenance"]["nodes"]
             if n["stage"] in SYSTEM_STAGES]
    keys = ("engine_settings", "seed", "decoding", "thinking", "answer_max_tokens")
    same = {k: all(f.get(k) == found[0].get(k) for f in found) for k in keys}
    return {"identical": all(same.values()), "identical_by_key": same,
            "system_runs": len(found), "note": NOT_COMPARED_NOTE + "; information only"}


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

    The natural-staleness probe never reads `configs/views/staleness.yaml`: its strategies are
    hard-coded in the probe (`NATURAL_STRATEGIES` quotes the source), and its resolved config
    records them under `strategies`. That block is compared; no `arms_config` is required."""
    check = _Check(scope, info["path"])
    config = resolved_config(Path(info["path"]))
    if config is None:
        check.fail("no resolved-config.yaml")
        config = {}
    views = config.get("views") if isinstance(config.get("views"), dict) else {}
    if "state_speaker" not in views:
        check.fail("views.state_speaker is not recorded")
    else:
        check.equal("views.state_speaker", views["state_speaker"], STATE_SPEAKER[kind])
    if kind == "replay":
        check.equal("arms_config", config.get("arms_config"), ARMS_CONFIG)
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
        if config.get("strategies") is None:
            check.fail("strategies is not recorded")
        elif config["strategies"] != NATURAL_STRATEGIES:
            check.fail("the recorded strategies differ from those of the tagged probe code")
        check.equal("views.base_config", views.get("base_config"), VIEWS_CONFIG)
        check.equal("views.instantiation_threshold", views.get("instantiation_threshold"), 1)
    info["provenance"]["not_verified"] += check.not_verified
    return info["provenance"]
