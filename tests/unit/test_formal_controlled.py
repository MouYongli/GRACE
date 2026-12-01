"""E016 driver (`grace.cli.formal_controlled`): the configs it reads and what it changes in the
development drivers. No data file is opened and no run is made."""

import contextlib
import io
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import ablation_a, ablation_a_extracted, reader_scale
from grace.cli import formal_controlled as fc
from grace.config.paths import REPO_ROOT, shared_dir
from grace.context.views.staleness import load_arms
from grace.eval.runner.harness import rundir
from grace.eval.runner.harness.rundir import CodeState


def load(path: str) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


class ConfigsRepeatTheFrozenProcedures(unittest.TestCase):
    """The E016 configs carry the values of the frozen procedure configs; only the experiment,
    the run directory and the data differ (and what each test names)."""

    def same(self, mine: dict, frozen: dict, keys) -> None:
        for key in keys:
            self.assertEqual(mine[key], frozen[key], key)

    def test_gold_is_e003(self):
        mine, frozen = load("configs/experiments/E016/gold.yaml"), load(fc.SMOKE_SOURCE["gold"])
        self.assertEqual(set(mine), set(frozen))
        self.same(mine, frozen, set(frozen) - {"experiment", "run_worker", "benchmark"})

    def test_extracted_is_e008_without_the_message_level_sensitivity(self):
        mine = load("configs/experiments/E016/extracted.yaml")
        frozen = load(fc.SMOKE_SOURCE["extracted"])
        self.assertEqual(set(mine), set(frozen))
        self.same(mine, frozen, set(frozen) - {"experiment", "run_worker", "benchmark",
                                               "sensitivity"})
        sens = mine["sensitivity"]
        self.assertEqual(sens["program_scan"]["predicates"], [])
        rows = (REPO_ROOT / sens["agent_labels"]).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(rows), 1)                      # the header only: no labelled message

    def test_accuracy_is_the_development_comparison(self):
        mine = load("configs/experiments/E016/accuracy.yaml")
        frozen = load(fc.SMOKE_SOURCE["accuracy"])
        self.same(mine, frozen, ("seed", "budget", "readers", "servers"))
        target, dev = mine["targets"]["change-seq"], frozen["targets"]["change-seq"]
        self.same(target, dev, ("benchmark", "metric", "population", "scoring"))
        self.assertEqual(mine["budget"], 1024)
        for name in ("grace", "rrf"):
            self.assertEqual(mine["systems"][name], {
                "engine": frozen["systems"][name]["engine"],
                "targets": {"change-seq": frozen["systems"][name]["targets"]["change-seq"]}})
        self.assertEqual({s["engine"] for s in mine["systems"].values()}, {
            "configs/engines/grace.yaml", "configs/engines/rrf.yaml",
            "configs/engines/full-history-cached.yaml", "configs/engines/grace-append-only.yaml",
            "configs/engines/grace-template.yaml"})
        self.assertEqual(mine["systems"]["full-history-cached"]["budget"], "full")

    def test_state_speaker_is_set_for_the_resident_views_only(self):
        for part in ("gold", "extracted"):
            views = load(f"configs/experiments/E016/{part}.yaml")["views"]
            self.assertEqual(views["state_speaker"], "user")
            self.assertEqual(views["base_config"], "configs/views/default.yaml")
        self.assertIsNone(load("configs/views/default.yaml").get("state_speaker"))
        self.assertNotIn("views", load("configs/experiments/E016/accuracy.yaml"))


class Resolve(unittest.TestCase):
    def resolved(self, part: str, smoke: bool = False) -> dict:
        return fc.resolve(part, yaml.safe_load(fc.CONFIGS[part].read_text(encoding="utf-8")),
                          smoke=smoke)

    def test_formal_configs_read_the_bound_held_out_split(self):
        bound = load("configs/benchmarks/change-seq.yaml")
        for part in ("gold", "extracted"):
            config = self.resolved(part)
            inline = config["benchmark"]["config"]
            self.assertEqual(config["benchmark"]["split"], "held-out")
            self.assertEqual(inline["manifest_sha256"], bound["manifest_sha256"])
            self.assertEqual(inline["version"], bound["version"])
            self.assertEqual(inline["data_root"], "data/change-seq")
            self.assertEqual(list(inline["splits"]), ["held-out"])
            self.assertEqual(len(inline["splits"]["held-out"]["histories"]), 525)
            self.assertNotIn("development_set", inline)

    def test_the_development_loaders_accept_the_e016_configs(self):
        for part, module in (("gold", ablation_a), ("extracted", ablation_a_extracted)):
            with fc.as_e016(part, smoke=False):
                config = module.load_experiment(fc.CONFIGS[part])
            self.assertEqual(config["experiment"], "E016")
            self.assertIsInstance(config["benchmark"]["config"], dict)
            self.assertEqual(set(config["sound_arms"]) | set(config["repaired_variants"]),
                             set(load_arms(REPO_ROOT / config["arms_config"])))
        with fc.as_e016("accuracy", smoke=False):
            config = reader_scale.load_experiment(fc.CONFIGS["accuracy"])
            plan = reader_scale.plan(config, "change-seq", "grace")
        self.assertEqual((plan["stage"], plan["budget"]), ("system", 1024))

    def test_h1b_runs_the_300_density_10_sequences(self):
        target = self.resolved("accuracy")["targets"]["change-seq"]
        ids = target["histories"]
        self.assertEqual(len(ids), 300)
        self.assertTrue(all("-rho10-L200-" in sid for sid in ids))
        families = Counter(fc.SEQUENCE_ID.match(sid)["family"] for sid in ids)
        self.assertEqual(sorted(families.values()), [20] * 15)
        self.assertEqual(set(families),
                         set(load("configs/changeseq/held-out.yaml")["cells"][0]["families"]))
        self.assertEqual(target["split"], "held-out")

    def test_a_wrong_count_is_refused(self):
        inline = fc.binding("configs/benchmarks/change-seq.yaml")
        with self.assertRaises(fc.FormalRunError):
            fc.histories_by_rule({"density": 10, "expected": 299}, inline, "held-out")
        with self.assertRaises(fc.FormalRunError):
            fc.histories_by_rule({"density": 10}, inline, "held-out")

    def test_smoke_takes_the_development_binding_of_the_frozen_config(self):
        for part in ("gold", "extracted"):
            config = self.resolved(part, smoke=True)
            frozen = load(fc.SMOKE_SOURCE[part])
            self.assertEqual(config["benchmark"], frozen["benchmark"])
            self.assertEqual(config["experiment"], "E016")
        target = self.resolved("accuracy", smoke=True)["targets"]["change-seq"]
        dev = load(fc.SMOKE_SOURCE["accuracy"])["targets"]["change-seq"]
        self.assertEqual((target["split"], target["histories"], target["config"]),
                         (dev["split"], dev["histories"], dev["config"]))

    def test_the_split_kind_must_match_the_mode(self):
        formal = yaml.safe_load(fc.CONFIGS["gold"].read_text(encoding="utf-8"))
        dev = dict(formal, benchmark=load(fc.SMOKE_SOURCE["gold"])["benchmark"])
        with self.assertRaises(fc.FormalRunError):
            fc.resolve("gold", dev, smoke=False)       # development data as a formal run
        other = dict(formal, experiment="E003")
        with self.assertRaises(fc.FormalRunError):
            fc.resolve("gold", other, smoke=False)


class RunRootAndConstants(unittest.TestCase):
    def test_formal_runs_go_under_runs_e016(self):
        home = (shared_dir("runs_root") / "E016").resolve()
        for part in ("gold", "extracted", "accuracy"):
            config = yaml.safe_load(fc.CONFIGS[part].read_text(encoding="utf-8"))
            root = fc.run_root(part, config, None).resolve()
            self.assertEqual(root, home / "artifacts" / "m01-E016")
        with self.assertRaises(fc.FormalRunError):
            fc.run_root("accuracy", {"run_root": "E022/artifacts/x"}, None)

    def test_smoke_runs_never_go_under_runs_e016(self):
        home = shared_dir("runs_root") / "E016"
        with self.assertRaises(fc.FormalRunError):
            fc.run_root("gold", {}, home / "artifacts" / "smoke")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fc.run_root("gold", {}, Path(tmp)), Path(tmp).resolve())

    def test_the_development_drivers_are_restored(self):
        before = (ablation_a.EXPERIMENT, ablation_a.load_experiment,
                  ablation_a_extracted.EXPERIMENT, ablation_a_extracted.load_experiment,
                  reader_scale.EXPERIMENTS, reader_scale.load_experiment)
        for part, module, name in (("gold", ablation_a, "EXPERIMENT"),
                                   ("extracted", ablation_a_extracted, "EXPERIMENT"),
                                   ("accuracy", reader_scale, "EXPERIMENTS")):
            with self.assertRaises(RuntimeError), fc.as_e016(part, smoke=False):
                self.assertIn("E016", getattr(module, name))
                raise RuntimeError("inside")
        self.assertEqual(before, (ablation_a.EXPERIMENT, ablation_a.load_experiment,
                                  ablation_a_extracted.EXPERIMENT,
                                  ablation_a_extracted.load_experiment,
                                  reader_scale.EXPERIMENTS, reader_scale.load_experiment))
        self.assertEqual(before[0], "E003")
        self.assertEqual(before[2], "E008")


def fake_probe(status: str = "completed"):
    """Stands in for `ablation_a.run_probe`: creates the run directory as the harness does and
    writes the two records the driver reads back."""
    calls = []

    def run_probe(config_path, schedule, *, root, processes=None, command=None):
        run_dir = rundir.create(root, ablation_a.EXPERIMENT)
        calls.append({"markers": sorted(p.name for p in run_dir.iterdir()),
                      "experiment": ablation_a.EXPERIMENT})
        (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump({"schedule": schedule}))
        (run_dir / "run.json").write_text(json.dumps({
            "run_id": run_dir.name, "experiment": ablation_a.EXPERIMENT, "stage": "probe",
            "upstream": [], "status": status, "started_at": f"2026-12-01T00:00:0{len(calls)}Z",
            "failure": None if status == "completed" else "interrupted"}))
        return run_dir, status

    return run_probe, calls


def quiet_main(argv):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = fc.main(argv)
    return code, out.getvalue()


class Main(unittest.TestCase):
    def test_smoke_run_is_marked_at_creation_and_says_e016(self):
        run_probe, calls = fake_probe()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ablation_a, "run_probe", run_probe):
            code, out = quiet_main(["gold-probe", "--schedule", "per_turn", "--smoke-root", tmp])
            (run_dir,) = (Path(tmp) / "E016").iterdir()
            self.assertFalse((run_dir / fc.SIDECAR).exists())
        self.assertEqual(code, 0)
        self.assertIn("smoke run, not a formal run", out)
        self.assertEqual(calls, [{"markers": [fc.SMOKE_FILE], "experiment": "E016"}])
        self.assertEqual(ablation_a.EXPERIMENT, "E003")
        self.assertIs(rundir.create, ORIGINAL_CREATE)

    def formal(self, tmp, argv, *, dirty=False, status="completed"):
        run_probe, calls = fake_probe(status)
        with mock.patch.object(ablation_a, "run_probe", run_probe), \
                mock.patch.object(fc, "run_root", lambda *a: Path(tmp)), \
                mock.patch.object(rundir, "code_state", lambda: CodeState("c" * 40, dirty)):
            code, out = quiet_main(argv)
        return code, out, calls

    def test_formal_run_refuses_a_dirty_tree_before_anything_is_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(fc.FormalRunError):
                self.formal(tmp, ["gold-probe", "--schedule", "per_turn"], dirty=True)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_formal_run_records_the_sidecar_and_attempts_are_enforced(self):
        argv = ["gold-probe", "--schedule", "per_turn"]
        with tempfile.TemporaryDirectory() as tmp:
            code, _, calls = self.formal(tmp, argv)
            self.assertEqual((code, calls[0]["markers"]), (0, [fc.SIDECAR]))
            (first,) = (Path(tmp) / "E016").iterdir()
            sidecar = json.loads((first / fc.SIDECAR).read_text())
            self.assertEqual(sidecar["cell"], {"stage": "probe", "graphs": "gold",
                                               "schedule": "per_turn"})
            self.assertEqual((sidecar["compute"], sidecar["earlier_attempts"],
                              sidecar["another_attempt_reason"]), ("none (CPU only)", [], None))
            with self.assertRaises(fc.FormalRunError):            # a completed run exists
                self.formal(tmp, argv)
            self.assertEqual(len(list((Path(tmp) / "E016").iterdir())), 1)
            code, _, _ = self.formal(tmp, ["gold-probe", "--schedule", "native"])   # other cell
            self.assertEqual(code, 0)
            code, out, _ = self.formal(tmp, [*argv, "--another-attempt", "disk fault"])
            self.assertEqual(code, 0)
            self.assertIn(f"earlier attempt: {first.name}", out)
            sidecars = [json.loads((d / fc.SIDECAR).read_text())
                        for d in (Path(tmp) / "E016").iterdir()]
            again = [s for s in sidecars if s["another_attempt_reason"]]
            self.assertEqual([a["run_id"] for a in again[0]["earlier_attempts"]], [first.name])

    def test_a_failed_attempt_is_not_repeated_without_a_reason(self):
        argv = ["gold-probe", "--schedule", "per_turn"]
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.formal(tmp, argv, status="failed")
            self.assertEqual(code, 1)
            self.assertIn("interrupted", out)
            with self.assertRaises(fc.FormalRunError):
                self.formal(tmp, argv)

    def test_formal_runs_with_a_server_need_the_reservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            for argv in (["extracted-probe", "--ingest", tmp, "--schedule", "per_turn",
                          "--judge-url", "http://localhost:1/v1"],
                         ["extracted-probe", "--ingest", tmp, "--schedule", "per_turn",
                          "--compute", "gpu 3, port 8252"],
                         ["ingest", "--base-url", "u", "--embed-url", "u", "--writer-url", "u"],
                         ["run", "--system", "grace", "--reader", "qwen3-8b"]):
                with self.assertRaises(fc.FormalRunError, msg=argv):
                    self.formal(tmp, argv)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_formal_mode_takes_only_the_bound_config(self):
        config = yaml.safe_load(fc.CONFIGS["gold"].read_text(encoding="utf-8"))
        config["benchmark"]["config"] = fc.binding(fc.BOUND_CONFIG)      # inline, same content
        with self.assertRaises(fc.FormalRunError):
            fc.resolve("gold", config, smoke=False)


ORIGINAL_CREATE = rundir.create


class ScoreTakesAFormalSystemRun(unittest.TestCase):
    def system_run(self, tmp, **changes) -> Path:
        bound = load(fc.BOUND_CONFIG)
        run = {"run_id": "r", "experiment": "E016", "stage": "system", "status": "completed",
               "code_dirty": False,
               "data": [{"benchmark": "change-seq", "split": "held-out",
                         "manifest_sha256": bound["manifest_sha256"]}]}
        run.update(changes)
        path = Path(tmp) / "r"
        path.mkdir(exist_ok=True)
        (path / "run.json").write_text(json.dumps(run))
        return path

    def test_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            fc.check_system_run(self.system_run(tmp))
            for changes in ({"experiment": "T037"}, {"status": "failed"}, {"code_dirty": True},
                            {"stage": "read"},
                            {"data": [{"benchmark": "change-seq", "split": "dev",
                                       "manifest_sha256": "x"}]}):
                with self.assertRaises(fc.FormalRunError, msg=changes):
                    fc.check_system_run(self.system_run(tmp, **changes))
            smoke = self.system_run(tmp)
            (smoke / fc.SMOKE_FILE).write_text("smoke")
            with self.assertRaises(fc.FormalRunError):
                fc.check_system_run(smoke)
            with self.assertRaises(fc.FormalRunError):
                fc.check_system_run(Path(tmp) / "missing")


class SensitivityBlockDropsNothing(unittest.TestCase):
    def test_no_version_is_flagged_even_for_the_development_wording(self):
        config = load("configs/experiments/E016/extracted.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            seq = Path(tmp) / "s-rho10-L200-000"
            seq.mkdir()
            (seq / "messages.jsonl").write_text(json.dumps(
                {"message_id": "m0001", "text": "I was in Cologne from January until March."})
                + "\n")
            (seq / "events.jsonl").write_text(json.dumps(
                {"message_id": "m0001", "version": 1, "cue": {"skeleton": "past"},
                 "events": [{"type": "NewClaim", "predicate": "livesIn"}]}) + "\n")
            flags = ablation_a_extracted.flagged_versions(config, {seq.name: seq})
        self.assertEqual(flags, {seq.name: {"s1": [], "s2": []}})


if __name__ == "__main__":
    unittest.main()
