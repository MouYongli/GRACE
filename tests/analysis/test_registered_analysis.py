"""The registered hypothesis analysis (protocol sections 2, 6, 7 and 10): bootstrap, mixed-model
test, decision rules, strict pairing, population checks, sensitivity analyses and the CLI.

Synthetic fixtures only, small enough to check by hand. The reproduction of the development
table of the protocol runs on development run directories and is not part of the tests.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import registered_analysis as cli
from grace.eval.analysis.metrics import ablation_a, ablation_a_extracted
from grace.eval.analysis.registered import (
    bootstrap,
    mixed_model,
    provenance,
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
# The registered populations and the frozen contents, as the CLI reads them from the frozen
# configs. The change-seq benchmark config is frozen unbound: the tests bind a manifest.
REGISTERED, _FROZEN, _ = cli.frozen_files()
FROZEN = {**_FROZEN, "manifests": {**_FROZEN["manifests"], "change-seq": "c" * 64}}
GRACE, SLOTS = report.ENGINES["H1a"]
RRF = report.ENGINES["H1b"][1]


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
        # a cluster exactly on the threshold counts as not in the predicted direction
        tie = sensitivity.sign_test(clusters(7, 0, 1), direction=1)
        self.assertEqual((tie["above"], tie["on_threshold"], tie["in_predicted_direction"]),
                         (7, 1, 7))
        self.assertAlmostEqual(tie["p_two_sided"], 2 * 9 / 256)           # 7 of 8
        against = sensitivity.sign_test(clusters(7, 0, 1), direction=-1)
        self.assertEqual(against["in_predicted_direction"], 0)
        self.assertAlmostEqual(against["p_two_sided"], 2 / 256)           # 0 of 8
        self.assertEqual(sensitivity.sign_test(clusters(12, 3), direction=1)["p_two_sided"],
                         sensitivity.sign_test(clusters(12, 3))["p_two_sided"])
        undirected = sensitivity.sign_test(clusters(7, 0, 1))
        self.assertEqual((undirected["on_threshold"], undirected["p_two_sided"]), (1, None))
        # against one half: 3 of 4 events is above, 1 of 4 below
        share = {"h1": {"rows": 4, "sum": 3.0, "mean": 0.75},
                 "h2": {"rows": 4, "sum": 1.0, "mean": 0.25},
                 "h3": {"rows": 0, "sum": 0.0, "mean": None}}
        got = sensitivity.sign_test(share, 0.5, 1)
        self.assertEqual((got["above"], got["below"], got["clusters"],
                          got["clusters_without_rows"]), (1, 1, 2, 1))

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
            "view_id": binding.lower(), "family": family, "schedule": "per_turn",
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
            "schedule": "per_turn", "arms": {a: entry(v) for a, v in full.items()}}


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

    def test_h1b_read_schedule_and_family(self) -> None:
        def score(read: str, family: str = "pet-care") -> dict:
            return {"read_id": read, "question_type": "changed", "value": 1.0,
                    "output": "answer", "family": family,
                    "history_id": "pet-care-rho10-L200-000"}
        got = rows.read_values([score("pet-care-rho10-L200-000:A20d1:r01:q1@32"),
                                score("pet-care-rho10-L200-000:U10:r01:q1@40")], "H1b")
        self.assertEqual(got.schedules, {"A20d1", "U10"})
        self.assertEqual(rows.schedule_of("r1", "s1"), "")
        with self.assertRaisesRegex(rows.InputShapeError, "names 'pet-care'"):
            rows.read_values([score("pet-care-rho10-L200-000:A20d1:r01:q1@32", "home-repair")],
                             "H1b")
        with self.assertRaisesRegex(rows.InputShapeError, "lacks the field 'family'"):
            rows.read_values([{"read_id": "x", "question_type": "changed"}], "H1b")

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
        with self.assertRaisesRegex(rows.InputShapeError, "h9"):     # not in histories.jsonl
            rows.h2c_events(events, ["h1"], "longmemeval-s", known=["h1", "h2", "h3"])
        with self.assertRaisesRegex(rows.InputShapeError, "lacks the field 'outcome'"):
            rows.h2c_events([{"benchmark": "longmemeval-s", "history_id": "h1"}], ["h1"],
                            "longmemeval-s")

    def test_session_clusters(self) -> None:
        sessions = {"h4": ["s9"], "h3": ["s3"], "h2": ["s2", "s3"], "h1": ["s1", "s2"]}
        # joined transitively; a cluster is named after its smallest history ID
        self.assertEqual(rows.session_clusters(sessions),
                         {"h1": "h1", "h2": "h1", "h3": "h1", "h4": "h4"})


class ReportTest(unittest.TestCase):
    """Run directories with synthetic records, written in the shapes of the development runs."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.n = 0
        self.node_of: dict[Path, Path | None] = {}       # score run -> its system or read run

    # -- fixtures -----------------------------------------------------------------------------

    def run_dir(self, name: str, records: dict[str, list[dict]] | None = None, *,
                benchmark: str, split: str = "dev", status: str = "completed",
                upstream: tuple = (), stage: str | None = None, config: dict | None = None,
                manifest: str | None = None, **more: object) -> Path:
        self.n += 1
        path = self.root / f"{name}-{self.n}"
        path.mkdir()
        if stage is None:
            stage = "probe" if records and "scores.jsonl" not in records else "score"
        named = [{"run_id": json.loads((u / "run.json").read_text("utf-8"))["run_id"],
                  "path": u.as_posix(),
                  "run_json_sha256": hashlib.sha256((u / "run.json").read_bytes()).hexdigest()}
                 for u in upstream]
        (path / "run.json").write_text(json.dumps(
            {"run_id": path.name, "experiment": "fixture", "stage": stage, "status": status,
             "code_sha": "0" * 40, "code_dirty": False,
             "data": [{"benchmark": benchmark, "split": split,
                       "manifest_sha256": manifest or FROZEN["manifests"][benchmark]}],
             "upstream": named, **more}), "utf-8")
        if config is not None:
            (path / "resolved-config.yaml").write_text(yaml.safe_dump(config), "utf-8")
        for file, rows_ in (records or {}).items():
            (path / file).write_text("".join(json.dumps(r) + "\n" for r in rows_), "utf-8")
        return path

    @staticmethod
    def write_side(engine: str) -> dict:
        """The write-side block the harness derives from an engine config (key structure of
        the development runs)."""
        block = FROZEN["engines"][engine]
        params = block.get("params") or {}
        return {"engine": block["engine"], "engine_llm": None,
                "extension": (params.get("components") or {}).get("extension"),
                "resident_views": {"views": params.get("views"),
                                   "staleness": params.get("staleness")},
                "writer": params.get("writer"), "writer_model": block.get("writer_model"),
                "files": {"writer": "4" * 64}}

    def system(self, engine: str, setting: str, benchmark: str, *, split: str = "held-out",
               stage: str = "system", edit: object = None, **more: object) -> Path:
        """A run of one stage, with the keys the development runs of that stage record:
        `system` (writer endpoint under `model.writer`), `read` (no writer endpoint; the write
        side under `write_side`), `ingest` (harness ingest, with `model.writer`) and `replay`
        (an ingest run of `grace.cli.replay_views`: no `model` block)."""
        block = copy.deepcopy(FROZEN["engines"][engine])
        has_writer = "writer_model" in block
        config = {"stage": "ingest" if stage == "replay" else stage, "engine_config": engine,
                  "engine": block, "write_side": self.write_side(engine), "seed": 0}
        model = {"model_config": report.SETTINGS[setting], "thinking": False,
                 "decoding": {"temperature": 0.0, "top_p": 1.0}}
        if stage in ("system", "read"):
            config.update(budget_tokens=1024, answer_max_tokens=256, model=model)
            if has_writer:
                config["engine_settings"] = {"rendering": {"mode": "template"}}
        if stage in ("system", "ingest") and has_writer:
            config["model"] = {**model, "writer": {"model_config": provenance.WRITER_MODEL}}
        if stage == "replay":
            config["view_replay"] = {"source": "stored change sets"}
        if stage == "read" and more.get("upstream"):
            ingest = more["upstream"][0]
            (ingest / "snapshot").mkdir(exist_ok=True)
            (ingest / "snapshot" / "manifest.json").write_text("{}", "utf-8")
            config["upstream_ingest"] = {
                "run_id": json.loads((ingest / "run.json").read_text("utf-8"))["run_id"],
                "engine_config": yaml.safe_load((ingest / "resolved-config.yaml").read_text(
                    "utf-8"))["engine_config"],
                "manifest_sha256": hashlib.sha256(b"{}").hexdigest()}
        if edit:
            edit(config)
        return self.run_dir(config["stage"], benchmark=benchmark, split=split,
                            stage=config["stage"], config=config, **more)

    def read_chain(self, engine: str, setting: str, benchmark: str, **more: object) -> Path:
        """read -> ingest (replay of stored change sets) -> ingest (harness), the shape of the
        development LoCoMo chains."""
        harness = self.system(engine, setting, benchmark, stage="ingest")
        replay = self.system(engine, setting, benchmark, stage="replay", upstream=(harness,))
        return self.system(engine, setting, benchmark, stage="read", upstream=(replay,), **more)

    def judge_node(self, system: Path, benchmark: str = "locomo", *, split: str = "held-out",
                   edit: object = None) -> Path:
        """A judge run as `grace.cli.run.judge` records it (shape of the development runs)."""
        config = {"judge": "blind", "judge_config": provenance.JUDGE_CONFIG,
                  "judge_config_sha256": FROZEN["judge"]["sha256"],
                  "model_config": FROZEN["judge"]["content"]["model"]["model_config"],
                  "model": dict(FROZEN["judge"]["content"]["model"]),
                  "prompt": "judge",
                  "prompt_sha256": FROZEN["judge"]["content"]["prompt_sha256"]}
        if edit:
            edit(config)
        return self.run_dir("judge", benchmark=benchmark, split=split, stage="judge",
                            config=config, upstream=(system,))

    def score(self, records: list[dict], benchmark: str, engine: str,
              registered: str | None, **more: object) -> Path:
        """A score run; `registered`: the model setting, and then a held-out run with an
        upstream system run."""
        if registered:
            chained = benchmark == "locomo" and "writer_model" in FROZEN["engines"][engine]
            node = (self.read_chain if chained else self.system)(engine, registered, benchmark)
            more = {"split": "held-out", "upstream": (node,), **more}
        path = self.run_dir("score", {"scores.jsonl": records}, benchmark=benchmark, **more)
        self.node_of[path] = more.get("upstream", (None,))[0]
        return path

    def locomo_pair(self, conversations: list[str], zero: str | None = None, *,
                    reads: list[int] | None = None, registered: str | None = None
                    ) -> tuple[Path, Path]:
        """Per conversation an even number of reads: GRACE 1.0 and 0.5, slot table 0.5 and 0.5
        (difference 0.25); in the conversation `zero` the differences are 0.25 and -0.25."""
        grace, slots = [], []
        for c, n in zip(conversations, reads or [2] * len(conversations), strict=True):
            g, s = ((0.5, 0.25), (0.25, 0.5)) if c == zero else ((1.0, 0.5), (0.5, 0.5))
            for q in range(n):
                extra = {"category": 1 + q % 4} if registered else {}
                grace.append({"read_id": f"{c}:q{q}@9", "f1": g[q % 2], "output": "answer",
                              **extra})
                slots.append({"read_id": f"{c}:q{q}@9", "f1": s[q % 2], "output": "answer",
                              **extra})
        return (self.score(grace, "locomo", GRACE, registered),
                self.score(slots, "locomo", SLOTS, registered))

    def h1a(self, pairs: dict, scope: str = "development", **more: object) -> tuple[dict, dict]:
        strict = scope == "registered"
        return report.analyse_h1("H1a", pairs, scope, registered=REGISTERED if strict else None,
                                 frozen=FROZEN if strict else None, **more)

    # -- H1a ----------------------------------------------------------------------------------

    def test_h1a_supported_when_every_conversation_is_positive(self) -> None:
        pair = self.locomo_pair([f"conv-{i}" for i in range(8)])
        got, runs = self.h1a({"a": pair})
        a = got["settings"]["a"]
        self.assertEqual(got["settings"]["b"], {"status": rules.NOT_PROVIDED})
        self.assertNotIn("verdict", got)                     # no verdict over the settings
        self.assertEqual(got["label_note"], rules.H1A_LABEL_NOTE)
        self.assertEqual(got["sign_test_note"], report.SIGN_NOTE)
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
        self.assertEqual(sens["macro_mean_of_cluster_means"], {"value": 0.25, "clusters": 8,
                                                               "clusters_without_rows": 0})
        # leave-one-cluster-out: value and interval only
        self.assertEqual(sorted(sens["leave_one_cluster_out"]["conv-0"]),
                         ["ci95", "clusters", "value"])
        self.assertEqual(sorted(runs), ["h1a-a-comparator", "h1a-a-grace"])
        self.assertEqual(runs["h1a-a-grace"]["provenance"]["not_verified"][0],
                         "the run names no upstream run")

    def test_h1a_zero_difference_and_the_version_without_conv_30(self) -> None:
        names = [f"conv-{i}" for i in (26, 30, 41, 42, 43, 44, 47, 48)]
        got, _ = self.h1a({"b": self.locomo_pair(names, zero="conv-30")})
        b = got["settings"]["b"]
        self.assertGreater(b["bootstrap"]["ci95"][0], 0)     # the interval alone would support
        self.assertEqual(b["conversation_differences"]["conv-30"]["difference"], 0.0)
        self.assertEqual(b["co_requirement"]["not_positive"], ["conv-30"])
        self.assertEqual(b["verdict"], rules.NOT_SUPPORTED)
        sign = b["sensitivity"]["sign_test_over_clusters"]      # 7 of 8 in the direction
        self.assertEqual((sign["in_predicted_direction"], sign["on_threshold"]), (7, 1))
        self.assertAlmostEqual(sign["p_two_sided"], 2 * 9 / 256)
        rest = b["without_conv_30"]
        self.assertEqual((rest["rows"], rest["clusters"]), (14, 7))
        self.assertEqual(rest["co_requirement"]["conversations"], 7)
        self.assertEqual(rest["outcome_of_the_rule"], rules.SUPPORTED)
        self.assertNotIn("agreement", rest)
        self.assertNotIn("verdict", rest)
        # the table row of a subset version has no verdict either
        rows_ = report.table_rows({"H2a": {"components": {}}, "H2b": {"components": {}},
                                   "H2c": {"components": {}}, "H1a": got,
                                   "H1b": {"settings": {"a": {"status": rules.NOT_PROVIDED},
                                                        "b": {"status": rules.NOT_PROVIDED}}}})
        subset = rows_[-1]
        self.assertIn("without conv-30", subset["analysis"])
        self.assertNotIn("verdict", subset)
        self.assertEqual(subset["outcome_of_the_rule"], rules.SUPPORTED)
        table = report.render_table({"label": "x", "runs": {}, "table": rows_, "hypotheses": {
            "H2a": {"verdict": "v"}, "H2b": {"verdict": "v"}, "H2c": {"verdict": "v"},
            "H1a": got, "H1b": {"settings": {}}}})
        self.assertIn("| outcome of the rule (no verdict): supported |", table)

    def test_h1a_contradicted_under_the_general_rule(self) -> None:
        grace, slots = self.locomo_pair([f"conv-{i}" for i in range(8)])
        got, _ = self.h1a({"a": (slots, grace)})                  # the comparator is better
        self.assertEqual(got["settings"]["a"]["verdict"], rules.CONTRADICTED)

    def test_h1a_without_the_audited_questions(self) -> None:
        pair = self.locomo_pair(["conv-1", "conv-2"])
        got, _ = self.h1a({"a": pair}, audited=["conv-1:q0", "conv-9:q0"])
        part = got["settings"]["a"]["without_audited_questions"]
        self.assertEqual((part["audited_questions_listed"],
                          part["audited_questions_in_the_runs"]), (2, 1))
        self.assertEqual((part["rows"], part["clusters"]), (3, 2))
        # conv-1 keeps q1 (difference 0): not positive
        self.assertEqual(part["co_requirement"]["not_positive"], ["conv-1"])
        self.assertEqual(part["outcome_of_the_rule"], rules.NOT_SUPPORTED)
        self.assertNotIn("verdict", part)
        # an audited question of a conversation of the runs that matches no read; no hit at all
        with self.assertRaisesRegex(report.PopulationError, "conv-1:q7"):
            self.h1a({"a": pair}, audited=["conv-1:q0", "conv-1:q7"])
        with self.assertRaisesRegex(report.PopulationError, "matches no read"):
            self.h1a({"a": pair}, audited=["conv-9:q0"])

    def judge_score(self, value: float, score_run: Path, registered: bool = False,
                    invalid: int = 0, edit: object = None, own_node: bool = False) -> Path:
        """A judge score run of the reads of `score_run`, as `grace.cli.judge_score` writes it:
        upstream = the system or read run of the F1 score run and the judge run, which itself
        names that run."""
        reads = [json.loads(line)["read_id"]
                 for line in (score_run / "scores.jsonl").read_text("utf-8").splitlines()]
        records = [{"read_id": read, "output": "answer", "verdict": "correct",
                    "judge-accuracy": value} for read in reads]
        for record in records[:invalid]:
            record.update({"verdict": "invalid", "judge-accuracy": None})
        if not registered:
            return self.run_dir("judge-score", {"scores.jsonl": records}, benchmark="locomo")
        node = self.node_of[score_run]
        if own_node:
            config = yaml.safe_load((node / "resolved-config.yaml").read_text("utf-8"))
            node = self.read_chain(config["engine_config"], "a", "locomo")
        return self.run_dir("judge-score", {"scores.jsonl": records}, benchmark="locomo",
                            split="held-out",
                            upstream=(node, self.judge_node(node, edit=edit)))

    def test_h1a_alongside(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        standalone = self.score([{"read_id": f"{c}:q{q}@9", "f1": 0.0, "output": "answer"}
                                 for c in ("conv-1", "conv-2") for q in range(2)], "locomo",
                                report.H1A_STANDALONE, None)
        got, runs = self.h1a({"a": (grace, slots)}, standalone={"a": standalone},
                             judge={"a": (self.judge_score(1.0, grace),
                                          self.judge_score(0.0, slots))})
        alongside = got["settings"]["a"]["alongside"]
        self.assertEqual(alongside["standalone_slot_table"]["bootstrap"]["value"], 0.75)
        self.assertNotIn("verdict", alongside["standalone_slot_table"])
        judged = alongside["blind_judge_accuracy"]
        self.assertEqual(judged["accuracy"][GRACE], {"value": 1.0, "reads": 4,
                                                     "judgements_left_out": 0})
        self.assertEqual(judged["paired_difference"]["bootstrap"]["value"], 1.0)
        self.assertIn("h1a-a-standalone", runs)
        self.assertIn("h1a-a-judge-2", runs)
        # a judgement that could not be parsed for one system only: each accuracy on its own
        # denominator, no paired difference
        got, _ = self.h1a({"a": (grace, slots)},
                          judge={"a": (self.judge_score(1.0, grace, invalid=1),
                                       self.judge_score(0.0, slots))})
        judged = got["settings"]["a"]["alongside"]["blind_judge_accuracy"]
        self.assertEqual(judged["accuracy"][GRACE], {"value": 1.0, "reads": 3,
                                                     "judgements_left_out": 1})
        self.assertEqual(judged["accuracy"][SLOTS]["reads"], 4)
        self.assertEqual(judged["paired_difference"],
                         {"status": "paired difference not computed",
                          "reads_left_out_for_one_system_only": 1})
        # the same reads left out for both: they leave the denominator, the difference is given
        got, _ = self.h1a({"a": (grace, slots)},
                          judge={"a": (self.judge_score(1.0, grace, invalid=1),
                                       self.judge_score(0.0, slots, invalid=1))})
        judged = got["settings"]["a"]["alongside"]["blind_judge_accuracy"]
        self.assertEqual(judged["paired_difference"]["rows"], 3)
        # judge score runs of other reads than the analysed ones
        other, _ = self.locomo_pair(["conv-1", "conv-3"])
        got, _ = self.h1a({"a": (grace, slots)},
                          judge={"a": (self.judge_score(1.0, other),
                                       self.judge_score(0.0, slots))})
        self.assertIn("are not the analysed reads",
                      got["settings"]["a"]["alongside"]["blind_judge_accuracy"]["status"])

    def test_registered_judge_score_runs_of_the_real_shape(self) -> None:
        pair = self.locomo_pair(CONVERSATIONS, reads=READS, registered="a")
        judges = (self.judge_score(1.0, pair[0], True), self.judge_score(0.0, pair[1], True))
        got, runs = self.h1a({"a": pair}, "registered", judge={"a": judges})
        a = got["settings"]["a"]
        judged = a["alongside"]["blind_judge_accuracy"]
        self.assertEqual(judged["paired_difference"]["bootstrap"]["value"], 1.0)
        nodes = runs["h1a-a-judge-1"]["provenance"]["nodes"]
        self.assertEqual(sorted(n["stage"] for n in nodes),
                         ["ingest", "ingest", "judge", "read"])
        self.assertEqual(runs["h1a-a-judge-1"]["provenance"]["not_verified"], [])

        def status(first: Path, second: Path) -> str:
            got, _ = self.h1a({"a": pair}, "registered", judge={"a": (first, second)})
            a = got["settings"]["a"]
            self.assertEqual(a["verdict"], rules.SUPPORTED)        # H1a itself still stands
            return a["alongside"]["blind_judge_accuracy"]["status"]

        # a judge that is not the registered one: the item is not available

        def other_judge(config: dict) -> None:
            config["judge_config_sha256"] = "f" * 64

        refused = status(self.judge_score(1.0, pair[0], True, edit=other_judge), judges[1])
        self.assertTrue(refused.startswith("not available: PopulationError"), refused)
        self.assertIn("judge_config_sha256", refused)
        # a score run without a judge run upstream is not a judge score run
        self.assertIn("no judge run", status(*pair))
        # in registered scope an item that is not available makes the result incomplete
        got, _ = self.h1a({"a": pair}, "registered", judge={"a": pair})
        hypotheses = {"H1a": got}
        self.assertEqual(report.errors(hypotheses, "development"), [])
        failed = report.errors(hypotheses, "registered")
        self.assertEqual(len(failed), 1)
        self.assertTrue(failed[0].startswith(
            "alongside H1a, a, blind_judge_accuracy: not available: PopulationError"))
        self.assertEqual(report.alongside_items(hypotheses)[0][0],
                         "H1a, a, blind_judge_accuracy")
        # a judge score run of another read run of the same engine, with the same reads
        self.assertIn("is not of the system run behind the score run",
                      status(self.judge_score(1.0, pair[0], True, own_node=True), judges[1]))

    def test_unpaired_runs_are_not_tested_and_the_rest_is_reported(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        lines = (slots / "scores.jsonl").read_text("utf-8").splitlines(keepends=True)
        (slots / "scores.jsonl").write_text("".join(lines[:-1]), "utf-8")
        got, _ = self.h1a({"a": (grace, slots), "b": self.locomo_pair(["conv-1", "conv-2"])})
        a = got["settings"]["a"]
        self.assertEqual((a["status"], a["verdict"]), (rules.NOT_TESTED, rules.NOT_TESTED))
        self.assertEqual(a["reason"], "unpaired (1 reads only in configs/engines/grace.yaml, "
                                      "0 only in configs/engines/grace-slots.yaml)")
        self.assertNotIn("bootstrap", a)
        self.assertEqual(got["settings"]["b"]["verdict"], rules.SUPPORTED)

    def test_incomplete_run_is_not_tested(self) -> None:
        grace, _ = self.locomo_pair(["conv-1", "conv-2"])
        failed = self.run_dir("failed", benchmark="locomo", status="failed")
        got, _ = self.h1a({"a": (grace, failed)})
        a = got["settings"]["a"]
        self.assertEqual((a["status"], a["verdict"]), (rules.NOT_TESTED, rules.NOT_TESTED))
        self.assertNotIn("bootstrap", a)
        self.assertIn("failed", a["reason"])

    def test_registered_h1a_population_by_identity(self) -> None:
        pair = self.locomo_pair(CONVERSATIONS, reads=READS, registered="a")
        got, runs = self.h1a({"a": pair}, "registered")
        a = got["settings"]["a"]
        self.assertEqual((a["status"], a["rows"], a["clusters"]), (report.ANALYSED, 1232, 8))
        self.assertEqual((a["without_conv_30"]["rows"],
                          a["without_conv_30"]["co_requirement"]["conversations"]), (1151, 7))
        self.assertEqual(runs["h1a-a-grace"]["provenance"]["not_verified"], [])
        # a conversation that is not registered: an error; a registered one missing: not tested
        other = [*CONVERSATIONS[:7], "conv-99"]
        with self.assertRaisesRegex(report.PopulationError, "conv-99"):
            self.h1a({"a": self.locomo_pair(other, reads=READS, registered="a")}, "registered")
        seven = self.locomo_pair(CONVERSATIONS[:7], reads=READS[:7], registered="a")
        got, _ = self.h1a({"a": seven}, "registered")
        self.assertEqual(got["settings"]["a"]["reason"],
                         "incomplete: 1 of 8 registered conversations missing (conv-50)")
        # the eight conversations with fewer or more reads than 1,232
        fewer = self.locomo_pair(CONVERSATIONS, reads=[*READS[:7], 160], registered="a")
        got, _ = self.h1a({"a": fewer}, "registered")
        self.assertEqual(got["settings"]["a"]["reason"],
                         "incomplete: 1230 of 1232 registered reads")
        more = self.locomo_pair(CONVERSATIONS, reads=[*READS[:7], 164], registered="a")
        with self.assertRaisesRegex(report.PopulationError, "1234 reads"):
            self.h1a({"a": more}, "registered")

    def test_registered_h1a_reads_are_end_of_history_reads(self) -> None:
        grace, slots = self.locomo_pair(CONVERSATIONS, reads=READS, registered="b")
        for path in (grace, slots):
            text = (path / "scores.jsonl").read_text("utf-8")
            (path / "scores.jsonl").write_text(text.replace("conv-41:q0@9", "conv-41:q0@5"),
                                               "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "more than one version"):
            self.h1a({"b": (grace, slots)}, "registered")

    # -- runs and their upstream graph --------------------------------------------------------

    def test_scope_checks_split_benchmark_and_dirty_code(self) -> None:
        with self.assertRaisesRegex(report.PopulationError, "held-out"):
            report.load_run(self.run_dir("dev", benchmark="locomo"), (), "registered", "locomo")
        with self.assertRaisesRegex(report.PopulationError, "dev"):
            report.load_run(self.run_dir("held", benchmark="locomo", split="held-out"), (),
                            "development", "locomo")
        with self.assertRaisesRegex(report.PopulationError, "change-seq"):
            report.load_run(self.run_dir("other", benchmark="locomo"), (), "development",
                            "change-seq")
        missing = self.run_dir("nosplit", benchmark="locomo", split="held-out")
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
        dirty = self.run_dir("dirty", benchmark="locomo", split="held-out", code_dirty=True)
        with self.assertRaisesRegex(report.PopulationError, "code_dirty"):
            report.load_run(dirty, (), "registered", "locomo")

    def test_the_stage_of_an_input_run_is_checked(self) -> None:
        gold, _ = self.h2_runs()
        pair = self.locomo_pair(["conv-1", "conv-2"])
        with self.assertRaisesRegex(report.PopulationError, "takes a 'score' run.*'probe'"):
            report.analyse_h1("H1b", {"b": (gold, gold)}, "development")
        with self.assertRaisesRegex(report.PopulationError, "takes a 'probe' run.*'score'"):
            report.analyse_h2c({"locomo": pair[0]}, "development")

    def load(self, *upstream: Path, engine: str = GRACE, setting: str = "a") -> dict:
        path = self.run_dir("score", {"scores.jsonl": []}, benchmark="locomo", split="held-out",
                            upstream=upstream)
        return report.load_score_run(path, "registered", "locomo", engine, setting, FROZEN)

    def test_registered_upstream_graph_is_walked_and_verified(self) -> None:
        info = self.load(self.read_chain(GRACE, "a", "locomo"))
        self.assertEqual([n["stage"] for n in info["provenance"]["nodes"]],
                         ["read", "ingest", "ingest"])
        self.assertEqual(info["provenance"]["not_verified"], [])
        self.assertEqual(info["provenance"]["data_manifests"], [FROZEN["manifests"]["locomo"]])
        read = info["provenance"]["nodes"][0]
        self.assertEqual(read["not_compared"], {
            "engine_settings": {"rendering": {"mode": "template"}}, "seed": 0,
            "decoding": {"temperature": 0.0, "top_p": 1.0}, "thinking": False,
            "answer_max_tokens": 256})
        self.assertEqual(read["not_compared_note"], "not compared (no frozen counterpart)")
        self.assertEqual(Path(read["path"]), Path(read["path"]).resolve())
        with self.assertRaisesRegex(report.PopulationError, "no upstream"):
            self.load()

    def test_writer_model_is_read_where_each_stage_records_it(self) -> None:
        def drop(path: str):
            def edit(config: dict) -> None:
                target = config
                *parents, last = path.split(".")
                for key in parents:
                    target = target[key]
                del target[last]
            return edit

        # a read run has no writer endpoint: the writer model is under write_side
        read = yaml.safe_load((self.read_chain(GRACE, "a", "locomo") / "resolved-config.yaml")
                              .read_text("utf-8"))
        self.assertNotIn("writer", read["model"])
        self.assertEqual(read["write_side"]["writer_model"], provenance.WRITER_MODEL)
        harness = self.system(GRACE, "a", "locomo", stage="ingest")
        replay = self.system(GRACE, "a", "locomo", stage="replay", upstream=(harness,))
        self.assertNotIn("model", yaml.safe_load((replay / "resolved-config.yaml")
                                                 .read_text("utf-8")))
        cases = (("read", "write_side.writer_model", "write_side.writer_model"),
                 ("replay", "write_side.writer_model", "writer_model"),
                 ("ingest", "model.writer", "model.writer.model_config"),
                 ("system", "model.writer", "model.writer.model_config"),
                 ("read", "engine.writer_model", "engine block differs"))
        for stage, dropped, pattern in cases:
            with self.subTest(stage=stage, dropped=dropped), \
                    self.assertRaisesRegex(report.PopulationError, pattern):
                if stage == "system":
                    self.load(self.system(GRACE, "a", "locomo", edit=drop(dropped)))
                    continue
                first = self.system(GRACE, "a", "locomo", stage="ingest",
                                    edit=drop(dropped) if stage == "ingest" else None)
                second = self.system(GRACE, "a", "locomo", stage="replay", upstream=(first,),
                                     edit=drop(dropped) if stage == "replay" else None)
                self.load(self.system(GRACE, "a", "locomo", stage="read", upstream=(second,),
                                      edit=drop(dropped) if stage == "read" else None))

    def test_an_ingest_run_must_be_the_write_side_of_its_read_run(self) -> None:
        def read_on(*ingest: Path) -> dict:
            return self.load(self.system(GRACE, "a", "locomo", stage="read", upstream=ingest))

        read_on(self.system(GRACE, "a", "locomo", stage="ingest"))
        for other in ("configs/engines/grace-noguard.yaml", RRF, SLOTS):
            with self.subTest(ingest=other), \
                    self.assertRaisesRegex(report.PopulationError, "engine_config \\(the engine"):
                read_on(self.system(other, "a", "locomo", stage="ingest"))
        with self.assertRaisesRegex(report.PopulationError, "names no ingest run upstream"):
            read_on()
        # the same engine config with another write side
        with self.assertRaisesRegex(report.PopulationError, "write_side differs .*\\['files'\\]"):
            read_on(self.system(GRACE, "a", "locomo", stage="ingest",
                                edit=lambda c: c["write_side"].update(files={"writer": "5"})))
        with self.assertRaisesRegex(report.PopulationError, "write_side is not recorded"):
            read_on(self.system(GRACE, "a", "locomo", stage="ingest",
                                edit=lambda c: c.pop("write_side")))
        # deeper: the harness ingest behind the replay ingest
        deep = self.system(SLOTS, "a", "locomo", stage="ingest")
        with self.assertRaisesRegex(report.PopulationError, "engine_config \\(the engine"):
            read_on(self.system(GRACE, "a", "locomo", stage="replay", upstream=(deep,)))
        # the slot table inside the assembly reads from its own ingest run
        chain = self.read_chain(SLOTS, "a", "locomo")
        self.assertEqual(self.load(chain, engine=SLOTS)["provenance"]["not_verified"], [])

    def test_a_read_run_names_the_ingest_run_it_read_from(self) -> None:
        def chain(edit: object) -> dict:
            harness = self.system(GRACE, "a", "locomo", stage="ingest")
            return self.load(self.system(GRACE, "a", "locomo", stage="read",
                                         upstream=(harness,), edit=edit))

        chain(None)
        chain(lambda c: c["upstream_ingest"].pop("manifest_sha256"))     # optional
        cases = (
            (lambda c: c["upstream_ingest"].update(engine_config=SLOTS),
             "upstream_ingest.engine_config"),
            (lambda c: c["upstream_ingest"].update(run_id="ingest-of-another-run"),
             "upstream_ingest.run_id"),
            (lambda c: c["upstream_ingest"].update(manifest_sha256="0" * 64),
             "upstream_ingest.manifest_sha256"),
            (lambda c: c.pop("upstream_ingest"), "records no upstream_ingest"))
        for edit, pattern in cases:
            with self.subTest(pattern=pattern), \
                    self.assertRaisesRegex(report.PopulationError, pattern):
                chain(edit)

    def test_malformed_resolved_configs_are_population_errors(self) -> None:
        node = self.system(GRACE, "a", "locomo")
        (node / "resolved-config.yaml").write_text("engine: [unclosed\n", "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "not valid YAML"):
            provenance.resolved_config(node)
        (node / "resolved-config.yaml").write_text("- a list\n", "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "not a mapping"):
            provenance.resolved_config(node)
        with self.assertRaisesRegex(report.PopulationError, "write_side .* is not a mapping"):
            ingest = self.system(GRACE, "a", "locomo", stage="ingest",
                                 edit=lambda c: c.update(write_side="grace"))
            self.load(self.system(GRACE, "a", "locomo", stage="read", upstream=(ingest,)))

    def test_registered_upstream_node_checks(self) -> None:
        def broken(pattern: str, *, stage: str = "system", engine: str = GRACE,
                   edit: object = None, deep: bool = False, **more: object) -> None:
            """A graph whose system (or deeper) node is wrong in one way is refused."""
            node = self.system(engine, "a", "locomo", stage=stage, edit=edit, **more)
            if deep:
                node = self.system(GRACE, "a", "locomo", upstream=(node,))
            with self.subTest(pattern=pattern), \
                    self.assertRaisesRegex(report.PopulationError, pattern):
                self.load(node)

        def set_(path: str, value: object):
            def edit(config: dict) -> None:
                target = config
                *parents, last = path.split(".")
                for key in parents:
                    target = target[key]
                if value is None:
                    del target[last]
                else:
                    target[last] = value
            return edit

        broken("status", status="failed")
        broken("code_dirty", code_dirty=True)
        broken("code_dirty", code_dirty=0)            # by identity: 0 is not false
        broken("held-out", split="dev")
        broken("budget_tokens is 2048", edit=set_("budget_tokens", 2048))
        broken("budget_tokens is not recorded", edit=set_("budget_tokens", None))
        broken("model.model_config", edit=set_("model.model_config", report.SETTINGS["b"]))
        broken("engine_config", engine=RRF)
        broken("engine block differs .* in \\['params'\\]",
               edit=set_("engine.params.views", None))
        broken("engine block differs .* in \\['extra'\\]", edit=set_("engine.extra", 1))
        broken("model.writer.model_config",
               edit=set_("model.writer.model_config", report.SETTINGS["b"]))
        broken("engine_config", stage="ingest", deep=True,
               edit=set_("engine_config", "configs/engines/mine.yaml"))
        broken("stage 'mystery'", stage="mystery", deep=True)
        broken("stage 'data'", stage="data", deep=True)     # a generation run as upstream
        # deeper nodes are checked too: a failed ingest run, an ingest run on another benchmark
        broken("status", stage="ingest", deep=True, status="failed")
        with self.assertRaisesRegex(report.PopulationError, "longmemeval-s"):
            other = self.system(GRACE, "a", "longmemeval-s", stage="ingest")
            self.load(self.system(GRACE, "a", "locomo", upstream=(other,)))
        # every system or read node carries the three values, not only one of them
        good = self.system(GRACE, "a", "locomo")
        wrong = self.read_chain(GRACE, "b", "locomo")
        with self.assertRaisesRegex(report.PopulationError, "model.model_config"):
            self.load(good, wrong)
        # an upstream without resolved config, and a graph with no system or read run
        with self.assertRaisesRegex(report.PopulationError, "resolved-config"):
            self.load(self.run_dir("bare", benchmark="locomo", split="held-out", stage="system"))
        with self.assertRaisesRegex(report.PopulationError, "no system or read run"):
            self.load(self.system(GRACE, "a", "locomo", stage="ingest"))

    def test_registered_upstream_records_must_match_the_runs(self) -> None:
        system = self.system(GRACE, "a", "locomo")
        score = self.run_dir("score", {"scores.jsonl": []}, benchmark="locomo",
                             split="held-out", upstream=(system,))

        def load() -> dict:
            return report.load_score_run(score, "registered", "locomo", GRACE, "a", FROZEN)

        load()
        data = json.loads((score / "run.json").read_text("utf-8"))
        for key, value, pattern in (("run_json_sha256", "0" * 64, "SHA-256 of run.json"),
                                    ("run_json_sha256", None, "SHA-256 of run.json"),
                                    ("run_id", "another-run", "run_id"),
                                    ("path", (self.root / "gone").as_posix(),
                                     "no run directory")):
            changed = copy.deepcopy(data)
            if value is None:
                del changed["upstream"][0][key]
            else:
                changed["upstream"][0][key] = value
            (score / "run.json").write_text(json.dumps(changed), "utf-8")
            with self.subTest(key=key, value=value), \
                    self.assertRaisesRegex(report.PopulationError, pattern):
                load()

    def test_one_data_manifest_equal_to_the_bound_one(self) -> None:
        def pair(first: str | None, second: str | None, inner: str | None = None) -> None:
            runs = []
            for engine, manifest in ((GRACE, first), (SLOTS, second)):
                system = self.system(engine, "a", "locomo", manifest=inner or manifest)
                runs.append(self.run_dir("score", {"scores.jsonl": []}, benchmark="locomo",
                                         split="held-out", upstream=(system,),
                                         manifest=manifest))
            report.analyse_h1("H1a", {"a": tuple(runs)}, "registered", registered=REGISTERED,
                              frozen=FROZEN)

        with self.assertRaisesRegex(report.PopulationError, "one is expected"):
            pair(None, "d" * 64)                       # the two paired runs differ
        with self.assertRaisesRegex(report.PopulationError, "one is expected"):
            pair(None, None, inner="d" * 64)           # an upstream run differs
        with self.assertRaisesRegex(report.PopulationError, "binds"):
            pair("d" * 64, "d" * 64)                   # not the manifest the config binds
        unbound = {**FROZEN, "manifests": {**FROZEN["manifests"], "locomo": None}}
        with self.assertRaisesRegex(report.PopulationError, "binds no data manifest"):
            report.analyse_h1("H1a", {"a": self.locomo_pair(CONVERSATIONS, reads=READS,
                                                            registered="a")}, "registered",
                              registered=REGISTERED, frozen=unbound)

    def test_settings_without_a_frozen_counterpart_are_recorded_and_never_refused(self) -> None:
        def pair(edit: object) -> tuple[dict, dict]:
            runs = []
            for engine, change in ((GRACE, None), (SLOTS, edit)):
                node = self.read_chain(engine, "a", "locomo", edit=change)
                runs.append(self.run_dir("score", {"scores.jsonl": []}, benchmark="locomo",
                                         split="held-out", upstream=(node,)))
            return report.analyse_h1("H1a", {"a": tuple(runs)}, "registered",
                                     registered=REGISTERED, frozen=FROZEN, catch=True)

        got, _ = pair(None)
        compared = got["settings"]["a"]["settings_of_the_paired_runs"]
        self.assertEqual((compared["identical"], compared["system_runs"]), (True, 2))
        # different settings, or none for one engine: reported, nothing is refused
        for edit, key in ((lambda c: c.update(engine_settings={"rendering": {"mode": "llm"}}),
                           "engine_settings"),
                          (lambda c: c.pop("engine_settings"), "engine_settings"),
                          (lambda c: c.update(seed=1), "seed"),
                          (lambda c: c["model"].update(thinking=True), "thinking"),
                          (lambda c: c["model"]["decoding"].update(temperature=0.7), "decoding"),
                          (lambda c: c.update(answer_max_tokens=512), "answer_max_tokens")):
            got, runs = pair(edit)
            compared = got["settings"]["a"]["settings_of_the_paired_runs"]
            self.assertFalse(compared["identical"])
            self.assertEqual([k for k, same in compared["identical_by_key"].items() if not same],
                             [key])
            self.assertEqual(runs["h1a-a-comparator"]["provenance"]["not_verified"], [])
        table = report.render_table({"label": "x", "runs": {}, "table": [], "hypotheses": {
            "H2a": {"verdict": "v"}, "H2b": {"verdict": "v"}, "H2c": {"verdict": "v"},
            "H1a": got, "H1b": {"settings": {}}}})
        self.assertIn("Settings of the paired runs, H1a setting (a): different in "
                      "answer_max_tokens (not compared (no frozen counterpart); information "
                      "only).", table)

    def test_development_scope_lists_what_it_cannot_verify(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        upstream = self.system(RRF, "a", "locomo", split="dev")
        data = json.loads((grace / "run.json").read_text("utf-8"))
        data["upstream"] = [{"run_id": "another-run", "path": upstream.as_posix()}]
        (grace / "run.json").write_text(json.dumps(data), "utf-8")
        # a recorded engine that is not the one of the input is an error in both scopes
        with self.assertRaisesRegex(report.PopulationError, "engine_config"):
            self.h1a({"a": (grace, slots)})
        _, runs = self.h1a({"a": (slots, slots)}, "development",
                           **{})  # nothing recorded: listed, not an error
        self.assertTrue(runs["h1a-a-grace"]["provenance"]["not_verified"])

    # -- H1b ----------------------------------------------------------------------------------

    def changeseq_pair(self, sequences: list[str], *, drop: str | None = None,
                       registered: str | None = None, schedule: str = "A20d1"
                       ) -> tuple[Path, Path]:
        """Per sequence two reads (`changed`, `uniform`) and one `known_then` read: GRACE 1 and
        0, hybrid retrieval 0 and 0."""
        def records(values: tuple[float, float]) -> list[dict]:
            out = []
            for s in sequences:
                family = rows.SEQUENCE_ID.match(s)["family"]
                for q, (qtype, value) in enumerate((("changed", values[0]),
                                                    ("uniform", values[1]), ("known_then", 1.0))):
                    out.append({"read_id": f"{s}:{schedule}:r01:q{q}@9", "question_type": qtype,
                                "value": value, "output": "answer", "family": family,
                                "history_id": s})
            return out
        return (self.score(records((1.0, 0.0)), "change-seq", GRACE, registered),
                self.score([r for r in records((0.0, 0.0)) if r["read_id"] != drop],
                           "change-seq", RRF, registered))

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
            self.assertNotIn("verdict", entry["without_flagged_families"])
        self.assertEqual(b["verdict"], rules.SUPPORTED)
        self.assertEqual(b["agreement"]["status"], "agrees")
        self.assertEqual(b["without_flagged_families"]["outcome_of_the_rule"], rules.SUPPORTED)
        self.assertEqual(b["sensitivity"]["sign_test_over_clusters"]["predicted_direction"], 1)
        self.assertNotIn("verdict", a)
        self.assertNotIn("agreement", a)
        self.assertNotIn("outcome_of_the_rule", a["without_flagged_families"])
        self.assertIsNone(a["sensitivity"]["sign_test_over_clusters"]["predicted_direction"])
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
        pair = self.changeseq_pair(sequences, drop="fam-a-rho10-L200-000:A20d1:r01:q1@9")
        got, _ = report.analyse_h1("H1b", {"b": pair}, "development")
        self.assertEqual(got["settings"]["b"]["status"], rules.NOT_TESTED)
        self.assertTrue(got["settings"]["b"]["reason"].startswith("unpaired (1 reads only in"))

    def test_registered_h1b_schedule_and_composition(self) -> None:
        registered = {**REGISTERED, "families": ["fam-a", "fam-b"],
                      "composition": {"10": 2, "1": 1}}

        def analyse(sequences: list[str], **more: object) -> dict:
            pair = self.changeseq_pair(sequences, registered="b", **more)
            got, _ = report.analyse_h1("H1b", {"b": pair}, "registered", registered=registered,
                                       frozen=FROZEN)
            return got["settings"]["b"]

        full = [f"fam-{f}-rho10-L200-{i:03d}" for f in "ab" for i in range(2)]
        self.assertEqual(analyse(full)["verdict"], rules.SUPPORTED)
        with self.assertRaisesRegex(report.PopulationError, "schedules \\['U10'\\].*A20d1 only"):
            analyse(full, schedule="U10")
        self.assertEqual(analyse(full[:3])["reason"],
                         "incomplete: 1 of 2 registered sequences of fam-b at density 10")
        with self.assertRaisesRegex(report.PopulationError, "3 sequences of fam-a at density"):
            analyse([*full, "fam-a-rho10-L200-002"])
        # a run with sequences of another density is refused, also one the design registers
        with self.assertRaisesRegex(report.PopulationError,
                                    "revision density 1; registered for this analysis: only 10"):
            analyse([*full, "fam-a-rho1-L200-000"])
        self.assertEqual(analyse(full[:2])["reason"],
                         "incomplete: 1 of 2 registered scenario families missing (fam-b)")

    # -- H2a and H2b --------------------------------------------------------------------------

    def h2_runs(self, *, registered: bool = False, missed: tuple[str, ...] = (),
                edit: object = None, schedule: str = "per_turn") -> tuple[Path, Path]:
        cp, pl = report.H2A_STRATEGIES
        cpf = report.H2A_ALONGSIDE[0]
        uc, ucp = report.H2B_COMPARATORS.values()
        gold, extracted = [], []
        for family in ("fam-a", "fam-b"):
            for version in range(1, 5):
                over = version % 2 == 0          # predicate level over-marks every second read
                sequence = f"{family}-rho{10 if version < 3 else 30}-L200-000"
                gold.append({**gold_row(sequence, version, "V1", family,
                                        {cp: ("none", False), pl: ("none", over),
                                         cpf: ("none", False)}, missed=missed),
                             "schedule": schedule})
                extracted.append(extracted_row(
                    sequence, version, "V1", family, "answer" if over else "none",
                    {cp: ("none", False, True), pl: ("none", over, True),
                     cpf: ("none", False, True),
                     uc: ("none", False, False), ucp: ("none", False, version == 4)}))
        config = {"arms_config": provenance.ARMS_CONFIG, "arms": FROZEN["staleness_arms"],
                  "schedule": "per_turn", "views": {"state_speaker": "user"},
                  "view_config": {"state_speaker": "user"}}
        if edit:
            edit(config)
        split = "held-out" if registered else "dev"
        upstream = ((self.system(GRACE, "b", "change-seq", stage="ingest"),)
                    if registered else ())
        return (self.run_dir("gold", {"instances.jsonl": gold}, benchmark="change-seq",
                             split=split, stage="probe", config=config),
                self.run_dir("extracted", {"instances.jsonl": extracted},
                             benchmark="change-seq", split=split, stage="probe", config=config,
                             upstream=upstream))

    H2_REGISTERED = {"families": ["fam-a", "fam-b"], "composition": {"10": 1, "30": 1}}

    def h2(self, gold: Path | None, extracted: Path | None, **more: object
           ) -> tuple[dict, dict, dict]:
        return report.analyse_h2(gold, extracted, "registered",
                                 {**REGISTERED, **self.H2_REGISTERED}, FROZEN, **more)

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
            self.assertNotIn("mixed_model", density["10"])       # strata carry no test
            self.assertNotIn("outcome_of_the_rule", density["10"])
            self.assertNotIn("staleness_by_event_log", c["strata"])      # H2b only
            along = c["alongside"]["claim_pattern_filters - predicate_level"]
            self.assertEqual(along["bootstrap"]["value"], -0.5)
            self.assertNotIn("verdict", along)
            without = c["without_flagged_families"]
            self.assertEqual((without["rows"], without["clusters"]), (4, 1))
            self.assertEqual(without["outcome_of_the_rule"], rules.SUPPORTED)
            self.assertNotIn("verdict", without)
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

    def test_registered_h2_population_and_composition(self) -> None:
        gold, extracted = self.h2_runs(registered=True)
        h2a, h2b, runs = self.h2(gold, extracted)
        self.assertEqual((h2a["verdict"], h2b["verdict"]), (rules.SUPPORTED, rules.SUPPORTED))
        self.assertEqual(runs["h2-gold"]["provenance"]["not_verified"], [])
        self.assertEqual([n["stage"] for n in runs["h2-extracted"]["provenance"]["nodes"]],
                         ["ingest"])

        def analyse(**population: object) -> dict:
            got, _, _ = report.analyse_h2(
                gold, extracted, "registered",
                {**REGISTERED, **self.H2_REGISTERED, **population}, FROZEN)
            return got["components"]["gold"]

        with self.assertRaisesRegex(report.PopulationError, "fam-b"):
            analyse(families=["fam-a", "fam-c"])
        self.assertEqual(analyse(families=["fam-a", "fam-b", "fam-c"])["reason"],
                         "incomplete: 1 of 3 registered scenario families missing (fam-c)")
        self.assertEqual(analyse(composition={"10": 1, "30": 2})["reason"],
                         "incomplete: 1 of 2 registered sequences of fam-a at density 30")
        self.assertEqual(analyse(composition={"10": 1, "30": 1, "3": 1})["reason"],
                         "incomplete: 0 of 1 registered sequences of fam-a at density 3")
        with self.assertRaisesRegex(report.PopulationError, "revision density 30"):
            analyse(composition={"10": 1})
        # the number of sequences follows from the composition: 15 x (20 + 5 + 5 + 5) = 525
        self.assertEqual(len(REGISTERED["families"]) * sum(REGISTERED["composition"].values()),
                         525)

    def test_registered_probe_run_is_verified(self) -> None:
        def refused(pattern: str, **more: object) -> None:
            gold, extracted = self.h2_runs(registered=True, **more)
            with self.subTest(pattern=pattern), \
                    self.assertRaisesRegex(report.PopulationError, pattern):
                self.h2(gold, extracted)

        refused("arms_config", edit=lambda c: c.update(arms_config="configs/views/mine.yaml"))
        refused("arms_config is not recorded", edit=lambda c: c.pop("arms_config"))
        refused("recorded arms differ",
                edit=lambda c: c.update(arms={**c["arms"], "requery": {"strategy": "x"}}))
        refused("views.state_speaker", edit=lambda c: c.update(views={"state_speaker": None}))
        refused("views.state_speaker is not recorded", edit=lambda c: c.update(views={}))
        refused("schedule", edit=lambda c: c.update(schedule="native"))
        refused("read schedules \\['native'\\]", schedule="native")
        # the extracted run needs its ingest run, with the registered writer
        gold, extracted = self.h2_runs(registered=True)
        data = json.loads((extracted / "run.json").read_text("utf-8"))
        data["upstream"] = []
        (extracted / "run.json").write_text(json.dumps(data), "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "no upstream"):
            self.h2(None, extracted)
        wrong = self.system(GRACE, "b", "change-seq", stage="ingest", edit=lambda c: c[
            "model"].update(writer={"model_config": report.SETTINGS["b"]}))
        extracted = self.run_dir(
            "extracted", {"instances.jsonl": [json.loads(line) for line in (
                self.h2_runs()[1] / "instances.jsonl").read_text("utf-8").splitlines()]},
            benchmark="change-seq", split="held-out", stage="probe",
            config=yaml.safe_load((gold / "resolved-config.yaml").read_text("utf-8")),
            upstream=(wrong,))
        with self.assertRaisesRegex(report.PopulationError, "model.writer.model_config"):
            self.h2(None, extracted)

    def test_soundness_gate_and_its_explanation(self) -> None:
        gold, extracted = self.h2_runs(registered=True, missed=("requery",))
        h2a, h2b, runs = self.h2(gold, extracted)
        # a miss in the gold run withholds every H2a and H2b entry
        for entry in (*h2a["components"].values(), *h2b["components"].values()):
            self.assertEqual(entry["status"], "withheld until the soundness miss is explained")
            self.assertEqual(entry["verdict"], entry["status"])
            self.assertNotIn("bootstrap", entry)
            self.assertIn("'gold'", entry["reason"])
        self.assertEqual(runs["h2-gold"]["soundness"]["misses_against_requery"]["requery"], 8)
        self.assertTrue(runs["h2-extracted"]["soundness"]["ok"])
        self.assertEqual((h2a["verdict"], h2b["verdict"]), (rules.BLOCKED, rules.BLOCKED))
        # with the written explanation the numbers are released and labelled
        explanation = {"path": "/somewhere/explanation.md", "sha256": "e" * 64}
        h2a, h2b, runs = self.h2(gold, extracted, soundness_explanation=explanation)
        released = h2a["components"]["gold"]
        label = "analysed; soundness check failed in the gold run, explained in explanation.md"
        self.assertEqual(released["status"], label)
        self.assertEqual(released["verdict"], rules.SUPPORTED)
        self.assertEqual((h2a["verdict"], h2b["verdict"]), (rules.SUPPORTED, rules.SUPPORTED))
        self.assertEqual(h2b["components"]["used_claims"]["status"], label)
        self.assertEqual(runs["h2-gold"]["soundness"]["explanation"], explanation)
        self.assertNotIn("explanation", runs["h2-extracted"]["soundness"])
        result = {"label": "x", "runs": runs, "hypotheses": {
            "H2a": h2a, "H2b": {"verdict": "v"}, "H2c": {"verdict": "v"},
            "H1a": {"settings": {}}, "H1b": {"settings": {}}},
            "table": [report._row("H2a, gold graphs", released)]}
        table = report.render_table(result).splitlines()
        self.assertTrue(table[2].startswith("Soundness check, h2-extracted"))       # first
        self.assertIn("explained in /somewhere/explanation.md", table[3])
        self.assertTrue(any(line.startswith(
            "| H2a, gold graphs (analysed; soundness check failed in the gold run, explained") and
            "| supported |" in line for line in table))
        # development scope: the misses are reported and nothing is withheld
        gold, _ = self.h2_runs(missed=("requery",))
        h2a, _, runs = report.analyse_h2(gold, None, "development")
        self.assertEqual(h2a["components"]["gold"]["verdict"], rules.SUPPORTED)
        self.assertFalse(runs["h2-gold"]["soundness"]["ok"])

    def test_registered_h2_needs_the_soundness_of_both_runs(self) -> None:
        gold, extracted = self.h2_runs(registered=True)
        label = "withheld: soundness of the other run not checked"
        # the other run is absent
        h2a, h2b, _ = self.h2(gold, None)
        self.assertEqual(h2a["components"]["gold"]["status"], label)
        self.assertNotIn("bootstrap", h2a["components"]["gold"])
        self.assertIn("extracted run is absent", h2a["components"]["gold"]["reason"])
        _, h2b, _ = self.h2(None, extracted)
        self.assertEqual(h2b["components"]["used_claims"]["status"], label)
        # the other run ended in an error
        broken = self.run_dir("gold", {"instances.jsonl": [{"history_id": "x"}]},
                              benchmark="change-seq", split="held-out",
                              config=yaml.safe_load((gold / "resolved-config.yaml")
                                                    .read_text("utf-8")))
        h2a, h2b, _ = self.h2(broken, extracted, catch=True)
        self.assertEqual(h2a["components"]["gold"]["status"], "error")
        self.assertEqual(h2a["components"]["extracted"]["status"], label)
        self.assertEqual(h2b["components"]["used_claims"]["status"], label)
        self.assertEqual((h2a["verdict"], h2b["verdict"]), (rules.ERROR, rules.BLOCKED))
        # development scope is unchanged, and an explanation that is not needed is noted
        dev_gold, _ = self.h2_runs()
        h2a, _, _ = report.analyse_h2(dev_gold, None, "development")
        self.assertEqual(h2a["components"]["gold"]["verdict"], rules.SUPPORTED)
        explanation = {"path": "/somewhere/explanation.md", "sha256": "e" * 64}
        h2a, _, runs = self.h2(gold, extracted, soundness_explanation=explanation)
        self.assertEqual(h2a["components"]["gold"]["status"], report.ANALYSED)
        self.assertEqual(runs["h2-gold"]["soundness"]["explanation_note"],
                         "supplied, not needed")
        table = report.render_table({"label": "x", "runs": runs, "table": [], "hypotheses": {
            "H2a": h2a, "H2b": {"verdict": "v"}, "H2c": {"verdict": "v"},
            "H1a": {"settings": {}}, "H1b": {"settings": {}}}})
        self.assertIn("An explanation file was supplied, not needed.", table)
        self.assertIn("Alongside, H2a, gold, claim_pattern_filters - predicate_level: analysed.",
                      table)

    def test_indicator_fields_must_be_booleans(self) -> None:
        cp, pl, uc = "claim_pattern", "predicate_level", "used_claims@repaired"
        i = ablation_a.ARM_FIELDS.index

        def gold(field: str, value: object, arm: str = cp) -> list[dict]:
            row = gold_row("s", 1, "V1", "f", {cp: ("none", False), pl: ("none", True)})
            row["arms"][arm][i(field)] = value
            return [row]

        for value in (None, 0, 1, "false"):
            with self.subTest(value=value), self.assertRaisesRegex(rows.InputShapeError,
                                                                   "`over` is"):
                rows.h2a_rows(gold("over", value), cp, pl, extracted=False)
            # the soundness check does not pass on nulls
            with self.subTest(value=value), self.assertRaisesRegex(rows.InputShapeError,
                                                                   "`missed` is"):
                rows.soundness(gold("missed", value, "requery"), extracted=False)
        j = ablation_a_extracted.ARM_FIELDS.index
        row = extracted_row("s", 1, "V1", "f", "answer",
                            {cp: ("answer", False, True), uc: ("answer", False, False)})
        self.assertEqual(rows.h2b_rows([row], cp, uc).d, (-1.0,))
        row["arms"][uc][j("reflects")] = None
        with self.assertRaisesRegex(rows.InputShapeError, "`reflects` is None"):
            rows.h2b_rows([row], cp, uc)
        # `reflects` is not read on rows that do not enter H2b
        fresh = extracted_row("s", 2, "V1", "f", "none", {cp: ("none", False, True),
                                                         uc: ("none", False, True)})
        fresh["arms"][uc][j("reflects")] = None
        self.assertEqual(rows.h2b_rows([fresh], cp, uc).d, ())

    def test_h2_family_must_be_the_family_of_the_sequence_id(self) -> None:
        gold, _ = self.h2_runs()
        text = (gold / "instances.jsonl").read_text("utf-8")
        (gold / "instances.jsonl").write_text(
            text.replace('"family": "fam-b"', '"family": "fam-a"', 1), "utf-8")
        with self.assertRaisesRegex(rows.InputShapeError, "names 'fam-b'"):
            report.analyse_h2(gold, None, "development")

    def test_complete_component_is_reported_next_to_an_incomplete_one(self) -> None:
        gold, _ = self.h2_runs()
        failed = self.run_dir("extracted", benchmark="change-seq", status="failed",
                              stage="probe")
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

    H2C_REGISTERED = {"longmemeval_held_out": ["h1", "h2", "h3", "h4"],
                      "locomo_conversations": ["conv-30", "conv-41"]}

    def h2c_runs(self, *, registered: bool = False, sessions: bool = False,
                 conversations: tuple[str, ...] = ("conv-30", "conv-41"),
                 edit: object = None, stray: bool = False) -> dict[str, Path]:
        def event(benchmark: str, history: str, kind: str, family: str = "list") -> dict:
            return {"benchmark": benchmark, "history_id": history, "type": kind,
                    "outcome": "answer", "family": family}
        lme = [event("longmemeval-s", h, k, f) for h in ("h1", "h2", "h3", "h4")
               for k, f in (("C2", "list"), ("C4", "count"), ("C3", "pending"), ("C1", "current"))]
        if stray:
            lme.append(event("longmemeval-s", "h7", "C2"))
        locomo = [event("locomo", h, k) for h in conversations
                  for k in (("C1", "C5", "C2") if h != "conv-30" else ("C2", "C2", "C1"))]
        shared = {"h1": ["s1"], "h2": ["s1", "s2"], "h3": ["s3"], "h4": ["s4"]}
        config = {"strategies": copy.deepcopy(provenance.NATURAL_STRATEGIES),
                  "views": {"state_speaker": None, "base_config": provenance.VIEWS_CONFIG,
                            "instantiation_threshold": 1}}
        if edit:
            edit(config)
        out = {}
        for benchmark, events, names in (("longmemeval-s", lme, ("h1", "h2", "h3", "h4")),
                                         ("locomo", locomo, conversations)):
            histories = [{"benchmark": benchmark, "history_id": h,
                          **({"session_ids": shared[h]}
                             if sessions and benchmark != "locomo" else {})} for h in names]
            upstream = ((self.system(GRACE, "b", benchmark, stage="ingest"),)
                        if registered else ())
            out[benchmark] = self.run_dir(
                "probe", {"events.jsonl": events, "histories.jsonl": histories},
                benchmark=benchmark, split="held-out" if registered else "dev", stage="probe",
                config=config, upstream=upstream)
        return out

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
        self.assertNotIn("verdict", rest)
        self.assertIn("without_count_family", rest)
        self.assertEqual(got["verdict"], rules.COUNTS_AGAINST)
        self.assertEqual(got["description"], "locomo: point estimate at or below the threshold")
        with self.assertRaisesRegex(rows.InputShapeError, "h7"):
            report.analyse_h2c({"longmemeval-s": self.h2c_runs(stray=True)["longmemeval-s"]},
                               "development")

    def test_h2c_listed_histories_and_session_clusters(self) -> None:
        run = {"longmemeval-s": self.h2c_runs(sessions=True)["longmemeval-s"]}
        got, _ = report.analyse_h2c(run, "development",
                                    longmemeval_histories=["h1", "h2", "h3", "h9"])
        self.assertEqual(got["components"]["longmemeval-s"]["reason"],
                         "incomplete: 1 of 4 listed histories missing (h9)")
        self.assertEqual(got["verdict"], rules.NOT_TESTED)
        with self.assertRaisesRegex(report.PopulationError, "repeats an ID"):
            report.analyse_h2c(run, "development", longmemeval_histories=["h1", "h2", "h1"])
        got, _ = report.analyse_h2c(run, "development")
        joined = got["components"]["longmemeval-s"]["session_clusters"]
        self.assertEqual((joined["clusters"], joined["largest_cluster_histories"]), (3, 2))
        self.assertFalse(joined["most_histories_in_one_cluster"])
        self.assertEqual(got["components"]["longmemeval-s"]["other_strata"], {"histories": 0})
        # session IDs from a file: the same as the run's, different, incomplete
        same = {"h1": ["s1"], "h2": ["s2", "s1"], "h3": ["s3"], "h4": ["s4"]}
        got, _ = report.analyse_h2c(run, "development", longmemeval_sessions=same)
        self.assertEqual(got["components"]["longmemeval-s"]["session_clusters"]["clusters"], 3)
        with self.assertRaisesRegex(report.PopulationError, "differ"):
            report.analyse_h2c(run, "development",
                               longmemeval_sessions={**same, "h3": ["s1"]})
        with self.assertRaisesRegex(report.PopulationError, "lacks 1 tested"):
            report.analyse_h2c(run, "development",
                               longmemeval_sessions={k: same[k] for k in ("h1", "h2", "h3")})
        plain = {"longmemeval-s": self.h2c_runs()["longmemeval-s"]}
        got, _ = report.analyse_h2c(plain, "development",
                                    longmemeval_sessions={**same, "h4": ["s3"]})
        joined = got["components"]["longmemeval-s"]["session_clusters"]
        self.assertEqual((joined["clusters"], joined["largest_cluster_histories"]), (2, 2))
        # 2 of 4 histories is not most of them: no label
        self.assertFalse(joined["most_histories_in_one_cluster"])
        self.assertNotIn("interval_label", got["components"]["longmemeval-s"])

    def test_h2c_single_session_cluster(self) -> None:
        """D012 reading (27). Every history has 4 events, 3 of them answer-stale (C2, C3, C4)
        and 1 not (C1): the share is 12/16 = 0.75 in every history and in every cluster."""
        run = {"longmemeval-s": self.h2c_runs()["longmemeval-s"]}

        def analyse(sessions: dict) -> tuple[dict, str]:
            got, _ = report.analyse_h2c(run, "development", longmemeval_sessions=sessions)
            table = report.render_table({"label": "x", "runs": {}, "table": [], "hypotheses": {
                "H2a": {"verdict": "v"}, "H2b": {"verdict": "v"}, "H2c": got,
                "H1a": {"settings": {}}, "H1b": {"settings": {}}}})
            return got["components"]["longmemeval-s"], table

        # one cluster: h1-h2-h3 share s1, h3-h4 share s2
        entry, table = analyse({"h1": ["s1"], "h2": ["s1"], "h3": ["s1", "s2"], "h4": ["s2"]})
        joined = entry["session_clusters"]
        self.assertEqual(joined["status"], "not available: all 4 histories form one cluster")
        self.assertNotIn("bootstrap", joined)
        self.assertNotIn("mixed_model", joined)
        self.assertEqual((joined["clusters"], joined["largest_cluster_histories"],
                          joined["most_histories_in_one_cluster"]), (1, 4, True))
        label = ("interval by instance: a lower bound on the uncertainty; histories joined by "
                 "shared sessions form one cluster of 4 (of 4)")
        self.assertEqual(entry["interval_label"], label)
        # the interval by instance and the verdict are unchanged
        self.assertEqual((entry["clusters"], entry["bootstrap"]["value"],
                          entry["bootstrap"]["ci95"]), (4, 0.75, [0.75, 0.75]))
        self.assertEqual(entry["verdict"], rules.SUPPORTED)
        self.assertIn("H2c, LongMemEval-S, clusters of histories that share a session: "
                      "not available: all 4 histories form one cluster.", table)
        self.assertIn(f"H2c, LongMemEval-S, share: {label}.", table)

        # two clusters, 3 of 4 histories in one: bootstrap reported and the label
        entry, table = analyse({"h1": ["s1"], "h2": ["s1"], "h3": ["s1"], "h4": ["s4"]})
        joined = entry["session_clusters"]
        self.assertEqual(joined["status"], "analysed")
        self.assertEqual((joined["clusters"], joined["largest_cluster_histories"],
                          joined["most_histories_in_one_cluster"]), (2, 3, True))
        self.assertEqual((joined["bootstrap"]["value"], joined["bootstrap"]["ci95"]),
                         (0.75, [0.75, 0.75]))
        self.assertNotIn("mixed_model", joined)
        self.assertEqual(entry["interval_label"],
                         "interval by instance: a lower bound on the uncertainty; histories "
                         "joined by shared sessions form one cluster of 3 (of 4)")
        self.assertIn("share: interval by instance: a lower bound", table)
        self.assertIn("2 clusters, share 0.7500 [0.7500, 0.7500].", table)

        # clusters not dominant (h1-h2, h3, h4): no label
        entry, table = analyse({"h1": ["s1"], "h2": ["s1"], "h3": ["s3"], "h4": ["s4"]})
        self.assertEqual((entry["session_clusters"]["clusters"],
                          entry["session_clusters"]["most_histories_in_one_cluster"]),
                         (3, False))
        self.assertIn("bootstrap", entry["session_clusters"])
        self.assertNotIn("interval_label", entry)
        self.assertNotIn("lower bound on the uncertainty", table)

    def test_registered_h2c_populations(self) -> None:
        runs = self.h2c_runs(registered=True)
        lme = {"longmemeval-s": runs["longmemeval-s"]}
        registered = {**REGISTERED, **self.H2C_REGISTERED}

        def analyse(run: dict, **more: object) -> dict:
            with mock.patch.object(report, "LONGMEMEVAL_HISTORIES", 3):
                got, _ = report.analyse_h2c(run, "registered", more.pop("registered", registered),
                                            FROZEN, **more)
            return got["components"]

        with self.assertRaisesRegex(report.PopulationError, "277"):
            report.analyse_h2c(lme, "registered", registered, FROZEN)
        with self.assertRaisesRegex(report.PopulationError, "has 3 IDs"):
            report.analyse_h2c(lme, "registered", registered, FROZEN,
                               longmemeval_histories=["h1", "h2", "h3"])
        got = analyse(lme, longmemeval_histories=["h1", "h2", "h3"])["longmemeval-s"]
        self.assertEqual((got["clusters"], got["other_strata"]["histories"]), (3, 1))
        with self.assertRaisesRegex(report.PopulationError, "repeats an ID"):
            analyse(lme, longmemeval_histories=["h1", "h2", "h2"])
        # the list must be a subset of the held-out histories, and so must the run
        with self.assertRaisesRegex(report.PopulationError, "listed histories are not held-out"):
            analyse(lme, longmemeval_histories=["h1", "h2", "dev-1"])
        with self.assertRaisesRegex(report.PopulationError, "histories of the run"):
            analyse(lme, longmemeval_histories=["h1", "h2", "h3"],
                    registered={**registered, "longmemeval_held_out": ["h1", "h2", "h3"]})
        locomo = {"locomo": runs["locomo"]}
        self.assertEqual(analyse(locomo)["locomo"]["verdict"], rules.NOT_ABOVE)
        self.assertEqual(
            analyse(locomo, registered={**registered, "locomo_conversations": [
                "conv-30", "conv-41", "conv-42"]})["locomo"]["reason"],
            "incomplete: 1 of 3 registered conversations missing (conv-42)")
        with self.assertRaisesRegex(report.PopulationError, "conv-41"):
            analyse(locomo, registered={**registered, "locomo_conversations": ["conv-30"]})

    def test_registered_h2c_probe_run_is_verified(self) -> None:
        registered = {**REGISTERED, **self.H2C_REGISTERED}

        def refused(pattern: str, **more: object) -> None:
            run = {"locomo": self.h2c_runs(registered=True, **more)["locomo"]}
            with self.subTest(pattern=pattern), \
                    self.assertRaisesRegex(report.PopulationError, pattern):
                report.analyse_h2c(run, "registered", registered, FROZEN)

        refused("views.state_speaker",
                edit=lambda c: c["views"].update(state_speaker="user"))
        refused("views.state_speaker is not recorded",
                edit=lambda c: c["views"].pop("state_speaker"))
        refused("strategies is not recorded", edit=lambda c: c.pop("strategies"))
        refused("strategies differ",
                edit=lambda c: c["strategies"]["filter"].update(local_filters=True))
        refused("strategies differ", edit=lambda c: c["strategies"].pop("predicate_level"))
        refused("instantiation_threshold",
                edit=lambda c: c["views"].update(instantiation_threshold=2))
        run = self.h2c_runs(registered=True)["locomo"]
        data = json.loads((run / "run.json").read_text("utf-8"))
        data["upstream"] = []
        (run / "run.json").write_text(json.dumps(data), "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "no upstream"):
            report.analyse_h2c({"locomo": run}, "registered", registered, FROZEN)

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
        self.assertEqual((result["input_files"]["excluded_families"]["entries"],
                          len(result["input_files"]["excluded_families"]["sha256"])), (1, 64))
        self.assertIsNone(result["registered_populations"])
        self.assertEqual(result["registered_tag_commit"],
                         "075d8a10ade63e0b3e05ae9457ce5b60ab76f2ab")
        self.assertTrue(result["frozen_files"][cli.LOCOMO_CONFIG]["as_frozen"])
        self.assertEqual([r["analysis"] for r in result["table"]],
                         ["H2a, gold graphs", "H2a, extracted graphs", "H2b, against used_claims",
                          "H2b, against used_claims_patterns"])
        table = (out / "table.md").read_text("utf-8")
        self.assertIn("| H2a, gold graphs | 8 | 2 (0); 2 | -0.5000 [-0.5000, -0.5000] |", table)
        self.assertIn("| converged |", table)
        self.assertIn("not available: all differences identical", table)
        self.assertLess(table.index("Soundness check, h2-gold"), table.index("| Analysis |"))
        with self.assertRaises(SystemExit):
            cli.main(["--scope", "development", "--out", str(out)])

    def registered_cli(self, **patches: object):
        """The git state a registered run needs, mocked."""
        stack = mock.patch.multiple(
            cli, tag_commit=mock.Mock(return_value=patches.get("tag", cli.TAG_COMMIT)),
            tag_is_ancestor=mock.Mock(return_value=patches.get("ancestor", True)))
        code = mock.patch.object(cli.rundir, "code_state", return_value=CodeState(
            "0" * 40, bool(patches.get("dirty", False))))
        return stack, code

    def test_cli_registered_scope_refuses_dirty_code_and_a_wrong_tag(self) -> None:
        argv = ["--scope", "registered", "--out", str(self.root / "never")]
        for patches, pattern in (({"dirty": True}, "uncommitted"), ({"tag": None}, "tag"),
                                 ({"tag": "1" * 40}, "registered commit"),
                                 ({"ancestor": False}, "ancestor")):
            stack, code = self.registered_cli(**patches)
            with self.subTest(patches=patches), stack, code, \
                    self.assertRaisesRegex(SystemExit, pattern):
                cli.main(argv)
        stack, code = self.registered_cli()
        changed = (REGISTERED, FROZEN, {cli.LOCOMO_CONFIG: {"as_frozen": False}})
        with stack, code, mock.patch.object(cli, "frozen_files", return_value=changed), \
                self.assertRaisesRegex(SystemExit, "neither the SHA-256"):
            cli.main(argv)
        self.assertFalse((self.root / "never").exists())

    def test_cli_frozen_files(self) -> None:
        registered, frozen, files = cli.frozen_files()
        self.assertEqual(registered["locomo_conversations"], CONVERSATIONS)
        self.assertEqual(len(registered["families"]), 15)
        self.assertIn("restaurant-booking", registered["families"])
        self.assertEqual(registered["composition"], {"10": 20, "1": 5, "3": 5, "30": 5})
        self.assertEqual(len(registered["longmemeval_held_out"]), 402)
        self.assertEqual(frozen["engines"][GRACE]["writer_model"], provenance.WRITER_MODEL)
        self.assertEqual(len(frozen["staleness_arms"]), 9)
        self.assertEqual(len(frozen["manifests"]["locomo"]), 64)
        # every frozen file read is as registered: at its manifest value, or at the value of its
        # last entry in the deviations file when it has one
        deviated = set(cli.preregistration.load_deviations(cli.REPO_ROOT / cli.DEVIATIONS))
        for path, f in files.items():
            with self.subTest(path=path):
                self.assertTrue(f["as_frozen"])
                self.assertEqual(f["basis"], "deviation" if path in deviated else "manifest")
        self.assertIn(cli.CHANGESEQ_BINDING, files)

    def test_cli_frozen_file_under_a_recorded_deviation(self) -> None:
        real = cli._sha256

        def changed(path: Path) -> str:      # the benchmark binding has changed since the tag
            return "d" * 64 if path.name == "change-seq.yaml" else real(path)

        entry = {"path": cli.CHANGESEQ_BINDING, "sha256": "d" * 64, "date": "2026-12-05",
                 "reason": "bound to the generated held-out sequences", "record": "PR #999"}
        argv = ["--scope", "registered", "--out", str(self.root / "out")]
        stack, code = self.registered_cli()
        passed = mock.patch.object(cli.preregistration, "check_repo", return_value=[])

        def deviations(value: dict):
            return mock.patch.object(cli.preregistration, "load_deviations", return_value=value)

        # neither the manifest value nor a recorded deviation: refused
        with stack, code, passed, mock.patch.object(cli, "_sha256", changed), \
                self.assertRaisesRegex(SystemExit, "neither the SHA-256.*change-seq.yaml"):
            cli.main(argv)
        with stack, code, passed, mock.patch.object(cli, "_sha256", changed), \
                deviations({cli.CHANGESEQ_BINDING: {**entry, "sha256": "e" * 64}}), \
                self.assertRaisesRegex(SystemExit, "neither the SHA-256"):
            cli.main(argv)
        # a file back at the manifest value while its last entry records another SHA-256
        with stack, code, passed, deviations({cli.CHANGESEQ_BINDING: entry}), \
                self.assertRaisesRegex(SystemExit, "neither the SHA-256.*change-seq.yaml"):
            cli.main(argv)
        # the registered check itself reports a problem
        problem = cli.preregistration.Problem("docs/research/preregistration.md", "registered",
                                              "differs from the tagged version")
        with stack, code, mock.patch.object(cli.preregistration, "check_repo",
                                            return_value=[problem]), \
                self.assertRaisesRegex(SystemExit, "check reports problems: registered"):
            cli.main(argv)
        # the SHA-256 of the last deviation entry: accepted and listed
        recorded = deviations({cli.CHANGESEQ_BINDING: entry})
        with mock.patch.object(cli, "_sha256", changed), recorded:
            _, _, files = cli.frozen_files()
        record = files[cli.CHANGESEQ_BINDING]
        self.assertEqual((record["as_frozen"], record["basis"]), (True, "deviation"))
        self.assertEqual(record["deviation"], {"sha256": "d" * 64, "date": "2026-12-05",
                                               "reason": entry["reason"], "record": "PR #999"})
        with stack, code, passed, mock.patch.object(cli, "_sha256", changed), recorded, \
                mock.patch("sys.stdout"):
            cli.main(argv)
        result = json.loads((self.root / "out" / "result.json").read_text("utf-8"))
        self.assertEqual(result["frozen_files"][cli.CHANGESEQ_BINDING]["basis"], "deviation")
        self.assertEqual(result["frozen_files"][cli.LOCOMO_CONFIG]["basis"], "manifest")
        table = (self.root / "out" / "table.md").read_text("utf-8")
        self.assertIn("Frozen file read under a recorded deviation: "
                      "configs/benchmarks/change-seq.yaml (date 2026-12-05; record: PR #999; "
                      "reason: bound to the generated held-out sequences).", table)

    def test_an_input_error_ends_one_analysis_and_the_exit_status_is_1(self) -> None:
        gold, extracted = self.h2_runs()
        text = (gold / "instances.jsonl").read_text("utf-8")
        (gold / "instances.jsonl").write_text(text.replace('"schedule": "per_turn", ', "", 1),
                                              "utf-8")
        pair = self.changeseq_pair(["fam-a-rho10-L200-000", "fam-b-rho10-L200-000"])
        out = self.root / "out"
        with mock.patch("sys.stdout"):
            status = cli.main(["--scope", "development", "--out", str(out), "--h2a-gold",
                               str(gold), "--h2-extracted", str(extracted), "--h1b-b",
                               str(pair[0]), str(pair[1]), "--h2c-locomo", str(pair[0])])
        self.assertEqual(status, 1)
        result = json.loads((out / "result.json").read_text("utf-8"))
        broken = result["hypotheses"]["H2a"]["components"]["gold"]
        self.assertEqual((broken["status"], broken["verdict"]), ("error", "error"))
        self.assertIn("lacks the field 'schedule'", broken["reason"])
        self.assertNotIn("bootstrap", broken)
        # the other analyses are written
        self.assertEqual(result["hypotheses"]["H2a"]["components"]["extracted"]["verdict"],
                         rules.SUPPORTED)
        self.assertEqual(result["hypotheses"]["H2a"]["verdict"], rules.ERROR)
        self.assertEqual(result["hypotheses"]["H2b"]["verdict"], rules.SUPPORTED)
        self.assertEqual(result["hypotheses"]["H1b"]["settings"]["b"]["verdict"],
                         rules.SUPPORTED)
        wrong = result["hypotheses"]["H2c"]["components"]["locomo"]      # a score run given
        self.assertEqual(wrong["status"], "error")
        self.assertEqual(len(result["errors"]), 2)
        table = (out / "table.md").read_text("utf-8")
        self.assertIn("| H2a, gold graphs | | | | | | | | | | error: InputShapeError", table)
        self.assertTrue(table.startswith("INCOMPLETE: 2 analyses ended in an input error\n- "))
        self.assertFalse(result["complete"])
        self.assertNotIn("not tested", table)
        self.assertIn("Nothing ties a run directory to the runs root", table)

    def test_input_values_and_files_are_validated(self) -> None:
        def scores(**row: object) -> list[dict]:
            return [{"read_id": "conv-1:q0@9", "output": "answer", **row}]

        for value in (None, "0.5", 1.5, -0.1, True):
            with self.subTest(value=value), self.assertRaises(rows.InputShapeError):
                rows.read_values(scores(f1=value), "H1a")
        self.assertEqual(rows.read_values(scores(f1=None, output="invalid"),
                                          "H1a").values["conv-1:q0@9"][0], 0.0)
        with self.assertRaises(rows.InputShapeError):      # a judged read without a value
            rows.judge_values([{"read_id": "conv-1:q0@9", "output": "answer",
                                "verdict": "correct", "judge-accuracy": None}])
        # the file of session IDs: an object of non-empty lists of strings
        run = {"longmemeval-s": self.h2c_runs()["longmemeval-s"]}
        for sessions in ([["h1", ["s1"]]], {"h1": "s1"}, {"h1": []}, {"h1": [1]}):
            with self.subTest(sessions=sessions), \
                    self.assertRaisesRegex(report.PopulationError, "JSON object"):
                report.analyse_h2c(run, "development", longmemeval_sessions=sessions)
        # an empty explanation of a soundness miss
        empty = self.root / "empty.md"
        empty.write_text("  \n", "utf-8")
        with self.assertRaisesRegex(SystemExit, "empty"):
            cli.main(["--scope", "development", "--out", str(self.root / "none"),
                      "--soundness-explanation", str(empty)])
        # an analysis without any row is an explicit error
        gold, _ = self.h2_runs()
        text = (gold / "instances.jsonl").read_text("utf-8")
        (gold / "instances.jsonl").write_text(text.replace('"none"', '"answer"'), "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "no row to analyse"):
            report.analyse_h2(gold, None, "development")

    def test_cli_registered_run_on_synthetic_held_out_fixtures(self) -> None:
        pair = self.locomo_pair(CONVERSATIONS, reads=READS, registered="a")
        out = self.root / "registered"
        stack, code = self.registered_cli()
        with stack, code, mock.patch("sys.stdout"):
            cli.main(["--scope", "registered", "--out", str(out), "--h1a-a", str(pair[0]),
                      str(pair[1])])
        result = json.loads((out / "result.json").read_text("utf-8"))
        a = result["hypotheses"]["H1a"]["settings"]["a"]
        self.assertEqual((a["verdict"], a["rows"]), (rules.SUPPORTED, 1232))
        self.assertTrue(result["complete"])
        self.assertEqual(result["registered_populations"]["locomo_conversations"], CONVERSATIONS)
        self.assertEqual(result["runs"]["h1a-a-grace"]["provenance"]["not_verified"], [])
        self.assertEqual(result["hypotheses"]["H2a"]["verdict"], rules.NOT_EVALUATED)


if __name__ == "__main__":
    unittest.main()
