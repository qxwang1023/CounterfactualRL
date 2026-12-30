"""Exact shared-ticket probabilities checked against complete small permutations."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from itertools import permutations, product
from math import comb, factorial
import unittest

from lab import quota_lottery as calc
from lab import quota_stats as stats
from tests.quota_examples import example_block, empty_block
from tools import quota_rank as rank


def enumerate_mass(n, treatment, control, targets):
    def hits(spec, ticket):
        taken = []
        for group in spec.ties:
            taken.extend([i for i in ticket if i in group.items][:group.seats])
        return spec.fixed+sum(i in targets for i in taken)
    counts = Counter(hits(treatment, ticket)-hits(control, ticket) for ticket in permutations(range(n)))
    return {value: F(c, factorial(n)) for value, c in counts.items()}


def zero_tier():
    """All 20 positions have historical score zero. Two flags share one scene."""
    original = empty_block(0, 20)
    p = [F(0)]*72
    p[3], p[12] = F(1, 10), F(9, 10)
    differences = list(original.online)
    differences[12] = stats.denominator(12)//20
    orders = dict(original.orders)
    h = list(range(20))
    h[3], h[12] = h[12], h[3]
    orders["history_p"] = orders["history_scene_p"] = h
    other = [j for j in range(20) if j not in (3, 12)]
    for name in ("quota_flag", "updated_flag", "smooth_flag", "weighted_flag", "within"):
        orders[name] = [3, 12, *other]
    for name in ("quota_p", "updated_p", "smooth_p", "weighted"):
        orders[name] = [12, 3, *other]
    return stats.Block(0, original.gap, differences, p, original.blind, original.scenes, orders)


class TestTieMechanisms(unittest.TestCase):
    def test_published_counterexample(self):
        a = calc.Selection(0, (calc.Tie([0, 1, 2], 2),))
        b = calc.Selection(0, (calc.Tie([0, 1], 1),))
        shared = calc.shared_difference(b, a, {0})
        self.assertEqual(shared, enumerate_mass(3, b, a, {0}))
        self.assertEqual(shared, {-1: F(1, 6), 0: F(5, 6)})
        independent = calc.plus({1: F(1, 2), 0: F(1, 2)}, {-1: F(2, 3), 0: F(1, 3)})
        self.assertNotIn(1, shared)
        self.assertEqual(independent[1], F(1, 6))
        self.assertEqual(sum(k*v for k, v in shared.items()), sum(k*v for k, v in independent.items()))

    def test_multiple_inner_groups_outside_group_and_remainder(self):
        # Two partial cells of the refined order lie inside the old tie.
        # One is disjoint. Position 4 belongs only to the control cutoff.
        new = calc.Selection(1, tuple(calc.Tie(pair, 1) for pair in [(0, 1), (2, 3), (5, 6)]))
        for k in (1, 2, 4):
            old = calc.Selection(0, (calc.Tie(range(5), k),))
            for cases in ({0, 2, 4, 6}, {0, 1, 4}, {1, 2, 5}):
                with self.subTest(k=k, cases=cases):
                    self.assertEqual(calc.shared_difference(new, old, cases),
                                     enumerate_mass(7, new, old, cases))

    def test_all_cuts_and_target_masks_in_same_group(self):
        for first, second in product(range(1, 5), repeat=2):
            a = calc.Selection(0, (calc.Tie(range(5), first),))
            b = calc.Selection(0, (calc.Tie(range(5), second),))
            for mask in range(32):
                targets = {i for i in range(5) if mask & (1 << i)}
                self.assertEqual(calc.shared_difference(b, a, targets),
                                 enumerate_mass(5, b, a, targets))

    def test_invalid_group_geometry_and_empty_boundary(self):
        a = calc.Selection(0, (calc.Tie([0, 1, 2], 1),))
        with self.assertRaisesRegex(ValueError, "nested"):
            calc.shared_difference(calc.Selection(0, (calc.Tie([0, 3], 1),)), a, {0})
        with self.assertRaisesRegex(ValueError, "overlap"):
            calc.shared_difference(calc.Selection(0, a.ties*2), a, {1})
        with self.assertRaises(ValueError):
            calc.Tie([0, 1], 2)
        self.assertEqual(calc.shared_difference(calc.Selection(3), calc.Selection(2), set()), {1: 1})

    def test_control_zero_tier_can_redistribute_precise_seats(self):
        b = zero_tier()
        rows = calc.report([b], rank.FLAG_WEIGHT)
        self.assertEqual(rows["rules"]["history_p"]["expected"], "0")
        self.assertEqual(rows["history_p_with_moving_counts"], "1/10")
        self.assertEqual(rows["rules"]["history_flag"]["expected"], "1/20")
        self.assertEqual(rows["rules"]["quota_flag"]["expected"], "1/2")
        self.assertEqual(rows["rules"]["quota_p"]["expected"], "1")
        self.assertEqual(rows["shared_primary"]["sign"]["positive"], 0.95)
        self.assertEqual(rows["shared_contrasts"]["ordering_at_old"], "1/20")

    def test_all_tie_masses_empty_pool_and_full_groups(self):
        for n in (0, 19, 20, 40, 72):
            summary = calc.report([empty_block(0, n)], rank.FLAG_WEIGHT)
            self.assertTrue(all(v["expected"] == "0" for v in summary["rules"].values()))
            self.assertEqual(summary["shared_primary"]["support"], [0, 0])
        complete = calc.cutoff([1, 3, 2], 2, {1: 3, 3: 3, 2: 2}, {3})
        self.assertEqual(complete, calc.Selection(1))

    def test_hand_decomposition_and_deterministic_shift(self):
        panel = calc.report([example_block()], rank.FLAG_WEIGHT)
        self.assertEqual(panel["paths_observed"], dict(allocation="0", ordering="1", difference="1",
                                                      interaction="2", total="1"))
        self.assertEqual(panel["paths_expected"], dict(allocation="1/2", ordering="1/2", difference="0",
                                                      interaction="1", total="1"))
        self.assertEqual(panel["shared_primary"]["central95"], [1, 1])
        self.assertEqual(panel["shared_primary"]["variance"], "0")
        self.assertNotIn("shared_primary", calc.report([example_block()], rank.FLAG_WEIGHT, rate=2))

    def test_portfolio_convolution_against_binomial(self):
        mass = calc.combine([{0: F(3, 5), 1: F(2, 5)}]*144 + [{-4: F(1)}])
        for n in range(145):
            self.assertEqual(mass[n-4], F(comb(144, n)*3**(144-n)*2**n, 5**144))
        summary = calc.mass_summary(mass, 55)
        self.assertEqual(F(summary["mean"]), 144*F(2, 5)-4)
        self.assertEqual(F(summary["variance"]), 144*F(6, 25))
        self.assertEqual(sum(F(int(x, 16), int(y, 16)) for x, y in summary["sign_hex"].values()), 1)
        with self.assertRaises(ValueError):
            calc.mass_summary(mass, -5)


if __name__ == "__main__":
    unittest.main()
