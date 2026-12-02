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
        self.assertEqual(systems["direct-state"],
                         {"kind": "engine", "engine": "configs/engines/full-history-cached.yaml",
                          "budget": "full"})
        self.assertEqual(systems["reactod"]["kind"], "reactod")
        self.assertEqual(systems["overwrite"]["policy"], "overwrite")
        self.assertEqual(systems["never-write"]["policy"], "user-only")

    def test_open_points_are_left_open(self):
        self.assertIsNone(self.config["budgets"])
        self.assertIsNone(self.config["analysis"]["bootstrap_seed"])
        self.assertTrue(self.config["systems"]["guard-projection"]["open"])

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
        with self.assertRaisesRegex(fm.FormalRunError, "open point"):
            fm.budget_for(self.config, grace, "256", smoke=False)
        with self.assertRaises(fm.FormalRunError):
            fm.budget_for(self.config, grace, "300", smoke=True)
        decided = {**self.config, "budgets": [256]}
        self.assertEqual(fm.budget_for(decided, grace, "256", smoke=False), "256")
        with self.assertRaises(fm.FormalRunError):
            fm.budget_for(decided, grace, "1024", smoke=False)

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
        args.system, args.setting = "direct-state", "a"
        self.assertEqual(fm.endpoints(args, self.config), [("run model", "http://run/v1", QWEN32)])
        args.system, args.writer_url = "slots-guard-bi", None
        with self.assertRaisesRegex(fm.FormalRunError, "writer-url"):
            fm.endpoints(args, self.config)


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
            "serves": ("system", "--system", "grace", "--setting", "a", "--budget", "256",
                       "--shard", "1", *ENGINE_URLS, "--compute", "c"),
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
        with self.assertRaisesRegex(fm.FormalRunError, "open point"):
            self.main("project", "--system", "guard-projection", "--rows", str(rows))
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
