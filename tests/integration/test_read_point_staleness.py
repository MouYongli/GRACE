"""E009 read-point bound: staleness of hit views under the citation-based strategies, and the
totals over reads.

The scripted history is E002's violin example (tests/integration/test_natural_staleness.py):
violin at 1, clarinet at 3 (a new match: both citation strategies miss it on the list view;
the count view aggregates, so only the patterns strategy marks it), the violin re-mentioned at
4, ended at 7 (a supersession of a used claim, which both strategies mark).
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from grace.cli import read_bound
from grace.config.paths import REPO_ROOT
from grace.eval.analysis.metrics import read_point_bound as metrics
from grace.eval.runner.probes import natural_staleness as ns
from grace.eval.runner.probes import read_point_staleness as rp
from tests.integration.test_natural_staleness import MELANIE, base_config, history

LIST, COUNT = "list:Melanie:playsInstrument", "count:Melanie:playsInstrument"


def replay(version, hits):
    _, extraction = history("h1", MELANIE)
    vocabulary = ns.vocabulary_from(extraction.vocabulary, "test")
    return rp.replay_history("h1", extraction.changesets, vocabulary, base_config(),
                             [rp.ReadPoint("h1@r", tuple(hits))], version)


class ReplayTest(unittest.TestCase):
    def test_new_match_missed_until_a_supersession_marks(self):
        out = replay(4, [LIST, COUNT])
        hits = {h["view_id"]: h for h in out.reads[0]["hits"]}
        self.assertEqual(hits[LIST]["arms"], {
            "used_claims/citation_only": "answer", "used_claims/engine": "answer",
            "used_claims_patterns/citation_only": "answer",
            "used_claims_patterns/engine": "answer"})
        self.assertEqual(hits[LIST]["types_answer"], ["C2"])
        self.assertEqual(hits[COUNT]["arms"]["used_claims/citation_only"], "answer")
        self.assertEqual(hits[COUNT]["arms"]["used_claims_patterns/citation_only"], "none")
        self.assertEqual(hits[COUNT]["types_answer"], ["C4"])
        self.assertEqual(out.resident["views"], 2)
        # at 8 the supersession at 7 marked both views: exact at the read under every arm
        late = replay(8, [LIST])
        self.assertEqual(set(late.reads[0]["hits"][0]["arms"].values()), {"none"})
        self.assertEqual(late.reads[0]["hits"][0]["unrefreshed_level"], "answer")

    def test_per_predicate_invalidation_and_vocabulary_following(self):
        """2026-11-29: `livesIn` is added to the vocabulary (as exclusive) at 5. A new predicate
        invalidates no view, so the engine arm equals the strategy alone on the list view (the
        clarinet at 3 is still missed at 6), and `livesIn` gets a `current` view. Under the
        former global rule (no label lookup) the change refreshed every view."""
        from dataclasses import replace

        from grace.context.memory.graph.vocabulary import PredicateSpec, Vocabulary
        from grace.context.pipeline.update.validate import LocalVocabulary
        _, extraction = history("h1", MELANIE)
        seed = Vocabulary("test", {"playsInstrument": PredicateSpec("playsInstrument", False)})
        local = LocalVocabulary(seed)
        local.add("livesIn", True, 5)
        changesets = [replace(cs, vocabulary_version="test" if cs.version < 5 else "test+1")
                      for cs in extraction.changesets]
        reads = [rp.ReadPoint("h1@r", (LIST,))]
        new = rp.replay_history("h1", changesets, seed, base_config(), reads, 6,
                                vocabularies=local.at)
        arms = new.reads[0]["hits"][0]["arms"]
        self.assertEqual(arms["used_claims/engine"], arms["used_claims/citation_only"])
        self.assertEqual(arms["used_claims/engine"], "answer")
        self.assertEqual(new.invalidations, [])
        self.assertEqual(new.vocabulary_rule_violations, [])
        self.assertIn("current:Melanie:livesIn", new.resident_view_ids)
        self.assertNotIn("list:Melanie:livesIn", new.resident_view_ids)
        self.assertEqual(new.invalidation_versions, [5])   # what the former rule did
        old = rp.replay_history("h1", changesets, seed, base_config(), reads, 6)
        self.assertEqual(old.reads[0]["hits"][0]["arms"]["used_claims/engine"], "none")
        self.assertIn("list:Melanie:livesIn", old.resident_view_ids)

    def test_unknown_hit_fails(self):
        with self.assertRaises(ValueError):
            replay(4, ["list:Caroline:playsInstrument"])

    def test_invalidation_versions(self):
        cs = [SimpleNamespace(version=v, entity_merges=m, vocabulary_version=voc)
              for v, m, voc in [(1, (), None), (2, (), "v1"), (3, (), "v1"), (4, (), "v1+1"),
                                (5, ("x",), None), (6, (), "v1+1")]]
        self.assertEqual(rp.invalidation_versions(cs), [4, 5])

    def test_reads_by_history(self):
        traces = [{"history_id": "a", "version": 9, "read_id": "a@1", "view_hits": ["v"]},
                  {"history_id": "a", "version": 9, "read_id": "a@2", "view_hits": []}]
        (version, reads), = rp.reads_by_history(traces).values()
        self.assertEqual((version, len(reads), reads[0].view_hits), (9, 2, ("v",)))
        with self.assertRaises(ValueError):
            rp.reads_by_history([*traces, {"history_id": "a", "version": 8, "read_id": "a@3",
                                           "view_hits": []}])


def read(history_id, *levels, types=("C2",)):
    hits = [{"view_id": f"list:{i}", "family": "list", "unrefreshed_level": lv,
             "arms": {"s/citation_only": lv, "s/engine": "none"},
             "types_answer": list(types) if lv == "answer" else []}
            for i, lv in enumerate(levels)]
    return {"benchmark": "b", "history_id": history_id, "read_id": history_id, "hits": hits}


class MetricsTest(unittest.TestCase):
    ARMS = ("s/citation_only", "s/engine")

    def test_summary_and_intervals(self):
        reads = [read("h0", "answer", "none"), read("h1", "citation"), read("h2"),
                 read("h3", "none")]
        hist = [{"benchmark": "b", "history_id": f"h{i}",
                 "resident": {"views": 3, "s/citation_only": {"answer": 1, "citation": 0},
                              "s/engine": {"answer": 0, "citation": 0}}} for i in range(4)]
        out = metrics.summarise(reads, hist, self.ARMS)["b"]
        self.assertEqual((out["reads"], out["reads_with_hit"], out["hits"]), (4, 3, 4))
        arm = out["arms"]["s/citation_only"]
        self.assertEqual(arm["reads_answer_stale_hit"], 1)
        self.assertEqual(arm["bound_points"], 25.0)
        self.assertEqual(arm["reads_citation_stale_hit_only"], 1)
        self.assertEqual(arm["answer_stale_hits_by_type"], {"C2": 1})
        self.assertEqual(arm["resident_views_stale_at_read"], {"answer": 4, "citation": 0})
        self.assertEqual(out["arms"]["s/engine"]["reads_answer_stale_hit"], 0)
        skipped = metrics.intervals(reads, self.ARMS, resamples=10, seed=0)
        self.assertIn("skipped", skipped["b"])
        many = [read(f"h{i}", "answer" if i % 2 else "none") for i in range(20)]
        iv = metrics.intervals(many, self.ARMS, resamples=200, seed=0)["b"]["intervals"]
        lo, hi = iv["s/citation_only"]
        self.assertTrue(0.0 <= lo <= 0.5 <= hi <= 1.0)
        self.assertEqual(iv["s/engine"], [0.0, 0.0])


class ConfigTest(unittest.TestCase):
    def test_config(self):
        config = read_bound.load_config(
            REPO_ROOT / "configs" / "experiments" / "E009-read-point-bound.yaml")
        self.assertEqual(sorted(config["inputs"]), ["locomo", "longmemeval-s"])
        for spec in config["inputs"].values():
            self.assertEqual(config["benchmarks"][spec["benchmark"]]["split"], "dev")
            self.assertTrue(all(not p.startswith("/") for p in spec["read_runs"]))


if __name__ == "__main__":
    unittest.main()
