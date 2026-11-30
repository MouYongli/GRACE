"""T037: one natural form for dates and times in every context the answering LLM sees.

The formatter (`api.render_time`, `api.render_times`) and one context per system: every engine
config in configs/engines/ that runs without its own environment, read over the LoCoMo fixture
(segment times only), plus Mem0's read rendering, Graphiti's edge rendering, GRACE's state lines
and the answer prompt's current date.
"""

import json
import re
import tempfile
import unittest
from pathlib import Path

from grace.context import api
from grace.context.pipeline.assembly.items import Item
from grace.context.pipeline.assembly.layout import line, serialise
from grace.eval.engines.baselines import graphiti
from grace.eval.runner.harness.answer import messages_for
from grace.eval.runner.harness.drive import build_engine, load_engine_config
from grace.eval.runner.harness.inputs import load_fixture
from grace.eval.runner.harness.models import FakeBackend, RecordingModel
from grace.llm.records import CallLedger

ROOT = Path(__file__).resolve().parents[2]
ENGINES = sorted((ROOT / "configs" / "engines").glob("*.yaml"))
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
SESSION_1, SESSION_2 = "8 May 2023, 13:56", "28 August 2023, 10:00"


class RenderTime(unittest.TestCase):
    def test_dates_and_times(self):
        cases = {
            "2023-05-08": "8 May 2023",
            "2023-05-08T13:56": "8 May 2023, 13:56",
            "2023-05-08T13:56:00": "8 May 2023, 13:56",
            "2023-05-08T09:05:07": "8 May 2023, 09:05:07",
            "2023-05-08T13:56:07.25": "8 May 2023, 13:56:07",
            "2023-12-31T00:00Z": "31 December 2023, 00:00 UTC",
            "2023-01-02T13:56:00+02:00": "2 January 2023, 13:56 UTC+02:00",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(api.render_time(value), expected)

    def test_other_values_unchanged(self):
        for value in (None, "unknown", "1:56 pm on 8 May, 2023", "2023-02-30", "2023-05",
                      "20230508", "2023-05-08T25:00", ""):
            with self.subTest(value=value):
                self.assertEqual(api.render_time(value), value)

    def test_tokens_in_text(self):
        self.assertEqual(api.render_times("start = 2023-05-08; end = 2023-05-10T08:30"),
                         "start = 8 May 2023; end = 10 May 2023, 08:30")
        self.assertEqual(api.render_times("moved on 2023-05-08."), "moved on 8 May 2023.")
        for text in ("id x2023-05-08", "2023-05-08x", "TR-2023-05-08", "p = 0", "2023-13-01"):
            with self.subTest(text=text):
                self.assertEqual(api.render_times(text), text)


def responder(messages):
    """Slot rows for the slot table, summaries for the summary baseline, unknown otherwise."""
    system, user = messages[0]["content"], messages[-1]["content"]
    if "slot table" in system:
        word = user.rsplit(" ", 1)[-1].strip(".!?") or "x"
        return json.dumps({"entries": [{"slot": "person.activity", "value": word,
                                        "function": "inform"}]})
    if "running summary" in system:
        return "summary of " + " ".join(user.split()[:20])
    return '{"output": "unknown"}'


class EveryEngine(unittest.TestCase):
    """One context per system over the fixture: no ISO date left, message times in the natural
    form wherever a message or a row citing one is shown."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def engine(self, config):
        ledger = CallLedger(self.dir / f"calls-{config.stem}.jsonl", "T037-20261130T000000Z-0000")
        settings = load_engine_config(config)
        if settings["engine"] == "summary":
            settings["params"].update(recent_k=1, block_size=2)
        return build_engine(settings, RecordingModel(FakeBackend(responder), ledger),
                            allow_no_client=True)

    def test_contexts(self):
        item = load_fixture(ROOT / "tests" / "fixtures" / "benchmarks" / "locomo",
                            "streaming").histories[0]
        task = next(t for t in item.reads if t.version == 5)
        checked = 0
        for config in ENGINES:
            with self.subTest(engine=config.stem):
                if not graphiti.runnable(config):
                    continue  # needs envs/graphiti; its rendering is tested below
                engine = self.engine(config)
                engine.open(item.history)
                for message in item.messages:
                    engine.write(message)
                text = engine.read(task, None).context.text
                self.assertIsNone(ISO.search(text), text)
                if "D1:" in text or "D2:" in text:
                    self.assertTrue(SESSION_1 in text or SESSION_2 in text, text)
                    checked += 1
        self.assertGreater(checked, 5)

    def test_mem0_memory_lines(self):
        engine = self.engine(ROOT / "configs" / "engines" / "mem0.yaml")
        item = load_fixture(ROOT / "tests" / "fixtures" / "benchmarks" / "locomo",
                            "streaming").histories[0]
        engine.open(item.history)
        engine.records = {"r1": {"local_id": "m1.0", "evidence_ids": ["D1:1"],
                                 "time": "2023-05-08T13:56:00"}}
        engine._search = lambda query, task: [{"id": "r1", "memory": "Mel plays violin",
                                               "score": 0.9}]
        task = next(t for t in item.reads if t.version == 5)
        context, _, _ = engine._build(task, None, None)
        self.assertEqual(context.text, f"[D1:1] ({SESSION_1}) Mel plays violin")


class OtherRenderings(unittest.TestCase):
    def test_graphiti_edge(self):
        valid = graphiti.reference_time("2023-05-08T13:56:00")
        self.assertEqual(graphiti.render_edge("Mel plays violin", ["D1:1"], valid, None),
                         f"[D1:1] (valid {SESSION_1} to unknown) Mel plays violin")

    def test_grace_lines(self):
        message = Item("D1:3", "message", "Mel: I moved on 2023-05-08.", ("D1:3",), ("D1:3",),
                       version=3, timestamp="2023-05-08T13:56:00")
        claim = Item("q1", "claim", "person = Mel; date = 2023-05-08", ("D1:3",), version=3)
        view = Item("v#1", "view", "Mel moved on 2023-05-08T13:56.", ("D1:3",), version=3)
        self.assertEqual(line(message), f"[D1:3] ({SESSION_1}) Mel: I moved on 2023-05-08.")
        self.assertEqual(line(claim), "[D1:3] person = Mel; date = 8 May 2023")
        self.assertEqual(line(view), f"[D1:3] Mel moved on {SESSION_1}.")
        self.assertEqual(line(claim, state_citations=False), "person = Mel; date = 8 May 2023")
        text = serialise([message, claim]).text
        self.assertIn("date = 8 May 2023", text)

    def test_answer_prompt_current_date(self):
        task = api.ReadTask("locomo", "dev", "h", "h:q@1", "h:q", 1, "question", "When?", None,
                            "2023-05-08T13:56:00", None)
        prompt = messages_for("[no memory]", task, None)
        self.assertIn(f"Current date: {SESSION_1}", prompt[-1]["content"])
        task = api.ReadTask("locomo", "dev", "h", "h:q@1", "h:q", 1, "question", "When?", None,
                            None, None)
        self.assertIn("Current date: 28 August 2023, 10:00",
                      messages_for("[no memory]", task, "2023-08-28T10:00")[-1]["content"])
        prompt = messages_for("[no memory]", task, None)
        self.assertIn("Current date: unknown", prompt[-1]["content"])


class DevCheckConfig(unittest.TestCase):
    def test_t037_config_mirrors_e022(self):
        from grace.cli import reader_scale as rs
        t037 = rs.load_experiment(ROOT / "configs" / "experiments" / "T037-date-rendering.yaml")
        e022 = rs.load_experiment(rs.CONFIG)
        self.assertEqual(t037["experiment"], "T037")
        for key in ("seed", "budget", "readers", "servers", "targets"):
            self.assertEqual(t037[key], e022[key], key)
        for system, spec in e022["systems"].items():
            self.assertEqual(t037["systems"][system], spec, system)


class AnswerDateForms(unittest.TestCase):
    def test_patterns(self):
        from grace.cli import date_rendering as dr
        self.assertTrue(dr.ISO_DATE.search("on 2023-05-07"))
        for text in ("7 May 2023", "May 7, 2023", "May 2023", "the week before 9 June"):
            with self.subTest(text=text):
                self.assertTrue(dr.NATURAL_DATE.search(text))
        self.assertIsNone(dr.NATURAL_DATE.search("may be soon"))
        self.assertTrue(dr.RELATIVE.search("Last week"))
        self.assertIsNone(dr.RELATIVE.search("8 May 2023"))
        self.assertEqual(dr.task_of("conv-26:q0@419"), "conv-26:q0")

    def test_outputs(self):
        from grace.cli import date_rendering as dr
        with tempfile.TemporaryDirectory() as tmp:
            dirs = {}
            rows = {"a@x": [("r1", "answer", "8 May 2023"), ("r2", "unknown", None)],
                    "a@x-e022": [("r1", "answer", "2023-05-08"), ("r2", "unknown", None),
                                 ("r3", "answer", "y")]}
            for arm, preds in rows.items():
                d = Path(tmp) / arm
                d.mkdir()
                (d / "run.json").write_text(json.dumps({"run_id": arm}))
                (d / "predictions.jsonl").write_text("".join(
                    json.dumps({"read_id": r, "output": o, "prediction": p}) + "\n"
                    for r, o, p in preds))
                dirs[arm] = d
            summary = dr.outputs(dirs, "a@x", Path(tmp) / "out")
        self.assertEqual(summary["arms"]["a@x"]["outputs"], {"answer": 1, "unknown": 1})
        self.assertEqual(summary["arms"]["a@x"]["identical_to_e022"], 1)
        self.assertEqual(summary["arms"]["a@x-e022"]["n_reads"], 2)


if __name__ == "__main__":
    unittest.main()
