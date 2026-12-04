"""E018 driver (`grace.cli.formal_locomo`): the configs it reads, the cells it runs and what it
refuses. No data file is opened, no model is called and no run is made."""

import argparse
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import formal_locomo as fl
from grace.cli import preregistration, reader_scale, staleness
from grace.config.paths import REPO_ROOT
from grace.eval.analysis.registered import provenance, report
from grace.eval.runner.harness import drive, rundir, stages
from grace.eval.runner.harness.rundir import CodeState

ORIGINAL_CREATE = rundir.create
T037 = "configs/experiments/T037-date-rendering.yaml"
ARMS = "configs/experiments/E018/arms/"
GRACE_ENGINE = "configs/engines/grace.yaml"


def load(path: str) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


class ConfigsAreBuiltFromFrozenFiles(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()
        self.frozen = {f["path"] for f in json.loads(
            (REPO_ROOT / "docs/research/preregistration/manifest.json").read_text())["files"]}

    def test_every_file_the_accuracy_config_names_is_frozen(self):
        named = [self.config["benchmark"]["config"], self.config["judge"]["config"],
                 *(s["engine"] for s in self.config["systems"].values()
                   if not s["engine"].startswith(ARMS)),
                 *(r["model"] for r in self.config["readers"].values())]
        self.assertEqual([p for p in named if p not in self.frozen], [])

    def test_the_channel_ablation_arms_are_grace_with_frozen_components_swapped_in(self):
        """D012 Log (38): each arm is configs/engines/grace.yaml with the retrieval (and for
        `no-graph` the assembly) config replaced by a frozen component config; nothing else."""
        grace = load("configs/engines/grace.yaml")
        swaps = {"grace-no-bm25": {"retrieval": "configs/retrieval/no-bm25.yaml"},
                 "grace-no-dense": {"retrieval": "configs/retrieval/no-dense.yaml"},
                 "grace-no-graph-channel": {"retrieval": "configs/retrieval/no-graph.yaml"},
                 "grace-no-graph": {"retrieval": "configs/retrieval/no-graph.yaml",
                                    "assembly": "configs/assembly/no-state.yaml"}}
        arms = {n: s for n, s in self.config["systems"].items() if s["engine"].startswith(ARMS)}
        self.assertEqual(sorted(arms), sorted(swaps))
        for name, spec in arms.items():
            arm = load(spec["engine"])
            self.assertEqual((spec["stage"], spec["ingest"], spec["budgets"]),
                             ("read", {"of": "grace"}, [1024]), name)
            self.assertEqual({k: v for k, v in arm.items() if k not in ("params",
                                                                         "description")},
                             {k: v for k, v in grace.items() if k not in ("params",
                                                                           "description")})
            changed = {k: v for k, v in arm["params"].items() if grace["params"][k] != v}
            self.assertEqual(changed, swaps[name], name)
            self.assertEqual(set(arm["params"]), set(grace["params"]), name)
            self.assertEqual([p for p in changed.values() if p not in self.frozen], [], name)
            # the harness restores the ingest of `grace` for a read of the arm
            self.assertEqual(stages.incompatibilities(
                stages.write_side(drive.load_engine_config(REPO_ROOT / GRACE_ENGINE)),
                stages.write_side(drive.load_engine_config(REPO_ROOT / spec["engine"]))), [],
                name)

    def test_readers_servers_and_seed_are_those_of_the_development_comparison(self):
        frozen = load(T037)
        for key in ("seed", "readers", "servers"):
            self.assertEqual(self.config[key], frozen[key], key)
        self.assertEqual(sorted(r["model"] for r in self.config["readers"].values()),
                         sorted(provenance.SETTINGS.values()))

    def test_budgets_are_the_frozen_memory_levels(self):
        self.assertEqual(self.config["budgets"], drive.budgets()["answer"]["memory_levels"])
        self.assertIn(provenance.BUDGET_TOKENS, self.config["budgets"])

    def test_worker_counts_are_fixed_in_the_config(self):
        self.assertEqual((self.config["workers"], self.config["judge"]["workers"]), (2, 16))

    def test_the_data_is_the_frozen_held_out_split(self):
        bound = load(fl.BOUND_CONFIG)
        split = bound["splits"][fl.split_for(self.config, smoke=False)]
        self.assertEqual(split["kind"], "held-out")
        self.assertEqual(len(split["histories"]), 8)
        self.assertEqual(self.config["benchmark"]["expected"], {
            k: split["counts"][k] for k in ("histories", "messages", "read_tasks")})
        self.assertEqual(self.config["benchmark"]["expected"]["read_tasks"], report.H1A_READS)
        self.assertEqual(bound["splits"][fl.split_for(self.config, smoke=True)]["kind"],
                         "development")

    def test_the_systems_are_grace_and_the_baselines_of_protocol_section_4(self):
        engines = {s["engine"].removeprefix("configs/engines/").removesuffix(".yaml")
                   for s in self.config["systems"].values() if not s["engine"].startswith(ARMS)}
        self.assertEqual(engines, {
            "grace", "full-history", "full-history-cached", "rrf", "summary-rewrite",
            "summary-reuse", "slot-table", "grace-slots", "grace-append-only", "grace-template",
            "mem0"})
        self.assertEqual(self.config["systems"]["full-history-cached"]["budgets"], ["full"])
        self.assertEqual(self.config["systems"]["full-history"]["budgets"], [])   # D012 (37)

    def test_h1a_systems_read_from_an_ingest_of_their_own_engine_config(self):
        grace, slots = report.ENGINES["H1a"]
        by_engine = {s["engine"]: (name, s) for name, s in self.config["systems"].items()}
        for engine in (grace, slots, report.H1A_STANDALONE):
            name, spec = by_engine[engine]
            self.assertEqual(spec["stage"], "read")
            self.assertIn(provenance.BUDGET_TOKENS, spec["budgets"])
            plan = fl.ingest_plan(self.config, name, "qwen3-32b")
            self.assertEqual((plan["owner"], plan["engine"]), (name, engine))
        # an engine with a writer: one ingest for both settings; without: one per setting
        self.assertEqual(by_engine[grace][1]["ingest"], "shared")
        self.assertEqual(by_engine[slots][1]["ingest"], "shared")
        self.assertEqual(by_engine[report.H1A_STANDALONE][1]["ingest"], "per-reader")

    def test_a_shared_ingest_is_only_for_engines_whose_write_side_calls_the_writer(self):
        for name, spec in self.config["systems"].items():
            engine = load(spec["engine"])
            if spec.get("ingest") == "shared":
                self.assertEqual(engine.get("writer_model"), provenance.WRITER_MODEL, name)
            elif spec.get("ingest") == "per-reader":
                self.assertNotIn("writer_model", engine, name)

    def test_staleness_is_e009_on_the_held_out_split(self):
        mine, frozen = load("configs/experiments/E018/staleness.yaml"), load(fl.STALENESS_CONFIG)
        self.assertIn(fl.STALENESS_CONFIG, self.frozen)
        self.assertEqual(set(mine), set(frozen))
        for key in set(frozen) - {"experiment", "run_worker", "benchmarks", "upstream"}:
            self.assertEqual(mine[key], frozen[key], key)
        self.assertEqual(mine["benchmarks"], {"locomo": {"split": "held-out", "roles": None}})
        self.assertEqual(mine["benchmarks"]["locomo"]["roles"],
                         frozen["benchmarks"]["locomo"]["roles"])
        views = mine["views"]
        self.assertEqual((views["base_config"], views["instantiation_threshold"],
                          views["state_speaker"]),
                         (provenance.VIEWS_CONFIG, 1, provenance.STATE_SPEAKER["natural"]))
        self.assertTrue(mine["measurement"]["full_check"]["locomo"])
        self.assertEqual(fl.load_staleness(smoke=True)["benchmarks"]["locomo"]["split"], "dev")

    def test_a_config_of_another_shape_is_refused(self):
        for change in ({"experiment": "E014"},
                       {"benchmark": {**self.config["benchmark"], "config": "x.yaml"}},
                       {"benchmark": {**self.config["benchmark"],
                                      "expected": {"read_tasks": 1231}}},
                       {"shared_ingest_reader": "nobody"}):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "c.yaml"
                path.write_text(yaml.safe_dump({**self.config, **change}))
                with self.assertRaises(fl.FormalRunError, msg=change):
                    fl.load_accuracy(path)
        for change in ({"budgets": [128]}, {"stage": "probe"}, {"ingest": {"of": "rrf"}},
                       {"stage": "system"}):
            systems = {**self.config["systems"], "grace": {**self.config["systems"]["grace"],
                                                           **change}}
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "c.yaml"
                path.write_text(yaml.safe_dump({**self.config, "systems": systems}))
                with self.assertRaises(fl.FormalRunError, msg=change):
                    fl.load_accuracy(path)


class Cells(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()

    def test_budget(self):
        self.assertEqual(fl.budget_of(self.config, "grace", "1024"), 1024)
        self.assertIsNone(fl.budget_of(self.config, "full-history-cached", "full"))
        # D012 Log (36) (i): the budgeted systems at 1,024 only, the cached full-history row at
        # full; (37): the full-history row without prefix caching is not run
        expected = {"full-history": [], "full-history-cached": ["full"]}
        for name, spec in self.config["systems"].items():
            self.assertEqual(spec["budgets"], expected.get(name, [1024]), name)
        for system, budget in (("full-history", "full"), ("full-history", "1024"),
                               ("full-history-cached", "1024"), ("grace", "2048"), ("grace", "256"),
                               ("mem0", "512"), ("rrf", "full")):
            with self.assertRaises(fl.FormalRunError):
                fl.budget_of(self.config, system, budget)

    def test_ingest_plans(self):
        plan = fl.ingest_plan(self.config, "grace", None)
        self.assertEqual(plan, {"owner": "grace", "engine": "configs/engines/grace.yaml",
                                "mode": "shared", "reader": "qwen3-8b"})
        self.assertEqual(fl.ingest_plan(self.config, "grace", "qwen3-32b"), plan)
        template = fl.ingest_plan(self.config, "grace-template", "qwen3-32b")
        self.assertEqual((template["owner"], template["engine"]),
                         ("grace", "configs/engines/grace.yaml"))
        self.assertEqual(fl.ingest_plan(self.config, "mem0", "qwen3-32b")["reader"], "qwen3-32b")
        for system, reader in (("mem0", None), ("rrf", "qwen3-8b"), ("mem0", "nobody")):
            with self.assertRaises(fl.FormalRunError):
                fl.ingest_plan(self.config, system, reader)

    def test_the_mapping_for_the_development_driver(self):
        for system, reader, budget, upstream, stage in (
                ("grace", "qwen3-32b", 1024, Path("/runs/E018/x"), "read"),
                ("rrf", "qwen3-8b", None, None, "system")):
            mapping = fl.reader_scale_config(self.config, system, reader, budget, "held-out",
                                             upstream, {})
            plan = reader_scale.plan(mapping, "locomo", system)
            self.assertEqual((plan["stage"], plan["budget"], plan["workers"]),
                             (stage, budget, 2))
            self.assertEqual(plan["engine"],
                             REPO_ROOT / self.config["systems"][system]["engine"])
            self.assertEqual(plan["upstream"], upstream and upstream.as_posix())
            client = reader_scale.client_for(mapping, reader)
            frozen = load(T037)
            self.assertEqual(client.base_url, frozen["readers"][reader]["base_url"])
            self.assertEqual(client.model_config, REPO_ROOT / frozen["readers"][reader]["model"])
            self.assertEqual((client.embed_url, client.writer_url),
                             (frozen["servers"]["embed"], frozen["servers"]["writer"]))
            self.assertEqual((mapping["experiment"], mapping["seed"]), ("E018", 0))
            self.assertEqual(mapping["targets"]["locomo"],
                             {"benchmark": "locomo", "split": "held-out"})

    def test_another_server_of_the_same_model_changes_only_the_endpoint(self):
        mapping = fl.reader_scale_config(self.config, "grace", "qwen3-32b", 1024, "held-out",
                                         Path("/x"), {"reader": "http://localhost:9/v1"})
        self.assertEqual(mapping["readers"]["qwen3-32b"], {
            "model": "configs/models/qwen3-32b.yaml", "base_url": "http://localhost:9/v1"})
        self.assertEqual(mapping["servers"], self.config["servers"])

    def test_runs_go_under_runs_e018_and_smoke_runs_never(self):
        root = fl.run_root(self.config, None)
        self.assertEqual(root, fl.home() / "artifacts" / "m01-E018")
        runs = fl.home().parent
        for inside in (runs, fl.home(), fl.home() / "artifacts" / "smoke",
                       runs / "E016" / "artifacts" / "smoke", runs / "T037" / "x"):
            with self.assertRaises(fl.FormalRunError, msg=inside):
                fl.run_root(self.config, inside)
        scratch = runs / fl.SCRATCH / "E018-smoke"
        self.assertEqual(fl.run_root(self.config, scratch), scratch)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fl.run_root(self.config, Path(tmp)), Path(tmp).resolve())

    def test_the_staleness_driver_is_restored(self):
        before = (dict(staleness.EXPERIMENTS), staleness.load_experiment, staleness.run_root)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(RuntimeError), \
                fl.staleness_as_e018({"experiment": "E018"}, Path(tmp)):
            self.assertEqual(staleness.EXPERIMENTS["E018"], staleness.EXPERIMENTS["E009"])
            self.assertEqual(staleness.load_experiment(Path("any")), {"experiment": "E018"})
            self.assertEqual(staleness.run_root({"experiment": "E018"}), Path(tmp))
            raise RuntimeError("inside")
        self.assertEqual(before, (dict(staleness.EXPERIMENTS), staleness.load_experiment,
                                  staleness.run_root))
        self.assertNotIn("E018", staleness.EXPERIMENTS)

    def test_a_cell_is_read_back_from_the_records_of_a_run(self):
        records = {
            "ingest": ({"engine_config": "e.yaml", "model": {"model_config": "m.yaml"}},
                       {"stage": "ingest", "engine_config": "e.yaml", "model_config": "m.yaml"}),
            "read": ({"engine_config": "e.yaml", "model": {"model_config": "m.yaml"},
                      "budget_tokens": 1024},
                     {"stage": "read", "engine_config": "e.yaml", "model_config": "m.yaml",
                      "budget_tokens": 1024}),
            "system": ({"engine_config": "e.yaml", "model": {"label": "fake"},
                        "budget_tokens": None},
                       {"stage": "system", "engine_config": "e.yaml", "model_config": None,
                        "budget_tokens": None}),
            "judge": ({"upstream_run": "r"}, {"stage": "judge", "system_run": "r"}),
            "probe": ({"benchmark": "locomo"}, {"stage": "probe", "benchmark": "locomo",
                                                "measurement": "natural-staleness"}),
        }
        scores = (({"system_run": "r", "metrics": []},
                   {"stage": "score", "metric": "f1", "system_run": "r"}),
                  ({"upstream_run": "r", "scorer": "grace.cli.evidence_score"},
                   {"stage": "score", "metric": "evidence", "system_run": "r"}),
                  ({"system_run": "r", "judge_run": "j", "judge": "blind"},
                   {"stage": "score", "metric": "judge-accuracy", "system_run": "r",
                    "judge_run": "j"}))
        cases = [(stage, *pair) for stage, pair in records.items()]
        cases += [("score", *pair) for pair in scores]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(fl.cell_of(Path(tmp)))
            (Path(tmp) / fl.SIDECAR).write_text(json.dumps({"cell": {"stage": "ingest"}}))
            self.assertEqual(fl.cell_of(Path(tmp)), {"stage": "ingest"})    # sidecar only
            (Path(tmp) / fl.SIDECAR).unlink()
            for index, (stage, resolved, cell) in enumerate(cases):
                run_dir = Path(tmp) / str(index)
                run_dir.mkdir()
                (run_dir / "run.json").write_text(json.dumps({"stage": stage}))
                (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump(resolved))
                self.assertEqual(fl.cell_of(run_dir), cell, stage)


def write_run(parent: Path, name: str, *, stage: str, resolved: dict | None = None,
              formal: bool = True, calls: list[dict] | None = None, shared: bool = False,
              infrastructure: bool | None = False, **changes) -> Path:
    """A run directory `<run root>/E018/<name>`. Each run gets a run root of its own
    (`<parent>/<name>.root`), so that it is the only run of its cell there, unless `shared`:
    then the run root is `parent`. `root_of` gives the run root back. An ingest, read or system
    run gets its post-run counts with the verdict `infrastructure` (none when it is None)."""
    bound = load(fl.BOUND_CONFIG)
    run = {"run_id": name, "experiment": "E018", "stage": stage, "status": "completed",
           "code_dirty": False, "upstream": [],
           "data": [{"benchmark": "locomo", "split": "held-out",
                     "manifest_sha256": bound["manifest_sha256"]}]}
    run.update(changes)
    path = (Path(parent) if shared else Path(parent) / f"{name}.root") / "E018" / name
    path.mkdir(parents=True, exist_ok=True)
    (path / "run.json").write_text(json.dumps(run))
    (path / "resolved-config.yaml").write_text(yaml.safe_dump(resolved or {}))
    if formal:
        (path / fl.SIDECAR).write_text("{}")
    if calls is not None:
        (path / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    if stage in fl.COUNTED_STAGES and infrastructure is not None:
        (path / fl.POSTRUN).write_text(json.dumps({"infrastructure_failure": infrastructure}))
    return path


def root_of(run_dir: Path) -> Path:
    return Path(run_dir).parents[1]


def upstream(run_dir: Path, wanted=("read", "system")) -> dict:
    return fl.check_upstream(run_dir, wanted, smoke=False, root=root_of(run_dir))


DEV = [{"benchmark": "locomo", "split": "dev", "manifest_sha256": "x"}]
WRITER, EMBED, READER = "Qwen/Qwen3-32B@r", "Qwen/Qwen3-Embedding-0.6B@r", "Qwen/Qwen3-8B@r"
CATEGORY = {"extract": "W", "embed": "embedding", "plan": "U", "answer": "A"}


def row(call_type, model, status="ok", attempt=1, history="conv-1", trigger="write", read=None):
    """One ledger row with the fields the counts read (shape of `calls.jsonl`)."""
    return {"history_id": history, "read_id": read, "call_type": call_type, "trigger": trigger,
            "category": CATEGORY[call_type], "model": model, "attempt": attempt,
            "status": status}


ROWS_CLEAN = [row("embed", EMBED), row("extract", WRITER),
              row("extract", WRITER, "invalid_output"),            # an answer, rejected: no rerun
              row("extract", WRITER, "failed"), row("extract", WRITER, "ok", 2)]   # recovered
ROWS_EXHAUSTED = [row("extract", WRITER, "failed", 1), row("embed", EMBED, history="conv-2"),
                  row("extract", WRITER, "failed", 2), row("extract", WRITER, "failed", 3),
                  row("extract", WRITER, "ok", 1)]                 # the next call of the unit


class UpstreamChecks(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()

    def test_a_formal_command_builds_on_a_formal_run_of_e018(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = write_run(tmp, "r", stage="read")
            self.assertEqual(upstream(good)["run_id"], "r")
            for changes in ({"experiment": "T037"}, {"status": "failed"}, {"code_dirty": True},
                            {"stage": "ingest"}, {"data": DEV}, {"data": []}):
                with self.assertRaises(fl.FormalRunError, msg=changes):
                    upstream(write_run(tmp, "bad", **{"stage": "read", **changes}))
            with self.assertRaises(fl.FormalRunError):                 # not made by the driver
                upstream(write_run(tmp, "plain", stage="read", formal=False))
            smoke = write_run(tmp, "smoke", stage="read")
            (smoke / fl.SMOKE_FILE).write_text("smoke")
            with self.assertRaises(fl.FormalRunError):
                upstream(smoke)
            with self.assertRaises(fl.FormalRunError):
                fl.check_upstream(Path(tmp) / "missing", ("read",), smoke=False, root=Path(tmp))

    def test_a_formal_command_builds_on_the_first_completed_run_of_a_cell_in_the_run_root(self):
        cell = {"engine_config": "e.yaml", "model": {"model_config": "m.yaml"}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            failed = write_run(root, "E018-1", stage="ingest", resolved=cell, shared=True,
                               status="failed")
            first = write_run(root, "E018-2", stage="ingest", resolved=cell, shared=True)
            again = write_run(root, "E018-3", stage="ingest", resolved=cell, shared=True)
            other = write_run(root, "E018-4", stage="ingest", shared=True,
                              resolved={**cell, "engine_config": "other.yaml"})
            for run_dir in (first, other):
                fl.check_upstream(run_dir, ("ingest",), smoke=False, root=root)
            with self.assertRaisesRegex(fl.FormalRunError, "not completed"):
                fl.check_upstream(failed, ("ingest",), smoke=False, root=root)
            with self.assertRaisesRegex(fl.FormalRunError, r"first registered run .*E018-2"):
                fl.check_upstream(again, ("ingest",), smoke=False, root=root)
            # a completed formal run somewhere else is not a run of this run root
            elsewhere = write_run(tmp, "E018-2", stage="ingest", resolved=cell)
            with self.assertRaisesRegex(fl.FormalRunError, "not a run directory of the run"):
                fl.check_upstream(elsewhere, ("ingest",), smoke=False, root=root)
            with self.assertRaises(ValueError):
                fl.check_upstream(first, ("ingest",), smoke=False)

    def test_an_infrastructure_failure_is_not_registered_and_not_built_on(self):
        cell = {"engine_config": "e.yaml", "model": {"model_config": "m.yaml"},
                "budget_tokens": 1024}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            failed = write_run(root, "E018-1", stage="read", resolved=cell, shared=True,
                               infrastructure=True)
            second = write_run(root, "E018-2", stage="read", resolved=cell, shared=True)
            with self.assertRaisesRegex(fl.FormalRunError, r"first registered run .*E018-2"):
                fl.check_upstream(failed, ("read",), smoke=False, root=root)
            fl.check_upstream(second, ("read",), smoke=False, root=root)
            found = fl.attempts(root, fl.cell_of(failed))
            self.assertEqual([(a["run_id"], fl.registered(a)) for a in found],
                             [("E018-1", False), ("E018-2", True)])
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    self.assertRaisesRegex(fl.FormalRunError, "registered run of this cell"):
                fl.check_attempts(found[:2], None)
            self.assertIn("infrastructure failure", out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaisesRegex(fl.FormalRunError, "none is registered"):
                fl.check_attempts(found[:1], None)         # the only attempt: a rerun is named
            # a completed run without post-run counts can be neither registered nor repeated
            uncounted = write_run(Path(tmp) / "u", "E018-3", stage="read", resolved=cell,
                                  shared=True, infrastructure=None)
            with self.assertRaisesRegex(fl.FormalRunError, "first registered run"):
                fl.check_upstream(uncounted, ("read",), smoke=False, root=root_of(uncounted))
            with contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaisesRegex(fl.FormalRunError, "postrun --run"):
                fl.check_attempts(fl.attempts(root_of(uncounted), fl.cell_of(uncounted)),
                                  "a reason")
            # score runs have no post-run counts and are registered when completed
            score = write_run(Path(tmp) / "s", "E018-4", stage="score", shared=True,
                              resolved={"system_run": "r"})
            fl.check_upstream(score, ("score",), smoke=False, root=root_of(score))

    def test_a_directory_with_a_sidecar_and_no_records_is_an_attempt(self):
        cell = {"stage": "ingest", "engine_config": "e.yaml", "model_config": "m.yaml"}
        with tempfile.TemporaryDirectory() as tmp:
            crashed = Path(tmp) / "E018" / "E018-1"
            crashed.mkdir(parents=True)
            (crashed / fl.SIDECAR).write_text(json.dumps({"cell": cell}))
            (Path(tmp) / "E018" / "E018-0-empty").mkdir()        # no sidecar: not an attempt
            found = fl.attempts(Path(tmp), cell)
            self.assertEqual(found, [{"run_id": "E018-1", "started_at": None,
                                      "status": fl.NO_RECORDS, "failure": None,
                                      "stage": "ingest", "infrastructure_failure": None}])
            with contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaisesRegex(fl.FormalRunError, "none is registered"):
                fl.check_attempts(found, None)
            with contextlib.redirect_stdout(io.StringIO()):
                fl.check_attempts(found, "the process was killed")

    def test_attempts_of_the_same_second_are_ordered_by_start_and_creation(self):
        cell = {"stage": "ingest", "engine_config": "e.yaml", "model_config": "m.yaml"}
        with tempfile.TemporaryDirectory() as tmp:
            made = []
            for name, started in (("E018-20261202T100000Z-ffff", "2026-12-02T10:00:00Z"),
                                  ("E018-20261202T100000Z-0000", "2026-12-02T10:00:00Z"),
                                  ("E018-20261202T095959Z-9999", None)):
                run_dir = Path(tmp) / "E018" / name
                run_dir.mkdir(parents=True)
                (run_dir / fl.SIDECAR).write_text(json.dumps({"cell": cell}))
                made.append((run_dir, started))
            for i, (run_dir, _) in enumerate(made):     # sidecars written in this order
                os.utime(run_dir / fl.SIDECAR, ns=(10**18 + i, 10**18 + i))
            self.assertEqual([a["run_id"] for a in fl.attempts(Path(tmp), cell)],
                             ["E018-20261202T095959Z-9999", "E018-20261202T100000Z-ffff",
                              "E018-20261202T100000Z-0000"])

    def test_a_smoke_command_never_builds_on_a_held_out_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(fl.FormalRunError):
                fl.check_upstream(write_run(tmp, "r", stage="read"), ("read",), smoke=True)
            dev = write_run(tmp, "d", stage="read", formal=False, experiment="T037", data=DEV)
            self.assertEqual(fl.check_upstream(dev, ("read",), smoke=True)["run_id"], "d")

    def ingest(self, tmp, system: str, reader: str, *, name="i", calls=(), **override) -> Path:
        engine = self.config["systems"][system]["engine"]
        label = f"label-of-{reader}"
        resolved = {"engine_config": engine,
                    "write_side": stages.write_side(drive.load_engine_config(REPO_ROOT / engine)),
                    "model": {"model_config": self.config["readers"][reader]["model"],
                              "label": label}}
        resolved.update(override)
        rows = [{"model": "writer"}, {"model": "embedding"},
                *({"model": label} for _ in calls)]
        return write_run(tmp, name, stage="ingest", resolved=resolved, calls=rows)

    def check(self, path, system, reader):
        fl.check_ingest(path, self.config, system, reader, smoke=False, root=root_of(path))

    def test_a_read_sits_on_an_ingest_of_its_own_engine_config_and_write_side(self):
        with tempfile.TemporaryDirectory() as tmp:
            grace = self.ingest(tmp, "grace", "qwen3-8b")
            for reader in ("qwen3-8b", "qwen3-32b"):               # one ingest, both settings
                self.check(grace, "grace", reader)
            self.check(grace, "grace-template", "qwen3-32b")       # the one named exception
            with self.assertRaisesRegex(fl.FormalRunError, "engine config"):
                self.check(grace, "grace-slots", "qwen3-8b")
            with self.assertRaisesRegex(fl.FormalRunError, "engine config"):
                self.check(self.ingest(tmp, "grace-slots", "qwen3-8b", name="s"), "grace",
                           "qwen3-8b")
            other = self.ingest(tmp, "grace", "qwen3-8b", name="w", write_side={"engine": "x"})
            with self.assertRaisesRegex(fl.FormalRunError, "write_side"):
                self.check(other, "grace", "qwen3-8b")

    def test_a_shared_ingest_made_no_call_on_the_runs_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            called = self.ingest(tmp, "grace", "qwen3-8b", calls=(1, 2))
            self.assertEqual(fl.calls_on_run_model(called), 2)
            with self.assertRaisesRegex(fl.FormalRunError, "2 of its calls"):
                self.check(called, "grace", "qwen3-32b")
            wrong = self.ingest(tmp, "grace", "qwen3-32b", name="m")
            with self.assertRaisesRegex(fl.FormalRunError, "shared ingest is made with"):
                self.check(wrong, "grace", "qwen3-32b")

    def test_an_ingest_that_calls_the_runs_model_serves_one_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            small = self.ingest(tmp, "slot-table", "qwen3-8b", calls=(1,))
            self.check(small, "slot-table", "qwen3-8b")
            with self.assertRaisesRegex(fl.FormalRunError, "calls the run's model"):
                self.check(small, "slot-table", "qwen3-32b")

    def test_the_judge_run_is_the_one_of_the_run_scored(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = write_run(tmp, "r", stage="read")
            entry = {"run_id": "r", "run_json_sha256": rundir.file_sha256(run / "run.json")}
            judged = write_run(tmp, "j", stage="judge", upstream=[entry])
            fl.check_judge_run(judged, run, smoke=False, root=root_of(judged))
            for upstream in ([], [{**entry, "run_id": "other"}],
                             [{**entry, "run_json_sha256": "0"}]):
                other = write_run(tmp, "k", stage="judge", upstream=upstream)
                with self.assertRaises(fl.FormalRunError):
                    fl.check_judge_run(other, run, smoke=False, root=root_of(other))

    def test_the_staleness_probe_takes_the_ingest_of_the_main_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = self.ingest(tmp, "grace", "qwen3-8b")
            fl.check_main_ingest(main, smoke=False, root=root_of(main))
            slots = self.ingest(tmp, "grace-slots", "qwen3-8b", name="s")
            with self.assertRaises(fl.FormalRunError):
                fl.check_main_ingest(slots, smoke=False, root=root_of(slots))
        self.assertEqual(fl.GRACE_ENGINE, provenance.GRACE_ENGINE)


def fake_ingest(status: str = "completed", ledger: list[dict] | None = None):
    """Stands in for `stages.run_ingest`: creates the run directory as the harness does and
    writes the two records the driver reads back (and `calls.jsonl`, if `ledger` is given)."""
    calls = []

    def run_ingest(*, engine_config, experiment, run_root, **kwargs):
        run_dir = rundir.create(run_root, experiment)
        calls.append({"markers": sorted(p.name for p in run_dir.iterdir()),
                      "experiment": experiment, **kwargs})
        (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump({
            "engine_config": drive.repo_relative(engine_config),
            "model": {"model_config": drive.repo_relative(kwargs["client"].model_config)
                      if kwargs.get("client") else None}}))
        failure = None if status == "completed" else "interrupted"
        (run_dir / "run.json").write_text(json.dumps({
            "run_id": run_dir.name, "experiment": experiment, "stage": "ingest", "upstream": [],
            "status": status, "started_at": f"2026-12-02T00:00:0{len(calls)}Z",
            "failure": failure}))
        if ledger is not None:
            (run_dir / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ledger))
        return stages.StageRun(run_dir, run_dir.name, status, failure, 0)

    return run_ingest, calls


def quiet_main(argv):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = fl.main(argv)
    return code, out.getvalue()


class PostRunCounts(unittest.TestCase):
    """D012 reading (26): transport failures of the write side and units given up make a run an
    infrastructure failure; invalid outputs never do."""

    def run_dir(self, tmp, rows, *, failures=None, writer="configs/common/writer.yaml"):
        run_dir = Path(tmp) / "E018" / "E018-20261202T000000Z-abcd"
        run_dir.mkdir(parents=True)
        (run_dir / "run.json").write_text(json.dumps({"run_id": run_dir.name,
                                                      "status": "completed"}))
        (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump(
            {"engine": {"params": {"writer": writer}}} if writer else {"engine": {}}))
        (run_dir / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        for history, record in (failures or {}).items():
            state = run_dir / "snapshot" / history / "writer"
            state.mkdir(parents=True)
            (state / fl.WRITER_STATE).write_text(json.dumps({"failures": record}))
        return run_dir

    def test_invalid_outputs_and_recovered_attempts_are_no_infrastructure_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts = fl.postrun_counts(self.run_dir(tmp, ROWS_CLEAN, failures={"conv-1": {}}))
        write = counts["write_side"]
        self.assertEqual((write["calls"], write["attempts"], write["failed_attempts"],
                          write["transport_failed_calls"], write["invalid_outputs"]),
                         (4, 5, 1, 0, 1))
        self.assertEqual((counts["units_given_up"]["given_up"],
                          counts["units_given_up"]["max_unit_failures"]), (0, 2))
        self.assertEqual((counts["infrastructure_failure"], counts["reasons"]), (False, []))

    def test_a_call_that_fails_every_transport_attempt_is_an_infrastructure_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            counts = fl.postrun_counts(self.run_dir(tmp, ROWS_EXHAUSTED))
            # a call cut off by the end of the ledger counts as failed in transport too
            cut = fl.postrun_counts(self.run_dir(Path(tmp) / "b", [row("embed", EMBED,
                                                                       "failed")]))
        self.assertEqual((counts["write_side"]["calls"],
                          counts["write_side"]["transport_failed_calls"],
                          counts["write_side"]["transport_failed_by_kind"]),
                         (3, 1, {f"extract {WRITER}": 1}))
        self.assertIsNone(counts["units_given_up"])                # no writer state
        self.assertTrue(counts["infrastructure_failure"])
        self.assertEqual(cut["write_side"]["transport_failed_by_kind"], {f"embed {EMBED}": 1})
        self.assertTrue(cut["infrastructure_failure"])

    def test_a_unit_given_up_without_a_transport_failure_is_no_infrastructure_failure(self):
        rows = [row("extract", WRITER, "invalid_output"),
                row("extract", WRITER, "invalid_output", history="conv-1")]
        with tempfile.TemporaryDirectory() as tmp:
            counts = fl.postrun_counts(self.run_dir(
                tmp, rows, failures={"conv-1": {"5": 1, "9": 2}, "conv-2": {}}))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                fl.report_postrun(Path(tmp) / "E018" / "E018-20261202T000000Z-abcd")
        given = counts["units_given_up"]
        self.assertEqual((given["given_up"], given["given_up_with_transport_failure"],
                          given["units_with_failed_calls"]), (1, 0, 2))
        self.assertEqual(given["by_history"]["conv-1"]["given_up"],
                         [{"first_version": 9, "failures": 2, "transport_failed_calls": 0}])
        self.assertEqual(given["max_unit_failures"],
                         load("configs/common/writer.yaml")["max_unit_failures"])
        self.assertEqual(counts["write_side"]["invalid_outputs"], 2)
        self.assertEqual((counts["infrastructure_failure"], counts["reasons"]), (False, []))
        self.assertIn("infrastructure failure under D012 (26): no", out.getvalue())

    def test_transport_failed_calls_are_attributed_to_the_units_given_up(self):
        def exhausted(history, version):
            return [row("extract", WRITER, "failed", a, history=history) | {"version": version}
                    for a in (1, 2, 3)]

        rows = [*exhausted("conv-1", 7),                  # unit 5 (last version 7)
                *exhausted("conv-1", 12), *exhausted("conv-1", 12),     # unit 9, twice
                *exhausted("conv-1", 3),                  # before every unit with failures
                *exhausted("conv-3", 4)]                  # a history without writer state
        with tempfile.TemporaryDirectory() as tmp:
            counts = fl.postrun_counts(self.run_dir(
                tmp, rows, failures={"conv-1": {"5": 1, "9": 2}}))
        given = counts["units_given_up"]
        self.assertEqual(given["by_history"]["conv-1"]["given_up"],
                         [{"first_version": 9, "failures": 2, "transport_failed_calls": 2}])
        self.assertEqual((given["given_up"], given["given_up_with_transport_failure"],
                          given["transport_failed_extract_calls_not_attributed"]), (1, 1, 2))
        self.assertEqual(counts["write_side"]["transport_failed_calls"], 5)
        self.assertTrue(counts["infrastructure_failure"])
        self.assertEqual(counts["reasons"],
                         ["5 write-side call(s) failed all their transport attempts"])

    def test_read_side_calls_are_counted_apart_and_writer_work_at_read_is_write_side(self):
        rows = [row("plan", READER, trigger="read", read="q1"),
                row("answer", READER, "failed", trigger="read", read="q1"),
                row("embed", EMBED, trigger="read", read="q1"),
                row("extract", WRITER, "failed", trigger="read", read="q2"),
                row("extract", WRITER, "failed", 2, trigger="read", read="q2")]
        with tempfile.TemporaryDirectory() as tmp:
            counts = fl.postrun_counts(self.run_dir(tmp, rows, writer=None))
        self.assertEqual((counts["read_side"]["calls"],
                          counts["read_side"]["transport_failed_calls"]), (3, 1))
        self.assertEqual((counts["write_side"]["calls"], counts["write_side"]["at_read"],
                          counts["write_side"]["transport_failed_calls"]), (1, 2, 1))
        self.assertTrue(counts["infrastructure_failure"])

    def test_reading_32_a_read_side_transport_failure_fails_a_read_or_system_run(self):
        rows = [row("plan", READER, trigger="read", read="q1"),
                row("answer", READER, "failed", trigger="read", read="q1"),
                row("answer", READER, "failed", 2, trigger="read", read="q1"),
                row("embed", EMBED, "invalid_output", trigger="read", read="q2")]
        for stage, failure in (("read", True), ("system", True), ("ingest", False)):
            with tempfile.TemporaryDirectory() as tmp:
                run_dir = self.run_dir(tmp, rows, writer=None)
                (run_dir / "run.json").write_text(json.dumps(
                    {"run_id": run_dir.name, "status": "completed", "stage": stage}))
                plain = fl.postrun_counts(run_dir)          # reading (26) only, unchanged
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    counts = fl.report_postrun(run_dir)
                written = json.loads((run_dir / fl.POSTRUN).read_text())
            self.assertFalse(plain["infrastructure_failure"])
            self.assertEqual((counts["infrastructure_failure"], written), (failure, counts),
                             stage)
            self.assertEqual(counts["read_side"]["transport_failed_calls"], 1)
            if failure:
                self.assertEqual(counts["reading"], "D012 (26) and (32)")
                self.assertEqual(counts["reasons"], ["1 read-side call(s) failed all their "
                                                     "transport attempts (D012 reading 32)"])
                self.assertIn("under D012 (26) and (32): yes", out.getvalue())
            else:
                self.assertEqual((counts["reading"], counts["reasons"]), ("D012 (26)", []))

    def test_the_postrun_command_writes_missing_counts_and_never_replaces_them(self):
        new = {"experiment": "E018", "status": "completed", "stage": "read",
               "started_at": "2026-12-04T01:00:00Z"}
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self.run_dir(tmp, [row("answer", READER, "failed", trigger="read",
                                             read="q1")], writer=None)

            def record(**changes):
                (run_dir / "run.json").write_text(json.dumps(
                    {"run_id": run_dir.name, **new, **changes}))

            record()
            with self.assertRaisesRegex(fl.FormalRunError, "not a completed formal E018"):
                quiet_main(["postrun", "--run", str(run_dir)])      # no sidecar
            (run_dir / fl.SIDECAR).write_text("{}")
            for changes in ({"experiment": "E019"}, {"status": "failed"}):
                record(**changes)
                with self.assertRaisesRegex(fl.FormalRunError, "not a completed formal E018"):
                    quiet_main(["postrun", "--run", str(run_dir)])
            record(started_at="2026-12-02T01:53:12Z")               # a part 1a read
            with self.assertRaisesRegex(fl.FormalRunError, "before D012 reading"):
                quiet_main(["postrun", "--run", str(run_dir)])
            self.assertFalse((run_dir / fl.POSTRUN).exists())
            record()
            code, out = quiet_main(["postrun", "--run", str(run_dir)])
            self.assertEqual(code, 1)
            self.assertTrue(json.loads((run_dir / fl.POSTRUN).read_text())
                            ["infrastructure_failure"])
            with self.assertRaisesRegex(fl.FormalRunError, "already"):
                quiet_main(["postrun", "--run", str(run_dir)])
            record(stage="score")
            (run_dir / fl.POSTRUN).unlink()
            with self.assertRaisesRegex(fl.FormalRunError, "not an ingest, read or system"):
                quiet_main(["postrun", "--run", str(run_dir)])

    def test_reading_32_covers_the_runs_started_after_it_only(self):
        rows = [row("answer", READER, "failed", trigger="read", read="q1")]
        for started, failure in (("2026-12-02T01:53:12Z", False), (fl.READING_32_FROM, True),
                                 ("2026-12-04T01:00:00Z", True), (None, True)):
            with tempfile.TemporaryDirectory() as tmp:
                run_dir = self.run_dir(tmp, rows, writer=None)
                (run_dir / "run.json").write_text(json.dumps(
                    {"run_id": run_dir.name, "status": "completed", "stage": "read",
                     "started_at": started}))
                counts = fl.postrun_verdict(run_dir)
            self.assertEqual(counts["infrastructure_failure"], failure, started)
            self.assertEqual(counts["reading"], "D012 (26) and (32)" if failure else "D012 (26)")

    def test_the_counts_are_written_next_to_the_sidecar_and_printed(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self.run_dir(tmp, ROWS_CLEAN)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                fl.report_postrun(run_dir)
            self.assertEqual(json.loads((run_dir / fl.POSTRUN).read_text()),
                             fl.postrun_verdict(run_dir))
        self.assertIn("1 invalid outputs", out.getvalue())
        self.assertIn("units given up: no writer state", out.getvalue())


class Main(unittest.TestCase):
    COMPUTE = ["--compute", "gpu 0, port 8253 (shared)"]

    def test_a_smoke_run_is_marked_at_creation_and_reads_development_data(self):
        run_ingest, calls = fake_ingest()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(stages, "run_ingest", run_ingest):
            code, out = quiet_main(["ingest", "--system", "grace", "--smoke-root", tmp,
                                    "--fake-backend", "--history", "conv-26"])
            (run_dir,) = (Path(tmp) / "E018").iterdir()
            self.assertFalse((run_dir / fl.SIDECAR).exists())
        self.assertEqual(code, 0)
        self.assertIn("smoke run, not a formal run", out)
        (call,) = calls
        self.assertEqual((call["markers"], call["experiment"], call["split"], call["benchmark"]),
                         ([fl.SMOKE_FILE], "E018", "dev", "locomo"))
        self.assertEqual((call["client"], call["backend_factory"], call["history_ids"]),
                         (None, fl.fake_backend, ["conv-26"]))
        self.assertIs(rundir.create, ORIGINAL_CREATE)

    SERVED = {"http://localhost:8252/v1": ["Qwen/Qwen3-8B"],
              "http://localhost:8253/v1": ["Qwen/Qwen3-32B"],
              "http://localhost:8251/v1": ["Qwen/Qwen3-Embedding-0.6B"]}

    def formal(self, tmp, argv, *, dirty=False, status="completed", problems=(), served=None,
               ledger=None):
        run_ingest, calls = fake_ingest(status, ledger)
        served = self.SERVED if served is None else served

        def models(url):
            if url not in served:
                raise OSError("connection refused")
            return served[url]

        with mock.patch.object(stages, "run_ingest", run_ingest), \
                mock.patch.object(fl, "served_models", models), \
                mock.patch.object(fl, "run_root", lambda *a: Path(tmp)), \
                mock.patch.object(preregistration, "check_repo", lambda: list(problems)), \
                mock.patch.object(rundir, "code_state", lambda: CodeState("c" * 40, dirty)):
            code, out = quiet_main(argv)
        return code, out, calls

    def test_a_formal_run_reads_the_held_out_split_and_records_the_sidecar(self):
        argv = ["ingest", "--system", "grace", *self.COMPUTE]
        with tempfile.TemporaryDirectory() as tmp:
            code, _, calls = self.formal(tmp, argv)
            (first,) = (Path(tmp) / "E018").iterdir()
            sidecar = json.loads((first / fl.SIDECAR).read_text())
            self.assertEqual((code, calls[0]["markers"]), (0, [fl.SIDECAR]))
            self.assertEqual((calls[0]["split"], calls[0]["history_ids"], calls[0]["workers"],
                              calls[0]["backend_factory"]), ("held-out", None, 2, None))
            client = calls[0]["client"]
            self.assertEqual((client.base_url, client.writer_url, client.embed_url),
                             ("http://localhost:8252/v1", "http://localhost:8253/v1",
                              "http://localhost:8251/v1"))
            self.assertEqual(sidecar["cell"], {
                "stage": "ingest", "engine_config": "configs/engines/grace.yaml",
                "model_config": "configs/models/qwen3-8b.yaml"})
            self.assertEqual((sidecar["compute"], sidecar["earlier_attempts"],
                              sidecar["another_attempt_reason"], sidecar["code_sha"]),
                             (self.COMPUTE[1], [], None, "c" * 40))
            self.assertIn("formal_locomo ingest --system grace", sidecar["command"])
            self.assertEqual([(s["role"], s["base_url"], s["served_name"])
                              for s in sidecar["servers"]],
                             [("reader", "http://localhost:8252/v1", "Qwen/Qwen3-8B"),
                              ("writer", "http://localhost:8253/v1", "Qwen/Qwen3-32B"),
                              ("embedding", "http://localhost:8251/v1",
                               "Qwen/Qwen3-Embedding-0.6B")])
            with self.assertRaises(fl.FormalRunError):               # a completed run exists
                self.formal(tmp, argv)
            self.assertEqual(len(list((Path(tmp) / "E018").iterdir())), 1)
            code, _, _ = self.formal(tmp, ["ingest", "--system", "grace-slots", *self.COMPUTE])
            self.assertEqual(code, 0)                                # another cell
            code, _, _ = self.formal(tmp, ["ingest", "--system", "slot-table", "--reader",
                                           "qwen3-32b", *self.COMPUTE])
            self.assertEqual(code, 0)
            code, out, _ = self.formal(tmp, [*argv, "--another-attempt", "server fault"])
            self.assertEqual(code, 0)
            self.assertIn(f"earlier attempt: {first.name}", out)
            again = [s for s in (json.loads((d / fl.SIDECAR).read_text())
                                 for d in (Path(tmp) / "E018").iterdir())
                     if s["another_attempt_reason"]]
            self.assertEqual([a["run_id"] for a in again[0]["earlier_attempts"]], [first.name])

    def test_a_failed_attempt_is_not_repeated_without_a_reason(self):
        argv = ["ingest", "--system", "grace", *self.COMPUTE]
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.formal(tmp, argv, status="failed")
            self.assertEqual(code, 1)
            self.assertIn("interrupted", out)
            with self.assertRaises(fl.FormalRunError):
                self.formal(tmp, argv)

    def test_what_a_formal_run_refuses_before_anything_is_created(self):
        base = ["ingest", "--system", "grace"]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(fl.FormalRunError, "uncommitted"):
                self.formal(tmp, [*base, *self.COMPUTE], dirty=True)
            with self.assertRaisesRegex(fl.FormalRunError, "preregistration check"):
                self.formal(tmp, [*base, *self.COMPUTE], problems=["a frozen file differs"])
            outside = Path(tmp).parent / "accuracy-outside-the-repository.yaml"
            for argv, message in (
                    (base, "--compute"),
                    ([*base, *self.COMPUTE, "--config", str(outside)], None),
                    ([*base, *self.COMPUTE, "--fake-backend"], "smoke runs"),
                    ([*base, *self.COMPUTE, "--history", "conv-30"], "smoke runs"),
                    ([*base, *self.COMPUTE, "--reader", "qwen3-32b"], "omit --reader"),
                    (["ingest", "--system", "slot-table", *self.COMPUTE], "give --reader"),
                    (["ingest", "--system", "grace-template", *self.COMPUTE], "no ingest run"),
                    (["ingest", "--system", "rrf", *self.COMPUTE], "no ingest run"),
                    (["run", "--system", "grace", "--reader", "qwen3-8b", "--budget", "1024",
                      *self.COMPUTE], "command `read`"),
                    (["run", "--system", "rrf", "--reader", "qwen3-8b", "--budget", "1024"],
                     "--compute"),
                    (["read", "--system", "grace", "--reader", "qwen3-8b", "--budget", "1024",
                      "--ingest", tmp, *self.COMPUTE], "not a run directory"),
                    (["score", "--run", tmp], "not a run directory"),
                    (["staleness", "--ingest", tmp], "not a run directory"),
                    (["judge", "--run", tmp, "--judge-url", "u", "--gpus", "5"], "--compute")):
                if message is None:                     # a copy of the config, not committed
                    outside.write_text(fl.CONFIGS["accuracy"].read_text())
                    self.addCleanup(outside.unlink)
                    message = "committed in the repository"
                with self.assertRaisesRegex(fl.FormalRunError, message, msg=argv):
                    self.formal(tmp, argv)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_an_ingest_records_and_prints_the_counts_of_reading_26(self):
        argv = ["ingest", "--system", "grace", *self.COMPUTE]
        for ledger, failure in ((ROWS_CLEAN, "no"), (ROWS_EXHAUSTED, "yes")):
            with tempfile.TemporaryDirectory() as tmp:
                code, out, _ = self.formal(tmp, argv, ledger=ledger)
                (run_dir,) = (Path(tmp) / "E018").iterdir()
                counts = json.loads((run_dir / fl.POSTRUN).read_text())
                self.assertEqual(code, 1 if failure == "yes" else 0)
                self.assertEqual(counts["infrastructure_failure"], failure == "yes")
                self.assertIn(f"infrastructure failure under D012 (26): {failure}", out)
                self.assertEqual(sorted(p.name for p in run_dir.iterdir()),
                                 sorted([fl.SIDECAR, fl.POSTRUN, "calls.jsonl", "run.json",
                                         "resolved-config.yaml"]))

    def test_a_read_that_is_an_infrastructure_failure_under_reading_32_exits_with_1(self):
        def fake_read(mapping, benchmark, system, reader, *, out_root, **kwargs):
            run_dir = rundir.create(Path(out_root), "E018")
            (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump({}))
            (run_dir / "run.json").write_text(json.dumps({
                "run_id": run_dir.name, "experiment": "E018", "stage": "read",
                "status": "completed", "started_at": "2026-12-04T01:00:00Z"}))
            (run_dir / "calls.jsonl").write_text(json.dumps(
                row("answer", READER, "failed", trigger="read", read="q1")) + "\n")
            return stages.StageRun(run_dir, run_dir.name, "completed", None, 0)

        argv = ["read", "--system", "mem0", "--reader", "qwen3-8b", "--budget", "1024",
                "--ingest", "unused", *self.COMPUTE]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(reader_scale, "run", fake_read), \
                mock.patch.object(fl, "check_ingest", lambda *a, **k: None):
            code, out, _ = self.formal(tmp, argv)
            (run_dir,) = (Path(tmp) / "E018").iterdir()
            counts = json.loads((run_dir / fl.POSTRUN).read_text())
        self.assertEqual(code, 1)
        self.assertTrue(counts["infrastructure_failure"])
        self.assertIn("infrastructure failure: not registered", out)

    def test_every_server_must_answer_with_the_expected_model_before_a_run_exists(self):
        base = ["ingest", "--system", "grace", *self.COMPUTE]
        second = "http://127.0.0.1:8255/v1"
        with tempfile.TemporaryDirectory() as tmp:
            down = {k: v for k, v in self.SERVED.items() if "8253" not in k}
            with self.assertRaisesRegex(fl.FormalRunError, "writer server .* does not answer"):
                self.formal(tmp, base, served=down)
            wrong = {**self.SERVED, "http://localhost:8253/v1": ["Qwen/Qwen3-8B"]}
            with self.assertRaisesRegex(fl.FormalRunError, "writer server .* serves"):
                self.formal(tmp, base, served=wrong)
            with self.assertRaisesRegex(fl.FormalRunError, "does not answer"):
                self.formal(tmp, [*base, "--writer-url", second])
            self.assertEqual(list(Path(tmp).iterdir()), [])
            code, _, calls = self.formal(tmp, [*base, "--writer-url", second],
                                         served={**down, second: ["Qwen/Qwen3-32B"]})
            self.assertEqual((code, calls[0]["client"].writer_url), (0, second))

    def test_the_endpoints_of_each_command(self):
        config = fl.load_accuracy()

        def roles(argv):
            args = argparse.Namespace(**{"reader": None, "reader_url": None,
                                         "writer_url": None, "embed_url": None, **argv})
            return [(role, url.rsplit(":", 1)[1][:4]) for role, url, _ in
                    fl.endpoints(args, config)]

        self.assertEqual(roles({"command": "ingest", "system": "slot-table",
                                "reader": "qwen3-32b"}), [("reader", "8253")])
        self.assertEqual(roles({"command": "read", "system": "grace", "reader": "qwen3-8b"}),
                         [("reader", "8252"), ("embedding", "8251")])      # no writer in a read
        self.assertEqual(roles({"command": "run", "system": "rrf", "reader": "qwen3-32b"}),
                         [("reader", "8253"), ("embedding", "8251")])
        self.assertEqual(roles({"command": "run", "system": "full-history",
                                "reader": "qwen3-8b"}), [("reader", "8252")])
        judge = argparse.Namespace(command="judge", judge_url="http://127.0.0.1:8254/v1")
        self.assertEqual(fl.endpoints(judge, config), [
            ("judge", "http://127.0.0.1:8254/v1", "deepseek-ai/DeepSeek-V4-Flash-0731")])

    def test_a_smoke_run_is_not_written_under_runs_e018(self):
        with self.assertRaises(fl.FormalRunError):
            quiet_main(["ingest", "--system", "grace", "--fake-backend", "--smoke-root",
                        str(fl.home() / "artifacts" / "smoke")])


class Streaming(unittest.TestCase):
    """Part 2 streaming cells (D012 Log (38)): grace in both settings, rrf in setting (b)."""

    def setUp(self):
        self.config = fl.load_accuracy()

    def args(self, system, reader):
        return argparse.Namespace(command="stream", system=system, reader=reader)

    def test_the_streaming_cells_and_their_cell_key(self):
        spec = self.config["streaming"]
        self.assertEqual(spec["systems"], {"grace": ["qwen3-32b", "qwen3-8b"],
                                           "rrf": ["qwen3-8b"]})
        self.assertEqual((spec["budget"], spec["state_probe"], spec["snapshot"]),
                         (1024, True, True))
        cell = fl.wanted_cell(self.args("rrf", "qwen3-8b"), self.config)
        self.assertEqual(cell, {"stage": "system", "engine_config": "configs/engines/rrf.yaml",
                                "model_config": "configs/models/qwen3-8b.yaml",
                                "budget_tokens": 1024, "schedule": "streaming"})
        for system, reader in (("rrf", "qwen3-32b"), ("mem0", "qwen3-8b")):
            with self.assertRaises(fl.FormalRunError):
                fl.wanted_cell(self.args(system, reader), self.config)

    def test_a_streaming_run_is_not_an_attempt_of_the_end_of_history_cell(self):
        resolved = {"engine_config": "configs/engines/rrf.yaml",
                    "model": {"model_config": "configs/models/qwen3-8b.yaml"},
                    "budget_tokens": 1024}
        with tempfile.TemporaryDirectory() as tmp:
            plain = write_run(tmp, "E018-1", stage="system",
                              resolved={**resolved, "read_tasks": "read_tasks.jsonl"})
            streamed = write_run(tmp, "E018-2", stage="system",
                                 resolved={**resolved,
                                           "read_tasks": "read_tasks.streaming.jsonl"})
            self.assertNotIn("schedule", fl.cell_of(plain))
            self.assertEqual(fl.cell_of(streamed),
                             fl.wanted_cell(self.args("rrf", "qwen3-8b"), self.config))
            self.assertNotEqual(fl.cell_of(plain), fl.cell_of(streamed))

    def test_the_streaming_section_is_checked(self):
        for change in ({"schedule": "read_tasks.jsonl"}, {"budget": 512},
                       {"systems": {"nothing": ["qwen3-8b"]}},
                       {"systems": {"grace": ["gpt"]}}):
            config = {**self.config, "streaming": {**self.config["streaming"], **change}}
            with self.assertRaises(fl.FormalRunError, msg=change):
                fl.check_streaming(config, Path("accuracy.yaml"))
        missing = {k: v for k, v in self.config["streaming"].items() if k != "snapshot"}
        with self.assertRaises(fl.FormalRunError):
            fl.check_streaming({**self.config, "streaming": missing}, Path("accuracy.yaml"))
        no_section = {k: v for k, v in self.config.items() if k != "streaming"}
        with self.assertRaises(fl.FormalRunError):
            fl.streaming_spec(no_section, "grace", "qwen3-8b")

    def test_a_system_run_saves_its_snapshot_only_when_asked(self):
        class Engine:
            version = 3

            def save(self, directory):
                path = Path(directory) / "writer" / "writer.json"
                path.parent.mkdir(parents=True)
                path.write_text("{}")
                return [path]

        with tempfile.TemporaryDirectory() as tmp:
            entry = drive.save_snapshot(Engine(), "conv-1", Path(tmp) / "snapshot")
            self.assertEqual(entry["version"], 3)
            self.assertEqual([f["path"] for f in entry["files"]],
                             ["conv-1/writer/writer.json"])
            with self.assertRaises(ValueError):
                drive.save_snapshot(Engine(), "../x", Path(tmp) / "snapshot")


if __name__ == "__main__":
    unittest.main()
