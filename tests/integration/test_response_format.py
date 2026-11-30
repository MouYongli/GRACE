"""Structured-output requests per engine (T037 Mem0 correction, user decision 2026-11-30).

Mem0's extraction calls carry Mem0's own `response_format: json_object` request through the model
port; Graphiti and rrf-tagged keep their configured `json_schema`; every other engine sends none.
Each engine config of configs/engines/ that runs here ingests the LoCoMo fixture and reads once
with the fake backend; every `chat` call through the port is recorded with its request.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grace.eval.engines.baselines import graphiti
from grace.eval.runner.harness.drive import build_engine, load_engine_config
from grace.eval.runner.harness.inputs import load_fixture
from grace.eval.runner.harness.models import FakeBackend, RecordingModel, fake_responder
from grace.llm.records import CallLedger

ROOT = Path(__file__).resolve().parents[2]
ENGINES = sorted((ROOT / "configs" / "engines").glob("*.yaml"))
EXPECTED = {"mem0": {"json_object"}, "rrf-tagged": {"json_schema"}}


def responder(messages):
    system, user = messages[0]["content"], messages[-1]["content"]
    if "slot table" in system:
        word = user.rsplit(" ", 1)[-1].strip(".!?") or "x"
        return json.dumps({"entries": [{"slot": "person.activity", "value": word,
                                        "function": "inform"}]})
    if "running summary" in system:
        return "summary of " + " ".join(user.split()[:20])
    return fake_responder(messages)


class ResponseFormatTest(unittest.TestCase):
    def test_only_structured_engines_send_a_response_format(self):
        item = load_fixture(ROOT / "tests" / "fixtures" / "benchmarks" / "locomo",
                            "streaming").histories[0]
        task = next(t for t in item.reads if t.version == 5)
        original = RecordingModel.chat
        for config in ENGINES:
            if not graphiti.runnable(config):
                continue  # needs envs/graphiti; its json_schema requests are tested there
            with self.subTest(engine=config.stem), tempfile.TemporaryDirectory() as tmp:
                seen: list = []

                def chat(model, messages, tag, *args, _seen=seen, **kwargs):
                    _seen.append((tag.call_type, kwargs.get("response_format")))
                    return original(model, messages, tag, *args, **kwargs)

                ledger = CallLedger(Path(tmp) / "calls.jsonl", "T037-20261130T000000Z-0000")
                settings = load_engine_config(config)
                if settings["engine"] == "summary":
                    settings["params"].update(recent_k=1, block_size=2)
                with mock.patch.object(RecordingModel, "chat", chat):
                    engine = build_engine(settings,
                                          RecordingModel(FakeBackend(responder), ledger),
                                          allow_no_client=True)
                    engine.open(item.history)
                    for message in item.messages:
                        engine.write(message)
                    engine.read(task, None)
                kinds = {(f or {}).get("type") for _, f in seen if f is not None}
                self.assertEqual(kinds, EXPECTED.get(config.stem, set()), seen)
                if config.stem == "mem0":
                    extraction = [f for t, f in seen if t == "external"]
                    self.assertEqual(len(extraction), len(item.messages))
                    self.assertTrue(all(f == {"type": "json_object"} for f in extraction))


if __name__ == "__main__":
    unittest.main()
