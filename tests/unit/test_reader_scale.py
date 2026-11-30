"""E022 reader-scale driver (grace.cli.reader_scale): config resolution, a system run with the fake
backend, and the paired comparison with read-side costs over synthetic run directories."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import yaml

from grace.cli import reader_scale as rs
from grace.eval.runner.harness.models import FakeBackend
from grace.eval.runner.harness.rundir import CodeState

CODE = CodeState("0123456789abcdef0123456789abcdef01234567", False)


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.config = rs.load_experiment(rs.CONFIG)

    def test_every_planned_run_resolves(self):
        for system, spec in self.config["systems"].items():
            for target in spec["targets"]:
                p = rs.plan(self.config, target, system)
                self.assertTrue(p["engine"].exists(), p["engine"])
                self.assertIn(p["stage"], ("read", "system"))
                if p["stage"] == "read":
                    self.assertTrue(p["upstream"])
        self.assertIsNone(rs.plan(self.config, "locomo", "full-history-cached")["budget"])
        self.assertEqual(rs.plan(self.config, "locomo", "grace")["budget"], 1024)

    def test_only_the_reading_model_differs(self):
        small = rs.client_for(self.config, "qwen3-8b")
        large = rs.client_for(self.config, "qwen3-32b")
        self.assertEqual(small.model_info()["served_name"], "Qwen/Qwen3-8B")
        self.assertEqual(large.model_info()["served_name"], "Qwen/Qwen3-32B")
        self.assertEqual((small.embed_url, small.writer_url), (large.embed_url, large.writer_url))

    def test_unknown_names_fail(self):
        with self.assertRaises(ValueError):
            rs.plan(self.config, "change-seq", "mem0")
        with self.assertRaises(ValueError):
            rs.client_for(self.config, "qwen3-4b")


class RunTest(unittest.TestCase):
    def test_system_run_on_fixture_records(self):
        config = copy.deepcopy(rs.load_experiment(rs.CONFIG))
        config["targets"]["fixture"] = {"records": "tests/fixtures/benchmarks/locomo",
                                        "split": "fixture"}
        config["systems"]["bm25"] = {"engine": "configs/engines/bm25.yaml",
                                     "targets": {"fixture": {"stage": "system"}}}
        with tempfile.TemporaryDirectory() as tmp:
            result = rs.run(config, "fixture", "bm25", "qwen3-8b", out_root=Path(tmp), code=CODE,
                            backend_factory=lambda c: FakeBackend(prefix_caching=c))
            self.assertEqual(result.status, "completed", result.failure)
            run = json.loads((result.run_dir / "run.json").read_text())
            self.assertEqual(run["experiment"], "E022")
            self.assertEqual(run["stage"], "system")


def _write_run(root: Path, run_id: str, stage: str, *, upstream=None, extra=None):
    d = root / run_id
    d.mkdir(parents=True)
    run = {"run_id": run_id, "stage": stage, "status": "completed", "code_sha": CODE.sha,
           "code_dirty": False, "upstream": upstream or [], "n_records": 4}
    (d / "run.json").write_text(json.dumps(run))
    (d / "resolved-config.yaml").write_text(yaml.safe_dump(extra or {}))
    return d


def _call(i, read, call_type, category, model, inp, out, cached=0):
    return {"call_id": f"c{i}", "run_id": "R", "history_id": read.split(":")[0], "read_id": read,
            "version": 1, "call_type": call_type, "trigger": "read", "category": category,
            "model": f"{model}@x", "attempt": 1, "status": "ok", "input_tokens": inp,
            "output_tokens": out, "cached_input_tokens": cached, "gpu_seconds": None,
            "latency_ms": 1.0, "prompt_sha256": None}


class CompareTest(unittest.TestCase):
    READS = ["conv-a:q0@9", "conv-a:q1@9", "conv-b:q0@9", "conv-b:q1@9"]

    def arm(self, root: Path, name: str, f1: list[float], model: str, plan_tokens: int,
            engine: str = "grace", reads: list[str] | None = None):
        up = _write_run(root, f"{name}-run", "read",
                        extra={"engine_config": f"configs/engines/{engine}.yaml",
                               "engine": {"engine": engine}, "budget_tokens": 1024,
                               "model": {"served_name": model}})
        calls = []
        for i, r in enumerate(self.READS):
            if plan_tokens:
                calls.append(_call(2 * i, r, "plan", "U", model, plan_tokens, 0))
            calls.append(_call(2 * i + 1, r, "answer", "A", model, 100, 0, cached=50))
        (up / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
        score = _write_run(root, f"{name}-score", "score",
                           upstream=[{"run_id": f"{name}-run", "path": up.as_posix()}])
        (score / "scores.jsonl").write_text("".join(
            json.dumps({"read_id": r, "f1": v, "output": "answer"}) + "\n"
            for r, v in zip(reads or self.READS, f1, strict=True)))
        return score

    def test_pairs_and_costs(self):
        config = rs.load_experiment(rs.CONFIG)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dirs = {"grace@qwen3-8b": self.arm(root, "g8", [0, 1, 0, 1], "Qwen/Qwen3-8B", 300),
                    "grace@qwen3-32b": self.arm(root, "g32", [1, 1, 0, 1], "Qwen/Qwen3-32B", 300),
                    "rrf@qwen3-8b": self.arm(root, "r8", [0, 1, 0, 0], "Qwen/Qwen3-8B", 0,
                                             engine="rrf"),
                    "rrf@qwen3-32b": self.arm(root, "r32", [1, 1, 1], "Qwen/Qwen3-32B", 0,
                                              engine="rrf", reads=self.READS[:3])}
            summary = rs.compare(config, "locomo", dirs, root / "out")
            self.assertTrue((root / "out" / "summary.json").exists())
        self.assertEqual(set(summary["paired"]), {
            "grace@qwen3-32b - grace@qwen3-8b", "rrf@qwen3-32b - rrf@qwen3-8b",
            "grace@qwen3-8b - rrf@qwen3-8b", "grace@qwen3-32b - rrf@qwen3-32b"})
        self.assertAlmostEqual(summary["paired"]["grace@qwen3-32b - grace@qwen3-8b"]
                               ["read"]["difference"], 0.25)
        self.assertAlmostEqual(summary["paired"]["grace@qwen3-32b - rrf@qwen3-32b"]
                               ["read"]["difference"], -1 / 3)
        self.assertEqual(summary["paired"]["grace@qwen3-32b - rrf@qwen3-32b"]
                         ["dropped_by_pairing"], {"grace@qwen3-32b": 1, "rrf@qwen3-32b": 0})
        # (g32 - r32) - (g8 - r8) over the 3 shared reads: (0, 0, -1) - (0, 0, 0)
        did = summary["difference_in_differences"]
        key = "(grace - rrf)@qwen3-32b - (grace - rrf)@qwen3-8b"
        self.assertEqual(did[key]["n_reads"], 3)
        self.assertAlmostEqual(did[key]["read"]["difference"], (0 + 0 - 1) / 3 - 0)
        cost = summary["arms"]["grace@qwen3-32b"]["cost"]
        self.assertEqual(cost["read_side_per_read"]["logical"], 400)
        self.assertEqual(cost["read_side_per_read"]["computed"], 350)
        self.assertEqual(cost["read_side_per_read"]["weighted"], 1600)
        self.assertAlmostEqual(cost["planner_share_logical"], 0.75)
        self.assertEqual(summary["arms"]["rrf@qwen3-8b"]["cost"]["planner_share_logical"], 0.0)

    def test_reader_pair_with_different_engine_fails(self):
        config = rs.load_experiment(rs.CONFIG)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dirs = {"grace@qwen3-8b": self.arm(root, "g8", [0, 1, 0, 1], "Qwen/Qwen3-8B", 300),
                    "grace@qwen3-32b": self.arm(root, "g32", [1, 1, 0, 1], "Qwen/Qwen3-32B", 300,
                                                engine="grace-template")}
            with self.assertRaisesRegex(ValueError, "engine_sha256"):
                rs.compare(config, "locomo", dirs, root / "out")

    def test_judge_accuracy_and_restriction(self):
        config = rs.load_experiment(rs.CONFIG)
        reads = ["h1@5", "h2@5", "h3@5"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dirs = {}
            # GRACE arms score h1, h2; rrf arms also h3. A judge-invalid verdict ("J") is left
            # out; an invalid prediction ("I") counts as 0.
            for name, arm, vals in (("g8", "grace@qwen3-8b", [0.0, 1.0]),
                                    ("g32", "grace@qwen3-32b", [1.0, "J"]),
                                    ("r8", "rrf@qwen3-8b", [0.0, 0.0, 1.0]),
                                    ("r32", "rrf@qwen3-32b", [1.0, "I", 1.0])):
                d = self.arm(root, name, [0.0] * 4, "Qwen/Qwen3-8B", 0,
                             engine="grace" if arm.startswith("grace") else "rrf")
                rows = []
                for r, v in zip(reads, vals, strict=False):
                    if v == "J":
                        rows.append({"read_id": r, "judge-accuracy": None, "output": "answer",
                                     "verdict": "invalid"})
                    elif v == "I":
                        rows.append({"read_id": r, "judge-accuracy": None, "output": "invalid",
                                     "verdict": None})
                    else:
                        rows.append({"read_id": r, "judge-accuracy": v, "output": "answer",
                                     "verdict": "correct" if v else "incorrect"})
                (d / "scores.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
                dirs[arm] = d
            summary = rs.compare(config, "longmemeval-s", dirs, root / "out",
                                 reads_of="grace@qwen3-8b")
        self.assertEqual(summary["arms"]["rrf@qwen3-8b"]["n_reads"], 3)
        self.assertEqual(summary["restricted"]["rrf@qwen3-8b"], {"n_before": 3, "n_after": 2})
        self.assertEqual(summary["restricted"]["grace@qwen3-32b"],
                         {"n_before": 1, "n_after": 1})
        self.assertAlmostEqual(summary["arms"]["rrf@qwen3-32b"]["restricted"]["accuracy"], 0.5)
        rrf = summary["paired"]["rrf@qwen3-32b - rrf@qwen3-8b"]
        self.assertEqual(rrf["n_reads"], 2)
        self.assertAlmostEqual(rrf["read"]["difference"], 0.5)
        g = summary["paired"]["grace@qwen3-32b - grace@qwen3-8b"]
        self.assertEqual(g["dropped_by_pairing"], {"grace@qwen3-32b": 0, "grace@qwen3-8b": 1})
        self.assertEqual(summary["inputs"]["grace@qwen3-32b"]["verdicts"],
                         {"correct": 1, "invalid": 1})
        self.assertEqual(summary["arms"]["rrf@qwen3-32b"]["n_reads"], 3)
        self.assertAlmostEqual(summary["arms"]["rrf@qwen3-32b"]["accuracy"], 2 / 3)


if __name__ == "__main__":
    unittest.main()
