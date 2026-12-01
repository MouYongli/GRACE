"""E018 driver (`grace.cli.formal_locomo`): the configs it reads, the cells it runs and what it
refuses. No data file is opened, no model is called and no run is made."""

import contextlib
import io
import json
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


def load(path: str) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


class ConfigsAreBuiltFromFrozenFiles(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()
        self.frozen = {f["path"] for f in json.loads(
            (REPO_ROOT / "docs/research/preregistration/manifest.json").read_text())["files"]}

    def test_every_file_the_accuracy_config_names_is_frozen(self):
        named = [self.config["benchmark"]["config"], self.config["judge"]["config"],
                 *(s["engine"] for s in self.config["systems"].values()),
                 *(r["model"] for r in self.config["readers"].values())]
        self.assertEqual([p for p in named if p not in self.frozen], [])

    def test_readers_servers_and_seed_are_those_of_the_development_comparison(self):
        frozen = load(T037)
        for key in ("seed", "readers", "servers"):
            self.assertEqual(self.config[key], frozen[key], key)
        self.assertEqual(self.config["settings"], {"a": "qwen3-32b", "b": "qwen3-8b"})
        for setting, reader in self.config["settings"].items():
            self.assertEqual(self.config["readers"][reader]["model"],
                             provenance.SETTINGS[setting])

    def test_budgets_are_the_frozen_memory_levels(self):
        self.assertEqual(self.config["budgets"], drive.budgets()["answer"]["memory_levels"])
        self.assertEqual(self.config["hypothesis_budget"], provenance.BUDGET_TOKENS)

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
                   for s in self.config["systems"].values()}
        self.assertEqual(engines, {
            "grace", "full-history", "full-history-cached", "rrf", "summary-rewrite",
            "summary-reuse", "slot-table", "grace-slots", "grace-append-only", "grace-template",
            "mem0"})
        for name in ("full-history", "full-history-cached"):
            self.assertEqual(self.config["systems"][name]["budgets"], ["full"])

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
        self.assertIsNone(fl.budget_of(self.config, "full-history", "full"))
        for system, budget in (("full-history", "1024"), ("grace", "2048")):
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
        for inside in (fl.home(), fl.home() / "artifacts" / "smoke"):
            with self.assertRaises(fl.FormalRunError):
                fl.run_root(self.config, inside)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fl.run_root(self.config, Path(tmp)), Path(tmp).resolve())

    def test_the_staleness_driver_is_restored(self):
        before = (dict(staleness.EXPERIMENTS), staleness.load_experiment, staleness.run_root)
        with self.assertRaises(RuntimeError), fl.staleness_as_e018({"experiment": "E018"},
                                                                  Path("/tmp/x")):
            self.assertEqual(staleness.EXPERIMENTS["E018"], staleness.EXPERIMENTS["E009"])
            self.assertEqual(staleness.load_experiment(Path("any")), {"experiment": "E018"})
            self.assertEqual(staleness.run_root({"experiment": "E018"}), Path("/tmp/x"))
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
            for index, (stage, resolved, cell) in enumerate(cases):
                run_dir = Path(tmp) / str(index)
                run_dir.mkdir()
                (run_dir / "run.json").write_text(json.dumps({"stage": stage}))
                (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump(resolved))
                self.assertEqual(fl.cell_of(run_dir), cell, stage)


def write_run(parent: Path, name: str, *, stage: str, resolved: dict | None = None,
              formal: bool = True, calls: list[dict] | None = None, **changes) -> Path:
    bound = load(fl.BOUND_CONFIG)
    run = {"run_id": name, "experiment": "E018", "stage": stage, "status": "completed",
           "code_dirty": False, "upstream": [],
           "data": [{"benchmark": "locomo", "split": "held-out",
                     "manifest_sha256": bound["manifest_sha256"]}]}
    run.update(changes)
    path = Path(parent) / name
    path.mkdir(exist_ok=True)
    (path / "run.json").write_text(json.dumps(run))
    (path / "resolved-config.yaml").write_text(yaml.safe_dump(resolved or {}))
    if formal:
        (path / fl.SIDECAR).write_text("{}")
    if calls is not None:
        (path / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    return path


DEV = [{"benchmark": "locomo", "split": "dev", "manifest_sha256": "x"}]


class UpstreamChecks(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()

    def test_a_formal_command_builds_on_a_formal_run_of_e018(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = write_run(tmp, "r", stage="read")
            self.assertEqual(fl.check_upstream(good, ("read", "system"), smoke=False)["run_id"],
                             "r")
            for changes in ({"experiment": "T037"}, {"status": "failed"}, {"code_dirty": True},
                            {"stage": "ingest"}, {"data": DEV}, {"data": []}):
                with self.assertRaises(fl.FormalRunError, msg=changes):
                    fl.check_upstream(write_run(tmp, "bad", **{"stage": "read", **changes}),
                                      ("read", "system"), smoke=False)
            with self.assertRaises(fl.FormalRunError):                 # not made by the driver
                fl.check_upstream(write_run(tmp, "plain", stage="read", formal=False),
                                  ("read",), smoke=False)
            smoke = write_run(tmp, "smoke", stage="read")
            (smoke / fl.SMOKE_FILE).write_text("smoke")
            with self.assertRaises(fl.FormalRunError):
                fl.check_upstream(smoke, ("read",), smoke=False)
            with self.assertRaises(fl.FormalRunError):
                fl.check_upstream(Path(tmp) / "missing", ("read",), smoke=False)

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
        fl.check_ingest(path, self.config, system, reader, smoke=False)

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
            fl.check_judge_run(write_run(tmp, "j", stage="judge", upstream=[entry]), run,
                               smoke=False)
            for upstream in ([], [{**entry, "run_id": "other"}],
                             [{**entry, "run_json_sha256": "0"}]):
                with self.assertRaises(fl.FormalRunError):
                    fl.check_judge_run(write_run(tmp, "k", stage="judge", upstream=upstream),
                                       run, smoke=False)

    def test_the_staleness_probe_takes_the_ingest_of_the_main_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            fl.check_main_ingest(self.ingest(tmp, "grace", "qwen3-8b"), smoke=False)
            with self.assertRaises(fl.FormalRunError):
                fl.check_main_ingest(self.ingest(tmp, "grace-slots", "qwen3-8b", name="s"),
                                     smoke=False)
        self.assertEqual(fl.GRACE_ENGINE, provenance.GRACE_ENGINE)


def fake_ingest(status: str = "completed"):
    """Stands in for `stages.run_ingest`: creates the run directory as the harness does and
    writes the two records the driver reads back."""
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
        return stages.StageRun(run_dir, run_dir.name, status, failure, 0)

    return run_ingest, calls


def quiet_main(argv):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = fl.main(argv)
    return code, out.getvalue()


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

    def formal(self, tmp, argv, *, dirty=False, status="completed", problems=()):
        run_ingest, calls = fake_ingest(status)
        with mock.patch.object(stages, "run_ingest", run_ingest), \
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

    def test_a_smoke_run_is_not_written_under_runs_e018(self):
        with self.assertRaises(fl.FormalRunError):
            quiet_main(["ingest", "--system", "grace", "--fake-backend", "--smoke-root",
                        str(fl.home() / "artifacts" / "smoke")])


if __name__ == "__main__":
    unittest.main()
