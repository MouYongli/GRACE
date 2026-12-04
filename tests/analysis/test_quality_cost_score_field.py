"""Options of `grace.cli.quality_cost` added for E019 (D012 Log (41)): `metrics.score_field` (F1
stays the default, so the E014 and E018 analyses are unchanged; a judged metric can be the quality
column), `--weightings`, `--accountings`, and the cumulative curves without a break-even baseline.
Synthetic run directories only; no tokenizer is loaded (`--counter none`)."""

import csv
import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import quality_cost
from grace.config.paths import REPO_ROOT
from tests.analysis.test_quality_cost import rec

READS = ["h1@1", "h2@1", "h3@1"]


def config(**metrics) -> dict:
    return {
        "models": {"answer": "configs/models/qwen3-8b.yaml"},
        "cost": {"c_marks": {"warm-read": 0.13}, "c_grid_steps": 4,
                 "weights": {"tokens": {}, "compute": {"Qwen/Qwen3-8B": 1.0}},
                 "cache_imputation": {"block_tokens": 16, "exempt_runs": []},
                 "baseline_for_break_even": None},
        "metrics": {"tokens_at_similar_quality": {"reference": "grace@1024", "margins": [0.01]},
                    "cumulative_over_reads": {"order": "run", "seed": 0, "budgets": [1024]},
                    "cost_per_success": {"success": "f1 >= 0.5"}, **metrics}}


class ScoreField(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name).resolve()
        run = self.runs / "E0" / "R-1"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({"run_id": "R-1", "status": "completed",
                                                  "stage": "system", "code_sha": "0" * 40}))
        calls = [asdict(rec(f"c{i}", "answer", read=r, history=r.split("@")[0]))
                 for i, r in enumerate(READS)]
        (run / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
        (run / "predictions.jsonl").write_text("".join(json.dumps(
            {"read_id": r, "history_id": r.split("@")[0], "version": 1}) + "\n" for r in READS))
        (run / "contexts.jsonl").write_text("".join(json.dumps(
            {"read_id": r, "tokens": 100}) + "\n" for r in READS))
        score = self.runs / "E0" / "S-1"
        score.mkdir()
        (score / "run.json").write_text(json.dumps({"run_id": "S-1", "status": "completed",
                                                    "stage": "score"}))
        rows = [{"read_id": "h1@1", "output": "answer", "f1": 0.9, "judge-accuracy": 0.0},
                {"read_id": "h2@1", "output": "answer", "f1": 0.2, "judge-accuracy": 1.0},
                {"read_id": "h3@1", "output": "invalid", "f1": None, "judge-accuracy": None}]
        (score / "scores.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.manifest = self.runs / "manifest.yaml"
        self.manifest.write_text(yaml.safe_dump({"target": "t", "entries": [
            {"system": "grace", "budget": 1024, "runs": ["E0/R-1"], "scores": ["E0/S-1"]}]}))

    def add_baseline(self, cached: int) -> None:
        """A full-history-cached run of the same reads (its calls report `cached` tokens) and
        its manifest entry."""
        run = self.runs / "E0" / "R-2"
        run.mkdir()
        (run / "run.json").write_text(json.dumps({"run_id": "R-2", "status": "completed",
                                                  "stage": "system", "code_sha": "0" * 40}))
        calls = [asdict(rec(f"d{i}", "answer", run="R-2", read=r, history=r.split("@")[0],
                            inp=5000, cached=cached))
                 for i, r in enumerate(READS)]
        (run / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
        for name in ("predictions.jsonl", "contexts.jsonl"):
            (run / name).write_bytes((self.runs / "E0" / "R-1" / name).read_bytes())
        entries = yaml.safe_load(self.manifest.read_text())["entries"]
        entries.append({"system": "full-history-cached", "budget": "full",
                        "runs": ["E0/R-2"], "scores": ["E0/S-1"]})
        self.manifest.write_text(yaml.safe_dump({"target": "t", "entries": entries}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, name: str, cfg: dict, *extra: str) -> Path:
        path = self.runs / f"{name}.yaml"
        path.write_text(yaml.safe_dump(cfg))
        out = self.runs / name
        with mock.patch.object(quality_cost, "shared_dir", return_value=self.runs):
            code = quality_cost.main(["--config", str(path), "--manifest", str(self.manifest),
                                      "--out", str(out), "--counter", "none", *extra])
        self.assertEqual(code, 0)
        return out

    def table(self, out: Path, name: str) -> list[list[str]]:
        with (out / name).open() as handle:
            return list(csv.reader(handle))

    def test_f1_is_the_default_and_its_output_is_unchanged(self):
        default = self.run_main("default", config())
        explicit = self.run_main("explicit", config(score_field="f1"))
        for name in ("quality.csv", "ledgers.csv", "success.csv", "similar-quality.csv"):
            self.assertEqual(self.table(default, name), self.table(explicit, name), name)
        quality = self.table(default, "quality.csv")
        self.assertEqual(quality[0][:5], ["system", "budget", "reads", "f1", "n_success"])
        self.assertAlmostEqual(float(quality[1][3]), (0.9 + 0.2 + 0.0) / 3)
        self.assertEqual(quality[1][4], "1")                     # f1 >= 0.5 once

    def test_e014_and_e018_configs_keep_f1(self):
        for path in ("configs/experiments/E014-dev-quality-cost.yaml",
                     "configs/experiments/E018/cost.yaml"):
            metrics = yaml.safe_load((REPO_ROOT / path).read_text())["metrics"]
            self.assertNotIn("score_field", metrics, path)

    def test_a_judged_metric_can_be_the_quality_column(self):
        out = self.run_main("judged", config(score_field="judge-accuracy",
                                             cost_per_success={"success": "judge-accuracy >= 1"}))
        quality = self.table(out, "quality.csv")
        self.assertEqual(quality[0][3], "judge-accuracy")
        self.assertAlmostEqual(float(quality[1][3]), 1 / 3)      # invalid output counts wrong
        self.assertEqual(quality[1][4], "1")
        self.assertEqual(self.table(out, "similar-quality.csv")[0][2], "target_judge-accuracy")
        override = self.run_main("override", config(), "--score-field", "judge-accuracy")
        self.assertEqual(self.table(override, "quality.csv")[1][3], quality[1][3])

    def test_weightings_can_be_restricted(self):
        out = self.run_main("tokens", config(), "--weightings", "tokens")
        self.assertEqual({row[8] for row in self.table(out, "quality.csv")[1:]}, {"tokens"})
        with self.assertRaises(SystemExit):
            self.run_main("bad", config(), "--weightings", "gpu")

    def test_missing_fields_are_refused_and_unparsed_judgements_leave_the_denominator(self):
        with self.assertRaisesRegex(SystemExit, "without `blind`"):
            self.run_main("missing", config(score_field="blind"))
        score = self.runs / "E0" / "S-1" / "scores.jsonl"
        rows = [json.loads(line) for line in score.read_text().splitlines()]
        rows[1].update({"verdict": "invalid", "judge-accuracy": None})
        score.write_text("".join(json.dumps(r) + "\n" for r in rows))
        out = self.run_main("unparsed", config(score_field="judge-accuracy"))
        quality = self.table(out, "quality.csv")
        self.assertEqual(quality[0][7], "n_judge_invalid")
        self.assertEqual(quality[1][2], "3")                     # reads of the run
        self.assertEqual(float(quality[1][3]), 0.0)              # 0 of the 2 scored reads
        self.assertEqual(quality[1][7], "1")
        self.assertNotIn("n_judge_invalid", self.table(self.run_main("f1", config()),
                                                       "quality.csv")[0])

    def test_accountings_can_be_restricted_and_similar_quality_follows(self):
        self.add_baseline(cached=0)                              # no cached token reported
        full = self.run_main("all", config())
        self.assertIn("imputed", {row[7] for row in self.table(full, "quality.csv")[1:]})
        out = self.run_main("reported", config(), "--accountings", "reported")
        self.assertEqual({row[7] for row in self.table(out, "quality.csv")[1:]}, {"reported"})
        self.assertEqual({row[2] for row in self.table(out, "ledgers.csv")[1:]}, {"reported"})
        self.assertEqual({row[2] for row in self.table(out, "success.csv")[1:]}, {"reported"})
        self.assertEqual({row[3] for row in self.table(out, "cumulative.csv")[1:]},
                         {"reported"})
        # the logical ledger does not depend on the accounting: same similar-quality points
        self.assertEqual(self.table(out, "similar-quality.csv"),
                         self.table(full, "similar-quality.csv"))
        self.assertGreater(len(self.table(out, "similar-quality.csv")), 1)
        with self.assertRaises(SystemExit):
            self.run_main("probe", config(), "--accountings", "probe")   # no probe given

    def test_cumulative_curves_without_a_baseline(self):
        out = self.run_main("nobase", config())
        rows = self.table(out, "cumulative.csv")
        self.assertEqual(rows[0][:3], ["system", "budget", "history_id"])
        self.assertEqual({(r[0], r[1]) for r in rows[1:]}, {("grace", "1024")})
        self.assertEqual({r[7] for r in rows[1:]}, {"run", "seed=0"})
        self.assertEqual({r[2] for r in rows[1:]}, {"h1", "h2", "h3"})
        self.assertEqual(json.loads((out / "crossings.json").read_text()), [])
        self.assertEqual(len(self.table(out, "break-even.csv")), 1)          # header only
        self.assertEqual(json.loads((out / "c-star.json").read_text()), {})

    def test_a_named_baseline_keeps_its_curves_crossings_and_break_even(self):
        named = config()
        named["cost"]["baseline_for_break_even"] = "full-history-cached"
        missing = self.run_main("missing-base", named)       # baseline not in the manifest
        self.assertEqual(len(self.table(missing, "cumulative.csv")), 1)       # header only
        self.assertEqual(json.loads((missing / "crossings.json").read_text()), [])
        self.add_baseline(cached=4000)
        named["metrics"]["cumulative_over_reads"]["budgets"] = [1024, "full"]
        out = self.run_main("base", named)
        rows = self.table(out, "cumulative.csv")[1:]
        self.assertEqual({(r[0], r[7]) for r in rows},
                         {("grace", "run"), ("grace", "seed=0"),
                          ("full-history-cached", "run")})               # baseline: run order
        crossings = json.loads((out / "crossings.json").read_text())
        self.assertTrue(crossings)
        self.assertEqual({c["system"] for c in crossings}, {"grace"})
        self.assertIn("grace@1024", json.loads((out / "c-star.json").read_text()))


if __name__ == "__main__":
    unittest.main()
