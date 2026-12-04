"""E017 driver (`grace.cli.formal_multiwoz`): the config it reads, the cells it runs and what it
refuses. No data file is opened, no model is called and no real run is made: the harness stage
and the T028 commands are replaced by stand-ins that create run directories as the real ones do.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

from grace.cli import formal_locomo, multiwoz, preregistration
from grace.cli import formal_multiwoz as fm
from grace.config.paths import REPO_ROOT
from grace.eval.analysis.registered import provenance
from grace.eval.runner.harness import drive, rundir
from grace.eval.runner.harness.rundir import CodeState

CLEAN = CodeState("c" * 40, False)
E011 = "configs/experiments/E011-ablation-b-attribution-guard.yaml"
QWEN8, QWEN32, EMBED = "Qwen/Qwen3-8B", "Qwen/Qwen3-32B", "Qwen/Qwen3-Embedding-0.6B"
URLS = {"http://run/v1": [QWEN8], "http://run32/v1": [QWEN32], "http://writer/v1": [QWEN32],
        "http://embed/v1": [EMBED]}
ENGINE_URLS = ("--base-url", "http://run/v1", "--writer-url", "http://writer/v1",
               "--embed-url", "http://embed/v1")
IDS = [f"D{i:02d}.json" for i in range(6)]          # the "test split" of the driver tests


def load(path: str) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


class ConfigIsBuiltFromFrozenFiles(unittest.TestCase):
    def setUp(self):
        self.config = fm.load_config()
        self.frozen = {f["path"] for f in json.loads(
            (REPO_ROOT / "docs/research/preregistration/manifest.json").read_text())["files"]}

    def test_every_file_the_config_names_is_frozen(self):
        named = [self.config["benchmark"]["config"], self.config["writer"],
                 *(s["model"] for s in self.config["settings"].values()),
                 *(s["engine"] for s in self.config["systems"].values() if "engine" in s)]
        self.assertEqual([p for p in named if p not in self.frozen], [])

    def test_settings_are_those_of_the_protocol(self):
        self.assertEqual({k: v["model"] for k, v in self.config["settings"].items()},
                         provenance.SETTINGS)
        self.assertEqual(self.config["writer"], provenance.WRITER_MODEL)
        self.assertEqual(self.config["seed"], 0)

    def test_the_ablation_b_arms_are_those_of_e011(self):
        e011 = load(E011)["arms"]
        arms = {s["arm"]: s["engine"] for s in self.config["systems"].values() if "arm" in s}
        self.assertEqual(arms, {name: spec["engine"] for name, spec in e011.items()})
        self.assertEqual(self.config["systems"]["grace"]["engine"], provenance.GRACE_ENGINE)

    def test_the_systems_of_the_protocol_row(self):
        systems = self.config["systems"]
        direct = dict(systems["direct-state"])
        serving = direct.pop("serving")
        self.assertEqual(direct, {"kind": "engine", "budget": "full",
                                  "engine": "configs/engines/full-history-cached.yaml"})
        self.assertEqual((serving["prefix_caching"], serving["prompt_tokens_details"]),
                         (True, True))
        launcher = (REPO_ROOT / "scripts/serve-model.sh").read_text(encoding="utf-8")
        self.assertTrue(all(a in launcher for a in serving["chat_args"]))
        self.assertEqual(systems["reactod"]["kind"], "reactod")
        self.assertEqual(systems["overwrite"]["policy"], "overwrite")
        self.assertEqual(systems["never-write"]["policy"], "user-only")

    def test_open_points_are_decided(self):
        # Decided by the user 2026-12-02 (experiment file Log; D012 Log (33)).
        self.assertEqual(self.config["budgets"], [1024])
        self.assertEqual(self.config["analysis"]["bootstrap"], "ratio_bootstrap")
        self.assertEqual(self.config["analysis"]["bootstrap_seed"], 20261129)
        self.assertEqual(self.config["analysis"]["over_marking"], "not-run")
        guard = self.config["systems"]["guard-projection"]
        self.assertTrue(guard["supplement"])
        self.assertNotIn("open", guard)
        self.assertFalse([n for n, s in self.config["systems"].items() if s.get("open")])

    def test_the_data_is_the_frozen_held_out_split(self):
        bound = load(fm.BOUND_CONFIG)
        self.assertEqual(fm.split_for(self.config, smoke=False), "held-out")
        self.assertEqual(fm.split_for(self.config, smoke=True), "dev")
        counts = bound["splits"]["held-out"]["counts"]
        self.assertEqual(self.config["benchmark"]["expected"],
                         {"histories": counts["histories"], "read_tasks": counts["read_tasks"]})
        self.assertEqual(fm.expected_data("held-out"), {
            ("multiwoz", "2.4", "held-out", bound["manifest_sha256"]),
            *(("multiwoz", v, "held-out", sha) for v, sha in bound["extra_manifests"].items())})


class Pieces(unittest.TestCase):
    def setUp(self):
        self.config = fm.load_config()

    def test_shards_partition_the_sorted_ids(self):
        ids = sorted(f"x{i}" for i in range(23))
        parts = [fm.shard_of(list(reversed(ids)), k, 5) for k in range(1, 6)]
        self.assertEqual(sorted(sum(parts, [])), ids)
        self.assertEqual(parts[0], ids[0::5])
        with self.assertRaises(fm.FormalRunError):
            fm.shard_of(ids, 6, 5)

    def test_budgets(self):
        grace, direct = self.config["systems"]["grace"], self.config["systems"]["direct-state"]
        self.assertEqual(fm.budget_for(self.config, direct, None, smoke=False), "full")
        with self.assertRaises(fm.FormalRunError):
            fm.budget_for(self.config, direct, "256", smoke=True)
        self.assertEqual(fm.budget_for(self.config, grace, "512", smoke=True), "512")
        with self.assertRaises(fm.FormalRunError):
            fm.budget_for(self.config, grace, "300", smoke=True)
        self.assertEqual(fm.budget_for(self.config, grace, "1024", smoke=False), "1024")
        for level in ("256", "512", "full"):
            with self.assertRaisesRegex(fm.FormalRunError, "not one of the config"):
                fm.budget_for(self.config, grace, level, smoke=False)
        undecided = {**self.config, "budgets": None}
        with self.assertRaisesRegex(fm.FormalRunError, "open point"):
            fm.budget_for(undecided, grace, "1024", smoke=False)

    def test_a_system_marked_open_is_refused(self):
        fm.check_open(self.config, {"system": "guard-projection"})
        systems = {**self.config["systems"],
                   "guard-projection": {**self.config["systems"]["guard-projection"],
                                        "open": True}}
        with self.assertRaisesRegex(fm.FormalRunError, "open point"):
            fm.check_open({**self.config, "systems": systems}, {"system": "guard-projection"})

    def test_smoke_root_is_outside_every_node(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(fm, "shared_dir", lambda name: Path(tmp)):
            with self.assertRaises(fm.FormalRunError):
                fm.run_root(self.config, Path(tmp) / "E017" / "artifacts" / "x")
            self.assertEqual(fm.run_root(self.config, Path(tmp) / "scratch" / "e017"),
                             (Path(tmp) / "scratch" / "e017").resolve())
            self.assertEqual(fm.run_root(self.config, None),
                             Path(tmp).resolve() / "E017" / "artifacts" / "m01-E017")

    def test_as_e017_is_restored(self):
        before = multiwoz.EXPERIMENT
        with fm.as_e017("python -m grace.cli.formal_multiwoz rows"):
            self.assertEqual(multiwoz.EXPERIMENT, "E017")
        self.assertEqual(multiwoz.EXPERIMENT, before)

    def test_engine_endpoints(self):
        args = SimpleNamespace(command="system", system="grace", setting="b",
                               base_url="http://run/v1", writer_url="http://writer/v1",
                               embed_url="http://embed/v1")
        self.assertEqual(fm.endpoints(args, self.config),
                         [("run model", "http://run/v1", QWEN8),
                          ("writer", "http://writer/v1", QWEN32),
                          ("embedding", "http://embed/v1", EMBED)])
        args.system, args.writer_url = "slots-guard-bi", None
        with self.assertRaisesRegex(fm.FormalRunError, "writer-url"):
            fm.endpoints(args, self.config)
        # Setting (a): the writer is the run's model and is called at --base-url.
        args.setting = "a"
        self.assertEqual(fm.endpoints(args, self.config),
                         [("run model", "http://run/v1", QWEN32),
                          ("writer", "http://run/v1", QWEN32),
                          ("embedding", "http://embed/v1", EMBED)])
        args.writer_url = "http://writer/v1"
        with self.assertRaisesRegex(fm.FormalRunError, "omit --writer-url"):
            fm.endpoints(args, self.config)
        args.system = "direct-state"
        with self.assertRaisesRegex(fm.FormalRunError, "has no writer"):
            fm.endpoints(args, self.config)
        args.writer_url = None
        self.assertEqual(fm.endpoints(args, self.config), [("run model", "http://run/v1", QWEN32)])

    def test_direct_state_records_its_serving_condition(self):
        args = SimpleNamespace(command="system", system="direct-state", setting="b",
                               base_url="http://run/v1", writer_url=None, embed_url=None)
        info = fm.client_settings(args, self.config).model_info()
        self.assertEqual(info["serving"], self.config["systems"]["direct-state"]["serving"])
        args.system, args.writer_url = "grace", "http://writer/v1"
        self.assertNotIn("serving", fm.client_settings(args, self.config).model_info())


class PostRunCounts(unittest.TestCase):
    """D012 readings (26) and (32), as the E019 part B driver counts them."""

    @staticmethod
    def run_dir(tmp, rows, serving=None) -> Path:
        run_dir = Path(tmp) / "E017" / "E017-20261203T000000Z-abcd"
        run_dir.mkdir(parents=True)
        (run_dir / "run.json").write_text(json.dumps({"run_id": run_dir.name,
                                                      "status": "completed"}))
        model = {"serving": serving} if serving else {}
        (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump({"engine": {},
                                                                      "model": model}))
        (run_dir / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        return run_dir

    @staticmethod
    def row(call_type, status, attempt=1, cached=0):
        return {"history_id": "h", "read_id": "q", "call_type": call_type, "trigger": "read",
                "category": {"answer": "A", "plan": "U", "reactod": "A"}[call_type],
                "model": "m", "attempt": attempt, "status": status,
                "cached_input_tokens": cached}

    def test_an_exhausted_read_side_call_fails_a_system_run_only(self):
        failed = [self.row("answer", "failed", a) for a in (1, 2, 3)]
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self.run_dir(tmp, failed)
            counts = fm.postrun_counts(run_dir, "system")
            self.assertTrue(counts["infrastructure_failure"])
            self.assertIn("reading 32", counts["reasons"][-1])
            self.assertEqual(counts["reading"], "D012 (26) and (32)")
            ingest = fm.postrun_counts(run_dir, "ingest")
            self.assertFalse(ingest["infrastructure_failure"])
            self.assertEqual(ingest["reading"], "D012 (26)")

    def test_invalid_outputs_and_retried_calls_are_no_failure(self):
        rows = [self.row("plan", "invalid_output"), self.row("answer", "failed", 1),
                self.row("answer", "ok", 2, cached=512)]
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self.run_dir(tmp, rows)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                counts = fm.report_postrun(run_dir, "system")
            self.assertFalse(counts["infrastructure_failure"])
            self.assertEqual(counts["cached_input_tokens"], 512)
            self.assertIn("(26) and (32): no", out.getvalue())
            self.assertEqual(json.loads((run_dir / fm.POSTRUN).read_text()), counts)

    def test_a_server_without_cached_token_reports_is_flagged(self):
        serving = {"prefix_caching": True, "prompt_tokens_details": True}
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self.run_dir(tmp, [self.row("answer", "ok")], serving)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                fm.check_serving(run_dir, fm.postrun_counts(run_dir, "system"))
            self.assertIn("report none", out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()) as out:
                fm.check_serving(run_dir, {"cached_input_tokens": 10})
            self.assertEqual(out.getvalue(), "")

    def test_a_completed_attempt_without_counts_is_refused(self):
        attempt = {"run_id": "E017-1", "started_at": None, "status": "completed",
                   "failure": None, "cell": {"stage": "system"}, "infrastructure_failure": None}
        with contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(fm.FormalRunError, "postrun --run"):
            fm.check_attempts([attempt], "server fault")
        with contextlib.redirect_stdout(io.StringIO()):
            fm.check_attempts([{**attempt, "infrastructure_failure": True}], "server fault")
            fm.check_attempts([{**attempt, "cell": {"stage": "read"}}], "again")


class Driver(unittest.TestCase):
    """`main` with the harness stage and the T028 commands replaced by stand-ins."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.runs = self.tmp / "runs"
        self.calls: list[tuple[str, object]] = []
        self.status = "completed"
        self.write_failed = 0               # write-side calls that failed every attempt
        self.read_failed = 0                # read-side calls that failed every attempt
        config = load("configs/experiments/E017/multiwoz.yaml")
        config.update(budgets=[256], shards=2)
        config["benchmark"]["expected"]["histories"] = len(IDS)
        self.config_path = self.tmp / "e017.yaml"
        self.config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
        counter = iter(range(1, 1000))
        patches = [
            mock.patch.object(fm, "shared_dir", lambda name: self.runs),
            mock.patch.object(fm, "CONFIG", self.config_path),
            mock.patch.object(fm, "split_histories", lambda split: list(IDS)),
            mock.patch.object(rundir, "new_run_id",
                              lambda experiment: f"{experiment}-20261202T0000{next(counter):02d}Z-"
                                                 "abcd"),
            mock.patch.object(rundir, "code_state", return_value=CLEAN),
            mock.patch.object(preregistration, "check_repo", return_value=[]),
            mock.patch.object(formal_locomo, "served_models", lambda url, timeout=10.0: URLS[url]),
            mock.patch.object(drive, "run_system", self.fake_system),
            mock.patch.object(multiwoz, "cmd_reactod", self.fake_t028("reactod", "system")),
            mock.patch.object(multiwoz, "cmd_rows", self.fake_t028("rows", "ingest")),
            mock.patch.object(multiwoz, "cmd_project", self.fake_t028("project", "read")),
            mock.patch.object(multiwoz, "cmd_score", self.fake_t028("score", "score")),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def write_run(self, run_dir: Path, stage: str, split: str, histories, *, experiment="E017"):
        bound = load(fm.BOUND_CONFIG)
        manifests = {"2.4": bound["manifest_sha256"], **bound["extra_manifests"]}
        (run_dir / "run.json").write_text(json.dumps({
            "run_id": run_dir.name, "experiment": experiment, "stage": stage,
            "status": self.status, "code_dirty": False, "started_at": run_dir.name,
            "failure": None if self.status == "completed" else "server lost",
            "data": [{"benchmark": "multiwoz", "version": v, "split": split,
                      "manifest_sha256": sha} for v, sha in manifests.items()]}),
            encoding="utf-8")
        (run_dir / "resolved-config.yaml").write_text(
            yaml.safe_dump({"histories": list(histories), "split": split}), encoding="utf-8")
        rows = [{"category": "W", "call_type": "extract", "status": "ok", "attempt": 1,
                 "model": "w"}]
        for i in range(self.write_failed):
            rows += [{"category": "W", "call_type": "extract", "status": "failed", "attempt": a,
                      "model": "w", "history_id": f"h{i}"} for a in (1, 2, 3)]
        for i in range(self.read_failed if stage == "system" else 0):
            rows += [{"category": "A", "call_type": "answer", "status": "failed", "attempt": a,
                      "trigger": "read", "model": "r", "history_id": f"h{i}", "read_id": "q"}
                     for a in (1, 2, 3)]
        (run_dir / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows),
                                             encoding="utf-8")

    def fake_system(self, **kwargs):
        self.calls.append(("system", kwargs))
        run_dir = rundir.create(kwargs["run_root"], kwargs["experiment"])
        self.write_run(run_dir, "system", kwargs["split"], kwargs["history_ids"])
        return SimpleNamespace(run_dir=run_dir, run_id=run_dir.name, status=self.status,
                               failure=None)

    def fake_t028(self, name: str, stage: str):
        def handler(ns, command):
            self.calls.append((name, ns, multiwoz.EXPERIMENT))
            run_dir = rundir.create(ns.out, multiwoz.EXPERIMENT)
            split = getattr(ns, "split", "held-out")
            self.write_run(run_dir, stage, split, IDS)
            return 0
        return handler

    def main(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fm.main([argv[0], "--config", str(self.config_path), *argv[1:]])
        return code, out.getvalue()

    def formal_dirs(self) -> list[Path]:
        where = self.runs / "E017" / "artifacts" / "m01-E017" / "E017"
        return sorted(where.iterdir()) if where.is_dir() else []

    def run_shards(self, *extra: str) -> list[Path]:
        for shard in ("1", "2"):
            code, out = self.main("system", "--system", "grace", "--setting", "b", "--budget",
                                  "256", "--shard", shard, *ENGINE_URLS, "--compute", "gpu 3",
                                  *extra)
            self.assertEqual(code, 0, out)
        return self.formal_dirs()

    def test_formal_system_run_reads_its_shard_with_the_setting(self):
        (d1, d2) = self.run_shards()
        (_, call), _ = self.calls
        self.assertEqual(call["history_ids"], IDS[0::2])
        self.assertEqual((call["split"], call["experiment"], call["benchmark"], call["budget"]),
                         ("held-out", "E017", "multiwoz", 256))
        self.assertEqual(call["engine_config"], REPO_ROOT / "configs/engines/grace.yaml")
        client = call["client"]
        self.assertEqual(client.model_config, REPO_ROOT / "configs/models/qwen3-8b.yaml")
        self.assertEqual((client.base_url, client.writer_url, client.embed_url),
                         ("http://run/v1", "http://writer/v1", "http://embed/v1"))
        sidecar = json.loads((d1 / fm.SIDECAR).read_text())
        self.assertEqual(sidecar["cell"], {"stage": "system", "system": "grace", "setting": "b",
                                           "budget": "256", "shard": "1/2"})
        self.assertEqual([s["role"] for s in sidecar["servers"]],
                         ["run model", "writer", "embedding"])
        self.assertFalse(json.loads((d2 / fm.POSTRUN).read_text())["infrastructure_failure"])

    def test_a_cell_is_not_run_twice_without_a_reason(self):
        self.run_shards()
        with self.assertRaisesRegex(fm.FormalRunError, "registered run of this cell exists"):
            self.main("system", "--system", "grace", "--setting", "b", "--budget", "256",
                      "--shard", "1", *ENGINE_URLS, "--compute", "gpu 3")
        code, out = self.main("system", "--system", "grace", "--setting", "b", "--budget",
                              "256", "--shard", "1", *ENGINE_URLS, "--compute", "gpu 3",
                              "--another-attempt", "server restarted")
        self.assertEqual(code, 0, out)
        self.assertIn("earlier attempt", out)

    def test_an_infrastructure_failure_is_not_registered(self):
        self.write_failed = 1
        code, out = self.main("system", "--system", "grace", "--setting", "b", "--budget", "256",
                              "--shard", "1", *ENGINE_URLS, "--compute", "gpu 3")
        self.assertEqual(code, 1)
        self.assertIn("infrastructure failure: not registered", out)
        self.write_failed = 0
        with self.assertRaisesRegex(fm.FormalRunError, "none is registered"):
            self.main("system", "--system", "grace", "--setting", "b", "--budget", "256",
                      "--shard", "1", *ENGINE_URLS, "--compute", "gpu 3")

    def test_an_exhausted_read_side_call_is_an_infrastructure_failure(self):
        self.read_failed = 1
        code, out = self.main("system", "--system", "grace", "--setting", "b", "--budget", "256",
                              "--shard", "1", *ENGINE_URLS, "--compute", "gpu 3")
        self.assertEqual(code, 1)
        self.assertIn("reading 32", out)
        (run,) = self.formal_dirs()
        self.assertTrue(json.loads((run / fm.POSTRUN).read_text())["infrastructure_failure"])
        # The slot rows (stage ingest) stay under reading (26).
        code, out = self.main("rows", "--setting", "b", "--base-url", "http://run/v1",
                              "--compute", "gpu 3")
        self.assertEqual(code, 0, out)

    def test_postrun_command_and_a_run_without_counts(self):
        self.run_shards()
        d1 = self.formal_dirs()[0]
        (d1 / fm.POSTRUN).unlink()
        with self.assertRaisesRegex(fm.FormalRunError, "postrun --run"):
            self.main("system", "--system", "grace", "--setting", "b", "--budget", "256",
                      "--shard", "1", *ENGINE_URLS, "--compute", "gpu 3",
                      "--another-attempt", "x")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(fm.main(["postrun", "--run", str(d1)]), 0)
        self.assertIn("(26) and (32): no", out.getvalue())
        self.assertTrue((d1 / fm.POSTRUN).is_file())

    def test_formal_refusals_create_nothing(self):
        base = ("system", "--system", "grace", "--setting", "b", "--budget", "256", "--shard",
                "1", *ENGINE_URLS)
        cases = {
            "needs --compute": base,
            "smoke runs": (*base, "--compute", "c", "--fake-backend"),
            "not one of the config": ("system", "--system", "grace", "--setting", "b",
                                      "--budget", "1024", "--shard", "1", *ENGINE_URLS,
                                      "--compute", "c"),
            "takes --shard": ("system", "--system", "grace", "--setting", "b", "--budget", "256",
                              *ENGINE_URLS, "--compute", "c"),
            "omit --writer-url": ("system", "--system", "grace", "--setting", "a", "--budget",
                                  "256", "--shard", "1", *ENGINE_URLS, "--compute", "c"),
            "serves": ("system", "--system", "grace", "--setting", "a", "--budget", "256",
                       "--shard", "1", "--base-url", "http://run/v1", "--embed-url",
                       "http://embed/v1", "--compute", "c"),
            "base-url": ("reactod", "--setting", "b", "--compute", "c"),
        }
        for message, argv in cases.items():
            with self.subTest(message), self.assertRaisesRegex(fm.FormalRunError, message):
                self.main(*argv)
        with mock.patch.object(rundir, "code_state", return_value=CodeState("c" * 40, True)), \
                self.assertRaisesRegex(fm.FormalRunError, "uncommitted"):
            self.main(*base, "--compute", "c")
        with mock.patch.object(preregistration, "check_repo", return_value=["x differs"]), \
                self.assertRaisesRegex(fm.FormalRunError, "preregistration check"):
            self.main(*base, "--compute", "c")
        self.assertEqual(self.formal_dirs(), [])
        self.assertEqual(self.calls, [])

    def test_the_committed_config_only(self):
        other = self.tmp / "other.yaml"
        other.write_text(self.config_path.read_text(), encoding="utf-8")
        with self.assertRaisesRegex(fm.FormalRunError, "committed config"):
            fm.main(["reactod", "--config", str(other), "--setting", "b", "--base-url",
                     "http://run/v1", "--compute", "c"])

    def test_reactod_and_rows_are_the_t028_commands_as_e017(self):
        self.assertEqual(self.main("reactod", "--setting", "a", "--base-url", "http://run32/v1",
                                   "--compute", "gpu 0")[0], 0)
        self.assertEqual(self.main("rows", "--setting", "b", "--base-url", "http://run/v1",
                                   "--compute", "gpu 3")[0], 0)
        (name, ns, experiment), (name2, ns2, _) = self.calls
        self.assertEqual((name, name2, experiment), ("reactod", "rows", "E017"))
        self.assertEqual((ns.split, ns.sample, ns.seed, ns.workers, ns.backend),
                         ("held-out", None, 0, 16, "client"))
        self.assertEqual(ns.model_config, REPO_ROOT / "configs/models/qwen3-32b.yaml")
        self.assertEqual(ns2.model_config, REPO_ROOT / "configs/models/qwen3-8b.yaml")
        cells = [json.loads((d / fm.SIDECAR).read_text())["cell"] for d in self.formal_dirs()]
        self.assertEqual(cells, [{"stage": "system", "system": "reactod", "setting": "a"},
                                 {"stage": "ingest", "system": "slot-rows", "setting": "b"}])
        self.assertEqual(multiwoz.EXPERIMENT, "T028")

    def test_projection_takes_the_registered_rows_run_of_its_setting(self):
        self.main("rows", "--setting", "b", "--base-url", "http://run/v1", "--compute", "gpu 3")
        (rows,) = self.formal_dirs()
        code, out = self.main("project", "--system", "overwrite", "--rows", str(rows))
        self.assertEqual(code, 0, out)
        _, ns, _ = self.calls[-1]
        self.assertEqual((ns.policy, Path(ns.upstream)), ("overwrite", rows))
        cell = json.loads((self.formal_dirs()[-1] / fm.SIDECAR).read_text())["cell"]
        self.assertEqual(cell, {"stage": "read", "system": "overwrite", "setting": "b"})
        code, out = self.main("project", "--system", "guard-projection", "--rows", str(rows))
        self.assertEqual(code, 0, out)
        _, ns, _ = self.calls[-1]
        self.assertEqual((ns.policy, Path(ns.upstream)), ("guard", rows))
        with self.assertRaisesRegex(fm.FormalRunError, "kind"):
            self.main("project", "--system", "reactod", "--rows", str(rows))

    def test_score_takes_every_shard_of_one_cell(self):
        d1, d2 = self.run_shards()
        with self.assertRaisesRegex(fm.FormalRunError, "all its 2 shards"):
            self.main("score", "--run", str(d1))
        code, out = self.main("score", "--run", str(d1), "--run", str(d2))
        self.assertEqual(code, 0, out)
        _, ns, _ = self.calls[-1]
        self.assertEqual(ns.upstream, [str(d1), str(d2)])
        cell = json.loads((self.formal_dirs()[-1] / fm.SIDECAR).read_text())["cell"]
        self.assertEqual(cell, {"stage": "score", "system": "grace", "setting": "b",
                                "budget": "256"})
        with self.assertRaisesRegex(fm.FormalRunError, "registered run of this cell"):
            self.main("score", "--run", str(d1), "--run", str(d2))

    def test_score_refuses_an_additional_attempt_and_foreign_runs(self):
        d1, d2 = self.run_shards()
        self.main("system", "--system", "grace", "--setting", "b", "--budget", "256", "--shard",
                  "1", *ENGINE_URLS, "--compute", "gpu 3", "--another-attempt", "test")
        d1b = self.formal_dirs()[-1]
        with self.assertRaisesRegex(fm.FormalRunError, "not the first registered run"):
            self.main("score", "--run", str(d1b), "--run", str(d2))
        smoke = self.runs / "scratch" / "x"
        self.main("system", "--system", "grace", "--setting", "b", "--budget", "256",
                  "--history", "MUL0001.json", "--smoke-root", str(smoke), "--fake-backend")
        (smoke_run,) = sorted((smoke / "E017").iterdir())
        self.assertTrue((smoke_run / fm.SMOKE_FILE).is_file())
        with self.assertRaisesRegex(fm.FormalRunError, "smoke run"):
            self.main("score", "--run", str(smoke_run), "--run", str(d2))

    def test_smoke_runs_are_marked_and_read_development_data(self):
        smoke = self.runs / "scratch" / "e017"
        with mock.patch.object(rundir, "code_state", return_value=CodeState("c" * 40, True)):
            code, out = self.main("system", "--system", "grace", "--setting", "b", "--budget",
                                  "1024", "--history", "MUL0001.json", "--smoke-root",
                                  str(smoke), "--fake-backend")
            self.assertEqual(code, 0, out)
            (_, call), = self.calls
            self.assertEqual((call["split"], call["history_ids"], call["client"]),
                             ("dev", ["MUL0001.json"], None))
            self.assertEqual(self.main("reactod", "--setting", "b", "--sample", "3",
                                       "--smoke-root", str(smoke), "--fake-backend")[0], 0)
        runs = sorted((smoke / "E017").iterdir())
        self.assertTrue(all((r / fm.SMOKE_FILE).is_file() for r in runs))
        self.assertFalse(any((r / fm.SIDECAR).exists() for r in runs))
        self.assertEqual(self.calls[-1][1].split, "dev")
        with self.assertRaisesRegex(fm.FormalRunError, "takes --history"):
            self.main("system", "--system", "grace", "--setting", "b", "--budget", "256",
                      "--smoke-root", str(smoke), "--fake-backend")
        with self.assertRaisesRegex(fm.FormalRunError, "scratch"):
            self.main("rows", "--setting", "b", "--sample", "2", "--fake-backend",
                      "--smoke-root", str(self.runs / "E017" / "x"))


if __name__ == "__main__":
    unittest.main()
