"""E015 (ablation F): frozen-vocabulary construction, readouts and the driver's arm vocabulary."""

from __future__ import annotations

import unittest

import yaml

from grace.cli import ablation_f
from grace.config.paths import REPO_ROOT
from grace.context.api import HistoryInfo, Segment
from grace.context.memory.graph.store import ClaimStore
from grace.context.memory.history.log import MessageLog
from grace.context.pipeline.update.extract import NullExtractor
from grace.context.pipeline.update.updater import Updater, WriterConfig
from grace.eval.analysis.metrics import vocabulary as vm

SEED = {"version": "v1", "predicates": {"livesIn": {"exclusive": True},
                                        "destination": {"exclusive": True}},
        "aliases": {"lives in": "livesIn"}}


def state(history: str, added: list[tuple[str, bool, int]], uses: dict[str, int],
          calls: list[dict] | None = None, aliases: list[dict] | None = None) -> dict:
    vocabulary = {"seed": "v1", "policy": "local",
                  "added": [{"name": n, "exclusive": e, "version": v,
                             "vocabulary_version": f"v1+{i + 1}"}
                            for i, (n, e, v) in enumerate(added)],
                  "uses": uses}
    if aliases:
        vocabulary["aliases"] = aliases
    out = {"history_id": history, "head": 100, "vocabulary": vocabulary}
    if calls is not None:
        out["vocabulary_maintenance"] = {"calls": calls}
    return out


class AliasRuleTest(unittest.TestCase):
    def test_tokens_and_key(self):
        self.assertEqual(vm.name_tokens("hasHobby"), ["has", "hobby"])
        self.assertEqual(vm.name_tokens("livesIn"), ["lives", "in"])
        self.assertEqual(vm.alias_key("hasHobby"), ("hobby",))
        self.assertEqual(vm.alias_key("hobbies"), ("hobby",))
        self.assertEqual(vm.alias_key("livesIn"), vm.alias_key("liveIn"))
        self.assertEqual(vm.alias_key("has"), ("has",))   # a lone auxiliary stays

    def test_tense_and_meaning_are_kept_apart(self):
        self.assertNotEqual(vm.alias_key("livedIn"), vm.alias_key("livesIn"))
        self.assertNotEqual(vm.alias_key("plansToVisit"), vm.alias_key("visited"))
        self.assertNotEqual(vm.alias_key("hasInterest"), vm.alias_key("hasHobby"))
        self.assertNotEqual(vm.alias_key("address"), vm.alias_key("addres"))   # ss kept


class FrozenVocabularyTest(unittest.TestCase):
    def setUp(self):
        self.states = [
            state("a", [("hasHobby", False, 3), ("liveIn", True, 5), ("owns", False, 9)],
                  {"hasHobby": 4, "liveIn": 1, "owns": 2}),
            state("b", [("hobbies", False, 2), ("liveIn", True, 4), ("owns", True, 6)],
                  {"hobbies": 1, "liveIn": 2, "owns": 1}),
            state("c", [("hasHobby", False, 1), ("rare", False, 1), ("owns", False, 2)],
                  {"hasHobby": 7, "rare": 1, "owns": 3}),
        ]

    def test_counts(self):
        counts = vm.added_counts(self.states)
        self.assertEqual(counts["owns"]["histories"], 3)
        self.assertEqual(counts["owns"]["uses"], 6)
        self.assertEqual(counts["owns"]["exclusive"][True], 1)

    def test_seed_and_core(self):
        built = vm.build_frozen_vocabularies(self.states, SEED, core_size=4, min_histories=2)
        seed = built["seed_aliases"]
        self.assertEqual(set(seed["predicates"]), {"livesIn", "destination"})
        self.assertEqual(seed["aliases"], {"lives in": "livesIn", "liveIn": "livesIn"})
        core = built["core_aliases"]
        # owns (3 histories) then hasHobby (2 histories, 11 uses); liveIn shares livesIn's key
        self.assertEqual(list(core["predicates"]),
                         ["livesIn", "destination", "owns", "hasHobby"])
        self.assertFalse(core["predicates"]["owns"]["exclusive"])   # 2 multi against 1 single
        self.assertEqual(core["aliases"]["liveIn"], "livesIn")
        self.assertNotIn("hobbies", core["aliases"])   # only one history: not frequent
        self.assertNotIn("rare", core["predicates"])
        self.assertEqual(built["record"]["core_added"], ["owns", "hasHobby"])

    def test_the_committed_tables_load(self):
        for name in ("seed", "core"):
            path = REPO_ROOT / "configs/experiments/E015" / f"vocabulary-{name}-aliases.yaml"
            vocabulary = ablation_f.load_arm_vocabulary(path)
            self.assertEqual(vocabulary.version, f"v1-e015-{name}")
            seed = yaml.safe_load((REPO_ROOT / "resources" / "rdf" / "predicates.yaml")
                                  .read_text("utf-8"))
            self.assertTrue(set(seed["predicates"]) <= set(vocabulary.predicates))
            self.assertLessEqual(len(vocabulary.predicates), 80)


class ReadoutTest(unittest.TestCase):
    def test_schema_growth(self):
        s = state("a", [("x", False, 10), ("y", False, 60)], {"x": 2, "y": 0, "livesIn": 3},
                  aliases=[{"alias": "z", "target": "x", "version": 30,
                            "vocabulary_version": "v1+3"}])
        g = vm.schema_growth(s, 100)
        self.assertEqual(g["added_at"], {"0.25": 1, "0.5": 1, "0.75": 2, "1": 2})
        self.assertEqual(g["aliases_at"]["0.25"], 0)
        self.assertEqual(g["aliases_at"]["0.5"], 1)
        self.assertEqual(g["distinct_used"], 2)
        self.assertEqual(g["accepted_items"], 5)

    def test_cluster_fragmentation(self):
        states = [state("a", [], {"hasHobby": 2, "likes": 1, "visited": 1}),
                  state("b", [], {"hasHobby": 3})]
        out = vm.cluster_fragmentation(states)
        self.assertEqual(out["interests"], {"histories": 2, "mean_distinct": 1.5})
        self.assertEqual(out["injury"], {"histories": 0, "mean_distinct": None})

    def test_write_cost(self):
        calls = [{"history_id": "a", "call_type": "extract", "input_tokens": 10,
                  "output_tokens": 2},
                 {"history_id": "a", "call_type": "vocabulary", "input_tokens": 5,
                  "output_tokens": 1},
                 {"history_id": "a", "call_type": "answer", "input_tokens": 99,
                  "output_tokens": 9}]
        cost = vm.write_cost(calls)["a"]
        self.assertEqual((cost["input"], cost["output"], cost["calls"]), (15, 3, 2))
        self.assertEqual(cost["by_type"]["vocabulary"]["input"], 5)

    def test_trigger_precision(self):
        def call(v, kind, outcome, used, cand="likes"):
            return {"history_id": "a", "version": v, "trigger": "unmapped",
                    "candidate": {"predicate": cand, "normalised": cand},
                    "proposal": {"kind": kind}, "outcome": outcome, "used": used}
        calls = [call(1, "alias", "committed", "hasHobby"),
                 call(2, "alias", "committed", "owns", "bought"),
                 call(3, "new", "committed", "likes"),
                 call(4, "alias", "rejected", None)]
        self.assertEqual(vm.merge_pairs(calls[2]), [])
        verdicts = {("a", 1, "likes", "hasHobby"): "same", ("a", 2, "bought", "owns"): "different"}
        tp = vm.trigger_precision(calls, verdicts)
        self.assertEqual((tp["calls"], tp["merges"], tp["merges_same"]), (4, 2, 1))
        self.assertEqual(tp["precision"], 0.25)
        self.assertEqual(tp["merge_precision"], 0.5)
        summary = vm.maintenance_summary(calls)
        self.assertEqual(summary["committed_by_kind"], {"alias": 2, "new": 1})

    def test_linking(self):
        pairs = [
            {"sequence": "s", "message_id": "m1", "gold_predicate": "livesIn",
             "writer_predicate": "livesIn", "equivalent": True},
            {"sequence": "s", "message_id": "m3", "gold_predicate": "livesIn",
             "writer_predicate": "residesIn", "equivalent": True},
            {"sequence": "s", "message_id": "m2", "gold_predicate": "livesIn",
             "writer_predicate": "livesIn", "equivalent": True},
            {"sequence": "s", "message_id": "m4", "gold_predicate": "worksIn",
             "writer_predicate": "likes", "equivalent": False},
        ]
        out = vm.linking(pairs)
        self.assertEqual(out["gold"], 0.75)
        self.assertEqual((out["repeats"], out["repeats_same"]), (2, 1))
        self.assertEqual(out["gold_predicates"], 2)


class IntervalTest(unittest.TestCase):
    def test_ratio_and_paired(self):
        r = vm.ratio_bootstrap({"a": 1, "b": 3}, {"a": 2, "b": 4}, resamples=200, seed=1)
        self.assertAlmostEqual(r["value"], 4 / 6)
        lo, hi = r["ci95"]
        self.assertTrue(0.5 <= lo <= hi <= 0.75)
        p = vm.paired_ratio_bootstrap(({"a": 2, "b": 4}, {"a": 2, "b": 4}),
                                      ({"a": 1, "b": 3}, {"a": 2, "b": 4}), resamples=200)
        self.assertAlmostEqual(p["difference"], 1 - 4 / 6)
        m = vm.paired_mean_bootstrap({"h1": 3.0, "h2": 5.0}, {"h1": 1.0, "h2": 1.0, "h3": 0.0},
                                     resamples=200)
        self.assertEqual((m["n"], m["difference"]), (2, 3.0))

    def test_f1(self):
        counts = {"x-rho1": {"gold": 10, "writer": 10, "loose": 5},
                  "y-rho1": {"gold": 10, "writer": 10, "loose": 10}}
        clusters = {"x-rho1": "x", "y-rho1": "y"}
        self.assertAlmostEqual(vm.f1_bootstrap(counts, clusters, "loose", resamples=50)["value"],
                               0.75)
        other = {k: {**v, "loose": 5} for k, v in counts.items()}
        d = vm.f1_bootstrap(counts, clusters, "loose", other=other, resamples=50)
        self.assertAlmostEqual(d["value"], 0.25)


class ArmVocabularyTest(unittest.TestCase):
    def config(self):
        return ablation_f.load_experiment(ablation_f.CONFIG)

    def updater(self):
        history = HistoryInfo("fixture", "dev", "h", None, 1, (Segment("s1", 1, 1, None, None),))
        return Updater(history, MessageLog("h"), ClaimStore("h"), NullExtractor(),
                       WriterConfig(unknown_predicates="drop"))

    def test_frozen_arm_replaces_the_seed_for_the_stage_only(self):
        import grace.context.engine as engine_module
        before = self.updater().vocabulary.seed.version
        with ablation_f.arm_vocabulary(self.config(), "frozen-core") as record:
            self.assertEqual(self.updater().vocabulary.seed.version, "v1-e015-core")
            self.assertEqual(engine_module.load_vocabulary().version, "v1-e015-core")
            self.assertEqual(record["vocabulary_version"], "v1-e015-core")
            self.assertEqual(len(record["vocabulary_sha256"]), 64)
        self.assertEqual(self.updater().vocabulary.seed.version, before)
        self.assertEqual(engine_module.load_vocabulary().version, before)

    def test_other_arms_change_nothing(self):
        with ablation_f.arm_vocabulary(self.config(), "local") as record:
            self.assertIsNone(record["vocabulary"])
            self.assertEqual(self.updater().vocabulary.seed.version, "v1")

    def test_restored_even_on_error(self):
        with self.assertRaises(RuntimeError):
            with ablation_f.arm_vocabulary(self.config(), "frozen-seed"):
                raise RuntimeError("stage failed")
        self.assertEqual(self.updater().vocabulary.seed.version, "v1")

    def test_extract_writes_arm_json_only_into_its_own_run(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from grace.cli import graph_quality

        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            other = parent / "E015" / "E015-20000101T000000Z-0000"   # a concurrent run

            def fake(args):
                (parent / "E015" / args.run_id).mkdir(parents=True)
                other.mkdir(parents=True)
                return 0

            with mock.patch.object(graph_quality, "extract_sequences", fake):
                ablation_f.extract_sequences(self.config(), "frozen-core", "http://x",
                                             workers=1, out_root=parent)
            own = [d for d in (parent / "E015").iterdir() if d != other]
            self.assertEqual(len(own), 1)
            self.assertTrue((own[0] / ablation_f.ARM_FILE).exists())
            self.assertFalse((other / ablation_f.ARM_FILE).exists())

    def test_reports_skip_runs_of_other_experiments(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            dirs = {}
            for name, exp in (("own", "E015"), ("reused", "E007")):
                d = Path(tmp) / name
                d.mkdir()
                (d / "run.json").write_text(json.dumps({
                    "run_id": name, "experiment": exp, "status": "completed", "code_sha": "x",
                    "config_path": "c", "config_sha256": "s", "data": [], "seed": 0,
                    "environment": {"device": "cpu"}, "command": "cmd", "upstream": [],
                    "failure": None, "n_records": 1}))
                dirs[name] = d
            manifest = {"arms": {"local": {"longmemeval-s_ingest": [str(dirs["reused"])],
                                           "locomo_ingest": [str(dirs["own"])]}}}
            summary = {"arms": {"local": {"locomo": {}, "longmemeval-s": {}}}}
            self.assertEqual(ablation_f.write_reports(manifest, summary), ["own"])
            self.assertTrue((dirs["own"] / "report.yaml").exists())
            self.assertFalse((dirs["reused"] / "report.yaml").exists())

    def test_arms_and_configs(self):
        config = self.config()
        self.assertEqual(set(config["arms"]), {"frozen-seed", "frozen-core", "local",
                                               "maintenance"})
        for arm in config["arms"]:
            self.assertTrue((REPO_ROOT / config["arms"][arm]["engine"]).is_file())
            graph = yaml.safe_load((REPO_ROOT / config["targets"]["graph"]["configs"][arm])
                                   .read_text("utf-8"))
            self.assertEqual(len(graph["sequences"]["ids"]), 25)
            WriterConfig.load(REPO_ROOT / graph["writer_config"])
        frozen = WriterConfig.load(REPO_ROOT / "configs/experiments/E015/writer-frozen.yaml")
        main = WriterConfig.load(REPO_ROOT / "configs/common/writer.yaml")
        self.assertEqual(frozen.unknown_predicates, "drop")
        self.assertEqual(frozen.__class__(**{**main.__dict__, "unknown_predicates": "drop"}),
                         frozen)


if __name__ == "__main__":
    unittest.main()
