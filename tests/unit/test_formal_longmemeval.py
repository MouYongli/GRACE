"""E019 driver, part A (`grace.cli.formal_longmemeval`): the config and the two lists it reads,
and what it changes in the development driver. No data file is opened, no model is called and
no run of a benchmark is made."""

import contextlib
import io
import json
import shutil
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
WRITER = "Qwen/Qwen3-32B@9216db5781bf21249d130ec9da846c4624c16137"
EMBED = "Qwen/Qwen3-Embedding-0.6B@97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"


def models_reply(name: str, window: int) -> dict:
    """The reply of vLLM to `GET /models` (a stand-in; no server is called)."""
    return {"object": "list", "data": [{"id": name, "object": "model", "root": name,
                                        "max_model_len": window, "owned_by": "vllm"}]}


SERVED = {"http://b/v1": models_reply("Qwen/Qwen3-8B", 32768),
          "http://e/v1": models_reply("Qwen/Qwen3-Embedding-0.6B", 32768),
          "http://w/v1": models_reply("Qwen/Qwen3-32B", 40960)}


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
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())) / "x"
        self.assertEqual(fl.run_root(config(), outside), outside.resolve())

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
        self.fault: dict = {}                 # failed writer records and unit failures to write
        self.served = dict(SERVED)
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
        self.committed = fl.CONFIG
        patch = mock.patch.object(fl, "CONFIG", self.config)   # the pinned config of the tests
        patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch.object(fl, "served_models", self.fake_served)
        patch.start()
        self.addCleanup(patch.stop)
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

    def fake_served(self, url: str, timeout: float = 10.0):
        reply = self.served[url]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def write_ledger(self, run_dir: Path, histories) -> None:
        """Call records and writer states of the shape of a development ingest: per history one
        writer call `ok`, one `invalid_output` and one embedding call; `self.fault` adds failed
        writer attempts and unit failures."""
        rows = []
        for h in histories:
            rows += [{"model": WRITER, "call_type": "extract", "status": "ok", "attempt": 1},
                     {"model": WRITER, "call_type": "extract", "status": "invalid_output",
                      "attempt": 1},
                     {"model": EMBED, "call_type": "embed", "status": "ok", "attempt": 1}]
            state = run_dir / "snapshot" / h / "writer" / "writer.json"
            state.parent.mkdir(parents=True)
            state.write_text(json.dumps({"history_id": h, "failures": {}}), encoding="utf-8")
        first = histories[0] if histories else None
        rows += [{"model": WRITER, "call_type": "extract", "status": "failed", "attempt": a,
                  "history_id": first} for a in self.fault.get("writer_attempts", [])]
        rows += [{"model": EMBED, "call_type": "embed", "status": "failed", "attempt": a,
                  "history_id": first} for a in self.fault.get("embed_attempts", [])]
        with (run_dir / "calls.jsonl").open("w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(r) + "\n" for r in rows)
        if "unit_failures" in self.fault:
            state = run_dir / "snapshot" / first / "writer" / "writer.json"
            state.write_text(json.dumps({"history_id": state.parent.parent.name,
                                         "failures": self.fault["unit_failures"]}),
                             encoding="utf-8")

    def fake_ingest(self, **kwargs):
        self.calls.append(kwargs)
        run_dir = rundir.create(kwargs["run_root"], kwargs["experiment"])
        self.write_run(run_dir, "ingest", kwargs["split"], kwargs["history_ids"])
        self.write_ledger(run_dir, kwargs["history_ids"])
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
        self.assertEqual(sidecar["config"], {"path": fl.drive.repo_relative(self.config),
                                             "sha256": rundir.file_sha256(self.config)})
        self.assertEqual(sidecar["workers"], 8)
        self.assertEqual([(s["role"], s["served"], s["max_model_len"])
                          for s in sidecar["servers"]],
                         [("run model", ["Qwen/Qwen3-8B"], [32768]),
                          ("writer", ["Qwen/Qwen3-32B"], [40960]),
                          ("embedding", ["Qwen/Qwen3-Embedding-0.6B"], [32768])])
        self.assertEqual(sidecar["servers"][1]["reply"], SERVED["http://w/v1"])

    def test_the_committed_config_is_one_ingest_run_of_all_histories(self):
        self.config = self.committed
        with mock.patch.object(fl, "CONFIG", self.committed):
            self.assertEqual(self.main("ingest", "--shard", "1", *URLS, "--compute", "x")[0], 0)
            (run_dir,) = self.formal_dirs()
            sidecar = json.loads((run_dir / fl.SIDECAR).read_text(encoding="utf-8"))
            self.assertEqual((sidecar["cell"]["shard"], sidecar["histories"]), ("1/1", 277))
            self.assertEqual(sidecar["config"], {
                "path": "configs/experiments/E019/natural-staleness.yaml",
                "sha256": rundir.file_sha256(self.committed)})
            self.assertEqual(self.calls[0]["workers"], 8)
            self.assertEqual(sidecar["workers"], 8)
            self.assertEqual(self.main("probe", "--ingest", str(run_dir))[0], 0)

    def test_a_formal_run_reads_the_committed_config_only(self):
        other = self.tmp / "other.yaml"
        other.write_text(self.config.read_text(encoding="utf-8"), encoding="utf-8")
        self.config = other
        for argv in (("ingest", "--shard", "1", *URLS, "--compute", "x"),
                     ("probe", "--ingest", str(self.tmp))):
            with self.subTest(argv[0]), self.assertRaisesRegex(fl.FormalRunError,
                                                               "committed config"):
                self.main(*argv)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.runs.exists())

    def test_the_servers_are_checked_before_anything_is_created(self):
        argv = ("ingest", "--shard", "1", *URLS, "--compute", "x")
        cases = {
            "the writer server at http://w/v1 serves \\['Qwen/Qwen3-8B'\\]":
                {"http://w/v1": models_reply("Qwen/Qwen3-8B", 40960)},
            "the embedding server at http://e/v1 does not answer":
                {"http://e/v1": OSError("connection refused")},
            "run model server at http://b/v1 serves \\[\\]": {"http://b/v1": {"data": []}},
            "max_model_len 16384; at least 32768":
                {"http://w/v1": models_reply("Qwen/Qwen3-32B", 16384)},
            "serves \\['Qwen/Qwen3-32B', 'other'\\]": {"http://w/v1": {"data": [
                {"id": "Qwen/Qwen3-32B", "max_model_len": 40960}, {"id": "other"}]}},
        }
        for message, change in cases.items():
            self.served = {**SERVED, **change}
            with self.subTest(message), self.assertRaisesRegex(fl.FormalRunError, message):
                self.main(*argv)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.runs.exists())

    def test_post_run_counts_of_a_clean_ingest(self):
        code, out = self.main("ingest", "--shard", "1", *URLS, "--compute", "x")
        self.assertEqual(code, 0)
        (run_dir,) = self.formal_dirs()
        counts = json.loads((run_dir / fl.COUNTS).read_text(encoding="utf-8"))
        self.assertEqual(counts["records_by_role_and_status"]["writer"],
                         {"ok": 70, "invalid_output": 70})
        self.assertEqual(counts["records_by_role_and_status"]["embedding"], {"ok": 70})
        self.assertEqual((counts["writer_invalid_outputs"], counts["units_given_up"],
                          counts["writer_calls_failed_all_attempts"],
                          counts["infrastructure_failure"], counts["registered"]),
                         (70, 0, 0, False, True))
        self.assertIn("no infrastructure failure under D012 Log reading 26", out)

    def test_a_retried_transport_failure_is_not_an_infrastructure_failure(self):
        self.fault = {"writer_attempts": [1, 2]}
        code, out = self.main("ingest", "--shard", "1", *URLS, "--compute", "x")
        self.assertEqual(code, 0)
        counts = json.loads((self.formal_dirs()[0] / fl.COUNTS).read_text(encoding="utf-8"))
        self.assertEqual((counts["writer_transport_failed_records"],
                          counts["writer_calls_failed_all_attempts"],
                          counts["infrastructure_failure"]), (2, 0, False))

    def test_a_unit_given_up_without_a_transport_failure_is_not_an_infrastructure_failure(
            self):
        self.fault = {"unit_failures": {"5": 2}}
        code, out = self.main("ingest", "--shard", "1", *URLS, "--compute", "x")
        self.assertEqual(code, 0)
        self.assertIn("no infrastructure failure under D012 Log reading 26", out)
        counts = json.loads((self.formal_dirs()[0] / fl.COUNTS).read_text(encoding="utf-8"))
        self.assertEqual((counts["units_given_up"],
                          counts["units_given_up_in_a_history_with_a_transport_failed_writer_call"],
                          counts["infrastructure_failure"], counts["registered"]),
                         (1, 0, False, True))
        self.assertIn("by history only", counts["units_given_up_attribution"])

    def test_an_embedding_call_that_failed_all_attempts_is_an_infrastructure_failure(self):
        self.fault = {"embed_attempts": [1, 2, 3]}
        code, out = self.main("ingest", "--shard", "1", *URLS, "--compute", "x")
        self.assertEqual(code, 1)
        self.assertIn("1 embedding calls failed all 3 transport attempts", out)

    def test_a_writer_call_that_failed_all_attempts_is_an_infrastructure_failure(self):
        argv = ("ingest", "--shard", "1", *URLS, "--compute", "x")
        self.fault = {"writer_attempts": [1, 2, 3, 1, 2, 3], "unit_failures": {"5": 2}}
        code, out = self.main(*argv)
        self.assertEqual(code, 1)
        self.assertIn("INFRASTRUCTURE FAILURE under D012 Log reading 26", out)
        self.assertIn("infrastructure failure: not registered", out)
        first = self.formal_dirs()[0]
        counts = json.loads((first / fl.COUNTS).read_text(encoding="utf-8"))
        self.assertEqual((counts["writer_calls_failed_all_attempts"],
                          counts["writer_calls_failed_all_attempts_by_writer_state"],
                          counts["units_given_up"],
                          counts["units_given_up_in_a_history_with_a_transport_failed_writer_call"],
                          counts["registered"]), (2, 2, 1, 1, False))
        with self.assertRaisesRegex(fl.FormalRunError, "none is registered"):
            self.main(*argv)
        self.fault = {}
        self.assertEqual(self.main(*argv, "--another-attempt", "writer server lost")[0], 0)
        ingests = self.ingest_rest()
        second = self.formal_dirs()[1]
        flags = [a for d in [first, *ingests] for a in ("--ingest", str(d))]
        with self.assertRaisesRegex(fl.FormalRunError, "an infrastructure failure by its"):
            self.main("probe", *flags)
        flags = [a for d in [second, *ingests] for a in ("--ingest", str(d))]
        self.assertEqual(self.main("probe", *flags)[0], 0)

    def ingest_rest(self) -> list[Path]:
        """Shards 2 to 4, after shard 1 was run by the test."""
        before = set(self.formal_dirs())
        for shard in range(2, 5):
            self.assertEqual(self.main("ingest", "--shard", str(shard), *URLS,
                                       "--compute", "x")[0], 0)
        return sorted(set(self.formal_dirs()) - before)

    def test_workers_are_those_of_the_config(self):
        with self.assertRaisesRegex(fl.FormalRunError, "workers of the config"):
            self.main("ingest", "--shard", "1", *URLS, "--compute", "x", "--workers", "14")
        self.assertFalse(self.runs.exists())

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
        with self.assertRaisesRegex(fl.FormalRunError, "none is registered"):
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
        (first / fl.SMOKE_FILE).unlink()
        (first / fl.COUNTS).rename(self.tmp / "counts")
        with self.assertRaisesRegex(fl.FormalRunError, "no formal-run-counts.json"):
            self.main("probe", *flags)
        (self.tmp / "counts").rename(first / fl.COUNTS)
        elsewhere = self.tmp / "elsewhere" / first.name
        shutil.copytree(first, elsewhere)
        with self.assertRaisesRegex(fl.FormalRunError, "not a run directory of the formal run"):
            self.main("probe", "--ingest", str(elsewhere), *flags[2:])
        self.assertEqual(self.main("probe", *flags)[0], 0)

    def test_formal_probe_takes_the_first_registered_run_of_a_cell(self):
        ingests = self.ingest_all()
        code, _ = self.main("ingest", "--shard", "1", *URLS, "--compute", "x",
                            "--another-attempt", "additional run")
        self.assertEqual(code, 0)
        additional = self.formal_dirs()[-1]
        sidecar = json.loads((additional / fl.SIDECAR).read_text(encoding="utf-8"))
        self.assertEqual(sidecar["cell"], json.loads(
            (ingests[0] / fl.SIDECAR).read_text(encoding="utf-8"))["cell"])
        flags = [a for d in [additional, *ingests[1:]] for a in ("--ingest", str(d))]
        with self.assertRaisesRegex(fl.FormalRunError, "not the first registered run of its "
                                    f"cell, which is \\['{ingests[0].name}'\\]"):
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
        self.assertIn("not an infrastructure failure under D012 Log reading 26", out)
        self.assertIn("the integration owner decides", out)
        counts = json.loads((self.formal_dirs()[0] / fl.COUNTS).read_text(encoding="utf-8"))
        self.assertEqual((counts["infrastructure_failure"], counts["registered"]),
                         (False, False))
        self.assertIn("integration owner decides", counts["decision"])
        self.assertTrue((self.formal_dirs()[0] / fl.SIDECAR).is_file())


if __name__ == "__main__":
    unittest.main()
