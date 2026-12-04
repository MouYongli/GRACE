"""E018 streaming analyses (`grace.cli.streaming`): over-marking at read points by replay of a
run's change sets (D012 Log (38) (vi)) and the rebuild counts ((vii)). Scripted histories of
the natural-staleness tests; no data file, no model."""

import json
import tempfile
import unittest
from pathlib import Path

from grace.cli import streaming as st
from grace.context.memory.graph.changeset import ChangeSet
from grace.eval.runner.probes import natural_staleness as ns
from tests.integration.test_natural_staleness import MELANIE, TRIP, base_config, history


def replay(history_id, script, read_versions, roles=None):
    messages, extraction = history(history_id, script)
    vocabulary = ns.vocabulary_from(extraction.vocabulary, "test")
    speakers = list(dict.fromkeys(m.speaker for m in messages))
    if roles is None and len(speakers) != 2:
        speakers = [*speakers, "other"][:2]
    orients = ns.orientations(speakers, roles)
    sparse = [cs.to_record() for cs in extraction.changesets
              if cs.claims or cs.attributions or cs.evidence_links or cs.supersessions]
    full = st.changesets_by_version(sparse, history_id, len(messages))
    mine = st.measure_read_points(history_id, full, messages, vocabulary, base_config(),
                                  orients, read_versions)
    probe = ns.measure_history(history_id, extraction.changesets, messages, vocabulary,
                               base_config(), orients, benchmark="test", full_check=True)
    return mine, probe


def total(result, field):
    return sum(v for k, v in result["counts"].items() if k.split("|")[2] == field)


class ReadPoints(unittest.TestCase):
    def test_read_points_at_every_version_give_the_probe_counts(self):
        for name, script, roles in (("mel", MELANIE, None),
                                    ("trip", TRIP, {"user": "user", "assistant": "assistant"})):
            mine, probe = replay(name, script, range(1, len(script) + 1), roles)
            stale = [e for e in probe.events if e["outcome"] != "none"]
            self.assertEqual(sum(v for k, v in mine["counts"].items()
                                 if k.split("|")[2].startswith("stale:")), len(stale), name)
            self.assertEqual(total(mine, "missed:filter"), 0)       # the sound filter
            for strategy in ns.REPORTED:
                over = [e for e in probe.events
                        if e["outcome"] == "none" and e["marks"][strategy]]
                self.assertEqual(total(mine, f"over_marked:{strategy}"), len(over),
                                 (name, strategy))
                missed = [e for e in stale if not e["marks"][strategy]]
                self.assertEqual(total(mine, f"missed:{strategy}"), len(missed),
                                 (name, strategy))
            self.assertEqual(mine["soundness_violations"], [])
            self.assertEqual(mine["read_points"], len(script))

    def test_marks_accumulate_between_read_points(self):
        mine, _ = replay("mel", MELANIE, [8])
        every, _ = replay("mel", MELANIE, range(1, 9))
        self.assertEqual(mine["read_points"], 1)
        self.assertLessEqual(total(mine, "instances"), total(every, "instances"))
        self.assertGreater(total(mine, "instances"), 0)
        # one instance per view at the single read point
        views = total(mine, "instances")
        self.assertEqual(views, total(mine, "fresh") + sum(
            v for k, v in mine["counts"].items() if k.split("|")[2].startswith("stale:")))

    def test_summary_is_a_ratio_with_the_registered_interval(self):
        a, _ = replay("mel", MELANIE, range(1, 9))
        b, _ = replay("trip", TRIP, range(1, 6), {"user": "user", "assistant": "assistant"})
        summary = st.over_marking_summary([a, b])
        entry = summary["predicate_level"]
        self.assertEqual(entry["fresh"], total(a, "fresh") + total(b, "fresh"))
        if entry["fresh"]:
            self.assertEqual(entry["interval"]["seed"], 20261129)
            self.assertEqual(entry["interval"]["clusters"], 2)


class ChangeSets(unittest.TestCase):
    def test_versions_without_a_change_set_are_empty(self):
        cs = ChangeSet("h", 2).to_record()
        full = st.changesets_by_version([cs], "h", 3)
        self.assertEqual([c.version for c in full], [1, 2, 3])
        with self.assertRaises(ValueError):
            st.changesets_by_version([cs, cs], "h", 3)
        with self.assertRaises(ValueError):
            st.changesets_by_version([cs], "h", 1)


def streaming_run(run: Path, **changes) -> Path:
    """A development streaming system run (shape only)."""
    (run / "traces").mkdir(parents=True, exist_ok=True)
    (run / "run.json").write_text(json.dumps({"run_id": "r", "experiment": "T031",
                                              "stage": "system", "status": "completed",
                                              **changes}))
    (run / "resolved-config.yaml").write_text(
        "engine_config: configs/engines/grace.yaml\nbenchmark: locomo\n"
        "read_tasks: read_tasks.streaming.jsonl\n")
    return run


class RunChecks(unittest.TestCase):
    def test_only_completed_streaming_system_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = streaming_run(Path(tmp))
            self.assertIn("shape only", st.check_streaming_run(run)[2]["check"])
            for changes in ({"status": "failed"}, {"stage": "read"}):
                streaming_run(run, **changes)
                with self.assertRaises(SystemExit, msg=changes):
                    st.check_streaming_run(run)
            streaming_run(run)
            (run / "resolved-config.yaml").write_text("benchmark: locomo\n"
                                                      "read_tasks: read_tasks.jsonl\n")
            with self.assertRaises(SystemExit):
                st.check_streaming_run(run)

    def test_an_e018_run_must_be_the_first_registered_of_its_streaming_cell(self):
        from tests.unit.test_formal_locomo import write_run
        resolved = {"engine_config": "configs/engines/grace.yaml",
                    "model": {"model_config": "configs/models/qwen3-8b.yaml"},
                    "budget_tokens": 1024, "benchmark": "locomo",
                    "read_tasks": "read_tasks.streaming.jsonl"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            first = write_run(root, "E018-1", stage="system", resolved=resolved, shared=True)
            again = write_run(root, "E018-2", stage="system", resolved=resolved, shared=True)
            self.assertIn("first registered", st.check_streaming_run(first, root)[2]["check"])
            with self.assertRaises(SystemExit):
                st.check_streaming_run(again, root)
            failed = write_run(Path(tmp) / "f", "E018-3", stage="system", resolved=resolved,
                               shared=True, infrastructure=True)
            with self.assertRaises(SystemExit):
                st.check_streaming_run(failed, Path(tmp) / "f")
            plain = write_run(Path(tmp) / "p", "E018-4", stage="system", shared=True,
                              resolved={**resolved, "read_tasks": "read_tasks.jsonl"})
            with self.assertRaises(SystemExit):
                st.check_streaming_run(plain, Path(tmp) / "p")
            smoke = write_run(Path(tmp) / "s", "E018-5", stage="system", resolved=resolved,
                              shared=True, infrastructure=None,
                              data=[{"benchmark": "locomo", "split": "dev",
                                     "manifest_sha256": "x"}])
            (smoke / "SMOKE.txt").write_text("smoke")
            with self.assertRaises(SystemExit):              # no post-run counts
                st.check_streaming_run(smoke)


class Rebuilds(unittest.TestCase):
    def test_counts_of_the_run_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = streaming_run(Path(tmp))
            rows = [{"history_id": "h", "staleness_decisions": [
                        {"decision": "answer_stale", "action": "rebuild"},
                        {"decision": "citation_stale", "action": "patch"}]},
                    {"history_id": "h", "staleness_decisions": []}]
            (run / "traces" / "read.jsonl").write_text("".join(json.dumps(r) + "\n"
                                                               for r in rows))
            (run / "traces" / "write.jsonl").write_text(json.dumps(
                {"trigger": "read", "stale_marks": [{"level": "answer"}]}) + "\n")
            (run / "calls.jsonl").write_text(json.dumps({"call_type": "plan"}) + "\n")
            counts = st.rebuild_counts(run)
            self.assertEqual((counts["reads"], counts["rebuilds"], counts["patches"],
                              counts["render_calls"], counts["rebuild_llm_tokens"]),
                             (2, 1, 1, 0, 0))
            self.assertEqual(counts["stale_marks"], {"answer|read": 1})


if __name__ == "__main__":
    unittest.main()
