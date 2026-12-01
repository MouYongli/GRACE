"""The registered hypothesis analysis (protocol sections 2, 6, 7 and 10): bootstrap, mixed-model
test, decision rules, strict pairing, population checks, sensitivity analyses and the CLI.

Synthetic fixtures only, small enough to check by hand. The reproduction of the development
table of the protocol runs on development run directories and is not part of the tests.
"""

from __future__ import annotations

import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grace.cli import registered_analysis as cli
from grace.eval.analysis.metrics import ablation_a, ablation_a_extracted
from grace.eval.analysis.registered import (
    bootstrap,
    mixed_model,
    report,
    rows,
    rules,
    sensitivity,
)
from grace.eval.analysis.registered.mixed_model import mixed_model_test
from grace.eval.runner.harness.rundir import CodeState

CONVERSATIONS = ["conv-30", "conv-41", "conv-42", "conv-43", "conv-44", "conv-47", "conv-48",
                 "conv-50"]
READS = [81, 152, 197, 177, 123, 149, 191, 162]          # 1,232 in all; 1,151 without conv-30


class MixedModelTest(unittest.TestCase):
    def test_registered_constants(self) -> None:
        self.assertEqual(len(mixed_model.GRID_LOG10), 121)
        self.assertEqual(mixed_model.GRID_LOG10[:2], (-10.0, -9.9))
        self.assertEqual(mixed_model.GRID_LOG10[-1], 2.0)
        self.assertEqual((mixed_model.XATOL, mixed_model.MAXITER), (1e-10, 500))
        self.assertEqual((mixed_model.BOUNDARY_TOLERANCE, mixed_model.ALPHA), (1e-8, 0.05))
        self.assertEqual(mixed_model.check_software(), {"numpy": "2.5.5", "scipy": "1.18.1"})

    def test_software_other_version_fails(self) -> None:
        with mock.patch.object(mixed_model.scipy, "__version__", "1.0.0"), \
                self.assertRaises(RuntimeError):
            mixed_model.check_software()

    def test_boundary_is_the_one_sample_z_test(self) -> None:
        # Two clusters with the same mean 0.5: tau2 = 0. Mean 0.5, sample variance 2/7,
        # standard error sqrt(2/7/8) = sqrt(1/28), z = sqrt(7).
        d = [0, 1, 0, 1, 1, 0, 1, 0]
        t = mixed_model_test(d, ["a"] * 4 + ["b"] * 4)
        self.assertTrue(t["available"] and t["at_boundary"])
        self.assertEqual((t["rows"], t["clusters"], t["tau2"], t["lambda"]), (8, 2, 0.0, 0.0))
        self.assertEqual(t["mu"], 0.5)
        self.assertAlmostEqual(t["se"], math.sqrt(1 / 28), places=14)
        self.assertAlmostEqual(t["z"], math.sqrt(7), places=13)
        self.assertAlmostEqual(t["p"], math.erfc(math.sqrt(7) / math.sqrt(2)), places=15)
        self.assertEqual(t["reml_loglik"], t["reml_loglik_at_tau2_0"])
        self.assertFalse(t["at_upper_bound"])

    def test_one_row_per_cluster_is_the_one_sample_z_test(self) -> None:
        # Mean 3, sample variance 2.5, standard error sqrt(0.5).
        t = mixed_model_test([1, 2, 3, 4, 5], list("abcde"))
        self.assertTrue(t["available"] and t["at_boundary"])
        self.assertEqual((t["rows"], t["clusters"]), (5, 5))
        self.assertAlmostEqual(t["mu"], 3.0, places=14)
        self.assertAlmostEqual(t["se"], math.sqrt(0.5), places=14)
        self.assertAlmostEqual(t["z"], 3 / math.sqrt(0.5), places=13)

    def test_all_differences_identical(self) -> None:
        for value in (0.0, 1.0, 0.1):
            t = mixed_model_test([value] * 6, list("aabbcc"))
            self.assertEqual((t["available"], t["reason"]), (False, "all differences identical"))
            self.assertEqual((t["rows"], t["clusters"]), (6, 3))
            self.assertNotIn("z", t)

    def test_fewer_than_two_rows(self) -> None:
        self.assertEqual(mixed_model_test([1.0], ["a"])["reason"], "fewer than two rows")
        self.assertFalse(mixed_model_test([], [])["available"])

    def test_balanced_design_has_the_closed_form(self) -> None:
        # Cluster means 1, 10, 19; n = 2. MSW = 6 / 3 = 2, MSB = 2 * 162 / 2 = 162.
        # REML: sigma2 = MSW = 2, tau2 = (MSB - MSW) / n = 80, lambda = 40,
        # mu = 10, standard error = sqrt(MSB / 6) = sqrt(27).
        t = mixed_model_test([0, 2, 9, 11, 18, 20], list("aabbcc"))
        self.assertTrue(t["available"])
        self.assertFalse(t["at_boundary"] or t["at_upper_bound"])
        self.assertAlmostEqual(t["mu"], 10.0, places=12)
        self.assertAlmostEqual(t["sigma2"], 2.0, places=6)
        self.assertAlmostEqual(t["tau2"], 80.0, places=5)
        self.assertAlmostEqual(t["lambda"], 40.0, places=5)
        self.assertAlmostEqual(t["se"], math.sqrt(27), places=6)
        self.assertAlmostEqual(t["z"], 10 / math.sqrt(27), places=6)
        self.assertGreater(t["gain_over_tau2_0"], 0)
        self.assertTrue(t["optimizer"]["success"])

    def test_unequal_clusters_weight_the_cluster_means(self) -> None:
        d = [0, 1, 0, 1, 0, 1, 0, 1, 9, 11]
        cluster = ["a"] * 8 + ["b"] * 2
        t = mixed_model_test(d, cluster)
        lam = t["lambda"]
        self.assertGreater(lam, 0)
        w = [8 / (1 + 8 * lam), 2 / (1 + 2 * lam)]
        mu = (w[0] * 0.5 + w[1] * 10) / sum(w)
        self.assertAlmostEqual(t["mu"], mu, places=12)
        self.assertGreater(t["mu"], sum(d) / len(d))        # the small cluster weighs more
        self.assertAlmostEqual(t["se"], math.sqrt(t["sigma2"] / sum(w)), places=12)
        self.assertAlmostEqual(t["tau2"], lam * t["sigma2"], places=12)

    def test_upper_end_is_reported(self) -> None:
        t = mixed_model_test([0, 1e-3, 100, 100 + 1e-3, 200, 200 + 1e-3], list("aabbcc"))
        self.assertTrue(t["available"] and t["at_upper_bound"])
        self.assertGreaterEqual(math.log10(t["lambda"]), 2 - mixed_model.UPPER_END_MARGIN)

    def test_rows_and_clusters_must_align(self) -> None:
        with self.assertRaises(ValueError):
            mixed_model_test([1.0, 2.0], ["a"])


class BootstrapTest(unittest.TestCase):
    def test_calls_the_registered_routine_with_the_registered_constants(self) -> None:
        self.assertIs(bootstrap.ratio_bootstrap, ablation_a.ratio_bootstrap)
        self.assertEqual((bootstrap.SEED, bootstrap.RESAMPLES), (20261129, 10_000))
        with mock.patch.object(bootstrap, "ratio_bootstrap",
                               wraps=ablation_a.ratio_bootstrap) as routine:
            got = bootstrap.mean_interval(["r1", "r2", "r3"], [1.0, 0.0, 1.0], ["a", "a", "b"])
        routine.assert_called_once()
        self.assertEqual(routine.call_args.kwargs, {"resamples": 10_000, "seed": 20261129})
        direct = ablation_a.ratio_bootstrap({"a": 1.0, "b": 1.0}, {"a": 2.0, "b": 1.0},
                                            {"a": "a", "b": "b"}, resamples=10_000,
                                            seed=20261129)
        self.assertEqual((got["value"], got["ci95"]), (direct["value"], direct["ci95"]))
        self.assertEqual(got["clusters"], 2)

    def test_hand_checked_intervals(self) -> None:
        # Both clusters have the mean 0.5: every resample gives 0.5.
        same = bootstrap.mean_interval(list("wxyz"), [1, 0, 0, 1], list("aabb"))
        self.assertEqual((same["value"], same["ci95"]), (0.5, [0.5, 0.5]))
        # Cluster means 1 and 0: a resample is 0, 0.5 or 1 with probability 1/4, 1/2, 1/4.
        apart = bootstrap.mean_interval(list("wxyz"), [1, 1, 0, 0], list("aabb"))
        self.assertEqual((apart["value"], apart["ci95"]), (0.5, [0.0, 1.0]))

    def test_bound_interpolated_between_two_resample_values(self) -> None:
        # Five resamples of the clusters a (mean 1) and b (mean 0), drawn here with the standard
        # library exactly as the protocol describes; the bound at level q lies at position
        # q * 4 between two sorted values.
        rng = random.Random(20261129)
        values = sorted(sum({"a": 1.0, "b": 0.0}[rng.choice(["a", "b"])] for _ in range(2)) / 2
                        for _ in range(7))
        self.assertGreater(len(set(values[:2]) | set(values[-2:])), 1)
        low = values[0] + (values[1] - values[0]) * (0.025 * 6)
        high = values[5] + (values[6] - values[5]) * (0.975 * 6 - 5)
        with mock.patch.object(bootstrap, "RESAMPLES", 7):
            got = bootstrap.mean_interval(["x", "y"], [1.0, 0.0], ["a", "b"])
        self.assertEqual(got["ci95"], [low, high])
        self.assertEqual(ablation_a._quantile([0.0, 1.0, 2.0], 0.25), 0.5)
        self.assertEqual(ablation_a._quantile([0.0, 0.5, 1.0, 1.0, 1.0], 0.025), 0.05)

    def test_cluster_without_rows_is_resampled(self) -> None:
        got = bootstrap.mean_interval(["x", "y"], [1.0, 1.0], ["a", "b"], ["a", "b", "c"])
        self.assertEqual((got["clusters"], got["value"], got["denominator"]), (3, 1.0, 2.0))

    def test_units_are_in_the_order_of_the_sorted_keys(self) -> None:
        num, den, clusters = bootstrap.row_units(["k2", "k1"], [0.25, 0.5], ["a", "a"])
        self.assertEqual(list(num.items()), [("k1", 0.5), ("k2", 0.25)])
        self.assertEqual((den, clusters), ({"k1": 1.0, "k2": 1.0}, {"k1": "a", "k2": "a"}))

    def test_keys_must_be_unique_strings(self) -> None:
        with self.assertRaises(ValueError):
            bootstrap.mean_interval(["x", "x"], [1.0, 0.0], ["a", "b"])
        with self.assertRaises(TypeError):
            bootstrap.mean_interval(["x", "y"], [1.0, 0.0], ["a", 3])


class RulesTest(unittest.TestCase):
    def test_interval_verdict(self) -> None:
        self.assertEqual(rules.interval_verdict([-0.2, -0.1], -1), rules.SUPPORTED)
        self.assertEqual(rules.interval_verdict([0.1, 0.2], -1), rules.CONTRADICTED)
        self.assertEqual(rules.interval_verdict([-0.1, 0.1], -1), rules.NOT_SUPPORTED)
        self.assertEqual(rules.interval_verdict([-0.1, 0.0], -1), rules.NOT_SUPPORTED)
        self.assertEqual(rules.interval_verdict([0.0, 0.1], -1), rules.NOT_SUPPORTED)
        self.assertEqual(rules.interval_verdict([0.0, 0.1], 1), rules.NOT_SUPPORTED)
        self.assertEqual(rules.interval_verdict([0.01, 0.1], 1), rules.SUPPORTED)
        self.assertEqual(rules.interval_verdict([-0.3, -0.1], 1), rules.CONTRADICTED)
        # H2c: against one half
        self.assertEqual(rules.interval_verdict([0.51, 0.9], 1, 0.5), rules.SUPPORTED)
        self.assertEqual(rules.interval_verdict([0.5, 0.9], 1, 0.5), rules.NOT_SUPPORTED)
        self.assertEqual(rules.interval_verdict([0.1, 0.4], 1, 0.5), rules.CONTRADICTED)
        self.assertEqual(rules.point_outcome(0.5, 0.5), rules.NOT_ABOVE)
        self.assertEqual(rules.point_outcome(0.51, 0.5), rules.ABOVE)

    def test_h1a_needs_every_conversation_positive(self) -> None:
        reads = {f"conv-{i}": [(1.0, 0.5), (0.5, 0.5)] for i in range(8)}
        diff = rules.conversation_differences(reads)
        self.assertEqual(diff["conv-0"], {"reads": 2, "difference": 0.25, "positive": True})
        req = rules.co_requirement(diff)
        self.assertTrue(req["all_positive"])
        self.assertEqual(rules.h1a_verdict([0.1, 0.3], req), rules.SUPPORTED)
        self.assertEqual(rules.h1a_verdict([-0.1, 0.3], req), rules.NOT_SUPPORTED)
        # A difference of exactly 0 is not positive.
        reads["conv-7"] = [(0.5, 0.25), (0.25, 0.5)]
        req = rules.co_requirement(rules.conversation_differences(reads))
        self.assertEqual((req["positive"], req["zero"], req["negative"]), (7, 1, 0))
        self.assertEqual(req["not_positive"], ["conv-7"])
        self.assertFalse(req["all_positive"])
        self.assertEqual(rules.h1a_verdict([0.1, 0.3], req), rules.NOT_SUPPORTED)
        self.assertEqual(rules.h1a_verdict([-0.3, -0.1], req), rules.CONTRADICTED)

    def test_combine(self) -> None:
        s, c, n = rules.SUPPORTED, rules.CONTRADICTED, rules.NOT_SUPPORTED

        def verdict(*states: str) -> str:
            return rules.combine({f"c{i}": v for i, v in enumerate(states)})["verdict"]

        self.assertEqual(verdict(s, s), s)
        self.assertEqual(verdict(s, rules.ABOVE), s)
        for states in ((s, n), (c, c), (s, c), (n, c), (n, n), (s, rules.NOT_ABOVE)):
            self.assertEqual(verdict(*states), rules.COUNTS_AGAINST, states)
        got = rules.combine({"gold": n, "extracted": c})
        self.assertEqual(got["component_verdicts"], {"gold": n, "extracted": c})
        self.assertEqual(got["description"], "gold: not supported; extracted: contradicted")
        # a component that is not tested: no verdict, and a note when another counts against
        got = rules.combine({"gold": c, "extracted": rules.NOT_TESTED})
        self.assertEqual(got["verdict"], rules.NOT_TESTED)
        self.assertEqual(got["note"],
                         "cannot be supported: component gold counts against (contradicted)")
        self.assertNotIn("note", rules.combine({"gold": s, "extracted": rules.NOT_TESTED}))
        self.assertEqual(verdict(s, rules.NOT_PROVIDED), rules.NOT_EVALUATED)
        self.assertEqual(verdict(rules.BLOCKED, rules.NOT_TESTED), rules.BLOCKED)

    def test_agreement_cases(self) -> None:
        def test(mu: float, p: float) -> dict:
            return {"available": True, "mu": mu, "p": p}

        cases = [  # verdict, mu, p, direction, agrees
            (rules.SUPPORTED, -0.1, 0.01, -1, True),
            (rules.SUPPORTED, -0.1, 0.05, -1, False),       # p >= 0.05
            (rules.SUPPORTED, 0.1, 0.01, -1, False),        # estimate on the other side
            (rules.CONTRADICTED, 0.1, 0.01, -1, True),
            (rules.CONTRADICTED, 0.1, 0.2, -1, False),
            (rules.CONTRADICTED, -0.1, 0.01, -1, False),    # estimate on the predicted side
            (rules.NOT_SUPPORTED, -0.1, 0.05, -1, True),
            (rules.NOT_SUPPORTED, -0.1, 0.049, -1, False),
            (rules.NOT_SUPPORTED, 0.1, 0.049, -1, False),
            (rules.SUPPORTED, 0.1, 0.01, 1, True),
        ]
        for verdict, mu, p, direction, agrees in cases:
            got = rules.agreement(verdict, test(mu, p), direction)
            self.assertEqual(got["status"], "agrees" if agrees else "disagrees",
                             (verdict, mu, p, direction))
            self.assertEqual(got["disagreement"], not agrees)
        na = rules.agreement(rules.SUPPORTED, {"available": False, "reason": "x"}, 1)
        self.assertEqual((na["status"], na["disagreement"]), ("test not available", False))
        with self.assertRaises(ValueError):
            rules.agreement(rules.NOT_TESTED, test(0.1, 0.01), 1)


class SensitivityTest(unittest.TestCase):
    def test_sign_test_values_of_the_protocol(self) -> None:
        def clusters(above: int, below: int, on: int = 0) -> dict:
            sums = [1.0] * above + [-1.0] * below + [0.0] * on
            return {f"c{i}": {"rows": 2, "sum": s, "mean": s / 2} for i, s in enumerate(sums)}

        self.assertAlmostEqual(sensitivity.sign_test(clusters(12, 3))["p_two_sided"],
                               2 * 576 / 2 ** 15)                       # 0.035
        self.assertAlmostEqual(sensitivity.sign_test(clusters(8, 0))["p_two_sided"], 2 / 256)
        self.assertAlmostEqual(sensitivity.sign_test(clusters(0, 7))["p_two_sided"], 2 / 128)
        self.assertEqual(sensitivity.sign_test(clusters(4, 4))["p_two_sided"], 1.0)
        tie = sensitivity.sign_test(clusters(7, 0, 1))
        self.assertEqual((tie["above"], tie["on_threshold"], tie["p_two_sided"]), (7, 1, None))
        # against one half: 3 of 4 events is above, 1 of 4 below
        share = {"h1": {"rows": 4, "sum": 3.0, "mean": 0.75},
                 "h2": {"rows": 4, "sum": 1.0, "mean": 0.25},
                 "h3": {"rows": 0, "sum": 0.0, "mean": None}}
        got = sensitivity.sign_test(share, 0.5)
        self.assertEqual((got["above"], got["below"], got["clusters_without_rows"]), (1, 1, 1))

    def test_per_cluster_macro_mean_and_leave_one_out(self) -> None:
        num, den, clusters = bootstrap.row_units(list("vwxyz"), [1, 1, 1, 0, 0],
                                                 ["a", "a", "a", "b", "c"])
        per = sensitivity.per_cluster(num, den, clusters)
        self.assertEqual(per["a"], {"rows": 3, "sum": 3.0, "mean": 1.0})
        self.assertEqual(sensitivity.macro_mean(per)["value"], 1 / 3)     # micro mean: 0.6
        loo = sensitivity.leave_one_cluster_out(num, den, clusters)
        self.assertEqual((loo["a"]["value"], loo["a"]["ci95"], loo["a"]["clusters"]),
                         (0.0, [0.0, 0.0], 2))
        self.assertEqual(loo["b"]["value"], 0.75)
        self.assertEqual(loo["c"]["value"], 0.75)


def gold_row(history: str, version: int, binding: str, family: str,
             arms: dict[str, tuple[str, bool]], missed: tuple[str, ...] = ()) -> dict:
    """An E003 instance; `arms`: strategy -> (reference level, over-marked). The strategies
    that cannot miss by construction are added, fresh and not over-marked, unless given."""
    def entry(arm: str, ref: str, over: bool) -> list:
        e = dict.fromkeys(ablation_a.ARM_FIELDS, False)
        e.update(ref=ref, over=over, missed=arm in missed)
        return [e[k] for k in ablation_a.ARM_FIELDS]
    full = {**dict.fromkeys(rows.SOUND_STRATEGIES, ("none", False)), **arms}
    return {"history_id": history, "version": version, "binding_id": binding,
            "view_id": binding.lower(), "family": family,
            "arms": {a: entry(a, *v) for a, v in full.items()}}


def extracted_row(history: str, version: int, binding: str, family: str, gold: str,
                  arms: dict[str, tuple[str, bool, bool] | None], *, bound: bool = True,
                  view: str | None = None) -> dict:
    """An E008 instance; `arms`: strategy -> (reference level, over-marked, reflects) or None."""
    def entry(value: tuple[str, bool, bool] | None) -> list | None:
        if value is None:
            return None
        e = dict.fromkeys(ablation_a_extracted.ARM_FIELDS, False)
        e.update(ref=value[0], over=value[1], reflects=value[2])
        return [e[k] for k in ablation_a_extracted.ARM_FIELDS]
    default = ("none", False, True) if bound else None
    full = {**dict.fromkeys(rows.SOUND_STRATEGIES, default), **arms}
    return {"history_id": history, "version": version, "binding_id": binding,
            "view_id": view or binding.lower(), "family": family, "gold": gold, "bound": bound,
            "arms": {a: entry(v) for a, v in full.items()}}


class RowsTest(unittest.TestCase):
    def test_pairing_is_strict(self) -> None:
        self.assertEqual(rows.pair_keys(["a", "b"], ["b", "a"], ("x", "y")), ["a", "b"])
        with self.assertRaisesRegex(rows.UnpairedError, "1 reads only in x") as caught:
            rows.pair_keys(["a", "b"], ["a"], ("x", "y"))
        self.assertEqual(caught.exception.summary, "unpaired (1 reads only in x, 0 only in y)")
        with self.assertRaisesRegex(rows.UnpairedError, "1 only in y"):
            rows.pair_keys(["a"], ["a", "b"], ("x", "y"))
        with self.assertRaisesRegex(rows.UnpairedError, "more than once"):
            rows.pair_keys(["a", "a"], ["a"], ("x", "y"))

    def test_density_from_the_sequence_id(self) -> None:
        self.assertEqual(rows.density_of("pet-care-rho10-L200-003", "pet-care"), "10")
        self.assertEqual(rows.density_of("pet-care-rho1-L200-000"), "1")
        self.assertIsNone(rows.density_of("pet-care-rho10-L200-003", "home-repair"))
        self.assertIsNone(rows.density_of("conv-26"))

    def test_h2a_gold_rows(self) -> None:
        cp, pl = "claim_pattern", "predicate_level"
        instances = [
            gold_row("fam-a-rho1-L200-000", 1, "V1", "fam-a",
                     {cp: ("none", False), pl: ("none", True)}),              # -1
            gold_row("fam-a-rho1-L200-000", 2, "V1", "fam-a",
                     {cp: ("none", True), pl: ("none", True)}),               # 0
            gold_row("fam-a-rho1-L200-000", 3, "V1", "fam-a",
                     {cp: ("answer", False), pl: ("answer", False)}),
            gold_row("fam-b-rho10-L200-000", 1, "V1", "fam-b",
                     {cp: ("none", True), pl: ("none", False)}),              # +1
            gold_row("fam-b-rho10-L200-000", 2, "V1", "fam-b",
                     {cp: ("none", False), pl: ("citation", False)}),
        ]
        got = rows.h2a_rows(instances, cp, pl, extracted=False)
        self.assertEqual(got.d, (-1.0, 0.0, 1.0))
        self.assertEqual(got.cluster, ("fam-a", "fam-a", "fam-b"))
        self.assertEqual(got.labels["density"], ("1", "1", "10"))
        self.assertEqual(got.histories, {"fam-a-rho1-L200-000", "fam-b-rho10-L200-000"})
        self.assertEqual(got.detail["fresh"], {cp: 4, pl: 3})
        self.assertEqual(got.detail["fresh_for_both"], 3)
        self.assertFalse(got.detail["same_fresh_instances"])
        self.assertEqual(rows.soundness(instances, extracted=False),
                         dict.fromkeys(rows.SOUND_STRATEGIES, 0))
        del instances[0]["arms"][pl]
        with self.assertRaises(rows.UnpairedError):
            rows.h2a_rows(instances, cp, pl, extracted=False)

    def test_soundness_counts_misses(self) -> None:
        instances = [gold_row("s", 1, "V1", "f", {}, missed=("requery",)),
                     gold_row("s", 2, "V1", "f", {}, missed=("requery", "push_confirm"))]
        got = rows.soundness(instances, extracted=False)
        self.assertEqual((got["requery"], got["push_confirm"], got["claim_pattern"]), (2, 1, 0))

    def test_swapped_gold_and_extracted_runs(self) -> None:
        cp, pl = "claim_pattern", "predicate_level"
        gold = [gold_row("s", 1, "V1", "f", {})]
        extracted = [extracted_row("s", 1, "V1", "f", "none", {})]
        with self.assertRaisesRegex(rows.InputShapeError, "swapped"):
            rows.h2a_rows(gold, cp, pl, extracted=True)
        with self.assertRaisesRegex(rows.InputShapeError, "swapped"):
            rows.h2a_rows(extracted, cp, pl, extracted=False)
        with self.assertRaisesRegex(rows.InputShapeError, "swapped"):
            rows.h2b_rows(gold, cp, "used_claims@repaired")

    def test_h2a_extracted_rows_and_duplicate_views(self) -> None:
        cp, pl = "claim_pattern", "predicate_level"
        both = {cp: ("none", False, False), pl: ("none", True, False)}
        instances = [
            extracted_row("s1", 1, "V1", "fam-a", "none", both, view="w1"),
            extracted_row("s1", 1, "V2", "fam-a", "none", both, view="w1"),   # the same view
            extracted_row("s1", 1, "V3", "fam-a", "none", {cp: None, pl: None}, bound=False),
            extracted_row("s1", 2, "V1", "fam-a", "none", both, view="w1"),
        ]
        got = rows.h2a_rows(instances, cp, pl, extracted=True)
        self.assertEqual((got.d, got.detail["instances"]), ((-1.0, -1.0), 2))
        self.assertEqual(got.detail["records_of_an_already_counted_view_collapsed"], 1)
        # two records of one view that disagree on a field that is used
        differing = [*instances, extracted_row(
            "s1", 2, "V2", "fam-a", "none",
            {cp: ("none", False, False), pl: ("none", False, False)}, view="w1")]
        with self.assertRaises(rows.DuplicateViewError):
            rows.h2a_rows(differing, cp, pl, extracted=True)
        instances.append(extracted_row("s1", 3, "V1", "fam-a", "none",
                                       {cp: ("none", False, False), pl: None}))
        with self.assertRaises(rows.UnpairedError):
            rows.h2a_rows(instances, cp, pl, extracted=True)

    def test_h2b_rows(self) -> None:
        cp, uc = "claim_pattern", "used_claims@repaired"
        instances = [
            extracted_row("s1", 1, "V1", "fam-a", "answer",
                          {cp: ("answer", False, True), uc: ("answer", False, False)}),   # -1
            extracted_row("s1", 2, "V1", "fam-a", "citation",
                          {cp: ("none", False, False), uc: ("none", False, False)}),      # 0
            extracted_row("s1", 3, "V2", "fam-a", "answer", {cp: None, uc: None},
                          bound=False),                                 # no counterpart: 0
            extracted_row("s1", 4, "V1", "fam-a", "none",
                          {cp: ("none", False, False), uc: ("none", False, False)}),
        ]
        got = rows.h2b_rows(instances, cp, uc)
        self.assertEqual(got.d, (-1.0, 0.0, 0.0))
        self.assertEqual(got.labels["staleness"], ("answer", "citation", "answer"))
        self.assertEqual(got.detail["missed"], {cp: 2, uc: 3})
        del instances[0]["arms"][uc]
        with self.assertRaises(rows.UnpairedError):
            rows.h2b_rows(instances, cp, uc)

    def test_read_rows(self) -> None:
        def score(read: str, qtype: str, value: float, output: str = "answer") -> dict:
            return {"read_id": read, "question_type": qtype, "value": value, "output": output,
                    "family": "fam-a", "history_id": "s1"}
        grace = [score("r1", "changed", 1.0), score("r2", "uniform", 1.0, "invalid"),
                 score("r3", "known_then", 1.0), score("r4", "abstention", 0.0)]
        other = [score("r1", "changed", 0.0), score("r2", "uniform", 0.0),
                 score("r3", "known_then", 0.0), score("r4", "abstention", 1.0)]
        a, b = rows.read_values(grace, "H1b"), rows.read_values(other, "H1b")
        got = rows.read_rows(a, b, ("grace", "rrf"))
        self.assertEqual(got.keys, ("r1", "r2", "r4"))
        self.assertEqual(got.d, (1.0, 0.0, -1.0))            # the invalid output has the value 0
        self.assertEqual((got.clusters, got.histories), ({"fam-a"}, {"s1"}))
        with self.assertRaisesRegex(rows.UnpairedError, "1 reads only in grace"):
            rows.read_rows(a, rows.read_values(other[:3], "H1b"), ("grace", "rrf"))
        with self.assertRaises(rows.UnpairedError):
            rows.read_values([*grace, grace[0]], "H1b")

    def test_h1a_values(self) -> None:
        scores = [{"read_id": "conv-1:q0@9", "f1": 0.5, "output": "answer", "category": 1},
                  {"read_id": "conv-1:q1@9", "f1": None, "output": "invalid", "category": 4},
                  {"read_id": "conv-1:q2@9", "f1-adversarial": 1.0, "output": "answer",
                   "category": 5}]
        self.assertEqual(rows.read_values(scores, "H1a").values,
                         {"conv-1:q0@9": (0.5, "conv-1", "conv-1"),
                          "conv-1:q1@9": (0.0, "conv-1", "conv-1")})
        with self.assertRaises(rows.InputShapeError):       # the registered F1 on category 5
            rows.read_values([{"read_id": "conv-1:q3@9", "f1": 1.0, "category": 5}], "H1a")
        with self.assertRaises(rows.InputShapeError):       # category 2 without it
            rows.read_values([{"read_id": "conv-1:q3@9", "category": 2}], "H1a")

    def test_judge_values(self) -> None:
        scores = [{"read_id": "conv-1:q0@9", "output": "answer", "verdict": "correct",
                   "judge-accuracy": 1.0},
                  {"read_id": "conv-1:q1@9", "output": "invalid", "verdict": "invalid",
                   "judge-accuracy": None},                 # invalid output: wrong
                  {"read_id": "conv-1:q2@9", "output": "answer", "verdict": "invalid",
                   "judge-accuracy": None}]                 # unparsable judgement: left out
        got = rows.judge_values(scores)
        self.assertEqual({k: v[0] for k, v in got.values.items()},
                         {"conv-1:q0@9": 1.0, "conv-1:q1@9": 0.0})
        self.assertEqual(got.left_out, {"conv-1:q2@9"})
        with self.assertRaises(rows.InputShapeError):
            rows.judge_values([{"read_id": "conv-1:q0@9", "f1": 1.0}])

    def test_h2c_events(self) -> None:
        def event(history: str, kind: str, outcome: str = "answer", family: str = "list"
                  ) -> dict:
            return {"benchmark": "longmemeval-s", "history_id": history, "type": kind,
                    "outcome": outcome, "family": family}
        events = [event("h1", "C2"), event("h1", "C4", family="count"), event("h1", "C1"),
                  event("h2", "C3"), event("h2", "C2", outcome="citation"), event("h9", "C2"),
                  {**event("h1", "C2"), "benchmark": "locomo"}]
        got, counts = rows.h2c_events(events, ["h1", "h2", "h3"], "longmemeval-s")
        self.assertEqual(counts, {"h1": (2, 3), "h2": (1, 1), "h3": (0, 0)})
        self.assertEqual(got.d, (0.5, 0.5, -0.5, 0.5))
        self.assertEqual(got.cluster, ("h1", "h1", "h1", "h2"))
        self.assertEqual(got.detail["histories_without_answer_stale_event"], ["h3"])
        _, without = rows.h2c_events(events, ["h1", "h2", "h3"], "longmemeval-s",
                                     without_family="count")
        self.assertEqual(without, {"h1": (1, 2), "h2": (1, 1), "h3": (0, 0)})

    def test_session_clusters(self) -> None:
        histories = {"h1": {"session_ids": ["s1", "s2"]}, "h2": {"session_ids": ["s2", "s3"]},
                     "h3": {"session_ids": ["s3"]}, "h4": {"session_ids": ["s9"]}}
        self.assertEqual(rows.session_clusters(histories),
                         {"h1": "h1", "h2": "h1", "h3": "h1", "h4": "h4"})
        self.assertIsNone(rows.session_clusters({"h1": {"session_ids": []}, "h2": {}}))


class ReportTest(unittest.TestCase):
    """Run directories with synthetic records."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.n = 0

    def run_dir(self, name: str, records: dict[str, list[dict]], *, benchmark: str,
                split: str = "dev", status: str = "completed", upstream: tuple = (),
                **more: object) -> Path:
        self.n += 1
        path = self.root / f"{name}-{self.n}"
        path.mkdir()
        (path / "run.json").write_text(json.dumps(
            {"run_id": path.name, "experiment": "fixture", "stage": "score", "status": status,
             "code_sha": "0" * 40, "code_dirty": False,
             "data": [{"benchmark": benchmark, "split": split}],
             "upstream": [{"run_id": u.name, "path": u.as_posix()} for u in upstream],
             **more}), "utf-8")
        for file, rows_ in records.items():
            (path / file).write_text("".join(json.dumps(r) + "\n" for r in rows_), "utf-8")
        return path

    def system(self, engine: str, setting: str, benchmark: str, *, split: str = "held-out",
               **more: object) -> Path:
        path = self.run_dir("system", {}, benchmark=benchmark, split=split, **more)
        (path / "resolved-config.yaml").write_text(
            f"engine_config: {engine}\nbudget_tokens: 1024\n"
            f"model:\n  model_config: {report.SETTINGS[setting]}\n", "utf-8")
        return path

    def locomo_pair(self, conversations: list[str], zero: str | None = None, *,
                    reads: list[int] | None = None, registered: str | None = None
                    ) -> tuple[Path, Path]:
        """Per conversation an even number of reads: GRACE 1.0 and 0.5, slot table 0.5 and 0.5
        (difference 0.25); in the conversation `zero` the differences are 0.25 and -0.25.
        `registered`: the model setting; the runs are then on the held-out split and name an
        upstream system run."""
        grace, slots = [], []
        for c, n in zip(conversations, reads or [2] * len(conversations), strict=True):
            g, s = ((0.5, 0.25), (0.25, 0.5)) if c == zero else ((1.0, 0.5), (0.5, 0.5))
            for q in range(n):
                extra = {"category": 1 + q % 4} if registered else {}
                grace.append({"read_id": f"{c}:q{q}@9", "f1": g[q % 2], "output": "answer",
                              **extra})
                slots.append({"read_id": f"{c}:q{q}@9", "f1": s[q % 2], "output": "answer",
                              **extra})
        out = []
        for records, engine in zip((grace, slots), report.ENGINES["H1a"], strict=True):
            split, upstream = "dev", ()
            if registered:
                split, upstream = "held-out", (self.system(engine, registered, "locomo"),)
            out.append(self.run_dir("score", {"scores.jsonl": records}, benchmark="locomo",
                                    split=split, upstream=upstream))
        return out[0], out[1]

    # -- H1a ----------------------------------------------------------------------------------

    def test_h1a_supported_when_every_conversation_is_positive(self) -> None:
        pair = self.locomo_pair([f"conv-{i}" for i in range(8)])
        got, runs = report.analyse_h1("H1a", {"a": pair}, "development")
        a = got["settings"]["a"]
        self.assertEqual(got["settings"]["b"], {"status": rules.NOT_PROVIDED})
        self.assertNotIn("verdict", got)                     # no verdict over the settings
        self.assertEqual(got["label_note"], rules.H1A_LABEL_NOTE)
        self.assertEqual((a["rows"], a["clusters"], a["mixed_model_clusters"]), (16, 8, 8))
        self.assertEqual((a["bootstrap"]["value"], a["bootstrap"]["ci95"]), (0.25, [0.25, 0.25]))
        self.assertTrue(a["co_requirement"]["all_positive"])
        self.assertEqual(a["verdict"], rules.SUPPORTED)
        # one-sample z-test: mean 0.25, sample variance (16 * 0.0625) / 15
        self.assertTrue(a["mixed_model"]["at_boundary"])
        self.assertAlmostEqual(a["mixed_model"]["se"], math.sqrt(1 / 15 / 16), places=14)
        self.assertEqual(a["agreement"]["status"], "agrees")
        self.assertTrue(a["without_conv_30"]["status"].startswith("not applicable"))
        sens = a["sensitivity"]
        self.assertEqual(sens["sign_test_over_clusters"]["p_two_sided"], 2 / 256)
        self.assertEqual(sens["macro_mean_of_cluster_means"]["value"], 0.25)
        self.assertEqual(sens["leave_one_cluster_out"]["conv-0"]["clusters"], 7)
        self.assertEqual(sorted(runs), ["h1a-a-comparator", "h1a-a-grace"])
        self.assertEqual(runs["h1a-a-grace"]["system"]["not_verified"],
                         ["budget_tokens", "engine_config", "model_config"])

    def test_h1a_zero_difference_and_the_version_without_conv_30(self) -> None:
        names = [f"conv-{i}" for i in (26, 30, 41, 42, 43, 44, 47, 48)]
        got, _ = report.analyse_h1("H1a", {"b": self.locomo_pair(names, zero="conv-30")},
                                   "development")
        b = got["settings"]["b"]
        self.assertGreater(b["bootstrap"]["ci95"][0], 0)     # the interval alone would support
        self.assertEqual(b["conversation_differences"]["conv-30"]["difference"], 0.0)
        self.assertEqual(b["co_requirement"]["not_positive"], ["conv-30"])
        self.assertEqual(b["verdict"], rules.NOT_SUPPORTED)
        self.assertIsNone(b["sensitivity"]["sign_test_over_clusters"]["p_two_sided"])
        rest = b["without_conv_30"]
        self.assertEqual((rest["rows"], rest["clusters"]), (14, 7))
        self.assertEqual(rest["co_requirement"]["conversations"], 7)
        self.assertEqual(rest["outcome_of_the_rule"], rules.SUPPORTED)
        self.assertNotIn("agreement", rest)
        self.assertNotIn("verdict", rest)

    def test_h1a_contradicted_under_the_general_rule(self) -> None:
        slots, grace = self.locomo_pair([f"conv-{i}" for i in range(8)])     # swapped
        with mock.patch.dict(report.ENGINES, {"H1a": report.ENGINES["H1a"]}):
            got, _ = report.analyse_h1("H1a", {"a": (grace, slots)}, "development")
        self.assertEqual(got["settings"]["a"]["verdict"], rules.CONTRADICTED)

    def test_h1a_without_the_audited_questions(self) -> None:
        pair = self.locomo_pair(["conv-1", "conv-2"])
        got, _ = report.analyse_h1("H1a", {"a": pair}, "development",
                                   audited=["conv-1:q0", "conv-9:q0"])
        part = got["settings"]["a"]["without_audited_questions"]
        self.assertEqual((part["audited_questions_listed"],
                          part["audited_questions_in_the_runs"]), (2, 1))
        self.assertEqual((part["rows"], part["clusters"]), (3, 2))
        # conv-1 keeps q1 (difference 0): not positive
        self.assertEqual(part["co_requirement"]["not_positive"], ["conv-1"])
        self.assertEqual(part["outcome_of_the_rule"], rules.NOT_SUPPORTED)

    def test_h1a_alongside(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        standalone = self.run_dir("standalone", {"scores.jsonl": [
            {"read_id": f"{c}:q{q}@9", "f1": 0.0, "output": "answer"}
            for c in ("conv-1", "conv-2") for q in range(2)]}, benchmark="locomo")

        def judged(first: float, verdict: str = "correct") -> Path:
            records = [{"read_id": f"{c}:q{q}@9", "output": "answer", "verdict": "correct",
                        "judge-accuracy": first} for c in ("conv-1", "conv-2") for q in range(2)]
            records[0]["verdict"] = verdict
            return self.run_dir("judge", {"scores.jsonl": records}, benchmark="locomo")

        got, runs = report.analyse_h1("H1a", {"a": (grace, slots)}, "development",
                                      standalone={"a": standalone},
                                      judge={"a": (judged(1.0), judged(0.0))})
        alongside = got["settings"]["a"]["alongside"]
        self.assertEqual(alongside["standalone_slot_table"]["bootstrap"]["value"], 0.75)
        self.assertNotIn("verdict", alongside["standalone_slot_table"])
        self.assertEqual(alongside["blind_judge_accuracy"]["bootstrap"]["value"], 1.0)
        self.assertEqual(alongside["blind_judge_accuracy"]["judgements_left_out"], 0)
        self.assertIn("h1a-a-standalone", runs)
        self.assertIn("h1a-a-judge-2", runs)
        # a judgement that could not be parsed for one system only: not computed
        got, _ = report.analyse_h1("H1a", {"a": (grace, slots)}, "development",
                                   judge={"a": (judged(1.0, "invalid"), judged(0.0))})
        status = got["settings"]["a"]["alongside"]["blind_judge_accuracy"]["status"]
        self.assertTrue(status.startswith("not computed: 1 reads"))

    def test_unpaired_runs_are_not_tested_and_the_rest_is_reported(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        lines = (slots / "scores.jsonl").read_text("utf-8").splitlines(keepends=True)
        (slots / "scores.jsonl").write_text("".join(lines[:-1]), "utf-8")
        got, _ = report.analyse_h1("H1a", {"a": (grace, slots),
                                           "b": self.locomo_pair(["conv-1", "conv-2"])},
                                   "development")
        a = got["settings"]["a"]
        self.assertEqual((a["status"], a["verdict"]), (rules.NOT_TESTED, rules.NOT_TESTED))
        self.assertEqual(a["reason"], "unpaired (1 reads only in configs/engines/grace.yaml, "
                                      "0 only in configs/engines/grace-slots.yaml)")
        self.assertNotIn("bootstrap", a)
        self.assertEqual(got["settings"]["b"]["verdict"], rules.SUPPORTED)

    def test_incomplete_run_is_not_tested(self) -> None:
        grace, _ = self.locomo_pair(["conv-1", "conv-2"])
        failed = self.run_dir("failed", {}, benchmark="locomo", status="failed")
        got, _ = report.analyse_h1("H1a", {"a": (grace, failed)}, "development")
        a = got["settings"]["a"]
        self.assertEqual((a["status"], a["verdict"]), (rules.NOT_TESTED, rules.NOT_TESTED))
        self.assertNotIn("bootstrap", a)
        self.assertIn("failed", a["reason"])

    def test_registered_h1a_population_by_identity(self) -> None:
        pair = self.locomo_pair(CONVERSATIONS, reads=READS, registered="a")
        got, runs = report.analyse_h1("H1a", {"a": pair}, "registered", clusters=CONVERSATIONS)
        a = got["settings"]["a"]
        self.assertEqual((a["status"], a["rows"], a["clusters"]), (report.ANALYSED, 1232, 8))
        self.assertEqual(a["without_conv_30"]["rows"], 1151)
        self.assertEqual(runs["h1a-a-grace"]["system"]["not_verified"], [])
        # a conversation that is not registered: an error; a registered one missing: not tested
        other = [*CONVERSATIONS[:7], "conv-99"]
        with self.assertRaisesRegex(report.PopulationError, "conv-99"):
            report.analyse_h1("H1a", {"a": self.locomo_pair(other, reads=READS, registered="a")},
                              "registered", clusters=CONVERSATIONS)
        seven = self.locomo_pair(CONVERSATIONS[:7], reads=READS[:7], registered="a")
        got, _ = report.analyse_h1("H1a", {"a": seven}, "registered", clusters=CONVERSATIONS)
        self.assertEqual(got["settings"]["a"]["reason"],
                         "incomplete: 1 of 8 registered conversations missing (conv-50)")
        # the eight conversations with fewer or more reads than 1,232
        fewer = self.locomo_pair(CONVERSATIONS, reads=[*READS[:7], 160], registered="a")
        got, _ = report.analyse_h1("H1a", {"a": fewer}, "registered", clusters=CONVERSATIONS)
        self.assertEqual(got["settings"]["a"]["reason"],
                         "incomplete: 1230 of 1232 registered reads")
        more = self.locomo_pair(CONVERSATIONS, reads=[*READS[:7], 164], registered="a")
        with self.assertRaisesRegex(report.PopulationError, "1234 reads"):
            report.analyse_h1("H1a", {"a": more}, "registered", clusters=CONVERSATIONS)

    def test_registered_h1a_reads_are_end_of_history_reads(self) -> None:
        grace, slots = self.locomo_pair(CONVERSATIONS, reads=READS, registered="b")
        for path in (grace, slots):
            text = (path / "scores.jsonl").read_text("utf-8")
            (path / "scores.jsonl").write_text(text.replace("conv-41:q0@9", "conv-41:q0@5"),
                                               "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "more than one version"):
            report.analyse_h1("H1a", {"b": (grace, slots)}, "registered",
                              clusters=CONVERSATIONS)

    def test_registered_scope_checks_split_benchmark_and_dirty_code(self) -> None:
        records = {"scores.jsonl": []}
        with self.assertRaisesRegex(report.PopulationError, "held-out"):
            report.load_run(self.run_dir("dev", records, benchmark="locomo"), (), "registered",
                            "locomo")
        with self.assertRaisesRegex(report.PopulationError, "dev"):
            report.load_run(self.run_dir("held", records, benchmark="locomo", split="held-out"),
                            (), "development", "locomo")
        with self.assertRaisesRegex(report.PopulationError, "change-seq"):
            report.load_run(self.run_dir("other", records, benchmark="locomo"), (),
                            "development", "change-seq")
        missing = self.run_dir("nosplit", records, benchmark="locomo", split="held-out")
        data = json.loads((missing / "run.json").read_text("utf-8"))
        del data["data"][0]["split"]
        (missing / "run.json").write_text(json.dumps(data), "utf-8")
        for scope in report.SCOPES:
            with self.assertRaisesRegex(report.PopulationError, "no split"):
                report.load_run(missing, (), scope, "locomo")
        data["data"] = []
        (missing / "run.json").write_text(json.dumps(data), "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "names no data"):
            report.load_run(missing, (), "registered", "locomo")
        dirty = self.run_dir("dirty", records, benchmark="locomo", split="held-out",
                             code_dirty=True)
        with self.assertRaisesRegex(report.PopulationError, "code_dirty"):
            report.load_run(dirty, (), "registered", "locomo")

    def test_registered_scope_needs_a_verified_upstream(self) -> None:
        engine = report.ENGINES["H1a"][0]

        def score(*upstream: Path) -> Path:
            return self.run_dir("score", {"scores.jsonl": []}, benchmark="locomo",
                                split="held-out", upstream=upstream)

        def load(path: Path) -> dict:
            return report.load_score_run(path, "registered", "locomo", engine, "a")

        with self.assertRaisesRegex(report.PopulationError, "no upstream"):
            load(score())
        bare = self.run_dir("bare", {}, benchmark="locomo", split="held-out")
        with self.assertRaisesRegex(report.PopulationError, "resolved-config"):
            load(score(bare))
        partial = self.run_dir("partial", {}, benchmark="locomo", split="held-out")
        (partial / "resolved-config.yaml").write_text(f"engine_config: {engine}\n", "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "budget_tokens"):
            load(score(partial))
        good = self.system(engine, "a", "locomo")
        self.assertEqual(load(score(good))["system"]["not_verified"], [])
        self.assertEqual(load(score(partial, good))["system"]["engine_config"], engine)
        # every upstream is read: the second one records another engine
        wrong = self.system("configs/engines/rrf.yaml", "a", "locomo")
        with self.assertRaisesRegex(report.PopulationError, "engine_config"):
            load(score(good, wrong))
        with self.assertRaisesRegex(report.PopulationError, "model_config"):
            load(score(self.system(engine, "b", "locomo")))
        with self.assertRaisesRegex(report.PopulationError, "code_dirty"):
            load(score(self.system(engine, "a", "locomo", code_dirty=True)))

    def test_development_scope_checks_what_the_upstream_records(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        upstream = self.system("configs/engines/rrf.yaml", "a", "locomo", split="dev")
        data = json.loads((grace / "run.json").read_text("utf-8"))
        data["upstream"] = [{"run_id": "system", "path": upstream.as_posix()}]
        (grace / "run.json").write_text(json.dumps(data), "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "engine_config"):
            report.analyse_h1("H1a", {"a": (grace, slots)}, "development")

    # -- H1b ----------------------------------------------------------------------------------

    def changeseq_pair(self, sequences: list[str], *, drop: str | None = None
                       ) -> tuple[Path, Path]:
        """Per sequence two reads (`changed`, `uniform`) and one `known_then` read: GRACE 1 and
        0, hybrid retrieval 0 and 0."""
        def records(values: tuple[float, float]) -> list[dict]:
            out = []
            for s in sequences:
                family = rows.SEQUENCE_ID.match(s)["family"]
                for q, (qtype, value) in enumerate((("changed", values[0]),
                                                    ("uniform", values[1]), ("known_then", 1.0))):
                    out.append({"read_id": f"{s}:r{q}@9", "question_type": qtype, "value": value,
                                "output": "answer", "family": family, "history_id": s})
            return out
        return (self.run_dir("grace", {"scores.jsonl": records((1.0, 0.0))},
                             benchmark="change-seq"),
                self.run_dir("rrf", {"scores.jsonl": [r for r in records((0.0, 0.0))
                                                      if r["read_id"] != drop]},
                             benchmark="change-seq"))

    def test_h1b_setting_b_has_a_verdict_and_setting_a_has_none(self) -> None:
        sequences = [f"fam-{f}-rho10-L200-{i:03d}" for f in "abc" for i in range(2)]
        got, _ = report.analyse_h1(
            "H1b", {"a": self.changeseq_pair(sequences), "b": self.changeseq_pair(sequences)},
            "development", excluded_families=["fam-c"])
        a, b = got["settings"]["a"], got["settings"]["b"]
        for entry in (a, b):
            self.assertEqual((entry["rows"], entry["clusters"]), (12, 3))
            self.assertEqual((entry["bootstrap"]["value"], entry["bootstrap"]["ci95"]),
                             (0.5, [0.5, 0.5]))
            self.assertTrue(entry["mixed_model"]["available"])
            self.assertEqual(entry["without_flagged_families"]["excluded_families"], ["fam-c"])
            self.assertEqual((entry["without_flagged_families"]["rows"],
                              entry["without_flagged_families"]["clusters"]), (8, 2))
        self.assertEqual(b["verdict"], rules.SUPPORTED)
        self.assertEqual(b["agreement"]["status"], "agrees")
        self.assertEqual(b["without_flagged_families"]["outcome_of_the_rule"], rules.SUPPORTED)
        self.assertNotIn("verdict", a)
        self.assertNotIn("agreement", a)
        self.assertNotIn("outcome_of_the_rule", a["without_flagged_families"])
        self.assertIn("no direction is predicted", a["note"])
        table = report.table_rows({"H2a": {"components": {}}, "H2b": {"components": {}},
                                   "H2c": {"components": {}}, "H1b": got,
                                   "H1a": {"settings": {"a": {"status": rules.NOT_PROVIDED},
                                                        "b": {"status": rules.NOT_PROVIDED}}}})
        self.assertEqual([(r["analysis"], r["verdict"]) for r in table],
                         [("H1b, setting (b)", rules.SUPPORTED), ("H1b, setting (a)", None)])
        with self.assertRaisesRegex(report.PopulationError, "fam-z"):
            report.analyse_h1("H1b", {"b": self.changeseq_pair(sequences)}, "development",
                              excluded_families=["fam-z"])

    def test_h1b_unpaired(self) -> None:
        sequences = ["fam-a-rho10-L200-000"]
        pair = self.changeseq_pair(sequences, drop="fam-a-rho10-L200-000:r1@9")
        got, _ = report.analyse_h1("H1b", {"b": pair}, "development")
        self.assertEqual(got["settings"]["b"]["status"], rules.NOT_TESTED)
        self.assertTrue(got["settings"]["b"]["reason"].startswith("unpaired (1 reads only in"))

    def test_registered_h1b_sequences(self) -> None:
        def population(sequences: list[str]) -> rows.Rows:
            families = frozenset(m["family"] for s in sequences
                                 if (m := rows.SEQUENCE_ID.match(s)))
            return rows.Rows((), (), (), frozenset(sequences), families)

        twenty = [f"fam-a-rho10-L200-{i:03d}" for i in range(20)]
        self.assertIsNone(report._check_h1b_sequences(population(twenty)))
        self.assertEqual(report._check_h1b_sequences(population(twenty[:19])),
                         "incomplete: 19 of 20 registered sequences of fam-a")
        with self.assertRaisesRegex(report.PopulationError, "21 sequences of fam-a"):
            report._check_h1b_sequences(population([*twenty, "fam-a-rho10-L200-020"]))
        with self.assertRaisesRegex(report.PopulationError, "density 3"):
            report._check_h1b_sequences(population([*twenty[:19], "fam-a-rho3-L200-000"]))
        with self.assertRaisesRegex(report.PopulationError, "generator's form"):
            report._check_h1b_sequences(population(["something-else"]))

    # -- H2a and H2b --------------------------------------------------------------------------

    def h2_runs(self, *, split: str = "dev", missed: tuple[str, ...] = ()) -> tuple[Path, Path]:
        cp, pl = report.H2A_STRATEGIES
        cpf = report.H2A_ALONGSIDE[0]
        uc, ucp = report.H2B_COMPARATORS.values()
        gold, extracted = [], []
        for family in ("fam-a", "fam-b"):
            for version in range(1, 5):
                over = version % 2 == 0          # predicate level over-marks every second read
                sequence = f"{family}-rho{10 if version < 3 else 30}-L200-000"
                gold.append(gold_row(sequence, version, "V1", family,
                                     {cp: ("none", False), pl: ("none", over),
                                      cpf: ("none", False)}, missed=missed))
                extracted.append(extracted_row(
                    sequence, version, "V1", family, "answer" if over else "none",
                    {cp: ("none", False, True), pl: ("none", over, True),
                     cpf: ("none", False, True),
                     uc: ("none", False, False), ucp: ("none", False, version == 4)}))
        return (self.run_dir("gold", {"instances.jsonl": gold}, benchmark="change-seq",
                             split=split),
                self.run_dir("extracted", {"instances.jsonl": extracted},
                             benchmark="change-seq", split=split))

    def test_h2a_and_h2b(self) -> None:
        gold, extracted = self.h2_runs()
        h2a, h2b, runs = report.analyse_h2(gold, extracted, "development",
                                           excluded_families=["fam-b"])
        for name in ("gold", "extracted"):
            c = h2a["components"][name]
            self.assertEqual((c["rows"], c["clusters"], c["clusters_without_rows"]), (8, 2, []))
            self.assertEqual((c["bootstrap"]["value"], c["bootstrap"]["ci95"]),
                             (-0.5, [-0.5, -0.5]))
            self.assertEqual(c["verdict"], rules.SUPPORTED)
            self.assertTrue(c["population"]["same_fresh_instances"])
            density = c["strata"]["revision_density"]
            self.assertEqual(sorted(density), ["10", "30"])
            self.assertEqual((density["10"]["rows"], density["10"]["bootstrap"]["value"]),
                             (4, -0.5))
            self.assertTrue(density["10"]["descriptive_only"])
            along = c["alongside"]["claim_pattern_filters - predicate_level"]
            self.assertEqual(along["bootstrap"]["value"], -0.5)
            self.assertNotIn("verdict", along)
            without = c["without_flagged_families"]
            self.assertEqual((without["rows"], without["clusters"]), (4, 1))
            self.assertEqual(without["outcome_of_the_rule"], rules.SUPPORTED)
            self.assertTrue(runs[f"h2-{name}"]["soundness"]["ok"])
        self.assertEqual(h2a["verdict"], rules.SUPPORTED)
        self.assertEqual(h2a["component_verdicts"], {"gold": rules.SUPPORTED,
                                                     "extracted": rules.SUPPORTED})
        first = h2b["components"]["used_claims"]
        self.assertEqual((first["rows"], first["bootstrap"]["value"]), (4, -1.0))
        self.assertEqual(first["mixed_model"]["reason"], "all differences identical")
        self.assertEqual(first["agreement"]["status"], "test not available")
        self.assertEqual(first["verdict"], rules.SUPPORTED)
        self.assertEqual(first["strata"]["staleness_by_event_log"]["answer"]["rows"], 4)
        self.assertEqual(h2b["components"]["used_claims_patterns"]["bootstrap"]["value"], -0.5)
        self.assertEqual(h2b["verdict"], rules.SUPPORTED)
        self.assertEqual(len(runs["h2-extracted"]["files"]["instances.jsonl"]), 64)
        only_gold, _, _ = report.analyse_h2(gold, None, "development")
        self.assertEqual(only_gold["verdict"], rules.NOT_EVALUATED)

    def test_swapped_h2_inputs(self) -> None:
        gold, extracted = self.h2_runs()
        with self.assertRaisesRegex(rows.InputShapeError, "swapped"):
            report.analyse_h2(extracted, gold, "development")

    def test_registered_h2_families_by_identity(self) -> None:
        gold, extracted = self.h2_runs(split="held-out")
        with self.assertRaisesRegex(report.PopulationError, "fam-b"):
            report.analyse_h2(gold, None, "registered", families=["fam-a", "fam-c"])
        h2a, _, _ = report.analyse_h2(gold, None, "registered",
                                      families=["fam-a", "fam-b", "fam-c"])
        self.assertEqual(h2a["components"]["gold"]["reason"],
                         "incomplete: 1 of 3 registered scenario families missing (fam-c)")
        h2a, _, _ = report.analyse_h2(gold, None, "registered", families=["fam-a", "fam-b"])
        self.assertEqual(h2a["components"]["gold"]["reason"],
                         "incomplete: 4 of 525 registered sequences")

    def test_soundness_gate_and_a_component_that_counts_against(self) -> None:
        gold, extracted = self.h2_runs(split="held-out", missed=("requery",))
        with mock.patch.object(report, "H2_SEQUENCES", 4):
            h2a, h2b, runs = report.analyse_h2(gold, extracted, "registered",
                                               families=["fam-a", "fam-b"])
        blocked = h2a["components"]["gold"]
        self.assertEqual((blocked["status"], blocked["verdict"]), (rules.BLOCKED, rules.BLOCKED))
        self.assertNotIn("bootstrap", blocked)
        self.assertEqual(runs["h2-gold"]["soundness"]["misses_against_requery"]["requery"], 8)
        self.assertEqual(h2a["components"]["extracted"]["verdict"], rules.SUPPORTED)
        self.assertEqual(h2a["verdict"], rules.BLOCKED)
        self.assertEqual(h2b["verdict"], rules.SUPPORTED)
        # development scope: the misses are reported and nothing is blocked
        gold, _ = self.h2_runs(missed=("requery",))
        h2a, _, runs = report.analyse_h2(gold, None, "development")
        self.assertEqual(h2a["components"]["gold"]["verdict"], rules.SUPPORTED)
        self.assertFalse(runs["h2-gold"]["soundness"]["ok"])

    def test_complete_component_is_reported_next_to_an_incomplete_one(self) -> None:
        gold, _ = self.h2_runs()
        failed = self.run_dir("extracted", {}, benchmark="change-seq", status="failed")
        with mock.patch.dict(report.DIRECTION, {"H2a": 1}):      # gold then counts against
            h2a, h2b, _ = report.analyse_h2(gold, failed, "development")
        self.assertEqual(h2a["components"]["gold"]["verdict"], rules.CONTRADICTED)
        self.assertIn("bootstrap", h2a["components"]["gold"])
        self.assertEqual(h2a["components"]["extracted"]["status"], rules.NOT_TESTED)
        self.assertEqual(h2a["verdict"], rules.NOT_TESTED)
        self.assertEqual(h2a["note"],
                         "cannot be supported: component gold counts against (contradicted)")
        self.assertEqual(h2b["verdict"], rules.NOT_TESTED)

    # -- H2c ----------------------------------------------------------------------------------

    def h2c_runs(self, *, split: str = "dev", sessions: bool = False,
                 conversations: tuple[str, ...] = ("conv-30", "conv-41")) -> dict[str, Path]:
        def event(benchmark: str, history: str, kind: str, family: str = "list") -> dict:
            return {"benchmark": benchmark, "history_id": history, "type": kind,
                    "outcome": "answer", "family": family}
        lme = [event("longmemeval-s", h, k, f) for h in ("h1", "h2", "h3", "h4")
               for k, f in (("C2", "list"), ("C4", "count"), ("C3", "pending"), ("C1", "current"))]
        locomo = [event("locomo", h, k) for h in conversations
                  for k in (("C1", "C5", "C2") if h != "conv-30" else ("C2", "C2", "C1"))]
        shared = {"h1": ["s1"], "h2": ["s1", "s2"], "h3": ["s3"], "h4": ["s4"]}
        return {
            "longmemeval-s": self.run_dir("lme", {
                "events.jsonl": lme,
                "histories.jsonl": [{"benchmark": "longmemeval-s", "history_id": h,
                                     **({"session_ids": shared[h]} if sessions else {})}
                                    for h in ("h1", "h2", "h3", "h4")]},
                benchmark="longmemeval-s", split=split),
            "locomo": self.run_dir("locomo", {
                "events.jsonl": locomo,
                "histories.jsonl": [{"benchmark": "locomo", "history_id": h}
                                    for h in conversations]}, benchmark="locomo", split=split)}

    def test_h2c(self) -> None:
        got, _ = report.analyse_h2c(self.h2c_runs(), "development",
                                    longmemeval_histories=["h1", "h2", "h3"])
        a = got["components"]["longmemeval-s"]
        self.assertEqual((a["rows"], a["clusters"], a["mixed_model_clusters"]), (12, 3, 3))
        self.assertEqual((a["bootstrap"]["value"], a["bootstrap"]["ci95"]), (0.75, [0.75, 0.75]))
        self.assertEqual(a["verdict"], rules.SUPPORTED)
        self.assertEqual(a["mixed_model"]["share"], 0.75)
        self.assertAlmostEqual(a["without_count_family"]["bootstrap"]["value"], 2 / 3)
        self.assertEqual(a["without_count_family"]["rows"], 9)
        # the history outside the list is reported separately and not pooled
        self.assertEqual((a["other_strata"]["histories"], a["other_strata"]["rows"]), (1, 4))
        self.assertTrue(a["session_clusters"]["status"].startswith("not available"))
        self.assertEqual(a["sensitivity"]["sign_test_over_clusters"]["above"], 3)
        b = got["components"]["locomo"]
        self.assertAlmostEqual(b["bootstrap"]["value"], 0.5)          # 3 of 6 events
        self.assertEqual(b["verdict"], rules.NOT_ABOVE)
        self.assertNotIn("mixed_model", b)
        rest = b["without_conv_30"]                                    # 1 of 3 events
        self.assertAlmostEqual(rest["bootstrap"]["value"], 1 / 3)
        self.assertEqual((rest["rows"], rest["clusters"]), (3, 1))
        self.assertEqual(rest["outcome_of_the_rule"], rules.NOT_ABOVE)
        self.assertIn("without_count_family", rest)
        self.assertEqual(got["verdict"], rules.COUNTS_AGAINST)
        self.assertEqual(got["description"], "locomo: point estimate at or below the threshold")

    def test_h2c_listed_histories_and_session_clusters(self) -> None:
        runs = self.h2c_runs(sessions=True)
        got, _ = report.analyse_h2c({"longmemeval-s": runs["longmemeval-s"]}, "development",
                                    longmemeval_histories=["h1", "h2", "h3", "h9"])
        self.assertEqual(got["components"]["longmemeval-s"]["reason"],
                         "incomplete: 1 of 4 listed histories missing (h9)")
        self.assertEqual(got["verdict"], rules.NOT_TESTED)
        got, _ = report.analyse_h2c({"longmemeval-s": runs["longmemeval-s"]}, "development")
        joined = got["components"]["longmemeval-s"]["session_clusters"]
        self.assertEqual((joined["clusters"], joined["largest_cluster_histories"]), (3, 2))
        self.assertFalse(joined["most_histories_in_one_cluster"])
        self.assertEqual(got["components"]["longmemeval-s"]["other_strata"], {"histories": 0})

    def test_registered_h2c_populations(self) -> None:
        runs = self.h2c_runs(split="held-out")
        with self.assertRaisesRegex(report.PopulationError, "277"):
            report.analyse_h2c({"longmemeval-s": runs["longmemeval-s"]}, "registered")
        with self.assertRaisesRegex(report.PopulationError, "has 3 IDs"):
            report.analyse_h2c({"longmemeval-s": runs["longmemeval-s"]}, "registered",
                               longmemeval_histories=["h1", "h2", "h3"])
        with mock.patch.object(report, "LONGMEMEVAL_HISTORIES", 3):
            got, _ = report.analyse_h2c({"longmemeval-s": runs["longmemeval-s"]}, "registered",
                                        longmemeval_histories=["h1", "h2", "h3"])
        self.assertEqual(got["components"]["longmemeval-s"]["clusters"], 3)
        got, _ = report.analyse_h2c({"locomo": runs["locomo"]}, "registered",
                                    conversations=["conv-30", "conv-41", "conv-42"])
        self.assertEqual(got["components"]["locomo"]["reason"],
                         "incomplete: 1 of 3 registered conversations missing (conv-42)")
        with self.assertRaisesRegex(report.PopulationError, "conv-41"):
            report.analyse_h2c({"locomo": runs["locomo"]}, "registered",
                               conversations=["conv-30"])

    # -- CLI ----------------------------------------------------------------------------------

    def test_cli_writes_result_and_table(self) -> None:
        gold, extracted = self.h2_runs()
        flagged = self.root / "flagged.txt"
        flagged.write_text("# flagged by the audit\nfam-b\n\n", "utf-8")
        out = self.root / "out"
        with mock.patch("sys.stdout"):
            self.assertEqual(cli.main(["--scope", "development", "--out", str(out),
                                       "--h2a-gold", str(gold),
                                       "--h2-extracted", str(extracted),
                                       "--excluded-families", str(flagged)]), 0)
        result = json.loads((out / "result.json").read_text("utf-8"))
        self.assertEqual(result["scope"], "development")
        self.assertEqual(len(result["code_sha"]), 40)
        self.assertEqual(result["constants"]["bootstrap"]["seed"], 20261129)
        self.assertEqual(result["constants"]["mixed_model"]["grid_points"], 121)
        self.assertEqual(result["software"], {"numpy": "2.5.5", "scipy": "1.18.1"})
        self.assertEqual(result["runs"]["h2-gold"]["run_id"], gold.name)
        self.assertEqual((result["lists"]["excluded_families"]["entries"],
                          len(result["lists"]["excluded_families"]["sha256"])), (1, 64))
        self.assertIsNone(result["registered_populations"])
        self.assertEqual([r["analysis"] for r in result["table"]],
                         ["H2a, gold graphs", "H2a, extracted graphs", "H2b, against used_claims",
                          "H2b, against used_claims_patterns"])
        table = (out / "table.md").read_text("utf-8")
        self.assertIn("| H2a, gold graphs | 8 | 2 (0); 2 | -0.5000 [-0.5000, -0.5000] |", table)
        self.assertIn("| converged |", table)
        self.assertIn("not available: all differences identical", table)
        self.assertIn("Soundness check, h2-gold", table)
        with self.assertRaises(SystemExit):
            cli.main(["--scope", "development", "--out", str(out)])

    def test_cli_registered_scope_refuses_dirty_code_and_a_missing_tag(self) -> None:
        argv = ["--scope", "registered", "--out", str(self.root / "never")]
        with mock.patch.object(cli.rundir, "code_state",
                               return_value=CodeState("0" * 40, True)), \
                self.assertRaisesRegex(SystemExit, "uncommitted"):
            cli.main(argv)
        clean = mock.patch.object(cli.rundir, "code_state",
                                  return_value=CodeState("0" * 40, False))
        with clean, mock.patch.object(cli, "tag_commit", return_value=None), \
                self.assertRaisesRegex(SystemExit, "tag"):
            cli.main(argv)
        with clean, mock.patch.object(cli, "tag_commit", return_value="1" * 40), \
                mock.patch.object(cli, "tag_is_ancestor", return_value=False), \
                self.assertRaisesRegex(SystemExit, "ancestor"):
            cli.main(argv)
        self.assertFalse((self.root / "never").exists())

    def test_cli_registered_populations_come_from_the_frozen_configs(self) -> None:
        got = cli.registered_populations()
        self.assertEqual(got["locomo_conversations"], CONVERSATIONS)
        self.assertEqual(len(got["families"]), 15)
        self.assertIn("restaurant-booking", got["families"])
        self.assertEqual(sorted(got["sources"]), [cli.LOCOMO_CONFIG, cli.CHANGESEQ_CONFIG])

    def test_cli_registered_run_on_synthetic_held_out_fixtures(self) -> None:
        pair = self.locomo_pair(CONVERSATIONS, reads=READS, registered="a")
        out = self.root / "registered"
        clean = mock.patch.object(cli.rundir, "code_state",
                                  return_value=CodeState("0" * 40, False))
        with clean, mock.patch.object(cli, "tag_commit", return_value="1" * 40), \
                mock.patch.object(cli, "tag_is_ancestor", return_value=True), \
                mock.patch("sys.stdout"):
            cli.main(["--scope", "registered", "--out", str(out), "--h1a-a", str(pair[0]),
                      str(pair[1])])
        result = json.loads((out / "result.json").read_text("utf-8"))
        a = result["hypotheses"]["H1a"]["settings"]["a"]
        self.assertEqual((a["verdict"], a["rows"]), (rules.SUPPORTED, 1232))
        self.assertEqual(result["registered_populations"]["locomo_conversations"], CONVERSATIONS)
        self.assertEqual(result["runs"]["h1a-a-grace"]["system"]["not_verified"], [])
        self.assertEqual(result["hypotheses"]["H2a"]["verdict"], rules.NOT_EVALUATED)


if __name__ == "__main__":
    unittest.main()
