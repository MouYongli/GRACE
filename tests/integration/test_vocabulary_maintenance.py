"""The vocabulary-maintenance call in the write path (T032), with a scripted fake LLM.

- Unmapped predicate -> a new predicate, then an alias; later uses of the alias resolve through
  `Vocabulary.resolve` without a call; each committed proposal is one vocabulary version that the
  change sets carry, and every label stays readable.
- At most one call per message; a trigger beyond it falls back to the inline local extension.
- Repeated type failures -> a split; the writer's next prompt lists the split predicate's parts.
- Rejected proposals, invalid outputs and failed calls change nothing and fall back.
- Each call is recorded (trigger, proposal, outcome, tokens) and is in the cost ledger with call
  type `vocabulary`; the writer state saves and restores the maintainer.
- Views (per-predicate rule of PR #195): an alias and a new predicate invalidate nothing, nor does
  a split; views left valid re-query to the same fingerprints (no false negative); the split's
  exclusive parts get `current` views; the planner's vocabulary fragment at each read follows
  the vocabulary in force (queries recompile).
- Off (the main configuration): no call, and the writer state is as before T032.
"""

from __future__ import annotations

import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from grace.context.engine import VocabularyFragment
from grace.context.memory.graph.store import ClaimStore
from grace.context.memory.graph.vocabulary import VocabularyError
from grace.context.memory.history.log import MessageLog
from grace.context.pipeline.update.segment import Granularity
from grace.context.pipeline.update.updater import Updater, WriterConfig, llm_writer
from grace.context.pipeline.update.vocab import MaintenanceConfig
from grace.context.views.staleness import make_strategy
from grace.context.views.staleness.base import compare
from grace.context.views.store import ViewStore
from grace.llm.records import read_calls
from tests.integration.writer_fixture import Rig, history_info, message

PER_MESSAGE = Granularity("message", None)


def config(**maintenance) -> WriterConfig:
    return WriterConfig(granularity=PER_MESSAGE,
                        vocabulary_maintenance=MaintenanceConfig(**maintenance))


def claim(msg: int, subject: str, predicate: str, obj: str, object_type: str = "entity",
          quote: str | None = None, exclusive: bool = False) -> dict:
    out = {"message": msg, "subject": subject, "predicate": predicate, "object": obj,
           "object_type": object_type, "function": "inform", "exclusive": exclusive}
    if quote:
        out["quote"] = quote
    return out


def patch(*claims: dict) -> dict:
    return {"claims": list(claims), "stances": []}


def predicates(rig: Rig) -> list[str]:
    state = rig.store.state(rig.store.head)
    return [c.predicate for c in sorted(state.claims.values(), key=lambda c: c.version)]


def calls(rig: Rig):
    return read_calls(Path(rig.tmp.name) / "calls.jsonl")


# ---------------------------------------------------------------------------------------------

TRAVEL = "t032-travel"


def travel_messages():
    return [message(TRAVEL, 1, "Joanna", "I plan to explore Kyoto next spring."),
            message(TRAVEL, 2, "Joanna", "I also plan to visit Osaka."),
            message(TRAVEL, 3, "Joanna", "And maybe plan to visit Nara too.")]


TRAVEL_SCRIPT = [
    patch(claim(1, "Joanna", "plansToExplore", "Kyoto", quote="explore Kyoto")),
    {"kind": "new", "name": "plansToExplore", "exclusive": False,
     "description": "A place the subject plans to explore.", "reason": "no such predicate"},
    patch(claim(1, "Joanna", "plans to visit", "Osaka", quote="visit Osaka")),
    {"kind": "alias", "target": "plansToExplore", "reason": "same plan"},
    patch(claim(1, "Joanna", "plansToVisit", "Nara", quote="visit Nara")),   # alias: no call
]


class UnmappedTest(unittest.TestCase):
    def setUp(self):
        self.rig = Rig(travel_messages(), TRAVEL_SCRIPT, config=config())
        self.addCleanup(self.rig.close)
        self.results = self.rig.write_all()

    def test_new_then_alias(self):
        rig = self.rig
        self.assertEqual(rig.transport.script, [])
        self.assertEqual(predicates(rig), ["plansToExplore"] * 3)
        local = rig.updater.vocabulary
        self.assertEqual(local.steps(), [("v1+1", 1), ("v1+2", 2)])
        self.assertEqual(local.current.resolve("plansToVisit"), "plansToExplore")
        self.assertEqual([cs.vocabulary_version for cs in rig.store.changesets()],
                         ["v1+1", "v1+2", "v1+2"])
        # every label the change sets carry stays readable (old versions)
        for cs in rig.store.changesets():
            self.assertEqual(local.at(cs.vocabulary_version).version, cs.vocabulary_version)
        self.assertNotIn("plansToExplore", local.at("v1"))
        with self.assertRaises(VocabularyError):
            local.at("v1+1").resolve("plansToVisit")

    def test_calls_are_recorded_and_counted(self):
        records = [r for u in self.results for r in u.maintenance]
        self.assertEqual([(r["trigger"], r["outcome"], r["used"]) for r in records],
                         [("unmapped", "committed", "plansToExplore"),
                          ("unmapped", "committed", "plansToExplore")])
        alias = records[1]
        self.assertEqual(alias["candidate"]["normalised"], "plansToVisit")
        self.assertEqual(alias["proposal"], {"kind": "alias", "target": "plansToExplore",
                                             "reason": "same plan"})
        self.assertEqual((alias["vocabulary_before"], alias["vocabulary_after"]),
                         ("v1+1", "v1+2"))
        self.assertGreater(alias["input_tokens"], 0)
        self.assertGreater(alias["output_tokens"], 0)
        ledger = {c.call_id: c for c in calls(self.rig)}
        for r in records:
            (cid,) = r["call_ids"]
            self.assertEqual((ledger[cid].call_type, ledger[cid].category, ledger[cid].status),
                             ("vocabulary", "W", "ok"))
            self.assertEqual(ledger[cid].input_tokens, r["input_tokens"])
        writer_ids = {c for u in self.results for c in u.call_ids}
        self.assertTrue(writer_ids.isdisjoint(c for r in records for c in r["call_ids"]))
        self.assertEqual(self.results[1].to_record()["vocabulary_maintenance"], [alias])
        self.assertNotIn("vocabulary_maintenance", self.results[2].to_record())
        self.assertEqual(self.results[1].notes["vocabulary_committed"], 1)
        self.assertNotIn("new_predicate", self.results[1].notes)

    def test_the_call_sees_vocabulary_and_candidate_only(self):
        request = self.rig.transport.requests[3]       # the alias call
        system, user = (m["content"] for m in request["messages"])
        self.assertIn("You maintain the predicate vocabulary", system)
        self.assertIn("- plansToExplore: multi, 1 uses -- A place the subject plans to explore.",
                      user)
        self.assertIn('the predicate "plans to visit" (normalised: plansToVisit)', user)
        self.assertIn("Claim: Joanna | plansToVisit | Osaka (entity)", user)
        self.assertIn("Message (Joanna): I also plan to visit Osaka.", user)
        self.assertIn("Allowed: alias, new, split, none", user)
        self.assertEqual(request["response_format"]["json_schema"]["name"],
                         "vocabulary_proposal")

    def test_state_save_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.rig.updater.save(Path(tmp))
            record = json.loads((Path(tmp) / "writer.json").read_text())
            self.assertEqual(len(record["vocabulary_maintenance"]["calls"]), 2)
            self.assertEqual(record["vocabulary"]["aliases"][0]["alias"], "plansToVisit")
            again = Updater(self.rig.info, self.rig.log, self.rig.store,
                            llm_writer(self.rig.config, self.rig.client, self.rig.info),
                            self.rig.config)
            again.restore_state(Path(tmp))
        self.assertEqual(again.vocabulary.current, self.rig.updater.vocabulary.current)
        self.assertEqual(again.maintainer.to_record(), self.rig.updater.maintainer.to_record())


class BudgetAndFallbackTest(unittest.TestCase):
    def test_at_most_one_call_per_message(self):
        h = "t032-budget"
        msgs = [message(h, 1, "Sam", "I'm allergic to peanuts and I collect stamps.")]
        script = [patch(claim(1, "Sam", "allergicTo", "peanuts"),
                        claim(1, "Sam", "collects", "stamps")),
                  {"kind": "none", "reason": "fine"}]
        rig = Rig(msgs, script, config=config())
        self.addCleanup(rig.close)
        (result,) = rig.write_all()
        self.assertEqual(len(result.maintenance), 1)
        self.assertEqual(result.maintenance[0]["outcome"], "none")
        self.assertEqual(result.notes["vocabulary_trigger_skipped"], 1)
        self.assertEqual(result.notes["new_predicate"], 2)     # both added inline
        self.assertEqual(predicates(rig), ["allergicTo", "collects"])

    def test_max_calls_per_history(self):
        h = "t032-cap"
        msgs = [message(h, 1, "Sam", "I collect stamps."), message(h, 2, "Sam", "I bake bread.")]
        script = [patch(claim(1, "Sam", "collects", "stamps")), {"kind": "none", "reason": "-"},
                  patch(claim(1, "Sam", "bakes", "bread"))]
        rig = Rig(msgs, script, config=config(max_calls=1))
        self.addCleanup(rig.close)
        results = rig.write_all()
        self.assertEqual(rig.transport.script, [])
        self.assertEqual(results[1].notes["vocabulary_trigger_skipped"], 1)

    def test_rejected_invalid_and_failed_calls_fall_back(self):
        h = "t032-fallback"
        msgs = [message(h, 1, "Sam", "I have a hobby: chess."),
                message(h, 2, "Sam", "My pet is a dog."),
                message(h, 3, "Sam", "I work as a nurse.")]
        script = [patch(claim(1, "Sam", "hobby", "chess")),
                  {"kind": "alias", "target": "nothingLikeThis", "reason": "?"},
                  patch(claim(1, "Sam", "pet", "dog")),
                  "this is not a proposal",
                  patch(claim(1, "Sam", "job", "nurse")),
                  urllib.error.URLError("connection refused")]
        rig = Rig(msgs, script, config=config())
        self.addCleanup(rig.close)
        results = rig.write_all()
        records = [r for u in results for r in u.maintenance]
        self.assertEqual([(r["outcome"], r["reason"], r["status"]) for r in records],
                         [("rejected", "unknown_target", "ok"),
                          ("invalid_output", None, "invalid_output"),
                          ("failed", None, "failed")])
        self.assertEqual(predicates(rig), ["hobby", "pet", "job"])   # inline, as without T032
        self.assertTrue(all(r["vocabulary_before"] == r["vocabulary_after"] for r in records))
        statuses = {c.call_id: c.status for c in calls(rig)}
        self.assertEqual([statuses[r["call_ids"][0]] for r in records],
                         ["ok", "invalid_output", "failed"])


    def test_a_commit_refused_by_the_vocabulary_is_rejected_and_falls_back(self):
        from unittest import mock

        from grace.context.pipeline.update.validate import LocalVocabulary
        h = "t032-refused"
        msgs = [message(h, 1, "Sam", "I collect stamps.")]
        script = [patch(claim(1, "Sam", "collects", "stamps")),
                  {"kind": "new", "name": "collectsItem", "exclusive": False, "reason": "-"}]
        rig = Rig(msgs, script, config=config())
        self.addCleanup(rig.close)
        with mock.patch.object(LocalVocabulary, "commit",
                               side_effect=VocabularyError("simulated redefinition")):
            (result,) = rig.write_all()
        (record,) = result.maintenance
        self.assertEqual(record["outcome"], "rejected")
        self.assertTrue(record["reason"].startswith("commit_refused: simulated redefinition"))
        self.assertIsNone(record["used"])
        self.assertEqual(result.notes["vocabulary_rejected"], 1)
        self.assertEqual(predicates(rig), ["collects"])                # inline extension
        self.assertEqual(rig.updater.vocabulary.steps(), [("v1+1", 1)])


# ---------------------------------------------------------------------------------------------

AGE = "t032-age"


def age_messages():
    return [message(AGE, 1, "Nate", "I'm 34."),
            message(AGE, 2, "Nate", "Well, in my thirties anyway."),
            message(AGE, 3, "Nate", "A young adult, I'd say."),
            message(AGE, 4, "Nate", "Still in my thirties, yes.")]


def age_script():
    return [
        patch(claim(1, "Nate", "age", "34", "integer", exclusive=True)),
        {"kind": "new", "name": "age", "exclusive": True, "description": "Age.", "reason": "-"},
        patch(claim(1, "Nate", "age", "thirties", "string", exclusive=True)),   # failure 1
        patch(claim(1, "Nate", "age", "young adult", "string", exclusive=True)),  # failure 2
        {"kind": "split", "predicate": "age", "use": "ageGroup", "reason": "mixed",
         "into": [{"name": "ageYears", "exclusive": True, "description": "Exact age."},
                  {"name": "ageGroup", "exclusive": True, "description": "Age range."}]},
        patch(claim(1, "Nate", "ageGroup", "thirties", "string", exclusive=True)),
    ]


class SplitTest(unittest.TestCase):
    def setUp(self):
        self.rig = Rig(age_messages(), age_script(), config=config(type_failures=2))
        self.addCleanup(self.rig.close)
        self.results = self.rig.write_all()

    def test_type_failures_trigger_a_split(self):
        rig = self.rig
        self.assertEqual(rig.transport.script, [])
        self.assertEqual(predicates(rig), ["age", "age", "ageGroup", "ageGroup"])
        self.assertEqual(self.results[1].notes["type_failure"], 1)
        (split,) = self.results[2].maintenance
        self.assertEqual(split["trigger"], "type_failures")
        self.assertEqual(split["type"], {"predicate": "age", "expected": "integer",
                                         "failures": 2})
        self.assertEqual(split["outcome"], "committed")
        local = rig.updater.vocabulary
        self.assertEqual(local.current.splits["age"], ("ageYears", "ageGroup"))
        self.assertEqual(local.current.resolve("age"), "age")     # still readable
        self.assertEqual(dict(local.at("v1+1").splits), {})
        user = rig.transport.requests[4]["messages"][-1]["content"]
        self.assertIn("type_failures: the predicate age keeps failing", user)
        self.assertIn("Accepted uses:\n  Nate | age | 34 (integer)", user)
        self.assertIn("Nate | age | young adult (string)", user)
        writer_prompt = rig.transport.requests[5]["messages"][-1]["content"]
        self.assertIn("- age: single (split into ageYears, ageGroup; use those)", writer_prompt)
        self.assertEqual(rig.updater.maintainer.failures["age"], 0)

    def test_views_and_queries_follow_the_split(self):
        rig = self.rig
        local = rig.updater.vocabulary
        views = ViewStore(AGE, vocabulary=local.seed, vocabularies=local.at)
        strategy = make_strategy("push_confirm", views, local_filters=True)
        split_label = local.steps()[-1][0]
        seen = False
        for cs in rig.store.changesets():
            split_here = cs.vocabulary_version == split_label and not seen
            if split_here:
                # a read just before the split repairs every view (the change at version 2
                # left an answer-stale mark), so the comparison below sees only the split
                strategy.read(rig.store, cs.version - 1, read_id="before-split")
            before = [v.view_id for v in views.views()]
            strategy.write(cs, rig.store)
            views.materialise(rig.store, cs.version)
            if split_here:
                seen = True
                # the split invalidates nothing, and every view left valid re-queries to the
                # same fingerprints at the split's version (no false negative)
                self.assertEqual(before, ["current:Nate:age"])
                self.assertFalse(any(views.flags(v).invalid for v in before))
                for view_id in before:
                    evaluation, _ = views.evaluate(view_id, rig.store, cs.version)
                    self.assertEqual(compare(views.get(view_id), evaluation).level, "none")
        self.assertTrue(seen)
        self.assertEqual(views.invalidations, [])
        self.assertIs(views.vocabulary, local.current)
        self.assertIn("current:Nate:age", views)
        self.assertIn("current:Nate:ageGroup", views)     # exclusive part -> current family
        self.assertNotIn("list:Nate:ageGroup", views)
        # the planner's vocabulary fragment at each read follows the vocabulary in force
        fragment = VocabularyFragment()
        names = [p.name for p in fragment.select("How old is Nate?", rig.store, 2,
                                                 local.current.is_exclusive)[0]]
        self.assertEqual(names, ["age"])
        later = fragment.select("How old is Nate?", rig.store, 4, local.current.is_exclusive)[0]
        self.assertEqual({(p.name, p.exclusive) for p in later},
                         {("age", True), ("ageGroup", True)})


class AliasViewsTest(unittest.TestCase):
    def test_alias_and_new_predicate_invalidate_nothing(self):
        rig = Rig(travel_messages(), TRAVEL_SCRIPT, config=config())
        self.addCleanup(rig.close)
        rig.write_all()
        local = rig.updater.vocabulary
        views = ViewStore(TRAVEL, vocabulary=local.seed, vocabularies=local.at)
        strategy = make_strategy("push_confirm", views, local_filters=True)
        for cs in rig.store.changesets():
            strategy.write(cs, rig.store)
            views.materialise(rig.store, cs.version)
        self.assertEqual(views.invalidations, [])
        self.assertIn("list:Joanna:plansToExplore", views)
        evaluation, _ = views.evaluate("list:Joanna:plansToExplore", rig.store, 3)
        self.assertEqual(len(evaluation.rows), 3)       # the aliased claims are on its query


class OffTest(unittest.TestCase):
    def test_no_call_and_unchanged_state_when_off(self):
        script = [patch(claim(1, "Joanna", "plansToExplore", "Kyoto")),
                  patch(claim(1, "Joanna", "plans to visit", "Osaka")),
                  patch(claim(1, "Joanna", "plansToVisit", "Nara"))]
        rig = Rig(travel_messages(), script, config=WriterConfig(granularity=PER_MESSAGE))
        self.addCleanup(rig.close)
        results = rig.write_all()
        self.assertIsNone(rig.updater.maintainer)
        self.assertEqual(predicates(rig), ["plansToExplore", "plansToVisit", "plansToVisit"])
        self.assertEqual({c.call_type for c in calls(rig)}, {"extract"})
        record = rig.updater.state_record()
        self.assertNotIn("vocabulary_maintenance", record)
        self.assertEqual(set(record["vocabulary"]), {"seed", "policy", "added", "uses"})
        self.assertTrue(all("vocabulary_maintenance" not in r.to_record() for r in results))

    def test_no_client_no_maintainer(self):
        from grace.context.pipeline.update.extract import NullExtractor
        info = history_info(TRAVEL, travel_messages())
        updater = Updater(info, MessageLog(TRAVEL), ClaimStore(TRAVEL), NullExtractor(),
                          config())
        self.assertIsNone(updater.maintainer)


if __name__ == "__main__":
    unittest.main()
