"""Independent shared-ticket integration versus literal anonymous permutations."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from itertools import permutations, product
from math import factorial
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tests.quota_witness import publish_toy
from tools import check_quota_tickets as law


def winners(draw, goals, rank):
    return draw.hit + sum(i in goals for group, seats in draw.partial
                          for i in sorted(group, key=rank.get)[:seats])


def brute(control, refined, goals, n):
    counts = Counter()
    for order in permutations(range(n)):
        rank = {x: j for j, x in enumerate(order)}
        counts[winners(refined, goals, rank)-winners(control, goals, rank)] += 1
    return {v: F(k, factorial(n)) for v, k in counts.items()}


def draw(hit, *parts):
    return law.Draw(hit, tuple((frozenset(seq), k) for seq, k in parts))


class TestConditionalAudit(unittest.TestCase):
    def test_common_three_ticket_example(self):
        original = draw(0, (range(3), 2))
        new = draw(0, (range(2), 1))
        mass = law.paired(original, new, {0})
        self.assertEqual(mass, {-1: F(1, 6), 0: F(5, 6)})
        self.assertEqual(mass, brute(original, new, {0}, 3))
        self.assertNotIn(1, mass)

    def test_identity_enumeration_with_shared_and_unshared_groups(self):
        for k, l, targets in product((1, 2, 3), (1, 2), ({0, 3, 5}, {1, 2}, {4, 6}, set())):
            control = draw(0, (range(5), k))
            new = draw(0, ((0, 1, 2), l), ((3, 4), 1), ((5, 6), 1))
            exact = brute(control, new, targets, 7)
            self.assertEqual(law.paired(control, new, targets), exact)

    def test_every_group_tied_full_or_empty(self):
        cases = [draw(0), draw(1), draw(0, ((0, 1, 2), 1))]
        for a in cases:
            for b in cases:
                for targets in (set(), {0}, {1, 2}, {0, 1, 2}):
                    self.assertEqual(law.paired(a, b, targets), brute(a, b, targets, 3))

    def test_bad_intersections_or_unregistered_large_enumerations(self):
        with self.assertRaisesRegex(ValueError, "overlapping"):
            law.paired(draw(0, ((0, 1, 2), 2)), draw(0, ((1, 3), 1)), {0, 3})
        with self.assertRaisesRegex(ValueError, "primary rate"):
            law.paired(draw(0, (range(5), 4)), draw(1), {0, 3})
        with self.assertRaisesRegex(ValueError, "urn"):
            law.proportions(4, 5, 1)

    def test_exact_rational_product_and_tails(self):
        laws = [{0: F(2, 3), 1: F(1, 3)}, {-1: F(1)}, {0: F(1, 2), 1: F(1, 2)}]
        exact = law.product(laws, lambda: None)
        self.assertEqual(exact, {-1: F(1, 3), 0: F(1, 2), 1: F(1, 6)})
        self.assertEqual(law.cdf_pick(exact, F(1, 3)), -1)
        self.assertEqual(law.cdf_pick(exact, F(1, 3)+F(1, 10**45)), 0)
        summary = law.mass_summary(laws, 0, lambda: None)
        self.assertEqual(summary["mean"], "-1/6")
        self.assertEqual(summary["variance"], "17/36")
        self.assertEqual(summary["sign_hex"], {"negative": ["1", "3"], "positive": ["1", "6"],
                                               "zero": ["1", "2"]})

    def test_independently_read_all_published_toy_tables(self):
        with TemporaryDirectory() as tmp:
            trial = publish_toy(Path(tmp).resolve())
        signature = law.verify(trial)
        self.assertEqual(signature, trial.report["ties"]["5"]["shared_primary"]["distribution"])
        trial.report["ties"]["5"]["shared_primary"]["sign_hex"]["zero"] = ["1", "1"]
        with self.assertRaisesRegex(ValueError, "common ticket mass"):
            law.verify(trial)


if __name__ == "__main__":
    unittest.main()
