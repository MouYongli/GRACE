"""E019 part B reporting (`grace.cli.formal_longmemeval_b_report`): which runs it takes, the
judged reads, the paired tables under both judges and what it refuses. Synthetic run directories
only; no data file is opened, no model is called and no run is made."""

import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grace.cli import formal_longmemeval_b as fb
from grace.cli import formal_longmemeval_b_report as fr
from grace.eval.analysis.registered import bootstrap
from grace.eval.analysis.registered import rows as paired
from tests.unit.test_formal_longmemeval_b import write_run

CLEAN = {"infrastructure_failure": False}
HISTORIES = [f"h{i:02d}" for i in range(6)]
READS = [f"{h}@9" for h in HISTORIES]
TYPES = {h: ("knowledge-update" if i < 2 else "multi-session") for i, h in enumerate(HISTORIES)}


def jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def metrics(path: Path, metric: str, value: float) -> None:
    rows = [{"metric": metric, "stratum": None, "value": value, "n_total": 6, "n_scored": 6,
             "n_invalid": 0, "n_unknown": 1, "n_judge_invalid": 0}]
    rows += [{"metric": metric, "stratum": f"question_type={t}", "value": value, "n_total": n,
              "n_scored": n, "n_invalid": 0, "n_unknown": 0, "n_judge_invalid": 0}
             for t, n in (("knowledge-update", 2), ("multi-session", 4))]
    (path / "metrics.json").write_text(json.dumps({"metrics": rows}))


class Fixture:
    """A run root with read or system runs of a few cells, each with its official and blind
    judge runs, their judge score runs and an evidence-score run."""

    def __init__(self, tmp: str, config: dict):
        self.root = Path(tmp) / "root"
        self.config = config
        self.dirs: dict[tuple[str, str, str], dict[str, Path]] = {}
        self.n = 0

    def name(self, tag: str) -> str:
        self.n += 1
        return f"E019-20261204T{self.n:06d}Z-{tag}"

    def cell(self, reader: str, system: str, budget: str, correct: dict[str, bool],
             *, judge: bool = True, invalid_verdict: frozenset = frozenset()) -> Path:
        cell = fr.run_cell(self.config, reader, system, budget)
        resolved = {"engine_config": cell["engine_config"],
                    "model": {"model_config": cell["model_config"]},
                    "budget_tokens": cell["budget_tokens"]}
        run = write_run(self.root, self.name("run0"), stage=cell["stage"], resolved=resolved,
                        postrun=CLEAN)
        chosen = {"run": run}
        if judge:
            for short, judge_name, metric in fr.JUDGES:
                j = write_run(self.root, self.name("jdg0"), stage="judge",
                              resolved={"judge": judge_name, "upstream_run": run.name})
                s = write_run(self.root, self.name("scr0"), stage="score",
                              resolved={"judge": judge_name, "system_run": run.name,
                                        "judge_run": j.name})
                jsonl(s / "scores.jsonl", [
                    {"read_id": r, "output": "answer",
                     "verdict": "invalid" if r in invalid_verdict else
                     ("correct" if correct[r] else "incorrect"),
                     metric: None if r in invalid_verdict else float(correct[r])}
                    for r in READS])
                metrics(s, metric, sum(correct.values()) / len(correct))
                chosen[f"{short}_judge"], chosen[f"{short}_score"] = j, s
            e = write_run(self.root, self.name("evd0"), stage="score",
                          resolved={"scorer": "grace.cli.evidence_score",
                                    "upstream_run": run.name})
            (e / "metrics.json").write_text(json.dumps({"metrics": [
                {"metric": "evidence_recall", "stratum": None, "value": 0.5, "n_total": 6,
                 "n_scored": 5, "n_invalid": 1, "n_unknown": 0, "n_judge_invalid": 0}]}))
            chosen["evidence"] = e
        self.dirs[(reader, system, budget)] = chosen
        return run


def answers(*right: str) -> dict[str, bool]:
    return {r: r.split("@")[0] in right for r in READS}


class Discovery(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()

    def test_cells_are_every_system_reader_and_budget_of_the_config(self):
        cells = fr.cells(self.config)
        self.assertEqual(len(cells), 53)               # 45 reads + 6 rrf + 2 full history
        self.assertIn(("qwen3-8b", "summary-rewrite", "256"), cells)
        self.assertNotIn(("qwen3-32b", "summary-rewrite", "256"), cells)   # D012 (31)
        self.assertIn(("qwen3.5-27b", "full-history-cached", "full"), cells)
        self.assertIn(("gemma-4-31b-it", "full-history-cached", "full"), cells)
        self.assertEqual(fr.run_cell(self.config, "qwen3-32b", "mem0", "512"),
                         {"stage": "read", "engine_config": "configs/engines/mem0.yaml",
                          "model_config": "configs/models/qwen3-32b.yaml",
                          "budget_tokens": 512})
        self.assertIsNone(fr.run_cell(self.config, "gemma-4-31b-it", "full-history-cached",
                                      "full")["budget_tokens"])

    def test_the_first_registered_runs_and_their_judges_are_taken(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            run = fx.cell("qwen3-8b", "grace", "1024", answers("h00", "h01", "h02"))
            fx.cell("qwen3-8b", "rrf", "1024", answers("h00"))
            # a later attempt of the grace cell is not taken
            write_run(fx.root, "E019-20261209T000000Z-late", stage="read",
                      resolved=fb._resolved(run), postrun=CLEAN)
            found, listing, missing = fr.discover(fx.root, self.config)
            self.assertEqual(set(found), {("qwen3-8b", "grace", "1024"),
                                          ("qwen3-8b", "rrf", "1024")})
            chosen = found[("qwen3-8b", "grace", "1024")]
            self.assertEqual(chosen["run"].name, run.name)
            self.assertEqual(set(chosen), {"run", "official_judge", "official_score",
                                           "blind_judge", "blind_score", "evidence"})
            self.assertTrue(all(v is not None for v in chosen.values()))
            self.assertEqual(len(listing["qwen3-8b:grace:1024"]), 2)
            self.assertIn("qwen3-32b:grace:1024", missing)
            self.assertNotIn("qwen3-8b:grace:1024:official-judge", missing)

    def test_a_failed_first_attempt_gives_way_to_the_completed_second(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            cell = fr.run_cell(self.config, "qwen3-8b", "mem0", "256")
            resolved = {"engine_config": cell["engine_config"],
                        "model": {"model_config": cell["model_config"]},
                        "budget_tokens": cell["budget_tokens"]}
            failed = write_run(fx.root, "E019-20261203T000000Z-fail", stage="read",
                               resolved=resolved, status="failed")
            run = fx.cell("qwen3-8b", "mem0", "256", answers("h00"))
            found, listing, _ = fr.discover(fx.root, self.config)
            self.assertEqual(found[("qwen3-8b", "mem0", "256")]["run"].name, run.name)
            self.assertEqual(listing["qwen3-8b:mem0:256"][0]["run_id"], failed.name)

    def test_an_uncounted_completed_attempt_stops_the_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            run = fx.cell("qwen3-8b", "grace", "1024", answers("h00"))
            write_run(fx.root, "E019-20261203T000000Z-unct", stage="read",
                      resolved=fb._resolved(run))
            with self.assertRaisesRegex(fr.ReportError, "post-run counts"):
                fr.discover(fx.root, self.config)

    def test_missing_judges_and_evidence_are_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.cell("qwen3-8b", "grace", "1024", answers("h00"), judge=False)
            _, _, missing = fr.discover(fx.root, self.config)
            for part in ("official-judge", "blind-judge", "evidence"):
                self.assertIn(f"qwen3-8b:grace:1024:{part}", missing)

    def test_every_input_is_checked_as_the_driver_checks_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.cell("qwen3-8b", "rrf", "1024", answers("h00"))
            found, _, _ = fr.discover(fx.root, self.config)
            with mock.patch.object(fb, "check_upstream",
                                   side_effect=lambda p, *a, **k: fb._run_json(p)) as up, \
                    mock.patch.object(fb, "check_judge_run") as jr, \
                    mock.patch.object(fb, "population", return_value=HISTORIES):
                inputs = fr.check_inputs(found, self.config, smoke=False, root=fx.root)
            self.assertEqual(len(inputs), 6)
            self.assertEqual(up.call_count, 6)
            self.assertEqual(jr.call_count, 2)
            self.assertIn("scores.jsonl",
                          inputs["qwen3-8b:rrf:1024:official_score"]["files_sha256"])
            with mock.patch.object(fb, "check_upstream",
                                   side_effect=fb.FormalRunError("not first registered")), \
                    mock.patch.object(fb, "population", return_value=HISTORIES):
                with self.assertRaisesRegex(fr.ReportError, "not first registered"):
                    fr.check_inputs(found, self.config, smoke=False, root=fx.root)


class JudgedReads(unittest.TestCase):
    def test_the_cluster_of_a_read_is_its_history(self):
        reads = fr.judge_reads([
            {"read_id": "gpt4_2f8be40d@474", "output": "answer", "verdict": "correct",
             "official-judge-accuracy": 1.0},
            {"read_id": "e831120c@481", "output": "unknown", "verdict": None,
             "official-judge-accuracy": 0.0},
            {"read_id": "aae3761f@485", "output": "invalid", "verdict": None,
             "official-judge-accuracy": None},
            {"read_id": "b1@3", "output": "answer", "verdict": "invalid",
             "official-judge-accuracy": None}], "official-judge-accuracy")
        self.assertEqual(reads.values["gpt4_2f8be40d@474"], (1.0, "gpt4_2f8be40d",
                                                             "gpt4_2f8be40d"))
        self.assertEqual(reads.values["e831120c@481"][0], 0.0)     # unknown: scored wrong
        self.assertEqual(reads.values["aae3761f@485"][0], 0.0)     # invalid output: wrong
        self.assertEqual(reads.left_out, frozenset({"b1@3"}))      # unparsable judgement
        self.assertEqual(len(reads.histories), 4)

    def test_malformed_records_are_errors(self):
        with self.assertRaises(paired.InputShapeError):
            fr.judge_reads([{"read_id": "no-version", "output": "answer"}], "judge-accuracy")
        with self.assertRaises(paired.InputShapeError):
            fr.judge_reads([{"read_id": "h@1", "output": "answer", "verdict": "correct"}],
                           "judge-accuracy")
        with self.assertRaises(paired.UnpairedError):
            fr.judge_reads([{"read_id": "h@1", "output": "answer", "verdict": "correct",
                             "judge-accuracy": 1.0}] * 2, "judge-accuracy")


class Tables(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()

    def test_pairs_are_grace_minus_system_with_the_registered_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.cell("qwen3-8b", "grace", "1024", answers("h00", "h01", "h02", "h03"))
            fx.cell("qwen3-8b", "rrf", "1024", answers("h00", "h01"))
            fx.cell("qwen3-8b", "grace", "256", answers("h00"))
            fx.cell("qwen3.5-27b", "full-history-cached", "full", answers("h00", "h05"))
            found, _, _ = fr.discover(fx.root, self.config)
            result = fr.analyse(found, HISTORIES)
            s = result["systems"]["qwen3-8b:grace:1024"]
            self.assertAlmostEqual(s["official"]["mean"], 4 / 6)
            self.assertEqual(s["blind"]["copied"]["question_type=multi-session"]["n_total"], 4)
            self.assertEqual(s["evidence"]["copied"]["evidence_recall"]["all"]["n_scored"], 5)
            c = result["contrasts"]["qwen3-8b:grace@1024-rrf@1024"]
            for short in ("official", "blind"):
                self.assertEqual(c[short]["status"], "computed")
                self.assertAlmostEqual(c[short]["bootstrap"]["value"], 2 / 6)
                self.assertEqual(c[short]["bootstrap"]["seed"], bootstrap.SEED)
                self.assertEqual(c[short]["bootstrap"]["resamples"], bootstrap.RESAMPLES)
                self.assertEqual(c[short]["clusters"], 6)
            expected = bootstrap.mean_interval(
                READS, [1.0 if r[:3] in ("h02", "h03") else 0.0 for r in READS],
                HISTORIES, HISTORIES)
            self.assertEqual(c["official"]["bootstrap"]["ci95"], expected["ci95"])
            # budgets pair with the same budget; no GRACE pair of a reader without GRACE
            self.assertNotIn("qwen3-8b:grace@1024-grace@256", result["contrasts"])
            full = result["contrasts"]["qwen3.5-27b:grace@1024-full-history-cached@full"]
            self.assertTrue(full["status"].startswith("no pair"))
            table = fr.render_table({**result, "kind": "smoke", "missing": [],
                                     "not_run": fr.NOT_RUN})
            self.assertIn("grace@1024 - rrf@1024 | 0.3333 |", table)
            self.assertIn("no pair", table)

    def test_a_full_row_pairs_with_grace_at_1024_of_the_same_reader(self):
        self.assertEqual(fr.reference_of(("qwen3-8b", "full-history-cached", "full")),
                         ("qwen3-8b", "grace", "1024"))
        self.assertEqual(fr.reference_of(("qwen3-32b", "mem0", "512")),
                         ("qwen3-32b", "grace", "512"))
        self.assertIsNone(fr.reference_of(("qwen3-32b", "grace", "512")))

    def test_differing_left_out_judgements_give_no_difference(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.cell("qwen3-32b", "grace", "512", answers("h00", "h01"),
                    invalid_verdict=frozenset({"h02@9"}))
            fx.cell("qwen3-32b", "slot-table", "512", answers("h00"))
            found, _, _ = fr.discover(fx.root, self.config)
            result = fr.analyse(found, HISTORIES)
            c = result["contrasts"]["qwen3-32b:grace@512-slot-table@512"]
            self.assertEqual(c["official"]["status"], "paired difference not computed")
            self.assertEqual(c["official"]["reads_left_out_for_one_system_only"], 1)
            self.assertEqual(result["systems"]["qwen3-32b:grace:512"]["official"]["left_out"],
                             1)

    def test_a_run_that_does_not_cover_the_population_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, self.config)
            fx.cell("qwen3-8b", "grace", "1024", answers("h00"))
            found, _, _ = fr.discover(fx.root, self.config)
            with self.assertRaisesRegex(fr.ReportError, "not the 7 of the population"):
                fr.analyse(found, HISTORIES + ["h99"])


class Refusals(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()

    def args(self, **changes):
        base = {"command": "tables", "out": None, "smoke": False, "root": None}
        base.update(changes)
        return argparse.Namespace(**base)

    def test_out_is_new_under_the_runs_root_and_outside_the_run_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp).resolve()
            with mock.patch.object(fb, "shared_dir", return_value=runs):
                (runs / "E019" / "analysis" / "old").mkdir(parents=True)
                with self.assertRaisesRegex(fr.ReportError, "never overwritten"):
                    fr.resolve_out(self.args(out=runs / "E019" / "analysis" / "old"),
                                   self.config, runs)
                with self.assertRaisesRegex(fr.ReportError, "under the runs root"):
                    fr.resolve_out(self.args(out=Path("/elsewhere/x")), self.config, runs)
                inside = fb.run_root(self.config, None) / "tables"
                with self.assertRaisesRegex(fr.ReportError, "run root"):
                    fr.resolve_out(self.args(out=inside), self.config, runs)
                with self.assertRaisesRegex(fr.ReportError, "must lie inside"):
                    fr.resolve_out(self.args(out=runs / "E019" / "x", smoke=True),
                                   self.config, runs)
                out = fr.resolve_out(self.args(), self.config, runs)
                self.assertEqual(out.parent, runs / "E019" / "analysis")

    def test_a_formal_report_needs_committed_code(self):
        dirty = mock.Mock(dirty=True, sha="0" * 40)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(fr.rundir, "code_state", return_value=dirty), \
                mock.patch.object(fr, "shared_dir", return_value=Path(tmp).resolve()):
            code = fr.main(["tables", "--out", str(Path(tmp) / "E019" / "analysis" / "t")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
