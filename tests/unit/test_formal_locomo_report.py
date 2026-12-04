"""E018 reporting (`grace.cli.formal_locomo_report`): which runs it takes, the paired tables,
the view hit rate, the cost manifests and what it refuses. Synthetic run directories only; no
data file is opened, no model is called and no run is made."""

import argparse
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grace.cli import formal_locomo as fl
from grace.cli import formal_locomo_report as fr
from grace.eval.analysis.registered import rows as paired
from tests.unit.test_formal_locomo import write_run


def jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def scores(values: dict[str, float]) -> list[dict]:
    return [{"read_id": r, "f1": v, "output": "answer"} for r, v in values.items()]


READS = [f"conv-{c}:q{q}@9" for c in (1, 2, 3) for q in range(4)]


class Fixture:
    """A run root with read runs of `grace` and `rrf` (setting (b)) and their score runs."""

    def __init__(self, tmp: str, config: dict):
        self.root = Path(tmp) / "root"
        self.config = config
        self.dirs = {}
        for i, (system, value, hits) in enumerate(
                (("grace", 0.6, True), ("rrf", 0.5, False))):
            cell = fr.run_cell(config, "b", system, "1024")
            resolved = {"engine_config": cell["engine_config"],
                        "model": {"model_config": cell["model_config"]},
                        "budget_tokens": cell["budget_tokens"]}
            run = write_run(self.root, f"E018-2026120{i}T000000Z-r{i}", stage=cell["stage"],
                            resolved=resolved, shared=True)
            jsonl(run / "traces" / "read.jsonl",
                  [{"read_id": r, "history_id": r.split(":")[0],
                    "view_hits": ["v1"] if hits and r.endswith("q0@9") else []}
                   for r in READS])
            score = write_run(self.root, f"E018-2026120{i}T000001Z-s{i}", stage="score",
                              shared=True, resolved={"system_run": run.name})
            jsonl(score / "scores.jsonl",
                  scores({r: value if not r.startswith("conv-3") else value - 0.1
                          for r in READS}))
            (score / "metrics.json").write_text(json.dumps({"metrics": [
                {"metric": "f1", "stratum": None, "value": value, "n_total": 12},
                {"metric": "f1", "stratum": "category=1", "value": value, "n_total": 12},
                {"metric": "evidence", "stratum": None, "value": 1.0}]}))
            self.dirs[system] = (run, score)

    def judge(self, system: str, verdicts: dict[str, str], name: str) -> None:
        """A judge run of the system's read and its judge score run (`verdicts`: read ID ->
        `correct`, `wrong` or `invalid`)."""
        run, _ = self.dirs[system]
        judge = write_run(self.root, f"E018-20261208T000000Z-j{name}", stage="judge",
                          shared=True, resolved={"upstream_run": run.name},
                          upstream=[{"run_id": run.name,
                                     "run_json_sha256": fr._sha256(run / "run.json")}])
        score = write_run(self.root, f"E018-20261208T000001Z-k{name}", stage="score",
                          shared=True, resolved={"judge": {}, "system_run": run.name,
                                                 "judge_run": judge.name})
        jsonl(score / "scores.jsonl",
              [{"read_id": r, "output": "answer", "verdict": v,
                **({} if v == "invalid" else {"judge-accuracy": float(v == "correct")})}
               for r, v in verdicts.items()])


class Discovery(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()

    def test_cells_are_every_system_and_budget_in_both_settings(self):
        cells = fr.cells(self.config)
        self.assertIn(("a", "grace", "1024"), cells)
        self.assertIn(("b", "full-history-cached", "full"), cells)
        self.assertNotIn("full-history", {c[1] for c in cells})        # D012 Log (37)
        self.assertIn(("b", "grace-no-graph", "1024"), cells)
        self.assertEqual(len(cells), 2 * sum(len(s["budgets"])
                                             for s in self.config["systems"].values()))
        self.assertEqual(fr.run_cell(self.config, "a", "grace-no-dense", "1024"),
                         {"stage": "read",
                          "engine_config": "configs/experiments/E018/arms/grace-no-dense.yaml",
                          "model_config": "configs/models/qwen3-32b.yaml",
                          "budget_tokens": 1024})

    def test_the_first_registered_runs_are_taken_and_missing_cells_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            # a later attempt of the grace cell is not taken
            run, _ = fx.dirs["grace"]
            resolved = fl._resolved(run)
            write_run(fx.root, "E018-20261209T000000Z-late", stage="read", resolved=resolved,
                      shared=True)
            found, listing, missing = fr.discover(fx.root, self.config)
            self.assertEqual(set(found), {("b", "grace", "1024"), ("b", "rrf", "1024")})
            self.assertEqual(found[("b", "grace", "1024")]["run"].name, run.name)
            self.assertEqual(len(listing["b:grace:1024"]), 2)
            self.assertIn("a:grace:1024", missing)
            self.assertIsNone(found[("b", "grace", "1024")]["judge_score"])
            inputs = fr.check_inputs(found, smoke=False, root=fx.root)
            self.assertEqual(len(inputs), 4)
            self.assertIn("scores.jsonl", inputs["b:rrf:1024:score"]["files_sha256"])

    def test_a_later_clean_run_is_taken_over_an_infrastructure_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            run, _ = fx.dirs["grace"]
            resolved = fl._resolved(run)
            failed = write_run(fx.root, "E018-20261130T000000Z-fail", stage="read",
                               resolved=resolved, shared=True, infrastructure=True)
            found, listing, _ = fr.discover(fx.root, self.config)
            self.assertEqual(found[("b", "grace", "1024")]["run"].name, run.name)
            self.assertEqual(listing["b:grace:1024"][0]["run_id"], failed.name)
            write_run(fx.root, "E018-20261130T000001Z-unct", stage="read", resolved=resolved,
                      shared=True, infrastructure=None)
            with self.assertRaisesRegex(fr.ReportError, "post-run counts"):
                fr.discover(fx.root, self.config)

    def test_a_missing_judge_is_missing_except_for_the_arms(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            _, _, missing = fr.discover(fx.root, self.config)
            self.assertIn("b:grace:1024:judge", missing)
            self.assertIn("b:rrf:1024:judge", missing)
            self.assertEqual(set(fr.NOT_JUDGED), {s for s in self.config["systems"]
                                                  if s.startswith("grace-no-")})

    def test_a_read_without_score_run_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            _, score = fx.dirs["rrf"]
            run_json = json.loads((score / "run.json").read_text())
            (score / "run.json").write_text(json.dumps({**run_json, "status": "failed"}))
            found, _, missing = fr.discover(fx.root, self.config)
            self.assertNotIn(("b", "rrf", "1024"), found)
            self.assertIn("b:rrf:1024:score", missing)


class Tables(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()

    def test_paired_differences_are_grace_minus_the_system_with_the_registered_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            found, _, missing = fr.discover(fx.root, self.config)
            result = fr.analyse(found)
            contrast = result["contrasts"]["b:grace@1024-rrf@1024"]
            self.assertEqual(contrast["f1"]["rows"], 12)
            self.assertEqual(contrast["f1"]["clusters"], 3)
            self.assertAlmostEqual(contrast["f1"]["bootstrap"]["value"], 0.1)
            self.assertEqual(contrast["f1"]["bootstrap"]["resamples"], 10_000)
            self.assertEqual(contrast["f1"]["bootstrap"]["seed"], 20261129)
            self.assertNotIn("judge", contrast)
            grace = result["systems"]["b:grace:1024"]
            self.assertAlmostEqual(grace["f1"]["mean"], (0.6 * 8 + 0.5 * 4) / 12)
            self.assertEqual(grace["categories"]["category=1"]["value"], 0.6)
            self.assertNotIn("evidence", json.dumps(grace["categories"]))
            self.assertEqual(grace["view_hits"]["reads_with_view_hit"], 3)
            self.assertEqual(grace["view_hits"]["per_history"]["conv-1"]["rate"], 0.25)
            result.update(kind="formal-partial", missing=missing, not_run=fr.NOT_RUN)
            table = fr.render_table(result)
            self.assertIn("Not the final result", table)
            self.assertIn("| (b) | grace@1024 - rrf@1024 | 12 | 0.1000 |", table)

    def test_unpaired_reads_stop_the_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            _, score = fx.dirs["rrf"]
            jsonl(score / "scores.jsonl", scores(dict.fromkeys(READS[:-1], 0.5)))
            found, _, _ = fr.discover(fx.root, self.config)
            with self.assertRaises(paired.UnpairedError):
                fr.analyse(found)

    def test_judge_pairs_are_not_computed_when_left_out_judgements_differ(self):
        a = paired.Reads({"c:q0@1": (1.0, "c", "c"), "c:q1@1": (0.0, "c", "c")},
                         frozenset({"c"}), frozenset())
        b = paired.Reads({"c:q0@1": (1.0, "c", "c")}, frozenset({"c"}), frozenset({"c:q1@1"}))
        self.assertEqual(fr.judge_pair(a, b, ("x", "y"))["status"],
                         "paired difference not computed")
        self.assertEqual(fr.judge_pair(a, a, ("x", "y"))["status"], "computed")

    def test_view_hits_only_for_engines_with_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "resolved-config.yaml").write_text("engine_config: configs/engines/rrf.yaml\n")
            jsonl(run / "traces" / "read.jsonl",
                  [{"read_id": "c:q0@1", "history_id": "c", "view_hits": []}])
            self.assertIsNone(fr.view_hits(run))              # no views: "no views", not 0
            (run / "resolved-config.yaml").write_text(
                "engine_config: configs/engines/grace.yaml\n")
            self.assertTrue(fr.has_views("configs/experiments/E018/arms/grace-no-graph.yaml"))
            self.assertFalse(fr.has_views("configs/engines/grace-append-only.yaml"))
            jsonl(run / "traces" / "read.jsonl", [{"read_id": "c:q0@1", "history_id": "c"}])
            with self.assertRaises(fr.ReportError):
                fr.view_hits(run)
            jsonl(run / "traces" / "read.jsonl",
                  [{"read_id": "c:q0@1", "history_id": "c", "view_hits": ["v", "w"]},
                   {"read_id": "c:q1@1", "history_id": "c", "view_hits": ["v"]},
                   {"read_id": "c:q2@1", "history_id": "c", "view_hits": []}])
            hits = fr.view_hits(run, {"c:q0@1": 1.0, "c:q1@1": 0.5, "c:q2@1": 0.0})
            self.assertEqual((hits["reads_with_view_hit"], hits["views_shown"],
                              hits["distinct_views"]), (2, 3, 2))
            self.assertEqual(hits["f1_with_view_hit"], {"reads": 2, "mean": 0.75})
            self.assertEqual(hits["f1_without_view_hit"], {"reads": 1, "mean": 0.0})

    def test_judge_pairs_through_the_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.judge("grace", dict.fromkeys(READS, "correct"), "g")
            fx.judge("rrf", {**dict.fromkeys(READS, "wrong"), READS[0]: "correct"}, "r")
            found, _, missing = fr.discover(fx.root, self.config)
            self.assertNotIn("b:grace:1024:judge", missing)
            fr.check_inputs(found, smoke=False, root=fx.root)
            result = fr.analyse(found)
            judge = result["contrasts"]["b:grace@1024-rrf@1024"]["judge"]
            self.assertEqual(judge["status"], "computed")
            self.assertAlmostEqual(judge["bootstrap"]["value"], 11 / 12)
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.judge("grace", {**dict.fromkeys(READS, "correct"), READS[1]: "invalid"}, "g")
            fx.judge("rrf", dict.fromkeys(READS, "correct"), "r")
            found, _, _ = fr.discover(fx.root, self.config)
            judge = fr.analyse(found)["contrasts"]["b:grace@1024-rrf@1024"]["judge"]
            self.assertEqual(judge, {"status": "paired difference not computed",
                                     "reads_left_out_for_one_system_only": 1})

    def test_a_judge_run_of_another_read_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.judge("grace", dict.fromkeys(READS, "correct"), "g")
            run, _ = fx.dirs["grace"]
            data = json.loads((run / "run.json").read_text())
            found, _, _ = fr.discover(fx.root, self.config)
            (run / "run.json").write_text(json.dumps({**data, "seed": 1}))   # changed since
            with self.assertRaisesRegex(fr.ReportError, "not the judge run"):
                fr.check_inputs(found, smoke=False, root=fx.root)

    def test_tables_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            runs = Path(tmp).resolve()
            with formal_env(fx.root, runs):
                self.assertEqual(fr.main(["tables", "--out", str(runs / "out")]), 0)
                self.assertEqual(fr.main(["tables", "--root", str(runs),
                                          "--out", str(runs / "out2")]), 2)   # not the root
            result = json.loads((runs / "out" / "result.json").read_text())
            self.assertEqual(result["kind"], "formal-partial")
            self.assertIn("b:grace:1024:judge", result["missing"])
            self.assertNotIn("b:grace-no-bm25:1024:judge", result["missing"])
            table = (runs / "out" / "table.md").read_text()
            self.assertIn("Not the final result", table)
            self.assertIn("| pending | no views |", table)             # rrf
            self.assertIn("| (b) | grace@1024 - rrf@1024 | 12 | 0.1000 |", table)


def formal_env(root: Path, runs: Path):
    """Formal mode on a synthetic run root: clean code, no preregistration problem, the run
    root and the runs root of the test."""
    import contextlib

    stack = contextlib.ExitStack()
    stack.enter_context(mock.patch.object(
        fr.rundir, "code_state", return_value=fr.rundir.CodeState("0" * 40, False)))
    stack.enter_context(mock.patch.object(fr.preregistration, "check_repo", return_value=[]))
    stack.enter_context(mock.patch.object(
        fl, "run_root", side_effect=lambda config, smoke: Path(smoke) if smoke else root))
    stack.enter_context(mock.patch.object(fr, "shared_dir", return_value=runs))
    stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
    stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
    return stack


class Cost(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()

    def test_one_manifest_per_setting_with_paths_relative_to_the_runs_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            found, _, _ = fr.discover(fx.root, self.config)
            manifest = fr.cost_manifest(found, "b", Path(tmp).resolve())
            self.assertEqual(manifest["target"], "locomo-held-out-b")
            self.assertEqual([(e["system"], e["budget"]) for e in manifest["entries"]],
                             [("grace", "1024"), ("rrf", "1024")])
            self.assertTrue(manifest["entries"][0]["runs"][0].startswith("root/E018/"))
            self.assertEqual(fr.cost_manifest(found, "a", Path(tmp).resolve())["entries"], [])

    def test_probes_name_a_registered_run_or_its_ingest(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            found, _, _ = fr.discover(fx.root, self.config)
            run, _ = fx.dirs["grace"]
            self.assertEqual(fr.probe_arg("plan,answer=b:grace", found),
                             f"plan,answer={run.resolve().as_posix()}")
            ingest = Path(tmp) / "ingest"
            data = json.loads((run / "run.json").read_text())
            (run / "run.json").write_text(json.dumps(
                {**data, "upstream": [{"stage": "ingest", "path": ingest.as_posix()}]}))
            self.assertEqual(fr.probe_arg("external=b:grace:ingest", found),
                             f"external={ingest.resolve().as_posix()}")
            for bad in ("plan=a:grace", "plan=b:mem0", "b:grace", "plan=b:grace:score"):
                with self.assertRaises(fr.ReportError, msg=bad):
                    fr.probe_arg(bad, found)

    def test_run_cost_writes_both_settings_or_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            runs = Path(tmp).resolve()
            found, _, _ = fr.discover(fx.root, self.config)
            config = runs / "cost.yaml"
            config.write_text(json.dumps({"experiment": "E018", "metrics": {}, "models": {},
                                          "cost": {"cache_imputation": {
                                              "probe": {"plan,answer": "b:grace"}}}}))
            calls = []

            def fake(argv):
                calls.append(argv)
                Path(argv[argv.index("--out") + 1]).mkdir()
                return 0
            args = argparse.Namespace(config=config, counter="none")
            with mock.patch.object(fr.quality_cost, "main", side_effect=fake):
                done = fr.run_cost(args, found, runs / "cost", runs)
            self.assertEqual(list(done["settings"]), ["b"])             # (a) has no run here
            self.assertIn("--probe", calls[0])
            self.assertTrue((runs / "cost" / "b").is_dir())
            self.assertFalse((runs / "cost.partial").exists())
            with mock.patch.object(fr.quality_cost, "main", side_effect=SystemExit("boom")):
                with self.assertRaisesRegex(fr.ReportError, "boom"):
                    fr.run_cost(args, found, runs / "cost2", runs)
            self.assertFalse((runs / "cost2").exists())
            self.assertTrue((runs / "cost2.partial").is_dir())

    def test_the_cost_config_needs_its_blocks(self):
        good = {"experiment": "E018", "cost": {"cache_imputation": {"probe": {"a": "b:grace"}}},
                "metrics": {}, "models": {}}
        fr.check_cost_config(good)
        for bad in ({**good, "experiment": "E014"}, {k: v for k, v in good.items()
                                                      if k != "models"},
                    {**good, "cost": {"cache_imputation": {"probe": ["b:grace"]}}}):
            with self.assertRaises(fr.ReportError):
                fr.check_cost_config(bad)


class Output(unittest.TestCase):
    def setUp(self):
        self.config = fl.load_accuracy()

    def args(self, **kw):
        return argparse.Namespace(**{"out": None, "smoke": False, "root": None,
                                     "command": "tables", **kw})

    def test_the_output_is_new_under_the_runs_root_and_outside_every_run_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp).resolve()
            with mock.patch.object(fl, "home", return_value=runs / "E018"):
                out = fr.resolve_out(self.args(), self.config, runs)
                self.assertEqual(out.parent, runs / "E018" / "analysis")
                self.assertTrue(out.name.startswith("tables-"))
                smoke = fr.resolve_out(self.args(smoke=True, out=runs / "scratch" / "x"),
                                       self.config, runs)
                self.assertEqual(smoke, runs / "scratch" / "x")
                for kw in ({"smoke": True},                           # smoke needs --out
                           {"out": runs / "scratch" / "x"},           # formal outside scratch
                           {"smoke": True, "out": runs / "E018" / "x"},
                           {"out": Path(tmp).parent / "elsewhere"},   # outside the runs root
                           {"out": runs / "E018" / "artifacts" / "m01-E018" / "x"}):
                    with self.assertRaises(fr.ReportError, msg=kw):
                        fr.resolve_out(self.args(**kw), self.config, runs)
                (runs / "taken").mkdir()
                with self.assertRaises(fr.ReportError):
                    fr.resolve_out(self.args(out=runs / "taken"), self.config, runs)

    def test_a_formal_report_needs_committed_code(self):
        with mock.patch.object(fr.rundir, "code_state",
                               return_value=fr.rundir.CodeState("0" * 40, True)), \
                mock.patch.object(fr, "resolve_out", return_value=Path("/nonexistent")):
            with self.assertRaisesRegex(fr.ReportError, "uncommitted"):
                fr.run(argparse.Namespace(accuracy=fl.CONFIGS["accuracy"], out=None,
                                          smoke=False, root=None, command="tables", argv=[]))


if __name__ == "__main__":
    unittest.main()
