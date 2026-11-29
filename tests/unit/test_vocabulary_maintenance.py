"""Pure logic of the vocabulary-maintenance call (T032): splits in `Vocabulary`, the change steps
of `LocalVocabulary`, proposal parsing and the program validation of proposals."""

from __future__ import annotations

import json
import unittest

from grace.config.paths import REPO_ROOT
from grace.context.memory.graph.vocabulary import PredicateSpec, Vocabulary, VocabularyError
from grace.context.pipeline.update.candidates import Candidates
from grace.context.pipeline.update.updater import CONFIG_FILE, WriterConfig
from grace.context.pipeline.update.validate import LocalVocabulary
from grace.context.pipeline.update.vocab import (
    MaintenanceConfig,
    Proposal,
    check_proposal,
    parse_proposal,
    vocabulary_lines,
)
from grace.llm.structured import load_schema

SEED = Vocabulary("v0", {"livesIn": PredicateSpec("livesIn", True),
                         "hasPet": PredicateSpec("hasPet", False),
                         "age": PredicateSpec("age", True)},
                  {"lives in": "livesIn"})
CONFIG = MaintenanceConfig()


class VocabularySplitTest(unittest.TestCase):
    def test_split_is_recorded_and_the_split_predicate_stays(self):
        v1 = SEED.extend("v0+1", predicates={"ageYears": True, "ageGroup": True},
                         splits={"age": ("ageYears", "ageGroup")})
        self.assertEqual(v1.splits["age"], ("ageYears", "ageGroup"))
        self.assertEqual(v1.resolve("age"), "age")        # old definitions are kept
        self.assertTrue(v1.is_exclusive("age"))
        self.assertEqual(dict(SEED.splits), {})
        with self.assertRaises(VocabularyError):          # at most one split per predicate
            v1.extend("v0+2", predicates={"ageText": False}, splits={"age": ("ageText", "x")})

    def test_malformed_splits_are_refused(self):
        for splits in ({"unknown": ("livesIn", "hasPet")}, {"age": ("livesIn",)},
                       {"age": ("age", "livesIn")}, {"age": ("livesIn", "nope")}):
            with self.subTest(splits=splits), self.assertRaises(VocabularyError):
                Vocabulary("x", SEED.predicates, {}, splits)


class LocalVocabularyStepsTest(unittest.TestCase):
    def build(self) -> LocalVocabulary:
        local = LocalVocabulary(SEED)
        local.add("plans to explore", False, 2)                                    # v0+1
        local.commit(4, aliases={"ownsPet": "hasPet"})                             # v0+2
        local.commit(6, [{"name": "allergicTo", "exclusive": False,
                          "description": "An allergy."}], {"isAllergicTo": "allergicTo"})  # v0+3
        local.commit(9, [{"name": "ageYears", "exclusive": True, "description": "Years."},
                         {"name": "ageGroup", "exclusive": True, "description": "Range."}],
                     splits={"age": ("ageYears", "ageGroup")})                     # v0+4
        return local

    def test_every_label_stays_readable(self):
        local = self.build()
        self.assertEqual(local.steps(), [("v0+1", 2), ("v0+2", 4), ("v0+3", 6), ("v0+4", 9)])
        self.assertIs(local.at("v0"), SEED)
        self.assertIn("plansToExplore", local.at("v0+1"))
        with self.assertRaises(VocabularyError):
            local.at("v0+1").resolve("ownsPet")
        self.assertEqual(local.at("v0+2").resolve("ownsPet"), "hasPet")
        self.assertNotIn("allergicTo", local.at("v0+2"))
        self.assertEqual(local.at("v0+3").resolve("isAllergicTo"), "allergicTo")
        self.assertEqual(dict(local.at("v0+3").splits), {})
        self.assertEqual(local.at("v0+4").splits["age"], ("ageYears", "ageGroup"))
        self.assertIs(local.at("v0+4"), local.current)
        with self.assertRaises(VocabularyError):
            local.at("v0+5")

    def test_aliases_resolve_in_any_surface_form(self):
        local = self.build()
        for name in ("ownsPet", "owns pet", "OwnsPet", "owns_pet"):
            with self.subTest(name=name):
                self.assertEqual(local.resolve(name), "hasPet")
        self.assertEqual(local.descriptions(), {"allergicTo": "An allergy.",
                                                "ageYears": "Years.", "ageGroup": "Range."})

    def test_record_round_trip(self):
        local = self.build()
        local.uses["hasPet"] += 3
        record = json.loads(json.dumps(local.to_record()))
        again = LocalVocabulary.from_record(SEED, record)
        for label, _ in local.steps():
            with self.subTest(label=label):
                self.assertEqual(again.at(label), local.at(label))
        self.assertEqual(again.current, local.current)
        self.assertEqual(again.uses["hasPet"], 3)
        self.assertEqual(again._next_label(), "v0+5")

    def test_record_without_maintenance_is_unchanged(self):
        """A history without calls has exactly the record keys and labels of before T032."""
        local = LocalVocabulary(SEED)
        local.add("hobby", False, 1)
        local.add("job title", True, 3)
        self.assertEqual(set(local.to_record()), {"seed", "policy", "added", "uses"})
        self.assertEqual([a["vocabulary_version"] for a in local.added], ["v0+1", "v0+2"])
        self.assertEqual(set(local.added[0]), {"name", "exclusive", "version",
                                               "vocabulary_version"})

    def test_off_path_resolves_as_before_t032(self):
        """Without maintenance aliases, a surface variant of a seed alias is not matched in its
        normalised form (review of PR #212): `plays.` stays unmapped and is added inline as
        `plays`, as on main before T032."""
        from grace.context.memory.graph.vocabulary import load_vocabulary
        local = LocalVocabulary(load_vocabulary())
        self.assertEqual(local.current.resolve("plays"), "playsInstrument")   # the seed alias
        self.assertIsNone(local.resolve("plays."))
        self.assertIsNone(local.resolve("Plays!"))
        self.assertEqual(local.resolve("Lives In"), "livesIn")
        self.assertEqual(local.add("plays.", False, 1), "plays")

    def test_a_proposal_that_redefines_is_refused(self):
        local = self.build()
        with self.assertRaises(VocabularyError):
            local.commit(10, [{"name": "hasPet", "exclusive": True}])
        self.assertEqual(local.version, "v0+4")


class ProposalTest(unittest.TestCase):
    validator = load_schema("maintain-vocabulary")

    def test_parse(self):
        p, error = parse_proposal('{"kind": "alias", "target": "hasPet", "reason": "same"}',
                                  self.validator)
        self.assertIsNone(error)
        self.assertEqual((p.kind, p.target), ("alias", "hasPet"))
        for text, reason in {
            '{"kind": "alias", "reason": "x"}': "without target",
            '{"kind": "new", "name": "x", "reason": "x"}': "without exclusive",
            '{"kind": "split", "predicate": "age", "reason": "x"}': "without into, use",
            '{"kind": "rename", "reason": "x"}': "schema violation",
            '{"kind": "none"}': "schema violation",
            "nope": "not a single JSON value",
        }.items():
            with self.subTest(text=text):
                p, error = parse_proposal(text, self.validator)
                self.assertIsNone(p)
                self.assertIn(reason, error)

    def check(self, proposal: Proposal, trigger: str = "unmapped",
              candidate: str | None = "plansToVisit", predicate: str | None = None,
              config: MaintenanceConfig = CONFIG, local: LocalVocabulary | None = None):
        return check_proposal(proposal, trigger, candidate, predicate,
                              local or LocalVocabulary(SEED), config)

    def test_alias(self):
        change, reason = self.check(Proposal("alias", target="has pet"), candidate="ownsPet")
        self.assertIsNone(reason)
        self.assertEqual((change.use, dict(change.aliases)), ("hasPet", {"ownsPet": "hasPet"}))
        self.assertEqual(self.check(Proposal("alias", target="nothing"))[1], "unknown_target")
        self.assertEqual(self.check(Proposal("alias", target="hasPet"), "type_failures", None,
                                    "age")[1], "alias_of_defined_predicate")

    def test_new(self):
        change, _ = self.check(Proposal("new", name="plans to visit", exclusive=False))
        self.assertEqual((change.use, dict(change.aliases)), ("plansToVisit", {}))
        change, _ = self.check(Proposal("new", name="travelPlan", exclusive=False,
                                        description=" A plan. "))
        self.assertEqual(dict(change.aliases), {"plansToVisit": "travelPlan"})
        self.assertEqual(change.predicates[0]["description"], "A plan.")
        self.assertEqual(self.check(Proposal("new", name="lives in", exclusive=True))[1],
                         "name_taken")
        self.assertEqual(self.check(Proposal("new", name="!!", exclusive=True))[1], "bad_name")
        change, _ = self.check(Proposal("new", name="ageGroup", exclusive=True),
                               "type_failures", None, "age")
        self.assertEqual((change.use, dict(change.aliases)), ("ageGroup", {}))

    def split(self, **kw) -> Proposal:
        into = kw.pop("into", ({"name": "ageYears", "exclusive": True},
                               {"name": "ageGroup", "exclusive": True}))
        return Proposal("split", predicate=kw.pop("predicate", "age"), into=into,
                        use=kw.pop("use", "ageGroup"))

    def test_split(self):
        change, reason = self.check(self.split(), "type_failures", None, "age")
        self.assertIsNone(reason)
        self.assertEqual(change.use, "ageGroup")
        self.assertEqual(dict(change.splits), {"age": ("ageYears", "ageGroup")})
        self.assertEqual(dict(change.aliases), {})
        # an unmapped candidate that is not a part becomes an alias of the part it uses
        change, _ = self.check(self.split(), candidate="ageRange")
        self.assertEqual(dict(change.aliases), {"ageRange": "ageGroup"})
        change, _ = self.check(self.split(), candidate="ageGroup")
        self.assertEqual(dict(change.aliases), {})
        cases = {
            "use_not_a_part": self.split(use="age"),
            "duplicate_parts": self.split(into=({"name": "a", "exclusive": True},
                                                {"name": "A", "exclusive": True})),
            "split_size": self.split(into=({"name": "a", "exclusive": True},)),
            "name_taken": self.split(into=({"name": "a", "exclusive": True},
                                           {"name": "livesIn", "exclusive": True})),
            "unknown_predicate": self.split(predicate="height"),
        }
        for reason, proposal in cases.items():
            with self.subTest(reason=reason):
                self.assertEqual(self.check(proposal, "type_failures", None, "age")[1], reason)
        self.assertEqual(self.check(self.split(predicate="livesIn"), "type_failures", None,
                                    "age")[1], "split_of_other_predicate")
        local = LocalVocabulary(SEED)
        local.commit(1, [{"name": "ageYears", "exclusive": True},
                         {"name": "ageGroup", "exclusive": True}],
                     splits={"age": ("ageYears", "ageGroup")})
        self.assertEqual(self.check(self.split(into=({"name": "b", "exclusive": True},
                                                     {"name": "c", "exclusive": True}), use="b"),
                                    "type_failures", None, "age", local=local)[1],
                         "already_split")

    def test_allowed_kinds_and_none(self):
        aliases_only = MaintenanceConfig(allowed=("alias",))
        self.assertEqual(self.check(Proposal("new", name="x", exclusive=False),
                                    config=aliases_only)[1], "kind_not_allowed")
        change, reason = self.check(Proposal("none"), config=aliases_only)
        self.assertIsNone(reason)
        self.assertTrue(change.empty)
        self.assertIsNone(change.use)


class ConfigAndLinesTest(unittest.TestCase):
    def test_main_writer_config_has_no_maintenance(self):
        self.assertIsNone(WriterConfig.load(CONFIG_FILE).vocabulary_maintenance)
        self.assertIsNone(WriterConfig().vocabulary_maintenance)

    def test_variant_differs_from_the_main_writer_only_by_the_option(self):
        main = WriterConfig.load(CONFIG_FILE)
        variant = WriterConfig.load(REPO_ROOT / "configs/common/writer-vocab-maintenance.yaml")
        self.assertEqual(variant.vocabulary_maintenance, MaintenanceConfig())
        from dataclasses import replace
        self.assertEqual(replace(variant, vocabulary_maintenance=None), main)

    def test_config_checks(self):
        with self.assertRaises(ValueError):
            MaintenanceConfig.from_record({"unknown": 1})
        with self.assertRaises(ValueError):
            MaintenanceConfig(allowed=("rename",))
        with self.assertRaises(ValueError):
            MaintenanceConfig(max_split_parts=1)

    def test_vocabulary_lines_and_writer_lines(self):
        local = LocalVocabulary(SEED)
        local.commit(1, [{"name": "ageYears", "exclusive": True, "description": "Years."},
                         {"name": "ageGroup", "exclusive": True, "description": "Range."}],
                     splits={"age": ("ageYears", "ageGroup")})
        local.uses["hasPet"] = 5
        lines = vocabulary_lines(local, 80).splitlines()
        self.assertEqual(lines[0], "- hasPet: multi, 5 uses")
        self.assertIn("- age: single, 0 uses; split into ageYears, ageGroup", lines)
        self.assertIn("- ageGroup: single, 0 uses -- Range.", lines)
        self.assertIn("- livesIn: single, 0 uses; also: lives in", lines)
        self.assertEqual(vocabulary_lines(local, 1, must=["livesIn"]).count("\n"), 1)
        writer = Candidates((("age", True, ()), ("hasPet", False, ())), (), (),
                            {"age": ("ageYears", "ageGroup")})
        self.assertEqual(writer.predicate_lines(),
                         "- age: single (split into ageYears, ageGroup; use those)\n"
                         "- hasPet: multi")
        self.assertEqual(Candidates((("hasPet", False, ()),), (), ()).predicate_lines(),
                         "- hasPet: multi")


if __name__ == "__main__":
    unittest.main()
