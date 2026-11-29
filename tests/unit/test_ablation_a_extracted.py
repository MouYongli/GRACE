"""E008 (ablation A on extracted graphs): alignment, end-to-end reflection, replay and probe run.

Synthetic fixtures only: the development sequence of the E003 tests (change-seq generator,
template surface). The "writer graph" is the gold graph itself (identity), or the gold graph with
some gold claims left out of the claim map, so every expected outcome is known.
"""

from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml

from grace.cli import ablation_a as e003
from grace.cli import ablation_a_extracted as cli
from grace.config.paths import REPO_ROOT
from grace.context.memory.graph.vocabulary import load_vocabulary
from grace.context.pipeline.update.validate import LocalVocabulary
from grace.context.views.staleness import load_arms
from grace.eval.analysis.metrics import ablation_a_extracted as metrics
from grace.eval.analysis.metrics.graph import PredicateMatcher, read_graph
from grace.eval.datasets.changeseq.gold_sequence import load_gold_sequence
from grace.eval.runner.harness.rundir import CodeState
from tests.unit.test_ablation_a import SID, write_dataset, write_e005

CONFIG = REPO_ROOT / "configs" / "experiments" / "E008-ablation-a-extracted.yaml"
SOUND = ("rebuild_every_turn", "predicate_level", "claim_pattern", "claim_pattern_filters",
         "requery", "push_confirm")


def entry(row, arm):
    return metrics.arm_entry(row, arm)


def identity(seq, drop=(), unbound=()):
    claims = {c.claim_id for cs in seq.store.changesets() for c in cs.claims}
    return {"claim_map": {c: c for c in sorted(claims) if c not in drop},
            "binding_map": {b.binding_id: None if b.binding_id in unbound else
                            [b.subject, b.predicate] for b in seq.bindings}}


def write_ingest(root: Path, seq, bench: dict) -> Path:
    """A fake completed E008 ingest run whose snapshot holds the gold graph as the writer's."""
    run = root / "ingest"
    history = run / "snapshot" / SID
    seq.store.save(history / "store")
    (history / "writer").mkdir(parents=True)
    vocab = LocalVocabulary(load_vocabulary())
    (history / "writer" / "writer.json").write_text(json.dumps(
        {"history_id": SID, "head": seq.store.head, "vocabulary": vocab.to_record(),
         "failures": {}, "entity_labels": {}}), encoding="utf-8")
    files = [{"path": p.relative_to(run / "snapshot").as_posix(), "sha256": "0"}
             for p in sorted(history.rglob("*")) if p.is_file()]
    (run / "snapshot" / "manifest.json").write_text(json.dumps(
        {"histories": [{"history_id": SID, "version": seq.store.head, "files": files}]}),
        encoding="utf-8")
    (run / "run.json").write_text(json.dumps({
        "run_id": "E008-ingest", "experiment": "E008", "stage": "ingest",
        "status": "completed", "data": [{"benchmark": bench["benchmark"],
                                          "version": bench["version"],
                                          "manifest_sha256": bench["manifest_sha256"],
                                          "split": "dev"}]}), encoding="utf-8")
    return run


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.dataset = write_dataset(cls.root)
        cls.seq_dir = cls.dataset / "sequences" / SID
        cls.seq = load_gold_sequence(cls.seq_dir)
        cls.config = cli.load_experiment(CONFIG)
        cls.arms = load_arms(REPO_ROOT / cls.config["arms_config"])
        cls.vocab = LocalVocabulary(load_vocabulary())
        cls.runs = {}
        for name, schedule in (("identity", "per_turn"), ("native", "native")):
            cls.runs[name] = cls.replay(identity(cls.seq), schedule)
        stale = [r for r in cls.runs["identity"] if r["gold"] in metrics.STALE]
        changed = Counter()
        for r in stale:
            for c in metrics.gold_change(cls.seq.gold.value(r["binding_id"], r["previous"]),
                                         cls.seq.gold.value(r["binding_id"], r["version"]))[
                                             "w_plus"]:
                changed[c] += 1
        cls.dropped = sorted(changed)[:2]
        cls.unbound = stale[0]["binding_id"]
        cls.runs["degraded"] = cls.replay(identity(cls.seq, cls.dropped, [cls.unbound]),
                                          "per_turn")

    @classmethod
    def replay(cls, alignment, schedule):
        points = e003.schedule_points(cls.seq, cls.seq_dir, schedule)
        instances, _ = cli.replay_extracted(
            cls.seq, cls.seq.store, cls.vocab, alignment, points, cls.arms,
            cli.view_config(cls.config), reference_arm="requery",
            rebuild_arm="rebuild_every_turn", schedule=schedule,
            repaired=cls.config["repaired_variants"],
            flags={"s1": [points[0]], "s2": [points[0], points[-1]]})
        return instances

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_instances_cover_every_read_and_gold_binding(self):
        rows = self.runs["identity"]
        points = e003.schedule_points(self.seq, self.seq_dir, "per_turn")
        self.assertEqual(len(rows), len(points) * len(self.seq.bindings))
        self.assertTrue(all(r["bound"] for r in rows))

    def test_event_log_level_matches_labels_and_identity_graph(self):
        for name in ("identity", "native"):
            for r in self.runs[name]:
                self.assertEqual(r["gold"], r["gold_log"])
                self.assertEqual(r["gold"], entry(r, "requery")["ref"], (name, r["binding_id"]))

    def test_identity_graph_has_no_end_to_end_miss_for_sound_arms(self):
        for name in ("identity", "native"):
            stale = [r for r in self.runs[name] if r["gold"] in metrics.STALE]
            self.assertTrue(stale)
            for r in stale:
                self.assertTrue(r["q_reflects"])
                for arm in SOUND:
                    self.assertTrue(entry(r, arm)["reflects"], (arm, r["binding_id"]))
                    self.assertFalse(entry(r, arm)["missed"])
                self.assertFalse(entry(r, "never_invalidate@repaired")["reflects"])

    def test_degraded_alignment_gives_extraction_induced_misses_only(self):
        rows = self.runs["degraded"]
        stale = [r for r in rows if r["gold"] in metrics.STALE]
        unbound = [r for r in rows if r["binding_id"] == self.unbound]
        self.assertTrue(all(r["arms"]["requery"] is None for r in unbound))
        self.assertTrue(all(r["cause"] == "unbound" for r in unbound
                            if r["gold"] in metrics.STALE))
        causes = Counter(r["cause"] for r in stale if not r["q_reflects"])
        self.assertGreater(causes["add_unextracted"] + causes["citation_not_reflected"], 0)
        for r in stale:
            for arm in SOUND:
                e = entry(r, arm)
                if e is None:
                    continue
                # sound arms serve the re-query: an e2e miss is always extraction-induced
                self.assertEqual(bool(e["reflects"]), bool(r["q_reflects"]), arm)

    def test_sensitivity_flags_mark_intervals(self):
        rows = self.runs["identity"]
        first = min(r["version"] for r in rows)
        self.assertTrue(all(r["s1"] == (r["version"] == first) for r in rows))
        self.assertTrue(all(r["s2"] >= r["s1"] for r in rows))


class AlignmentTest(unittest.TestCase):
    def test_identity_writer_graph_aligns_to_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dataset = write_dataset(root)
            seq_dir = dataset / "sequences" / SID
            seq = load_gold_sequence(seq_dir)
            seq.store.save(root / "w" / "store")
            graph = read_graph(root / "w")
            bindings = [json.loads(x) for x in
                        (seq_dir / "bindings.jsonl").read_text(encoding="utf-8").splitlines()]
            a = metrics.align_sequence(seq_dir, graph, bindings, PredicateMatcher("normalised"),
                                       {}, ["user", "assistant"])
            self.assertTrue(a["claim_map"])
            self.assertTrue(all(k == v for k, v in a["claim_map"].items()))
            for b in bindings:
                target = a["binding_map"][b["binding_id"]]
                if target is not None:
                    self.assertEqual(target, [b["subject"], b["predicate"]])
            self.assertEqual(a["counts"]["gold_claims"], a["counts"]["gold_claims_aligned"])

    def test_majority_is_deterministic(self):
        self.assertEqual(metrics._majority(Counter({("b", "p"): 2, ("a", "q"): 2})), ("a", "q"))
        self.assertIsNone(metrics._majority(Counter()))


class ReflectionTest(unittest.TestCase):
    BEFORE = {"ans": ["x"], "wit": [["x", [["a1", "c1"]]]], "ev": [["x", ["m1"]]]}
    AFTER = {"ans": ["y"], "wit": [["y", [["a2", "c2"]]]], "ev": [["y", ["m2"]]]}
    MENTION = {"ans": ["x"], "wit": [["x", [["a1", "c1"], ["a3", "c1"]]]],
               "ev": [["x", ["m1", "m3"]]]}

    def test_answer_change(self):
        ch = metrics.gold_change(self.BEFORE, self.AFTER)
        self.assertEqual((ch["w_plus"], ch["w_minus"]), ({"c2"}, {"c1"}))
        self.assertTrue(metrics.reflects("answer", ch, frozenset({"c2"}), frozenset()))
        self.assertFalse(metrics.reflects("answer", ch, frozenset({"c1", "c2"}), frozenset()))
        self.assertFalse(metrics.reflects("answer", ch, frozenset(), frozenset()))
        self.assertEqual(metrics.cause("answer", ch, frozenset({"c1"}), frozenset({"c1"})),
                         "add_unextracted")
        self.assertEqual(metrics.cause("answer", ch, frozenset({"c1"}),
                                       frozenset({"c1", "c2"})), "add_not_in_view")
        self.assertEqual(metrics.cause("answer", ch, frozenset({"c1", "c2"}),
                                       frozenset({"c1", "c2"})), "removal_not_reflected")
        self.assertEqual(metrics.cause("answer", ch, None, frozenset()), "unbound")

    def test_lenient_diagnostic_and_evidence_only_cause(self):
        ch = metrics.gold_change(self.BEFORE, self.AFTER)
        # writer claim w1 matched to c1 (majority) and c2: strict misses the addition of c2
        strict = metrics.view_content([(("w1",), ("m2",))], {"w1": "c1"})
        lenient = metrics.view_content_lenient([(("w1",), ("m2",))], {"w1": ["c1", "c2"]})
        self.assertFalse(metrics.reflects("answer", ch, *strict))
        self.assertFalse(metrics.reflects_lenient("answer", ch, *strict, *lenient))  # c1 kept
        strict2 = metrics.view_content([(("w2",), ("m2",))], {})
        lenient2 = metrics.view_content_lenient([(("w2",), ("m2",))], {"w2": ["c2"]})
        self.assertTrue(metrics.reflects_lenient("answer", ch, *strict2, *lenient2))
        # citation: an unaligned witness citing the new message passes the lenient test only
        mention = metrics.gold_change(self.BEFORE, self.MENTION)
        s3 = metrics.view_content([(("w9",), ("m1", "m3"))], {})
        l3 = metrics.view_content_lenient([(("w9",), ("m1", "m3"))], {})
        self.assertFalse(metrics.reflects("citation", mention, *s3))
        self.assertTrue(metrics.reflects_lenient("citation", mention, *s3, *l3))
        empty = {k: frozenset() for k in ("w_plus", "w_minus", "e_plus", "e_minus")}
        self.assertEqual(metrics.cause("answer", empty, frozenset(), frozenset()),
                         "answer_evidence_only")

    def test_citation_change_uses_claim_message_pairs(self):
        ch = metrics.gold_change(self.BEFORE, self.MENTION)
        self.assertEqual(ch["e_plus"], {("c1", "m3")})
        rows_ok = metrics.view_content([(("w1",), ("m1", "m3#char=0,19"))], {"w1": "c1"})
        rows_old = metrics.view_content([(("w1",), ("m1",))], {"w1": "c1"})
        self.assertTrue(metrics.reflects("citation", ch, *rows_ok))
        self.assertFalse(metrics.reflects("citation", ch, *rows_old))
        self.assertEqual(metrics.cause("citation", ch, rows_old[0], frozenset({"c1"})),
                         "citation_not_reflected")

    def test_end_to_end_tally(self):
        t = metrics.EndToEnd()
        row = {"gold": "answer", "q_reflects": False, "cause": "add_unextracted", "bound": True}
        t.add("s", row, {"reflects": False})
        t.add("s", {**row, "q_reflects": True, "cause": None}, {"reflects": False})
        t.add("s", {**row, "q_reflects": True, "cause": None}, {"reflects": True})
        t.add("s", {**row, "gold": "none"}, {"reflects": None})
        c = t.total()
        self.assertEqual((c["stale"], c["missed"], c["extraction"], c["detection"]),
                         (3, 2, 1, 1))
        self.assertEqual(c["cause:add_unextracted"], 1)


class ProbeRunTest(unittest.TestCase):
    def test_probe_run_writes_files_and_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dataset = write_dataset(root)
            seq = load_gold_sequence(dataset / "sequences" / SID)
            config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
            bench = config["benchmark"]["config"]
            bench["data_root"] = "fixture"
            bench["manifest_sha256"] = hashlib.sha256(
                (dataset / "MANIFEST.sha256").read_bytes()).hexdigest()
            bench["splits"]["dev"]["histories"] = [SID]
            config["comparison"]["bootstrap"]["resamples"] = 200
            config["alignment"]["predicate_match"] = "normalised"
            labels = root / "labels.csv"
            with labels.open("w", encoding="utf-8", newline="") as handle:
                w = csv.writer(handle)
                w.writerow(["item_id", "annotator", "label", "subclass", "note"])
                w.writerow([f"{SID}:m0030", "x", "missing", "", ""])
                w.writerow([f"{SID}:m0031", "x", "unnatural", "", ""])
                w.writerow([f"{SID}:U5:r01:q1", "x", "ambiguous", "", ""])
            config["sensitivity"]["agent_labels"] = labels.as_posix()
            path = root / "config.yaml"
            path.write_text(yaml.safe_dump(config), encoding="utf-8")
            ingest = write_ingest(root, seq, bench)
            run_dir, status = cli.run_probe(
                path, ingest, "per_turn", root=root / "runs", data_root=root,
                code=CodeState("a" * 40, False), command="test", processes=1,
                e005_dir=write_e005(root))
            self.assertEqual(status, "completed")
            run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(run["upstream"][0]["run_id"], "E008-ingest")
            m = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
            self.assertEqual(run["n_records"], m["instances"])
            self.assertTrue(m["soundness"]["ok"])
            self.assertEqual(m["event_log_check"]["gold_value_vs_labels_disagree"], 0)
            req = m["per_arm"]["requery"]["end_to_end"]
            self.assertEqual(req["counts"].get("missed", 0), 0)
            self.assertEqual(m["sensitivity"]["s1"]["dropped_instances"], len(seq.bindings))
            self.assertIn("graph_quality", m)
            self.assertEqual(m["shared_writer_view_instances"], 0)
            self.assertEqual(req["counts"].get("missed_lenient", 0), 0)
            align = [json.loads(x) for x in
                     (run_dir / "alignment.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(align[0]["flagged"]["s1"], [30])
            self.assertTrue(align[0]["claim_map"])
            self.assertEqual(align[0]["counts"]["writer_claims_multi_gold"], 0)
            self.assertEqual(m["narrowing"]["contrasts"][0]["same_stale_instances"], True)


if __name__ == "__main__":
    unittest.main()
