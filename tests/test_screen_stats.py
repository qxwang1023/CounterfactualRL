"""Small finite-population examples for the prospective audit endpoint."""
from fractions import Fraction
from itertools import combinations
from random import Random
from unittest import TestCase

from lab.screen_stats import (Block, bootstrap, cutoff, decision, eligible, expect, interval,
                              large_effect, matched, summarize)


class AuditRatios(TestCase):
    def test_thresholds_use_signed_exact_margins(self):
        for exponent in (16, 20, 25):
            den = 600**exponent
            for sign in (1, -1):
                self.assertFalse(eligible(sign*den//100, den))
                self.assertTrue(eligible(sign*(den//100-1), den))
                self.assertTrue(large_effect(sign*den//20, den))
                self.assertFalse(large_effect(sign*(den//20-1), den))
                self.assertTrue(eligible(0, den))
        for n, d in ((0., 1), (False, 2), (0, 0), (2, 1)):
            with self.assertRaises(ValueError):
                eligible(n, d)

    def test_tie_expectation_counts_only_the_boundary(self):
        order = list("abcdef")
        scores = dict(zip(order, (6, 4, 4, 4, 4, 1)))
        targets = set("abcf")
        self.assertEqual(cutoff(order, scores, 2, targets),
                         dict(higher=1, fixed=1, tied=4, targets=2, drawn=1, expected=Fraction(3, 2)))
        for k in range(7):
            seen = [len(targets.intersection((["a"]+list(t)+["f"])[:k])) for t in
                    combinations("bcde", min(4, max(0, k-1)))]
            self.assertEqual(cutoff(order, scores, k, targets)["expected"], Fraction(sum(seen), len(seen)))
        for invalid in (("a", "a"), ("z",)):
            with self.assertRaises(ValueError):
                matched(scores, invalid, targets)
            with self.assertRaises(ValueError):
                cutoff(order, scores, 2, invalid)

    def test_best_cheap_is_selected_after_pooling_in_each_bootstrap_draw(self):
        rows = [Block(10, 2, 2, 1, {"x": 2, "y": 0}), Block(10, 2, 2, 1, {"x": 0, "y": 2})]
        self.assertEqual(summarize(rows, cheap=["x", "y"])["controls"]["best_cheap"]["hits"], 2)
        bounds = bootstrap(rows, cheap=["x", "y"], draws=400)["additional_per100"]["best_cheap"]
        self.assertEqual((bounds["low"], bounds["high"]), (-50., 0.))
        with self.assertRaises(ValueError):
            summarize(rows, cheap=["uniform"])

    def test_uniform_matches_exhaustive_subsets(self):
        for n in range(9):
            for k in range(n+1):
                subsets = list(combinations(range(n), k))
                for t in range(n+1):
                    found = sum(sum(i < t for i in subset) for subset in subsets)
                    self.assertEqual(expect(k, t, n), Fraction(found, len(subsets)))

    def test_allocation_conditioned_on_exact_slot_counts(self):
        groups = dict(enumerate("aaabbbb"))
        self.assertEqual(matched(groups, [0, 3, 4], [1, 2, 3]), Fraction(2, 3)+Fraction(2, 4))
        self.assertEqual(matched({}, [], []), 0)

    def test_no_mean_of_block_percentages(self):
        rows = [Block(2, 1, 1, 0), Block(10, 2, 4, 2)]
        point = summarize(rows)
        self.assertEqual(point["coverage_percent"], 200/3)
        self.assertEqual(point["yield_per100"], 40.)
        self.assertEqual(point["controls"]["uniform"]["expected_or_observed"], "13/10")
        self.assertEqual(point["controls"]["uniform"]["additional_per100"], 14.)
        self.assertNotEqual(point["yield_per100"], (0 + 50)/2)

    def test_paired_recomputation_independent_small_sample(self):
        rows = [Block(2, 1, 1, 0, {"flag": 1}), Block(10, 2, 4, 2, {"flag": 0})]
        rng = Random(777)
        counts = [rng.randrange(2)+rng.randrange(2) for _ in range(400)]
        draws = bootstrap(rows, seed=777, draws=400)
        # Zero, one or two copies of the second block.
        delta = [[-50., 14., 30.][i] for i in counts]
        paired = [[-100., 20., 50.][i] for i in counts]
        self.assertEqual(draws["additional_per100"]["uniform"], interval(delta, 400))
        self.assertEqual(draws["additional_per100"]["flag"], interval(paired, 400))
        self.assertEqual(decision(summarize(rows), draws, verified=True), "inconclusive")
        self.assertEqual(decision(summarize(rows), draws, verified=False), "unverified")

    def test_empty_pool_zero_budget_and_no_targets(self):
        for row, status in ((Block(0, 0, 0, 0), "no_audits"), (Block(9, 3, 0, 0), "no_audits"),
                            (Block(20, 0, 2, 0), "no_targets")):
            summary = summarize([row])
            samples = bootstrap([row], draws=10)
            self.assertEqual(decision(summary, samples, verified=True), status)
            if not row.slots:
                self.assertIsNone(summary["yield_per100"])
                self.assertIsNone(samples["additional_per100"]["uniform"]["low"])
            if not row.targets:
                self.assertIsNone(summary["coverage_percent"])
                self.assertEqual(samples["coverage_percent"]["undefined"], 10)
        reps = bootstrap([Block(0, 0, 0, 0), Block(10, 2, 1, 1)], seed=37, draws=200)
        self.assertTrue(0 < reps["coverage_percent"]["valid"] < 200)
        self.assertEqual(reps["additional_per100"]["uniform"]["low"], 80.)

    def test_touching_zero_never_supports_the_claim(self):
        for hits, verdict in [(0, "lower"), (1, "inconclusive"), (2, "higher")]:
            rows = [Block(4, 2, 2, hits)]
            self.assertEqual(decision(summarize(rows), bootstrap(rows, draws=11), verified=True),
                             verdict)
        estimate = interval([0., 1., 2.], 3)
        self.assertAlmostEqual(estimate["low"], .05)
        self.assertAlmostEqual(estimate["high"], 1.95)

    def test_impossible_discoveries_rejected(self):
        for values in [(2, 1, 3, 0), (2, 3, 1, 1), (2, 2, 1, 0), (8, 1, 3, True)]:
            with self.assertRaises(ValueError):
                Block(*values)
        with self.assertRaises(ValueError):
            Block(2, 1, 1, 1, {"flag": 1.0})
