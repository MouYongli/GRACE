"""Per-predicate invalidation on vocabulary changes (user decision of 2026-11-29; plan 5.2) and the
view store following the vocabulary in force (`ViewStore.note_changeset`).

- A new predicate invalidates no existing view; its bindings get the family of its own
  exclusivity rule.
- A change of the profile of predicate p (its exclusivity rule) invalidates exactly the views on
  p; task views and views on other predicates are untouched.
- An unknown label, or a store without a vocabulary lookup, still invalidates every view; an
  entity merge still invalidates every view (`test_staleness.InvalidationTest`).
- No false negatives: after each kind of vocabulary change, every view the rule leaves valid
  re-queries to the same fingerprints as before the change (`compare` level `none`).
"""

from __future__ import annotations

import unittest

from grace.context.memory.graph.changeset import ChangeSet
from grace.context.memory.graph.vocabulary import PredicateSpec, Vocabulary, VocabularyError
from grace.context.views.staleness import make_strategy
from grace.context.views.staleness.base import compare
from grace.context.views.store import FULL_REBUILD, ViewStore
from grace.context.views.template_families import predicate_profile
from tests.integration.views_fixture import HISTORY, att, build_store, changeset, ev, new

PREDICATES = {"livesIn": False, "maintains": False, "playsInstrument": False,
              "arriveBy": False, "destination": False, "selectedService": False,
              "scheduledArrival": False}
V0 = Vocabulary("v0", {p: PredicateSpec(p, x) for p, x in PREDICATES.items()})


def lookup(*vocabularies: Vocabulary):
    table = {v.version: v for v in vocabularies}

    def at(label: str) -> Vocabulary:
        if label not in table:
            raise VocabularyError(label)
        return table[label]
    return at


class PerPredicateTest(unittest.TestCase):
    def setup(self, *vocabularies: Vocabulary):
        graph = build_store()
        store = ViewStore(HISTORY, vocabulary=V0, vocabularies=lookup(V0, *vocabularies))
        store.materialise(graph)
        strategy = make_strategy("push_confirm", store, local_filters=True)
        strategy.prime(graph.changesets())
        return graph, store, strategy

    def commit(self, graph, store, strategy, cs):
        graph.commit(cs)
        record = strategy.write(cs, graph)
        new_views = store.materialise(graph, cs.version)
        return record, new_views

    def assert_unchanged(self, graph, store, view_ids, version):
        """No false negative: every view left valid has the same fingerprints at `version`."""
        for view_id in view_ids:
            evaluation, _ = store.evaluate(view_id, graph, version)
            self.assertEqual(compare(store.get(view_id), evaluation).level, "none", view_id)

    def test_new_predicate_invalidates_nothing(self):
        v1 = V0.extend("v1", predicates={"relationshipStatus": True})
        graph, store, strategy = self.setup(v1)
        before = [v.view_id for v in store.views()]
        record, _ = self.commit(graph, store, strategy, ChangeSet(HISTORY, 16,
                                                                  vocabulary_version="v1"))
        self.assertFalse(record.invalidated)
        self.assertFalse(any(store.flags(v).invalid for v in before))
        self.assertEqual(store.invalidations, [])
        self.assertIs(store.vocabulary, v1)
        self.assert_unchanged(graph, store, before, 16)
        read = strategy.read(graph, 16, read_id="r16")
        self.assertNotIn(FULL_REBUILD, {c.action for c in read.checks})

    def test_new_exclusive_predicate_gets_a_current_view(self):
        """Regression (E009 follow-up): a predicate the writer adds as exclusive is bound to the
        `current` family, not `list`/`count` (the store used to keep the seed vocabulary)."""
        v1 = V0.extend("v1", predicates={"relationshipStatus": True})
        graph, store, strategy = self.setup(v1)
        cs = changeset(16, new("c_single", "melanie", "relationshipStatus", "single", 16,
                               "melanie", "inform"), vocabulary_version="v1")
        record, created = self.commit(graph, store, strategy, cs)
        self.assertFalse(record.invalidated)
        self.assertIn("current:melanie:relationshipStatus", created)
        self.assertNotIn("list:melanie:relationshipStatus", store)
        self.assertNotIn("count:melanie:relationshipStatus", store)

    def test_profile_change_invalidates_only_the_views_on_that_predicate(self):
        changed = dict(V0.predicates, maintains=PredicateSpec("maintains", True))
        v2 = Vocabulary("v2", changed)
        graph, store, strategy = self.setup(v2)
        before = [v.view_id for v in store.views()]
        record, created = self.commit(graph, store, strategy,
                                      ChangeSet(HISTORY, 16, vocabulary_version="v2"))
        self.assertTrue(record.invalidated)
        invalid = {v for v in before if store.flags(v).invalid}
        self.assertEqual(invalid, {"list:lina:maintains", "count:lina:maintains"})
        ((version, reason, ids),) = store.invalidations
        self.assertEqual((version, ids), (16, ("count:lina:maintains", "list:lina:maintains")))
        self.assertIn("v0 -> v2", reason)
        self.assertEqual(created, ["current:lina:maintains"])   # the new family's binding
        self.assert_unchanged(graph, store, sorted(set(before) - invalid), 16)
        read = strategy.read(graph, 16, read_id="r16")
        rebuilt = {c.view_id for c in read.checks if c.action == FULL_REBUILD}
        self.assertEqual(rebuilt, invalid)

    def test_alias_that_changes_a_profile(self):
        """An alias resolves names: `inhabits` made an alias of an exclusive predicate changes the
        profile of claims stored under `inhabits` (if any), and only of those."""
        self.assertEqual(predicate_profile("inhabits", V0), (False,))
        v3 = V0.extend("v3", predicates={"residence": True}, aliases={"inhabits": "residence"})
        self.assertEqual(predicate_profile("inhabits", v3), (True,))
        self.assertEqual(predicate_profile("livesIn", v3), predicate_profile("livesIn", V0))
        graph, store, strategy = self.setup(v3)
        self.commit(graph, store, strategy, changeset(
            16, new("c_inh", "lina", "inhabits", "Bonn", 16, "user", "inform"),
            vocabulary_version="v0"))
        self.assertIn("list:lina:inhabits", store)
        record, _ = self.commit(graph, store, strategy,
                                ChangeSet(HISTORY, 17, vocabulary_version="v3"))
        self.assertTrue(record.invalidated)
        self.assertEqual({v.view_id for v in store.views() if store.flags(v.view_id).invalid},
                         {"list:lina:inhabits", "count:lina:inhabits"})

    def test_unknown_label_invalidates_every_view(self):
        graph, store, strategy = self.setup()
        record, _ = self.commit(graph, store, strategy,
                                ChangeSet(HISTORY, 16, vocabulary_version="v9"))
        self.assertTrue(record.invalidated)
        self.assertTrue(all(store.flags(v.view_id).invalid for v in store.views()))

    def test_entity_merge_still_invalidates_every_view(self):
        from grace.context.memory.graph.entities import EntityEquivalence
        graph, store, strategy = self.setup()
        before = [v.view_id for v in store.views()]
        merge = ChangeSet(HISTORY, 16, entity_merges=(
            EntityEquivalence("q_mel", "melanie", "mel", 16),))
        record, _ = self.commit(graph, store, strategy, merge)
        self.assertTrue(record.invalidated)
        self.assertTrue(all(store.flags(v).invalid for v in before))

    def test_restore_follows_the_saved_label(self):
        import tempfile
        from pathlib import Path
        v1 = V0.extend("v1", predicates={"relationshipStatus": True})
        graph, store, strategy = self.setup(v1)
        self.commit(graph, store, strategy, changeset(
            16, attributions=(att("a_x", "c_violin", 16, "melanie", "inform"),),
            evidence=(ev("e_x", "c_violin", 16),), vocabulary_version="v1"))
        with tempfile.TemporaryDirectory() as tmp:
            store.save(Path(tmp))
            again = ViewStore.restore(Path(tmp), HISTORY, vocabulary=V0,
                                      vocabularies=lookup(V0, v1))
        self.assertIs(again.vocabulary, v1)


class LocalVocabularyTest(unittest.TestCase):
    def test_every_label_of_a_history(self):
        from grace.context.pipeline.update.validate import LocalVocabulary
        local = LocalVocabulary(V0)
        local.add("relationship status", True, 3)
        local.add("hobby", False, 5)
        self.assertIs(local.at("v0"), V0)
        first = local.at("v0+1")
        self.assertTrue(first.is_exclusive("relationshipStatus"))
        self.assertNotIn("hobby", first)
        self.assertIs(local.at("v0+2"), local.current)
        with self.assertRaises(VocabularyError):
            local.at("v9")
        again = LocalVocabulary.from_record(V0, local.to_record())
        self.assertEqual(dict(again.at("v0+1").predicates), dict(first.predicates))


if __name__ == "__main__":
    unittest.main()
