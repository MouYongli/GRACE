"""E017 reporting (`grace.cli.formal_multiwoz_report`, `grace.eval.analysis.metrics.
multiwoz_paired`): paired differences with the registered bootstrap routine, guard share,
stale-value use and the report written from synthetic score runs. No data file is opened and no
model is called: the gold records are synthetic and `load_records` is replaced.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import formal_multiwoz as fm
from grace.cli import formal_multiwoz_report as fr
from grace.eval.analysis.metrics import multiwoz_paired as mp
from grace.eval.analysis.metrics.ablation_a import ratio_bootstrap
from grace.eval.analysis.registered import bootstrap as registered_bootstrap

SEED, RESAMPLES = registered_bootstrap.SEED, registered_bootstrap.RESAMPLES
D = fr.ANN_D


class PairedDifference(unittest.TestCase):
    A = {"i1": 1.0, "i2": 1.0, "i3": 0.0, "i4": 1.0, "i5": 0.0}
    B = {"i1": 0.0, "i2": 1.0, "i3": 0.0, "i4": 0.0, "i5": 1.0}
    CL = {"i1": "d1", "i2": "d1", "i3": "d2", "i4": "d3", "i5": "d3"}

    def test_value_interval_and_sensitivity(self):
        r = mp.paired_difference(self.A, self.B, self.CL, self.CL, resamples=RESAMPLES, seed=SEED)
        self.assertAlmostEqual(r["difference"], 1 / 5)
        self.assertAlmostEqual(r["a"], 3 / 5)
        self.assertAlmostEqual(r["b"], 2 / 5)
        # dialogue mean differences: d1 0.5, d2 0, d3 0
        self.assertAlmostEqual(r["macro_difference"], 0.5 / 3)
        self.assertEqual((r["dialogues_a_higher"], r["dialogues_b_higher"],
                          r["dialogues_equal"]), (1, 0, 2))
        # leave d1 out: 0 / 3; leave d2 out: 1 / 4; leave d3 out: 1 / 3
        self.assertEqual(r["leave_one_dialogue_out"], [0.0, 1 / 3])
        self.assertEqual((r["n"], r["dialogues"], r["small"]), (5, 3, True))
        # the interval is the registered routine on one unit per item, denominator 1
        keys = sorted(self.A)
        direct = ratio_bootstrap({k: self.A[k] - self.B[k] for k in keys}, dict.fromkeys(keys, 1.0),
                                 self.CL, resamples=RESAMPLES, seed=SEED)
        self.assertEqual(r["ci95"], list(direct["ci95"]))
        self.assertEqual((r["seed"], r["resamples"]), (SEED, RESAMPLES))

    def test_invalid_counts(self):
        oa = dict.fromkeys(self.A, "state") | {"i3": "invalid"}
        ob = dict.fromkeys(self.A, "invalid")
        r = mp.paired_difference(self.A, self.B, self.CL, self.CL, resamples=10, seed=SEED,
                                 outputs_a=oa, outputs_b=ob)
        self.assertEqual((r["n_invalid_a"], r["n_invalid_b"]), (1, 5))

    def test_unpaired_items_and_moved_items_fail(self):
        with self.assertRaises(mp.UnpairedError):
            mp.paired_difference(self.A, {**self.B, "i6": 1.0}, self.CL,
                                 {**self.CL, "i6": "d4"}, resamples=10, seed=SEED)
        with self.assertRaises(mp.UnpairedError):
            mp.paired_difference(self.A, self.B, self.CL, {**self.CL, "i1": "d2"},
                                 resamples=10, seed=SEED)
        with self.assertRaises(ValueError):
            mp.paired_difference({**self.A, "i1": 2.0}, self.B, self.CL, self.CL, resamples=10,
                                 seed=SEED)

    def test_cell_summary(self):
        outputs = dict.fromkeys(self.A, "state") | {"i3": "invalid"}
        s = mp.cell_summary(self.A, self.CL, outputs, interval=True, resamples=RESAMPLES,
                            seed=SEED)
        self.assertAlmostEqual(s["value"], 3 / 5)
        self.assertAlmostEqual(s["macro"], (1 + 0 + 0.5) / 3)
        self.assertEqual((s["n"], s["n_invalid"], s["dialogues"]), (5, 1, 3))
        self.assertEqual(len(s["ci95"]), 2)

    def test_guard_share(self):
        cl = [self.CL] * 4
        tag_on, tag_off = {"i1": 1.0, "i2": 0.0, "i3": 0.0, "i4": 1.0, "i5": 0.0}, \
            dict.fromkeys(self.A, 0.0)
        guard_on = dict.fromkeys(self.A, 1.0)
        guard_off = {"i1": 0.0, "i2": 0.0, "i3": 0.0, "i4": 0.0, "i5": 1.0}
        s = mp.guard_share(tag_on, tag_off, guard_on, guard_off, cl, resamples=RESAMPLES,
                           seed=SEED)
        self.assertAlmostEqual(s["share"], 2 / 4)
        self.assertAlmostEqual(s["tag_gain"], 2 / 5)
        self.assertAlmostEqual(s["guard_gain"], 4 / 5)
        self.assertEqual(s["undefined_resamples"], mp.undefined_resamples(
            {k: guard_on[k] - guard_off[k] for k in self.A}, self.CL, resamples=RESAMPLES,
            seed=SEED))
        # a guard gain only in one dialogue of three: the routine keeps the other resamples
        single = mp.guard_share(tag_on, tag_off, {**guard_off, "i1": 1.0}, guard_off, cl,
                                resamples=RESAMPLES, seed=SEED)
        self.assertAlmostEqual(single["undefined_resamples"] / RESAMPLES, (2 / 3) ** 3, delta=0.02)
        zero = mp.guard_share(tag_on, tag_off, guard_on, guard_on, cl, resamples=10, seed=SEED)
        self.assertIsNone(zero["share"])
        with self.assertRaises(mp.UnpairedError):
            mp.guard_share(tag_on, tag_off, guard_on, {"i1": 0.0}, cl, resamples=10, seed=SEED)


class ConfigAndContrasts(unittest.TestCase):
    def setUp(self):
        self.config = fm.load_config()

    def test_the_decided_analysis_block(self):
        self.assertEqual(fr.check_config(self.config), {"resamples": RESAMPLES, "seed": SEED})
        for key, value in (("bootstrap_seed", 0), ("bootstrap", "paired_bootstrap"),
                           ("stale_value", "other"), ("over_marking", "run")):
            bad = {**self.config, "analysis": {**self.config["analysis"], key: value}}
            with self.assertRaises(fr.ReportError):
                fr.check_config(bad)

    def test_contrasts(self):
        c = fr.contrasts(self.config)
        others = [s for s in fr.systems_order(self.config)
                  if s not in ("grace", "guard-projection")]
        for s in others:
            self.assertIn("GRACE - each system", c[f"grace - {s}"]["families"])
        self.assertEqual(c["grace - graph-noguard-bi"]["families"],
                         ["GRACE - each system", "guard on - off"])
        self.assertEqual(c["tagged - rrf"]["families"], ["tag gain"])
        self.assertEqual(c["slots-noguard-single - never-write"]["families"],
                         ["arm - never-write rule"])
        self.assertEqual(c["graph-noguard-single - slots-noguard-single"]["families"],
                         ["graph - slots"])
        self.assertEqual(c["slots-noguard-bi - slots-noguard-single"]["families"],
                         ["bi-temporal - single time"])
        supplement = sorted(k for k, v in c.items() if v["supplement"])
        self.assertEqual(supplement, ["guard-projection - never-write",
                                      "guard-projection - overwrite"])
        self.assertFalse(any("guard-projection" in k for k, v in c.items()
                             if not v["supplement"]))
        self.assertEqual(len(c), 13 + 3 * 3 + 1 + 7 + 2)
        self.assertEqual(fr.share_arms(self.config),
                         {"tag_on": "tagged", "tag_off": "rrf", "guard_on": "grace",
                          "guard_off": "graph-noguard-bi"})
        self.assertNotIn("slot-rows", fr.systems_order(self.config))

    def test_discover_takes_the_first_registered_score_run_of_each_cell(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def score(run_id, system, status, budget="1024"):
                d = root / fm.EXPERIMENT / run_id
                d.mkdir(parents=True)
                cell = {"stage": "score", "system": system, "setting": "b"}
                if budget:
                    cell["budget"] = budget
                (d / fm.SIDECAR).write_text(json.dumps({"cell": cell}))
                (d / "run.json").write_text(json.dumps({"run_id": run_id, "status": status,
                                                        "started_at": run_id}))
            score("E017-20261203T000001Z-aaaa", "grace", "failed")
            score("E017-20261203T000002Z-bbbb", "grace", "completed")
            score("E017-20261203T000003Z-cccc", "grace", "completed")
            score("E017-20261203T000004Z-dddd", "reactod", "completed", budget=None)
            score("E017-20261203T000005Z-eeee", "direct-state", "completed", budget="full")
            found, attempts, missing = fr.discover(root, self.config)
        self.assertEqual({k: p.name for k, p in found.items()},
                         {("b", "grace"): "E017-20261203T000002Z-bbbb",
                          ("b", "reactod"): "E017-20261203T000004Z-dddd",
                          ("b", "direct-state"): "E017-20261203T000005Z-eeee"})
        self.assertEqual(len(attempts["b:grace"]), 3)
        self.assertIn("a:grace", missing)
        self.assertIn("b:tagged", missing)
        self.assertNotIn("b:slot-rows", missing)

    def test_a_formal_report_is_never_written_into_a_formal_run_root(self):
        clean = fr.rundir.CodeState("c" * 40, False)
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            root = fm.run_root(self.config, None)
            for out, root_arg in ((root / "report", None), (root / "E017" / "r", None),
                                  (runs / "E017" / "artifacts" / "other" / "r",
                                   runs / "E017" / "artifacts" / "other")):
                argv = ["--out", str(out)] + (["--root", str(root_arg)] if root_arg else [])
                base = root.parents[2] if root_arg is None else runs
                with mock.patch.object(fr, "shared_dir", lambda name, b=base: b), \
                        mock.patch.object(fr.rundir, "code_state", lambda: clean), \
                        contextlib.redirect_stderr(io.StringIO()) as err, \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(fr.main(argv), 2)
                self.assertIn("lies in the formal run root", err.getvalue())
        default = fr.default_out(Path("/r"))
        self.assertEqual(default.parent, Path("/r/E017/analysis"))
        self.assertTrue(default.name.startswith("report-"))

    def test_a_partial_formal_report_says_so(self):
        result = {"kind": "formal-partial", "bootstrap": {"routine": "r", "resamples": 1,
                                                          "seed": 1, "cluster": "dialogue"},
                  "code_sha": "c", "code_dirty": False, "split": "held-out", "n_dialogues": 1,
                  "n_reads": 1, "not_run": [], "missing_cells": ["a:grace"], "supplement": [],
                  "cells": {}, "metrics": {"table": []}}
        table = mp.render_table(result)
        self.assertIn("Partial formal analysis", table)
        self.assertIn("cell `a:grace`: no registered score run", table)

    def test_a_formal_report_needs_committed_code(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(fr, "shared_dir", lambda name: Path(tmp)), \
                mock.patch.object(fr.rundir, "code_state",
                                  lambda: fr.rundir.CodeState("c" * 40, True)), \
                contextlib.redirect_stderr(io.StringIO()) as err, \
                contextlib.redirect_stdout(io.StringIO()):
            code = fr.main(["--out", str(Path(tmp) / "E017" / "report")])
        self.assertEqual(code, 2)
        self.assertIn("committed code", err.getvalue())


# ---------------------------------------------------------------------------------------------
# Synthetic score runs

DIALOGUES = [f"D{i}.json" for i in range(6)]
SPLIT = "dev"


def records():
    tasks, gold, derived = [], [], {}
    for h in DIALOGUES:
        for turn, ref in ((0, {"hotel-area": "north"}),
                          (2, {"hotel-area": "north", "hotel-name": "acorn guest house"})):
            tid = f"{h}:{turn}"
            tasks.append({"benchmark": "multiwoz", "split": SPLIT, "history_id": h,
                          "read_id": f"{tid}@{turn + 1}", "task_id": tid, "version": turn + 1,
                          "kind": "state", "question": None, "state_schema": "multiwoz-slots",
                          "asked_at": None, "asked_at_raw": None})
            for ann in fr.ANNOTATIONS:
                gold.append({"benchmark": "multiwoz", "split": SPLIT, "history_id": h,
                             "task_id": tid, "annotation": ann, "reference": ref,
                             "evidence_ids": None, "labels": {}})
        tid = f"{h}:2"
        derived[tid] = {"task_id": tid, "history_id": h, "annotation": D, "labels":
                        {"response": "accept"}, "reference": {
                            "retention": [{"slot": "hotel-area", "original": "north",
                                           "conflict": True, "offered": ["south"]}],
                            "paired": [{"domain": "hotel", "entity_slot": "hotel-name",
                                        "offered_entity": ["acorn guest house"],
                                        "response": "accept",
                                        "originals": {"hotel-area": "north"},
                                        "conflict_slots": ["hotel-area"]}]}}
    return tasks, gold, derived


def predictions(tasks, system):
    """good: every state right; stale: the offered area in dialogues 0-2; invalid: dialogue 5
    unreadable; the rest copy good."""
    out = []
    for t in tasks:
        h, turn = t["history_id"], t["version"] - 1
        state = {"hotel-area": "north"} if turn == 0 else {"hotel-area": "north",
                                                          "hotel-name": "acorn guest house"}
        output = "state"
        if system == "stale" and turn == 2 and DIALOGUES.index(h) < 3:
            state = {**state, "hotel-area": "south"}
        if system == "invalid" and DIALOGUES.index(h) == 5:
            state, output = None, "invalid"
        out.append({"benchmark": "multiwoz", "split": SPLIT, "history_id": h,
                    "read_id": t["read_id"], "task_id": t["task_id"], "version": t["version"],
                    "output": output, "prediction": state, "cited_ids": [], "context_ids": [],
                    "further_retrieval": False, "raw_output": None})
    return out


def write_jsonl(path: Path, rows) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def make_score(base: Path, name: str, kind: str, tasks, gold, derived,
               histories=DIALOGUES) -> Path:
    system = base / f"sys-{name}"
    system.mkdir(parents=True)
    preds = [p for p in predictions(tasks, kind) if p["history_id"] in histories]
    write_jsonl(system / "predictions.jsonl", preds)
    (system / "resolved-config.yaml").write_text(yaml.safe_dump({"histories": list(histories)}))
    (system / "run.json").write_text(json.dumps({"run_id": f"sys-{name}", "stage": "system",
                                                 "status": "completed", "code_sha": "c" * 40,
                                                 "seed": 0}))
    score = base / f"score-{name}"
    score.mkdir()
    write_jsonl(score / "derived-gold.jsonl", derived.values())
    (score / "resolved-config.yaml").write_text("stage: score\n")
    wanted = set(histories)
    items = fr.cell_items(preds, [t for t in tasks if t["history_id"] in wanted], [],
                          [g for g in gold if g["history_id"] in wanted], derived)
    summary = {m: {"value": sum(v["values"].values()) / len(v["values"]),
                   "n": len(v["values"])} for m, v in items.items() if m != fr.STALE}
    (score / "summary.json").write_text(json.dumps(summary))
    data = [{"benchmark": "multiwoz", "version": v, "split": SPLIT, "manifest_sha256": "x"}
            for v in fr.ANNOTATIONS]
    (score / "run.json").write_text(json.dumps({
        "run_id": f"score-{name}", "stage": "score", "status": "completed", "code_sha": "c" * 40,
        "code_dirty": False, "seed": 0, "data": data, "upstream": [{
            "run_id": f"sys-{name}", "stage": "system", "path": system.as_posix(),
            "run_json_sha256": fr._sha256(system / "run.json")}]}))
    return score


class SmokeReport(unittest.TestCase):
    CELLS = {"grace": "good", "graph-noguard-bi": "stale", "tagged": "good", "rrf": "stale",
             "never-write": "invalid", "guard-projection": "good", "overwrite": "stale"}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name) / "runs"
        self.base = self.runs / "scratch" / "inputs"
        self.tasks, self.gold, self.derived = records()
        self.scores = {s: make_score(self.base, s, kind, self.tasks, self.gold, self.derived)
                       for s, kind in self.CELLS.items()}
        patches = [mock.patch.object(fr, "shared_dir", lambda name: self.runs),
                   mock.patch.object(fr, "load_records", self.load)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def load(self, split, histories):
        wanted = set(histories)
        self.assertEqual(split, SPLIT)
        return ([t for t in self.tasks if t["history_id"] in wanted], [],
                [g for g in self.gold if g["history_id"] in wanted])

    def report(self, out: Path, extra=(), scores=None):
        argv = ["--smoke", "--out", str(out), "--workers", "1"]
        for s, path in (scores or self.scores).items():
            argv += ["--score", f"b:{s}={path}"]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = fr.main([*argv, *extra])
        return code, err.getvalue()

    def test_report_writes_differences_share_and_stale_value(self):
        out = self.runs / "scratch" / "report"
        code, err = self.report(out)
        self.assertEqual((code, err), (0, ""))
        result = json.loads((out / "result.json").read_text())
        self.assertTrue((out / "table.md").is_file() and (out / "SMOKE.txt").is_file())
        self.assertEqual(result["kind"], "smoke")
        self.assertEqual((result["n_dialogues"], result["n_reads"]), (6, 12))
        c = result["contrasts"]["b"]["grace - graph-noguard-bi"]["metrics"]
        # stale arm loses retention and paired correctness in 3 of 6 dialogues
        self.assertAlmostEqual(c[f"retained|{D}"]["difference"], 0.5)
        self.assertAlmostEqual(c[f"paired_correct|{D}"]["difference"], 0.5)
        self.assertAlmostEqual(c["jga|2.4"]["difference"], 3 / 12)
        self.assertAlmostEqual(c[fr.STALE]["difference"], -0.5)
        self.assertEqual(c[f"retained|{D}"]["seed"], SEED)
        self.assertIn(f"retained|{D}|conflict=true", c)
        self.assertIn(f"paired_correct|{D}|domain=hotel", c)
        # the invalid dialogue counts as wrong
        nw = result["contrasts"]["b"]["grace - never-write"]["metrics"]
        self.assertAlmostEqual(nw["jga|2.2"]["difference"], 2 / 12)
        self.assertEqual(result["cells"]["b"]["never-write"]["metrics"]["jga|2.1"]["n_invalid"],
                         2)
        # stale-value use per cell, with the registered interval
        stale = result["cells"]["b"]["graph-noguard-bi"]["metrics"][fr.STALE]
        self.assertAlmostEqual(stale["value"], 0.5)
        self.assertEqual(len(stale["ci95"]), 2)
        # guard share: tag gain 0.5 / guard gain 0.5
        share = result["guard_share"]["b"]["metrics"][f"retained|{D}"]
        self.assertAlmostEqual(share["share"], 1.0)
        # missing cells, supplement, not run
        self.assertEqual(result["contrasts"]["b"]["grace - reactod"]["status"],
                         "not available (cell missing)")
        self.assertTrue(result["contrasts"]["b"]["guard-projection - overwrite"]["supplement"])
        self.assertEqual([n["status"] for n in result["not_run"]], ["not run"] * 4)
        self.assertIn("budgets 256, 512 and full", result["not_run"][0]["what"])
        self.assertIn("over-marking", result["not_run"][1]["what"])
        # inputs and checksums
        grace = result["inputs"]["b:grace"]
        self.assertEqual(grace["files_sha256"]["run.json"],
                         fr._sha256(self.scores["grace"] / "run.json"))
        self.assertEqual(grace["upstream"][0]["predictions_sha256"],
                         fr._sha256(self.base / "sys-grace" / "predictions.jsonl"))
        items = fr.cell_items(predictions(self.tasks, "good"), self.tasks, [], self.gold,
                              self.derived)
        self.assertEqual(grace["verified_metrics"], len(items) - 1)   # all but stale-value use
        self.assertEqual(result["bootstrap"]["seed"], SEED)
        table = (out / "table.md").read_text()
        self.assertIn("Not a formal analysis", table)
        self.assertIn("guard-projection - overwrite (supplement)", table)
        self.assertIn("over-marking on per-turn reads: not run", table)

    def test_parallel_workers_give_the_same_values(self):
        scores = {k: self.scores[k] for k in ("grace", "graph-noguard-bi")}
        self.assertEqual(self.report(self.runs / "scratch" / "one", scores=scores)[0], 0)
        self.assertEqual(self.report(self.runs / "scratch" / "two", ("--workers", "2"),
                                     scores=scores)[0], 0)
        one, two = (json.loads((self.runs / "scratch" / d / "result.json").read_text())
                    for d in ("one", "two"))
        self.assertEqual(one["contrasts"], two["contrasts"])
        self.assertEqual(one["cells"], two["cells"])

    def test_refusals(self):
        # a summary that the recomputation does not reproduce
        summary = self.scores["rrf"] / "summary.json"
        s = json.loads(summary.read_text())
        s["jga|2.4"]["value"] += 0.01
        summary.write_text(json.dumps(s))
        code, err = self.report(self.runs / "scratch" / "bad")
        self.assertEqual(code, 2)
        self.assertIn("rrf: jga|2.4 recomputed", err)
        self.assertFalse((self.runs / "scratch" / "bad").exists())

    def test_unpaired_cells_and_changed_upstream_are_refused(self):
        short = make_score(self.base, "short", "good", self.tasks, self.gold, self.derived,
                           DIALOGUES[:4])
        code, err = self.report(self.runs / "scratch" / "x",
                                scores={"grace": self.scores["grace"], "rrf": short})
        self.assertEqual(code, 2)
        self.assertIn("do not hold the same dialogues", err)
        (self.base / "sys-rrf" / "run.json").write_text("{}")
        code, err = self.report(self.runs / "scratch" / "y")
        self.assertEqual(code, 2)
        self.assertIn("run.json has SHA-256", err)

    def test_output_location_and_mode(self):
        code, err = self.report(self.runs / "E017" / "out")
        self.assertEqual(code, 2)
        self.assertIn("must lie inside", err)
        code, err = self.report(Path(self.tmp.name) / "elsewhere")
        self.assertIn("must lie under the runs root", err)
        (self.runs / "scratch" / "exists").mkdir(parents=True)
        code, err = self.report(self.runs / "scratch" / "exists")
        self.assertIn("never overwritten", err)
        with contextlib.redirect_stderr(io.StringIO()) as e, \
                contextlib.redirect_stdout(io.StringIO()):
            code = fr.main(["--out", str(self.runs / "E017" / "z"), "--score",
                            f"b:grace={self.scores['grace']}"])
        self.assertEqual(code, 2)
        self.assertIn("--score is for --smoke", e.getvalue())


if __name__ == "__main__":
    unittest.main()
