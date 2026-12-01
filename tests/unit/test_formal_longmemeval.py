"""E019 driver, part A (`grace.cli.formal_longmemeval`): the config and the two lists it reads,
and what it changes in the development driver. No data file is opened, no model is called and
no run of a benchmark is made."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import formal_longmemeval as fl
from grace.cli import staleness
from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.analysis.registered import provenance
from grace.eval.analysis.registered import report as registered_report
from grace.eval.analysis.registered import rows as registered_rows
from grace.eval.runner.harness import rundir, stages
from grace.eval.runner.harness.rundir import CodeState

CLEAN = CodeState("c" * 40, False)
URLS = ["--base-url", "http://b/v1", "--embed-url", "http://e/v1", "--writer-url", "http://w/v1"]


def load(path: str) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


def config() -> dict:
    return yaml.safe_load(fl.CONFIG.read_text(encoding="utf-8"))


class ConfigRepeatsTheFrozenProcedure(unittest.TestCase):
    def test_values_of_e009(self):
        mine, frozen = config(), load(fl.SMOKE_SOURCE)
        self.assertEqual(set(mine) - set(frozen), {"population", "ingest"})
        self.assertEqual(set(frozen) - set(mine), set())
        for key in ("seed", "views", "decision_rule", "intervals", "audit_sample"):
            self.assertEqual(mine[key], frozen[key], key)
        self.assertEqual(mine["measurement"]["processes"], frozen["measurement"]["processes"])
        self.assertEqual(mine["measurement"]["full_check"],
                         {fl.BENCHMARK: frozen["measurement"]["full_check"][fl.BENCHMARK]})
        self.assertEqual(mine["benchmarks"], {fl.BENCHMARK: {
            "split": "held-out", "roles": frozen["benchmarks"][fl.BENCHMARK]["roles"]}})

    def test_the_development_loader_takes_the_config_as_e009(self):
        with fl.as_e019(fl.resolve(config(), smoke=False), Path("/nowhere")):
            loaded = staleness.load_experiment(fl.CONFIG)
        self.assertEqual(loaded["experiment"], "E019")
        missing = [k for k in staleness.EXPERIMENTS["E009"]["keys"] if k not in loaded]
        self.assertEqual(missing, [])

    def test_views_are_the_registered_ones_of_h2c(self):
        views = config()["views"]
        self.assertEqual(views["state_speaker"], provenance.STATE_SPEAKER["natural"])
        self.assertEqual(views["base_config"], provenance.VIEWS_CONFIG)
        self.assertEqual(views["instantiation_threshold"], 1)
        self.assertIsNone(load("configs/views/default.yaml").get("state_speaker"))

    def test_ingest_is_the_main_configuration(self):
        ingest = config()["ingest"]
        self.assertEqual(ingest["engine"], provenance.GRACE_ENGINE)
        self.assertEqual(ingest["models"]["writer"], provenance.WRITER_MODEL)
        self.assertEqual(load(ingest["engine"])["writer_model"], provenance.WRITER_MODEL)


class Lists(unittest.TestCase):
    def test_the_committed_lists_pass_the_checks(self):
        histories, sessions, record = fl.check_lists(config())
        self.assertEqual(len(histories), registered_report.LONGMEMEVAL_HISTORIES)
        held_out = load(fl.BOUND_CONFIG)["splits"]["held-out"]["histories"]
        self.assertLess(set(histories), set(held_out))
        self.assertEqual(sorted(sessions), histories)
        self.assertEqual(set(record), {"histories", "sessions"})
        self.assertEqual(sum(fl.MAIN_STRATA.values()), 277)

    def test_the_files_are_what_the_registered_analysis_reads(self):
        """The list as `registered_analysis.read_file` parses it; the mapping in the form
        `report._sessions` accepts; the clusters can be formed."""
        from grace.cli import registered_analysis

        population = config()["population"]
        files: dict = {}
        listed = registered_analysis.read_file(REPO_ROOT / population["histories"], files, "h")
        self.assertEqual(listed, fl.read_list(REPO_ROOT / population["histories"]))
        self.assertEqual(files["h"]["sha256"], population["histories_sha256"])
        given = registered_analysis.read_file(REPO_ROOT / population["sessions"], files, "s",
                                              "json")
        records = {h: {} for h in listed}
        session_ids = registered_report._sessions(records, listed, given)
        joined = registered_rows.session_clusters(session_ids)
        self.assertEqual(set(joined), set(listed))

    def test_a_changed_file_is_refused(self):
        changed = config()
        changed["population"]["histories_sha256"] = "0" * 64
        with self.assertRaisesRegex(fl.FormalRunError, "SHA-256"):
            fl.check_lists(changed)

    def test_text_forms_are_stable(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "list.txt"
        path.write_text(fl.list_text(["b", "a"]), encoding="utf-8")
        self.assertEqual(fl.read_list(path), ["a", "b"])
        text = fl.sessions_text({"b": ["s2", "s1"], "a": ["s1"]})
        self.assertEqual(json.loads(text), {"a": ["s1"], "b": ["s2", "s1"]})
        self.assertEqual(text.splitlines()[1], '"a": ["s1"],')

    def test_shards_partition_the_list(self):
        histories, _, _ = fl.check_lists(config())
        self.assertEqual(fl.shard_of(histories, 1, 1), histories)
        shards = 4
        parts = [fl.shard_of(histories, k, shards) for k in range(1, shards + 1)]
        self.assertEqual(sorted(h for part in parts for h in part), histories)
        self.assertEqual(sorted(map(len, parts)), [69, 69, 69, 70])
        with self.assertRaises(fl.FormalRunError):
            fl.shard_of(histories, shards + 1, shards)


class Resolve(unittest.TestCase):
    def test_formal_reads_held_out_and_smoke_reads_development(self):
        self.assertEqual(fl.resolve(config(), smoke=False)["benchmarks"][fl.BENCHMARK]["split"],
                         "held-out")
        self.assertEqual(fl.resolve(config(), smoke=True)["benchmarks"][fl.BENCHMARK]["split"],
                         "dev")

    def test_the_split_kind_must_match_the_mode(self):
        wrong = config()
        wrong["benchmarks"][fl.BENCHMARK]["split"] = "dev"
        with self.assertRaisesRegex(fl.FormalRunError, "formal run"):
            fl.resolve(wrong, smoke=False)
        other = config()
        other["experiment"] = "E009"
        with self.assertRaises(fl.FormalRunError):
            fl.resolve(other, smoke=False)

    def test_run_roots(self):
        home = (shared_dir("runs_root") / "E019").resolve()
        self.assertEqual(fl.run_root(config(), None), home / "artifacts" / "m01-E019")
        for inside in (home, home / "artifacts" / "smoke"):
            with self.assertRaises(fl.FormalRunError):
                fl.run_root(config(), inside)
        self.assertEqual(fl.run_root(config(), Path("/tmp/x")), Path("/tmp/x").resolve())

    def test_the_development_driver_is_restored(self):
        before = (staleness.load_experiment, staleness.run_root, dict(staleness.EXPERIMENTS))
        with fl.as_e019(config(), Path("/nowhere")):
            self.assertEqual(staleness.EXPERIMENTS["E019"], staleness.EXPERIMENTS["E009"])
            self.assertEqual(staleness.run_root({"experiment": "E019"}), Path("/nowhere"))
        self.assertEqual((staleness.load_experiment, staleness.run_root,
                          dict(staleness.EXPERIMENTS)), before)
        self.assertNotIn("E019", staleness.EXPERIMENTS)


class Driver(unittest.TestCase):
    """`main` with the harness stage and the measurement replaced by stand-ins that create the
    run directory as the real ones do."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.runs = self.tmp / "runs"
        self.calls: list[dict] = []
        self.status = "completed"
        for target, value in (("shared_dir", lambda name: self.runs),):
            patch = mock.patch.object(fl, target, value)
            patch.start()
            self.addCleanup(patch.stop)
        counter = iter(range(1, 1000))        # run IDs in the order of creation
        patch = mock.patch.object(rundir, "new_run_id",
                                  lambda experiment: f"{experiment}-{next(counter):04d}")
        patch.start()
        self.addCleanup(patch.stop)
        self.code = mock.patch.object(rundir, "code_state", return_value=CLEAN)
        self.code.start()
        self.addCleanup(self.code.stop)
        patch = mock.patch.object(stages, "run_ingest", self.fake_ingest)
        patch.start()
        self.addCleanup(patch.stop)
        four = config()
        four["ingest"]["shards"] = 4           # the driver with more than one shard
        self.config = self.tmp / "four-shards.yaml"
        self.config.write_text(yaml.safe_dump(four), encoding="utf-8")
        patch = mock.patch.object(staleness, "measure", self.fake_measure)
        patch.start()
        self.addCleanup(patch.stop)

    def write_run(self, run_dir: Path, stage: str, split: str, histories, status=None) -> None:
        bound = load(fl.BOUND_CONFIG)
        (run_dir / "run.json").write_text(json.dumps({
            "run_id": run_dir.name, "experiment": "E019", "stage": stage,
            "status": status or self.status, "code_dirty": False, "started_at": run_dir.name,
            "failure": None if (status or self.status) == "completed" else "server lost",
            "data": [{"benchmark": fl.BENCHMARK, "split": split,
                      "manifest_sha256": bound["manifest_sha256"]}]}), encoding="utf-8")
        (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump({
            "engine_config": "configs/engines/grace.yaml", "histories": list(histories),
            "model": {"writer": {"model_config": "configs/models/qwen3-32b.yaml"}}}),
            encoding="utf-8")

    def fake_ingest(self, **kwargs):
        self.calls.append(kwargs)
        run_dir = rundir.create(kwargs["run_root"], kwargs["experiment"])
        self.write_run(run_dir, "ingest", kwargs["split"], kwargs["history_ids"])
        return stages.StageRun(run_dir, run_dir.name, self.status, None, 0)

    def fake_measure(self, config_path, upstream, **kwargs):
        loaded = staleness.load_experiment(config_path)
        self.calls.append({"config": loaded, "upstream": upstream, **kwargs})
        run_dir = rundir.create(staleness.run_root(loaded), loaded["experiment"])
        self.write_run(run_dir, "probe", loaded["benchmarks"][fl.BENCHMARK]["split"], [])
        return run_dir

    def main(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fl.main([argv[0], "--config", str(self.config), *argv[1:]])
        return code, out.getvalue()

    def formal_dirs(self) -> list[Path]:
        home = self.runs / "E019" / "artifacts" / "m01-E019" / "E019"
        return sorted(p for p in home.iterdir()) if home.is_dir() else []

    def ingest_all(self) -> list[Path]:
        for shard in range(1, 5):
            self.assertEqual(self.main("ingest", "--shard", str(shard), *URLS,
                                       "--compute", "gpu 0, port 8253")[0], 0)
        return self.formal_dirs()

    def test_formal_ingest_writes_the_shard_the_sidecar_and_the_lists(self):
        code, _ = self.main("ingest", "--shard", "2", *URLS, "--compute", "gpu 0, port 8253")
        self.assertEqual(code, 0)
        (call,), (run_dir,) = self.calls, self.formal_dirs()
        histories, _, _ = fl.check_lists(config())
        self.assertEqual(call["history_ids"], histories[1::4])
        self.assertEqual((call["split"], call["experiment"], call["benchmark"], call["seed"]),
                         ("held-out", "E019", fl.BENCHMARK, 0))
        self.assertEqual(call["engine_config"], REPO_ROOT / "configs/engines/grace.yaml")
        client = call["client"]
        self.assertEqual((client.base_url, client.embed_url, client.writer_url),
                         ("http://b/v1", "http://e/v1", "http://w/v1"))
        self.assertEqual(client.model_config, REPO_ROOT / "configs/models/qwen3-8b.yaml")
        self.assertIn("formal_longmemeval ingest --config", call["command"])
        sidecar = json.loads((run_dir / fl.SIDECAR).read_text(encoding="utf-8"))
        self.assertEqual(sidecar["cell"], {"stage": "ingest", "shard": "2/4",
                                           "engine_config": "configs/engines/grace.yaml"})
        self.assertEqual(sidecar["compute"], "gpu 0, port 8253")
        self.assertEqual(sidecar["histories"], 69)
        population = config()["population"]
        self.assertEqual(sidecar["lists"]["histories"]["sha256"], population["histories_sha256"])
        self.assertEqual(rundir.file_sha256(run_dir / fl.HISTORIES_COPY),
                         population["histories_sha256"])
        self.assertEqual(rundir.file_sha256(run_dir / fl.SESSIONS_COPY),
                         population["sessions_sha256"])
        self.assertFalse((run_dir / fl.SMOKE_FILE).exists())

    def test_the_committed_config_is_one_ingest_run_of_all_histories(self):
        self.config = fl.CONFIG
        self.assertEqual(self.main("ingest", "--shard", "1", *URLS, "--compute", "x")[0], 0)
        (run_dir,) = self.formal_dirs()
        sidecar = json.loads((run_dir / fl.SIDECAR).read_text(encoding="utf-8"))
        self.assertEqual((sidecar["cell"]["shard"], sidecar["histories"]), ("1/1", 277))
        self.assertEqual(self.calls[0]["workers"], 14)
        self.assertEqual(self.main("probe", "--ingest", str(run_dir))[0], 0)

    def test_formal_refusals_create_nothing(self):
        cases = {
            "uncommitted": ("ingest", "--shard", "1", *URLS, "--compute", "x"),
            "--compute": ("ingest", "--shard", "1", *URLS),
            "--shard": ("ingest", *URLS, "--compute", "x"),
            "no --history": ("ingest", "--shard", "1", "--history", "h", *URLS, "--compute", "x"),
            "client backend": ("ingest", "--shard", "1", "--backend", "fake", "--compute", "x"),
            "--writer-url": ("ingest", "--shard", "1", "--base-url", "u", "--compute", "x"),
            "not one of": ("ingest", "--shard", "5", *URLS, "--compute", "x"),
        }
        for message, argv in cases.items():
            dirty = message == "uncommitted"
            with self.subTest(message), mock.patch.object(
                    rundir, "code_state", return_value=CodeState("c" * 40, dirty)):
                with self.assertRaisesRegex(fl.FormalRunError, message):
                    self.main(*argv)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.runs.exists())

    def test_a_cell_is_not_run_twice_without_a_reason(self):
        argv = ("ingest", "--shard", "1", *URLS, "--compute", "x")
        self.status = "failed"
        self.assertEqual(self.main(*argv)[0], 1)
        with self.assertRaisesRegex(fl.FormalRunError, "none completed"):
            self.main(*argv)
        self.status = "completed"
        code, out = self.main(*argv, "--another-attempt", "server lost (infrastructure)")
        self.assertEqual(code, 0)
        self.assertIn("earlier attempt", out)
        with self.assertRaisesRegex(fl.FormalRunError, "registered one"):
            self.main(*argv)
        self.assertEqual(self.main("ingest", "--shard", "2", *URLS, "--compute", "x")[0], 0)
        second = json.loads((self.formal_dirs()[1] / fl.SIDECAR).read_text(encoding="utf-8"))
        self.assertEqual([a["status"] for a in second["earlier_attempts"]], ["failed"])
        self.assertEqual(second["another_attempt_reason"], "server lost (infrastructure)")

    def test_a_run_directory_without_sidecar_blocks_the_root(self):
        stray = self.runs / "E019" / "artifacts" / "m01-E019" / "E019" / "E019-stray"
        stray.mkdir(parents=True)
        with self.assertRaisesRegex(fl.FormalRunError, "without formal-run.json"):
            self.main("ingest", "--shard", "1", *URLS, "--compute", "x")

    def test_formal_probe_takes_the_complete_formal_ingest(self):
        ingests = self.ingest_all()
        flags = [a for d in ingests for a in ("--ingest", str(d))]
        with self.assertRaisesRegex(fl.FormalRunError, "69 of the 277 listed ones are missing"):
            self.main("probe", *flags[:6])
        with self.assertRaisesRegex(fl.FormalRunError, "more than one ingest run"):
            self.main("probe", *flags, *flags[:2])
        self.calls.clear()
        code, _ = self.main("probe", *flags)
        self.assertEqual(code, 0)
        (call,) = self.calls
        self.assertEqual(call["config"]["experiment"], "E019")
        self.assertEqual(call["config"]["benchmarks"][fl.BENCHMARK]["split"], "held-out")
        self.assertEqual(call["upstream"], ingests)
        probe = self.formal_dirs()[-1]
        sidecar = json.loads((probe / fl.SIDECAR).read_text(encoding="utf-8"))
        self.assertEqual(sidecar["cell"]["stage"], "probe")
        self.assertEqual(sidecar["compute"], "none (CPU only)")
        self.assertTrue((probe / fl.SESSIONS_COPY).is_file())
        with self.assertRaisesRegex(fl.FormalRunError, "registered one"):
            self.main("probe", *flags)
        self.assertNotIn("E019", staleness.EXPERIMENTS)

    def test_formal_probe_refuses_other_ingest_runs(self):
        ingests = self.ingest_all()
        flags = [a for d in ingests for a in ("--ingest", str(d))]
        first = ingests[0]

        def edit(name: str, change) -> str:
            path = first / name
            saved = path.read_text(encoding="utf-8")
            data = json.loads(saved) if name.endswith(".json") else yaml.safe_load(saved)
            change(data)
            path.write_text(json.dumps(data) if name.endswith(".json")
                            else yaml.safe_dump(data), encoding="utf-8")
            return saved

        changes = {
            "status is not completed": ("run.json", lambda d: d.update(status="failed")),
            "code_dirty": ("run.json", lambda d: d.update(code_dirty=True)),
            "experiment is not E019": ("run.json", lambda d: d.update(experiment="E007")),
            "is not the held-out data": ("run.json", lambda d: d["data"][0].update(split="dev")),
            "engine_config": ("resolved-config.yaml",
                              lambda d: d.update(engine_config="configs/engines/rrf.yaml")),
            "writer model": ("resolved-config.yaml", lambda d: d["model"]["writer"].update(
                model_config="configs/models/qwen3-8b.yaml")),
        }
        for message, (name, change) in changes.items():
            with self.subTest(message):
                saved = edit(name, change)
                with self.assertRaisesRegex(fl.FormalRunError, message):
                    self.main("probe", *flags)
                (first / name).write_text(saved, encoding="utf-8")
        (first / fl.SMOKE_FILE).write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(fl.FormalRunError, "a smoke run"):
            self.main("probe", *flags)

    def test_smoke_runs_are_marked_and_read_development_data(self):
        smoke = self.tmp / "smoke"
        with mock.patch.object(rundir, "code_state", return_value=CodeState("c" * 40, True)):
            code, out = self.main("ingest", "--smoke-root", str(smoke), "--backend", "fake",
                                  "--history", "h1")
            self.assertEqual(code, 0)
            self.assertIn("smoke run, not a formal run", out)
            call = self.calls[-1]
            self.assertEqual((call["split"], call["history_ids"], call["client"]),
                             ("dev", ["h1"], None))
            (ingest,) = (smoke / "E019").iterdir()
            self.assertEqual((ingest / fl.SMOKE_FILE).read_text(encoding="utf-8"), fl.SMOKE_NOTE)
            self.assertFalse((ingest / fl.SIDECAR).exists())
            self.assertEqual(self.main("probe", "--smoke-root", str(smoke), "--ingest",
                                       str(ingest))[0], 0)
            self.assertEqual(self.calls[-1]["config"]["benchmarks"][fl.BENCHMARK]["split"],
                             "dev")
            with self.assertRaisesRegex(fl.FormalRunError, "--history and no --shard"):
                self.main("ingest", "--smoke-root", str(smoke), "--shard", "1", *URLS)
            with self.assertRaisesRegex(fl.FormalRunError, "not written under"):
                self.main("probe", "--smoke-root", str(self.runs / "E019" / "x"), "--ingest",
                          str(ingest))
        self.assertEqual(len(list((smoke / "E019").iterdir())), 2)
        self.assertFalse((self.runs / "E019").exists())

    def test_a_failed_ingest_is_reported_from_its_record(self):
        def failing(**kwargs):
            run_dir = rundir.create(kwargs["run_root"], kwargs["experiment"])
            self.write_run(run_dir, "ingest", kwargs["split"], [], status="failed")
            raise RuntimeError("connection refused")

        with mock.patch.object(stages, "run_ingest", failing):
            code, out = self.main("ingest", "--shard", "1", *URLS, "--compute", "x")
        self.assertEqual(code, 1)
        self.assertIn("failed (server lost)", out)
        self.assertTrue((self.formal_dirs()[0] / fl.SIDECAR).is_file())


if __name__ == "__main__":
    unittest.main()
