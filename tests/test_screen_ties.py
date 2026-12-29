"""Small complete enumeration of the common-shuffle law, with no training data."""
from collections import Counter
from fractions import Fraction
from itertools import permutations, product
from math import factorial
from types import SimpleNamespace
import unittest

from tools import check_screen_ties as paired
from tools.screen_read import Queue


def enumerate_differences(s, t, k, h, y):
    counts = Counter()
    for order in permutations(sorted(s | t)):
        a = [i for i in order if i in s][:k]
        b = [i for i in order if i in t][:h]
        counts[len(y.intersection(a))-len(y.intersection(b))] += 1
    return {d: Fraction(n, factorial(len(s | t))) for d, n in counts.items()}


class CommonShuffleTests(unittest.TestCase):
    def test_every_small_overlap_shape_and_quota(self):
        # All sizes up to five positions. Rotate the target labels with the quotas.
        for x, y, z in product(range(6), repeat=3):
            n = x+y+z
            if n > 5:
                continue
            s = set(range(x+z))
            t = set(range(x, n))
            for a, b in product(range(len(s)+1), range(len(t)+1)):
                positive = {i for i in range(n) if (i+2*a+b) % 3}
                with self.subTest(x=x, y=y, z=z, a=a, b=b):
                    self.assertEqual(paired.block_law(s, t, a, b, positive),
                                     enumerate_differences(s, t, a, b, positive))

    def test_all_labelings_for_two_overlapping_groups(self):
        s, t = {0, 1, 2, 3}, {2, 3, 4, 5}
        for mask in range(64):
            targets = {i for i in range(6) if mask >> i & 1}
            for a, b in ((2, 2), (3, 1), (1, 3)):
                self.assertEqual(paired.block_law(s, t, a, b, targets),
                                 enumerate_differences(s, t, a, b, targets))

    def test_identical_groups_cannot_win_at_equal_quota(self):
        pool = set(range(72))
        # Two independent shuffles would produce a spurious non-degenerate law.
        self.assertEqual(paired.block_law(pool, pool, 7, 7, {0, 1, 2}), {0: 1})
        self.assertEqual(paired.block_law(pool, pool, 8, 7, {0}), {0: Fraction(71, 72), 1: Fraction(1, 72)})
        with self.assertRaises(ValueError):
            paired.overlap_counts(2, 3, 0, 3, 2)

    def test_excluded_scores_and_fixed_hits(self):
        pool = tuple(range(20))
        first = {i: 2 if i == 2 else "1/2" if i < 5 else 0 for i in pool}
        second = {i: int(2 <= i < 7) for i in pool}
        scores = dict(weighted=first, weighted_flag=second)
        orders = dict(weighted=(2, 0, 1, 3, 4, *range(5, 20)),
                      weighted_flag=(2, 3, 4, 5, 6, 0, 1, *range(7, 20)))
        q = Queue(0, "128", 128, pool, (), (), scores, orders, ())
        one = SimpleNamespace(queue=q, positive=frozenset((0, 2, 5)))
        self.assertEqual(paired.boundary(q, "weighted", 10, one.positive), (1, {0, 1, 3, 4}, 1, 2))
        self.assertEqual(paired.boundary(q, "weighted", 0, one.positive), (0, set(), 0, 0))
        self.assertEqual(paired.boundary(q, "weighted", 100, one.positive), (3, set(), 0, 3))
        diff = 1+Fraction(1, 4)-Fraction(4, 5)
        result, _ = paired.paired([one, one], 10, "weighted_flag", 2*diff, lambda: None)
        self.assertEqual(result["shared_variable_boundaries"], 2)
        self.assertEqual(result["actual"], 2)
        self.assertEqual(result["exact_mean"], "9/10")
        with self.assertRaisesRegex(ValueError, "mean"):
            paired.paired([one], 10, "weighted_flag", 0, lambda: None)

    def test_bounds_allow_an_unknown_joint_distribution(self):
        rows = [dict(win=Fraction(4, 5), tie=Fraction(1, 10), loss=Fraction(1, 10)),
                dict(win=Fraction(3, 5), tie=Fraction(3, 10), loss=Fraction(1, 10))]
        self.assertEqual(paired.best_bounds(rows), dict(win=[.4, .6], tie=[.2, .4], loss=[.1, .2]))
        with self.assertRaisesRegex(ValueError, "unattainable"):
            paired.describe({0: 1}, 1, 0)
