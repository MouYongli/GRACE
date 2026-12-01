"""The registered hypothesis analysis (protocol sections 2 and 7): bootstrap, mixed-model test,
decision rules, strict pairing and the CLI.

Synthetic fixtures only, small enough to check by hand. The reproduction of the development
table of the protocol runs on development run directories and is not part of the tests.
"""

from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grace.cli import registered_analysis as cli
from grace.eval.analysis.metrics import ablation_a, ablation_a_extracted
from grace.eval.analysis.registered import bootstrap, mixed_model, report, rows, rules
from grace.eval.analysis.registered.mixed_model import mixed_model_test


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
        self.assertEqual(t["lambda"], 100.0)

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

    def test_cluster_without_rows_is_resampled(self) -> None:
        got = bootstrap.mean_interval(["x", "y"], [1.0, 1.0], ["a", "b"], ["a", "b", "c"])
        self.assertEqual((got["clusters"], got["value"], got["denominator"]), (3, 1.0, 2.0))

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
        self.assertEqual(rules.combine([s, s]), s)
        self.assertEqual(rules.combine([s, n]), n)
        self.assertEqual(rules.combine([c, c]), c)
        self.assertEqual(rules.combine([s, c]), rules.COUNTS_AGAINST)
        self.assertEqual(rules.combine([s, rules.NOT_TESTED]), rules.NOT_TESTED)
        self.assertEqual(rules.combine([s, rules.ABOVE]), s)
        self.assertEqual(rules.combine([s, rules.NOT_ABOVE]), rules.COUNTS_AGAINST)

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


def gold_row(history: str, version: int, binding: str, family: str,
             arms: dict[str, tuple[str, bool]]) -> dict:
    """An E003 instance; `arms`: strategy -> (reference level, over-marked)."""
    def entry(ref: str, over: bool) -> list:
        e = dict.fromkeys(ablation_a.ARM_FIELDS, False)
        e.update(ref=ref, over=over)
        return [e[k] for k in ablation_a.ARM_FIELDS]
    return {"history_id": history, "version": version, "binding_id": binding,
            "view_id": binding.lower(), "family": family,
            "arms": {a: entry(*v) for a, v in arms.items()}}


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
    return {"history_id": history, "version": version, "binding_id": binding,
            "view_id": view or binding.lower(), "family": family, "gold": gold, "bound": bound,
            "arms": {a: entry(v) for a, v in arms.items()}}


class RowsTest(unittest.TestCase):
    def test_pairing_is_strict(self) -> None:
        self.assertEqual(rows.pair_keys(["a", "b"], ["b", "a"], ("x", "y")), ["a", "b"])
        with self.assertRaisesRegex(rows.UnpairedError, "1 only in x"):
            rows.pair_keys(["a", "b"], ["a"], ("x", "y"))
        with self.assertRaisesRegex(rows.UnpairedError, "1 only in y"):
            rows.pair_keys(["a"], ["a", "b"], ("x", "y"))
        with self.assertRaisesRegex(rows.UnpairedError, "more than once"):
            rows.pair_keys(["a", "a"], ["a"], ("x", "y"))

    def test_h2a_gold_rows(self) -> None:
        cp, pl = "claim_pattern", "predicate_level"
        instances = [
            gold_row("s1", 1, "V1", "fam-a", {cp: ("none", False), pl: ("none", True)}),   # -1
            gold_row("s1", 2, "V1", "fam-a", {cp: ("none", True), pl: ("none", True)}),    # 0
            gold_row("s1", 3, "V1", "fam-a", {cp: ("answer", False), pl: ("answer", False)}),
            gold_row("s2", 1, "V1", "fam-b", {cp: ("none", True), pl: ("none", False)}),   # +1
            gold_row("s2", 2, "V1", "fam-b", {cp: ("none", False), pl: ("citation", False)}),
        ]
        got = rows.h2a_rows(instances, cp, pl, extracted=False)
        self.assertEqual(got.d, (-1.0, 0.0, 1.0))
        self.assertEqual(got.cluster, ("fam-a", "fam-a", "fam-b"))
        self.assertEqual(got.histories, {"s1", "s2"})
        self.assertEqual(got.detail["fresh"], {cp: 4, pl: 3})
        self.assertEqual(got.detail["fresh_for_both"], 3)
        self.assertFalse(got.detail["same_fresh_instances"])
        del instances[0]["arms"][pl]
        with self.assertRaises(rows.UnpairedError):
            rows.h2a_rows(instances, cp, pl, extracted=False)

    def test_h2a_extracted_rows(self) -> None:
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
        self.assertEqual(got.clusters, {"fam-a"})
        with self.assertRaisesRegex(rows.UnpairedError, "1 only in grace"):
            rows.read_rows(a, rows.read_values(other[:3], "H1b"), ("grace", "rrf"))
        with self.assertRaises(rows.UnpairedError):
            rows.read_values([*grace, grace[0]], "H1b")

    def test_h1a_values(self) -> None:
        scores = [{"read_id": "conv-1:q0@9", "f1": 0.5, "output": "answer"},
                  {"read_id": "conv-1:q1@9", "f1": None, "output": "invalid"},
                  {"read_id": "conv-1:q2@9", "f1-adversarial": 1.0, "output": "answer"}]
        self.assertEqual(rows.read_values(scores, "H1a"),
                         {"conv-1:q0@9": (0.5, "conv-1", "conv-1"),
                          "conv-1:q1@9": (0.0, "conv-1", "conv-1")})

    def test_h2c_events(self) -> None:
        def event(history: str, kind: str, outcome: str = "answer", family: str = "list"
                  ) -> dict:
            return {"benchmark": "longmemeval-s", "history_id": history, "type": kind,
                    "outcome": outcome, "family": family}
        histories = [{"benchmark": "longmemeval-s", "history_id": h} for h in ("h1", "h2", "h3")]
        histories.append({"benchmark": "locomo", "history_id": "conv-1"})
        events = [event("h1", "C2"), event("h1", "C4", family="count"), event("h1", "C1"),
                  event("h2", "C3"), event("h2", "C2", outcome="citation"),
                  {**event("conv-1", "C2"), "benchmark": "locomo"}]
        got, counts = rows.h2c_events(events, histories, "longmemeval-s")
        self.assertEqual(counts, {"h1": (2, 3), "h2": (1, 1), "h3": (0, 0)})
        self.assertEqual(got.d, (0.5, 0.5, -0.5, 0.5))
        self.assertEqual(got.cluster, ("h1", "h1", "h1", "h2"))
        self.assertEqual(got.detail["histories_without_answer_stale_event"], ["h3"])
        _, without = rows.h2c_events(events, histories, "longmemeval-s", without_family="count")
        self.assertEqual(without, {"h1": (1, 2), "h2": (1, 1), "h3": (0, 0)})
        with self.assertRaises(ValueError):
            rows.h2c_events([event("h9", "C2")], histories, "longmemeval-s")


class ReportTest(unittest.TestCase):
    """Run directories with synthetic records."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_dir(self, name: str, records: dict[str, list[dict]], *, split: str = "dev",
                status: str = "completed") -> Path:
        path = self.root / name
        path.mkdir()
        (path / "run.json").write_text(json.dumps(
            {"run_id": name, "experiment": "fixture", "stage": "score", "status": status,
             "code_sha": "0" * 40, "code_dirty": False,
             "data": [{"benchmark": "fixture", "split": split}], "upstream": []}), "utf-8")
        for file, rows_ in records.items():
            (path / file).write_text("".join(json.dumps(r) + "\n" for r in rows_), "utf-8")
        return path

    def locomo_pair(self, conversations: list[str], zero: str | None = None, *,
                    split: str = "dev") -> tuple[Path, Path]:
        """Two reads per conversation: GRACE 1.0 and 0.5, slot table 0.5 and 0.5 (difference
        0.25); in the conversation `zero` the differences are 0.25 and -0.25."""
        grace, slots = [], []
        for c in conversations:
            g, s = ((0.5, 0.25), (0.25, 0.5)) if c == zero else ((1.0, 0.5), (0.5, 0.5))
            for q in range(2):
                grace.append({"read_id": f"{c}:q{q}@9", "f1": g[q], "output": "answer"})
                slots.append({"read_id": f"{c}:q{q}@9", "f1": s[q], "output": "answer"})
        n = len(list(self.root.iterdir()))
        return (self.run_dir(f"grace-{n}", {"scores.jsonl": grace}, split=split),
                self.run_dir(f"slots-{n}", {"scores.jsonl": slots}, split=split))

    def test_h1a_supported_when_every_conversation_is_positive(self) -> None:
        pair = self.locomo_pair([f"conv-{i}" for i in range(8)])
        got, runs = report.analyse_h1("H1a", {"a": pair}, "development")
        a = got["settings"]["a"]
        self.assertEqual(got["settings"]["b"], {"status": report.NOT_PROVIDED})
        self.assertNotIn("verdict", got)                     # no verdict over the settings
        self.assertEqual((a["rows"], a["clusters"]), (16, 8))
        self.assertEqual((a["bootstrap"]["value"], a["bootstrap"]["ci95"]), (0.25, [0.25, 0.25]))
        self.assertTrue(a["co_requirement"]["all_positive"])
        self.assertEqual(a["verdict"], rules.SUPPORTED)
        # one-sample z-test: mean 0.25, sample variance (16 * 0.0625) / 15
        self.assertTrue(a["mixed_model"]["at_boundary"])
        self.assertAlmostEqual(a["mixed_model"]["se"], math.sqrt(1 / 15 / 16), places=14)
        self.assertEqual(a["agreement"]["status"], "agrees")
        self.assertTrue(a["without_conv_30"]["status"].startswith("not applicable"))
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
        rest = b["without_conv_30"]
        self.assertEqual((rest["rows"], rest["clusters"]), (14, 7))
        self.assertEqual(rest["co_requirement"]["conversations"], 7)
        self.assertEqual(rest["outcome_of_the_rule"], rules.SUPPORTED)
        self.assertNotIn("agreement", rest)
        self.assertNotIn("verdict", rest)

    def test_unpaired_read_fails(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        lines = (slots / "scores.jsonl").read_text("utf-8").splitlines(keepends=True)
        (slots / "scores.jsonl").write_text("".join(lines[:-1]), "utf-8")
        with self.assertRaisesRegex(rows.UnpairedError, "does not drop"):
            report.analyse_h1("H1a", {"a": (grace, slots)}, "development")

    def test_incomplete_run_is_not_tested(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        failed = self.run_dir("failed", {}, status="failed")
        got, _ = report.analyse_h1("H1a", {"a": (grace, failed)}, "development")
        a = got["settings"]["a"]
        self.assertEqual((a["status"], a["verdict"]), (rules.NOT_TESTED, rules.NOT_TESTED))
        self.assertNotIn("bootstrap", a)
        self.assertIn("failed", a["reason"])

    def test_registered_sizes(self) -> None:
        seven = self.locomo_pair([f"conv-{i}" for i in range(7)], split="held-out")
        got, _ = report.analyse_h1("H1a", {"a": seven}, "registered")
        a = got["settings"]["a"]
        self.assertEqual(a["status"], rules.NOT_TESTED)
        self.assertEqual(a["reason"], "incomplete: 7 of 8 registered clusters")
        self.assertNotIn("bootstrap", a)
        nine = self.locomo_pair([f"conv-{i}" for i in range(9)], split="held-out")
        with self.assertRaises(report.PopulationError):
            report.analyse_h1("H1a", {"a": nine}, "registered")
        self.assertIsNone(report._short({"clusters": 8, "rows": 1232},
                                        report.REGISTERED_COUNTS["H1a"]))
        self.assertEqual(report._short({"clusters": 8, "rows": 1231},
                                       report.REGISTERED_COUNTS["H1a"]),
                         "incomplete: 1231 of 1232 registered rows")

    def test_scope_guards_the_split(self) -> None:
        held_out = self.locomo_pair(["conv-1"], split="held-out")
        with self.assertRaises(report.PopulationError):
            report.analyse_h1("H1a", {"a": held_out}, "development")
        with self.assertRaises(report.PopulationError):
            report.analyse_h1("H1a", {"a": self.locomo_pair(["conv-1"])}, "registered")

    def test_upstream_system_is_checked(self) -> None:
        grace, slots = self.locomo_pair(["conv-1", "conv-2"])
        upstream = self.root / "system"
        upstream.mkdir()
        (upstream / "resolved-config.yaml").write_text(
            "engine_config: configs/engines/rrf.yaml\nbudget_tokens: 1024\n", "utf-8")
        data = json.loads((grace / "run.json").read_text("utf-8"))
        data["upstream"] = [{"run_id": "system", "path": upstream.as_posix()}]
        (grace / "run.json").write_text(json.dumps(data), "utf-8")
        with self.assertRaisesRegex(report.PopulationError, "engine_config"):
            report.analyse_h1("H1a", {"a": (grace, slots)}, "development")

    def h2_runs(self) -> tuple[Path, Path]:
        cp, pl = report.H2A_STRATEGIES
        uc, ucp = report.H2B_COMPARATORS.values()
        gold, extracted = [], []
        for family in ("fam-a", "fam-b"):
            for version in range(1, 5):
                over = version % 2 == 0          # predicate level over-marks every second read
                gold.append(gold_row(f"{family}-s", version, "V1", family,
                                     {cp: ("none", False), pl: ("none", over)}))
                extracted.append(extracted_row(
                    f"{family}-s", version, "V1", family, "answer" if over else "none",
                    {cp: ("none", False, True), pl: ("none", over, True),
                     uc: ("none", False, False), ucp: ("none", False, version == 4)}))
        return (self.run_dir("gold", {"instances.jsonl": gold}),
                self.run_dir("extracted", {"instances.jsonl": extracted}))

    def test_h2a_and_h2b(self) -> None:
        gold, extracted = self.h2_runs()
        h2a, h2b, runs = report.analyse_h2(gold, extracted, "development")
        for name in ("gold", "extracted"):
            c = h2a["components"][name]
            self.assertEqual((c["rows"], c["clusters"]), (8, 2))
            self.assertEqual((c["bootstrap"]["value"], c["bootstrap"]["ci95"]),
                             (-0.5, [-0.5, -0.5]))
            self.assertEqual(c["verdict"], rules.SUPPORTED)
            self.assertTrue(c["population"]["same_fresh_instances"])
        self.assertEqual(h2a["verdict"], rules.SUPPORTED)
        first = h2b["components"]["used_claims"]
        self.assertEqual((first["rows"], first["bootstrap"]["value"]), (4, -1.0))
        self.assertEqual(first["mixed_model"]["reason"], "all differences identical")
        self.assertEqual(first["agreement"]["status"], "test not available")
        self.assertEqual(first["verdict"], rules.SUPPORTED)
        second = h2b["components"]["used_claims_patterns"]
        self.assertEqual(second["bootstrap"]["value"], -0.5)
        self.assertEqual(h2b["verdict"], rules.SUPPORTED)
        self.assertEqual(len(runs["h2-extracted"]["files"]["instances.jsonl"]), 64)
        only_gold, _, _ = report.analyse_h2(gold, None, "development")
        self.assertEqual(only_gold["verdict"], "not evaluated: an input is not provided")

    def test_h2c(self) -> None:
        def event(benchmark: str, history: str, kind: str, family: str = "list") -> dict:
            return {"benchmark": benchmark, "history_id": history, "type": kind,
                    "outcome": "answer", "family": family}
        lme = [event("longmemeval-s", h, k, f) for h in ("h1", "h2", "h3")
               for k, f in (("C2", "list"), ("C4", "count"), ("C3", "pending"), ("C1", "current"))]
        locomo = [event("locomo", h, k) for h in ("conv-1", "conv-2") for k in ("C1", "C5", "C2")]
        runs = {
            "longmemeval-s": self.run_dir("lme", {
                "events.jsonl": lme,
                "histories.jsonl": [{"benchmark": "longmemeval-s", "history_id": h}
                                    for h in ("h1", "h2", "h3")]}),
            "locomo": self.run_dir("locomo", {
                "events.jsonl": locomo,
                "histories.jsonl": [{"benchmark": "locomo", "history_id": h}
                                    for h in ("conv-1", "conv-2")]})}
        got, _ = report.analyse_h2c(runs, "development")
        a = got["components"]["longmemeval-s"]
        self.assertEqual((a["rows"], a["clusters"]), (12, 3))
        self.assertEqual((a["bootstrap"]["value"], a["bootstrap"]["ci95"]), (0.75, [0.75, 0.75]))
        self.assertEqual(a["verdict"], rules.SUPPORTED)
        self.assertEqual(a["mixed_model"]["share"], 0.75)
        self.assertAlmostEqual(a["without_count_family"]["bootstrap"]["value"], 2 / 3)
        self.assertEqual(a["without_count_family"]["answer_stale_events"], 9)
        b = got["components"]["locomo"]
        self.assertAlmostEqual(b["bootstrap"]["value"], 1 / 3)
        self.assertEqual(b["verdict"], rules.NOT_ABOVE)
        self.assertNotIn("mixed_model", b)
        self.assertEqual(got["verdict"], rules.COUNTS_AGAINST)

    def test_cli_writes_result_and_table(self) -> None:
        gold, extracted = self.h2_runs()
        out = self.root / "out"
        with mock.patch("sys.stdout"):
            self.assertEqual(cli.main(["--scope", "development", "--out", str(out),
                                       "--h2a-gold", str(gold),
                                       "--h2-extracted", str(extracted)]), 0)
        result = json.loads((out / "result.json").read_text("utf-8"))
        self.assertEqual(result["scope"], "development")
        self.assertEqual(len(result["code_sha"]), 40)
        self.assertEqual(result["constants"]["bootstrap"]["seed"], 20261129)
        self.assertEqual(result["constants"]["mixed_model"]["grid_points"], 121)
        self.assertEqual(result["software"], {"numpy": "2.5.5", "scipy": "1.18.1"})
        self.assertEqual(result["runs"]["h2-gold"]["run_id"], "gold")
        self.assertEqual([r["analysis"] for r in result["table"]],
                         ["H2a, gold graphs", "H2a, extracted graphs", "H2b, against used_claims",
                          "H2b, against used_claims_patterns"])
        table = (out / "table.md").read_text("utf-8")
        self.assertIn("| H2a, gold graphs | 8; 2 | -0.5000 [-0.5000, -0.5000] |", table)
        self.assertIn("not available: all differences identical", table)
        with self.assertRaises(SystemExit):
            cli.main(["--scope", "development", "--out", str(out)])


if __name__ == "__main__":
    unittest.main()
