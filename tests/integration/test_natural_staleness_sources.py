"""E009: `staleness measure` on GRACE writer ingests and on corrected extractions (synthetic
run directories), entity merges in the replay, and the bootstrap intervals over histories."""

from __future__ import annotations

import json
import tempfile
import unittest
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

from grace.cli import staleness as st
from grace.config.paths import REPO_ROOT
from grace.context.memory.graph.changeset import ChangeSet
from grace.context.memory.graph.vocabulary import load_vocabulary
from grace.context.views.template_families import load_view_config
from grace.eval.analysis.metrics.natural_staleness import intervals, summarise
from grace.eval.runner.harness import rundir
from grace.eval.runner.probes import natural_staleness as ns

E002_CONFIG = REPO_ROOT / "configs" / "experiments" / "E002-rough-staleness-distribution.yaml"
E009_CONFIG = REPO_ROOT / "configs" / "experiments" / "E009-natural-staleness-distribution.yaml"
EMPTY = {"claims": [], "attributions": [], "evidence_links": [], "supersessions": []}


def claim_entries(v, i, s, p, o, speaker, message_id):
    cid = f"c{v}.{i}"
    return {
        "claims": [{"claim_id": cid, "subject": s, "predicate": p, "object": {"entity": o},
                    "scope": None, "valid_time": {"start": None, "end": None,
                                                  "expression": None}, "version": v}],
        "attributions": [{"attribution_id": f"a{v}.{i}", "claim_id": cid, "speaker": speaker,
                          "function": "inform", "report_mode": "own", "polarity": "positive",
                          "certainty": "certain", "derived": False, "message_id": message_id,
                          "version": v}],
        "evidence_links": [], "supersessions": []}


def record(history, v, entries=None, merges=()):
    return {"history_id": history, "version": v, "entries": entries or EMPTY,
            "vocabulary_version": "v1", "entity_merges": list(merges)}


# Two peers; Bob and Robert are merged at version 4 (same person).
SCRIPT = [("Ann", ("Bob", "likes", "jazz")), ("Cy", None), ("Ann", ("Robert", "likes", "rock")),
          ("Cy", "merge"), ("Ann", ("Bob", "likes", "blues"))]


def changesets(history="h1"):
    out = []
    for v, (speaker, what) in enumerate(SCRIPT, start=1):
        if what == "merge":
            out.append(record(history, v, merges=[{"equivalence_id": f"q{v}.1",
                                                   "entity_a": "Bob", "entity_b": "Robert",
                                                   "version": v}]))
        elif what:
            out.append(record(history, v, claim_entries(v, 1, *what, speaker, f"m{v}")))
        else:
            out.append(record(history, v))
    return out


def messages(history="h1"):
    return [SimpleNamespace(history_id=history, version=v, message_id=f"m{v}", speaker=speaker,
                            role="peer", text=f"message {v}", timestamp=None, segment_id="s1")
            for v, (speaker, _) in enumerate(SCRIPT, start=1)]


def write_jsonl(path: Path, records) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")


def write_ingest(root: Path, histories=("h1",), benchmark="locomo") -> Path:
    run_dir = root / "ingest"
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(json.dumps(
        {"run_id": "E007-ingest", "experiment": "E007", "stage": "ingest",
         "status": "completed"}), encoding="utf-8")
    (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump(
        {"benchmark": benchmark, "histories": list(histories)}), encoding="utf-8")
    write_jsonl(run_dir / "changesets.jsonl", [r for h in histories for r in changesets(h)])
    seed = load_vocabulary().version
    for h in histories:
        writer = {"history_id": h, "vocabulary": {
            "seed": seed, "policy": "local", "uses": {},
            "added": [{"name": "likes", "exclusive": False, "version": 1,
                       "vocabulary_version": f"{seed}+1"}]}}
        path = run_dir / "snapshot" / h / "writer" / "writer.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(writer), encoding="utf-8")
        write_jsonl(run_dir / "snapshot" / h / "log" / "messages.jsonl",
                    [{"history_id": h, "message_id": m.message_id} for m in messages(h)])
    return run_dir


def write_correction(root: Path, ingest: Path) -> Path:
    """A correction run that rejects Robert's claim (v3) and edits the v5 claim's predicate."""
    run_dir = root / "correction"
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(json.dumps(
        {"run_id": "E009-correction", "experiment": "E009", "stage": "probe",
         "status": "completed",
         "upstream": [{"run_id": "E007-ingest", "stage": "ingest", "path": ingest.as_posix(),
                       "run_json_sha256": rundir.file_sha256(ingest / "run.json")}]}),
        encoding="utf-8")
    (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump(
        {"ingest_run_id": "E007-ingest", "corrections": [], "fallback_proposals": None,
         "undecided_items_policy": "writer extraction kept"}), encoding="utf-8")
    records = changesets()
    records[2] = record("h1", 3)
    records[4]["entries"]["claims"][0]["predicate"] = "enjoysGenre"
    write_jsonl(run_dir / "changesets.jsonl", records)
    write_jsonl(run_dir / "snapshot" / "h1" / "log" / "messages.jsonl",
                [{"history_id": "h1", "message_id": m.message_id} for m in messages()])
    return run_dir


class ConfigTest(unittest.TestCase):
    def test_both_experiments_load(self):
        self.assertEqual(st.load_experiment(E002_CONFIG)["experiment"], "E002")
        e009 = st.load_experiment(E009_CONFIG)
        self.assertEqual(e009["views"]["choice_predicate"], "selectedService")
        self.assertTrue(str(st.run_root(e009)).endswith("E009/artifacts/w01-E009"))
        self.assertTrue(str(st.run_root(st.load_experiment(E002_CONFIG)))
                        .endswith("E002/artifacts/manager"))
        self.assertEqual(len(st.config_inputs(E009_CONFIG, "longmemeval-s")), 2)

    def test_extract_is_e002_only(self):
        with self.assertRaisesRegex(ValueError, "one-off extraction"):
            st.extract(E009_CONFIG, "locomo", ["http://127.0.0.1:1/v1"])


class UpstreamTest(unittest.TestCase):
    def test_writer_ingest(self):
        with tempfile.TemporaryDirectory() as tmp:
            up = st.load_upstream(write_ingest(Path(tmp), ("h1", "h2")))
        self.assertEqual((up.kind, up.benchmark, up.histories), ("writer_ingest", "locomo",
                                                                 ["h1", "h2"]))
        self.assertEqual(up.notes, {"entity_merges": 2})
        self.assertEqual(up.vocabularies["h1"]["likes"], {"exclusive": False})
        self.assertIn("livesIn", up.vocabularies["h1"])          # seed predicates are kept
        self.assertEqual(len(up.changesets["h2"]), len(SCRIPT))

    def test_corrected_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            ingest = write_ingest(Path(tmp))
            up = st.load_upstream(write_correction(Path(tmp), ingest))
            self.assertEqual((up.kind, up.benchmark, up.histories),
                             ("corrected_extraction", "locomo", ["h1"]))
            self.assertEqual(up.notes["ingest"]["run_id"], "E007-ingest")
            self.assertEqual(up.notes["predicates_added_by_corrections"], {"h1": 1})
            self.assertEqual(up.changesets["h1"][2]["entries"], EMPTY)
            # a changed ingest after the correction is refused
            (ingest / "run.json").write_text("{\"status\": \"completed\", \"run_id\": "
                                             "\"E007-ingest\", \"stage\": \"ingest\", "
                                             "\"experiment\": \"E007\"}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed since the correction"):
                st.load_upstream(Path(tmp) / "correction")

    def test_unrecognised_and_incomplete_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            ingest = write_ingest(Path(tmp))
            (ingest / "snapshot" / "h1" / "writer" / "writer.json").unlink()
            with self.assertRaisesRegex(ValueError, "no writer state"):
                st.load_upstream(ingest)
            data = json.loads((ingest / "run.json").read_text(encoding="utf-8"))
            (ingest / "run.json").write_text(json.dumps(data | {"status": "failed"}),
                                             encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not completed"):
                st.load_upstream(ingest)


class MergeTest(unittest.TestCase):
    def replay(self, full_check):
        base = replace(load_view_config(), instantiation_threshold=1, state_speaker=None)
        vocabulary = ns.vocabulary_from({"likes": {"exclusive": False}}, "test")
        css = [ChangeSet.from_record(r) for r in changesets()]
        return ns.measure_history("h1", css, messages(), vocabulary, base,
                                  ns.orientations(["Ann", "Cy"], None), benchmark="test",
                                  full_check=full_check)

    def test_merge_version_is_requeried_and_flagged(self):
        for full in (True, False):
            result = self.replay(full)
            self.assertEqual(result.soundness_violations, [], full)
            self.assertEqual(result.entity_merge_versions, 1)
            at_merge = [e for e in result.events if e["version"] == 4]
            self.assertTrue(at_merge, "the merge changes Bob's views")
            self.assertTrue(all(e["entity_merge"] for e in at_merge))
            self.assertTrue(any(e["outcome"] != "none" and not e["filtered"]
                                for e in at_merge), "merge staleness outside the filter")
            self.assertNotIn("entity_merge", {k for e in result.events if e["version"] != 4
                                              for k in e})
            summary = result.summary()
            self.assertEqual(summary["entity_merge_versions"], 1)
            totals = summarise(result.events, [{"benchmark": "test", "messages": 5, **summary}],
                               {"test": 5}, {"max_per_thousand": 1.0, "max_share": 0.1})
            self.assertEqual(totals["test"]["entity_merges"]["versions"], 1)
            self.assertGreaterEqual(totals["test"]["entity_merges"]["stale_outside_filter"], 1)


class IntervalTest(unittest.TestCase):
    @staticmethod
    def data(n_histories, answers):
        events, hist = [], []
        for i in range(n_histories):
            h = f"h{i}"
            hist.append({"benchmark": "b", "history_id": h, "messages": 100})
            for k in range(answers(i)):
                events.append({"benchmark": "b", "history_id": h, "version": k + 1,
                               "outcome": "answer", "type": "C2",
                               "marks": {"used_claims": None, "used_claims_patterns": None}})
        return events, hist

    def test_identical_histories_give_a_point(self):
        events, hist = self.data(12, lambda i: 5)
        out = intervals(events, hist, resamples=200, seed=0)["b"]
        self.assertEqual(out["intervals"]["answer_stale_per_1k_messages"], [50.0, 50.0])
        self.assertEqual(out["intervals"]["used_claims_missed_answer_share"], [1.0, 1.0])

    def test_interval_covers_the_estimate_and_is_reproducible(self):
        events, hist = self.data(30, lambda i: i % 7)
        a = intervals(events, hist, resamples=500, seed=3)["b"]["intervals"]
        b = intervals(events, hist, resamples=500, seed=3)["b"]["intervals"]
        self.assertEqual(a, b)
        point = 1000.0 * len(events) / 3000
        lo, hi = a["answer_stale_per_1k_messages"]
        self.assertLess(lo, point)
        self.assertGreater(hi, point)

    def test_few_histories_are_skipped(self):
        events, hist = self.data(2, lambda i: 3)
        out = intervals(events, hist, resamples=100, seed=0, min_histories=10)["b"]
        self.assertIn("skipped", out)


class MeasureEndToEndTest(unittest.TestCase):
    """`measure` over two upstream runs of one benchmark, with the benchmark loader and the run
    root replaced by synthetic ones."""

    def test_two_ingests_one_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            a = write_ingest(tmp / "a", ("h1",))
            b = write_ingest(tmp / "b", ("h2",))
            by_history = defaultdict(list, {h: messages(h) for h in ("h1", "h2")})
            records = SimpleNamespace(messages=[m for ms in by_history.values() for m in ms])
            config = tmp / "E009.yaml"
            data = yaml.safe_load(E009_CONFIG.read_text(encoding="utf-8"))
            data["measurement"]["processes"] = 2
            data["intervals"]["min_histories"] = 2
            config.write_text(yaml.safe_dump(data), encoding="utf-8")
            clean = rundir.CodeState("0" * 40, False)
            with mock.patch.object(st, "load_records",
                                   return_value=(records, by_history, [{"benchmark": "locomo"}])), \
                    mock.patch.object(st, "run_root", return_value=tmp / "runs"), \
                    mock.patch.object(st.rundir, "code_state", return_value=clean):
                run_dir = st.measure(config, [a, b], label="synthetic")
            run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(run["status"], "completed", run.get("failure"))
            self.assertEqual(run["n_records"], 2 * len(SCRIPT))
            self.assertEqual([u["run_id"] for u in run["upstream"]], ["E007-ingest"] * 2)
            dist = json.loads((run_dir / "distribution.json").read_text(encoding="utf-8"))
            self.assertEqual(dist["locomo"]["histories"], 2)
            self.assertEqual(dist["locomo"]["entity_merges"]["versions"], 2)
            self.assertIn("intervals", dist["locomo"]["intervals"])
            resolved = yaml.safe_load((run_dir / "resolved-config.yaml").read_text("utf-8"))
            self.assertEqual(resolved["label"], "synthetic")
            self.assertEqual([u["kind"] for u in resolved["upstream_runs"]],
                             ["writer_ingest"] * 2)


class CorrectionLabelTest(unittest.TestCase):
    """`locomo-final` labels its input from the export, not with a fixed "human-corrected"."""

    def label(self, *records):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.jsonl"
            path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
            return st.correction_label([path])

    def test_labels(self):
        agent = {"basis": "agent-agreed", "review": "pending-human"}
        human = {"basis": "agent-confirmed"}
        self.assertEqual(self.label(agent, agent),
                         "LoCoMo dev, agent correction, human review pending")
        self.assertEqual(self.label(human, {"basis": "human"}), "LoCoMo dev, human-corrected")
        self.assertIn("mixed", self.label(agent, human))
        final = (REPO_ROOT / "docs" / "research" / "annotations" / "locomo-correction"
                 / "corrections-agent-final.jsonl")
        self.assertEqual(st.correction_label([final]),
                         "LoCoMo dev, agent correction, human review pending")


if __name__ == "__main__":
    unittest.main()
