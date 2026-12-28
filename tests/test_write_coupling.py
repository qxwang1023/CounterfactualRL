from itertools import permutations
from unittest import TestCase

from tools.write_coupling import all_pairs, compare, paired_summary, reordering


class CouplingTests(TestCase):
    def test_extrema_by_brute_force_including_ties(self):
        for x, y in [([3, 9, 3], [2, 0, 6]), ([6, 3, 1, 0, 6], [8, 1, 0, 7, 3]),
                     ([0, 0, 0], [0, 0, 0])]:
            signed, original, low, high, product = reordering(x, y)
            scores = []
            for order in permutations(y):
                gaps = [a-b for a, b in zip(x, order)]
                self.assertEqual(sum(gaps), signed)
                scores.append(sum(map(abs, gaps)))
            self.assertEqual((low, high), (min(scores), max(scores)))
            self.assertEqual(scores[0], original)
            self.assertEqual(product, sum(abs(a-b) for a in x for b in y))
        self.assertEqual(all_pairs([1], [1, 1, 4]), 3)

    def test_two_future_cancellation(self):
        shared = [(100, 0, 100, 0), (0, 100, 0, 100)]
        table = paired_summary(shared, 100)
        self.assertEqual(table["abs_E"], 1.)
        self.assertEqual(table["abs_mean_E"], 0.)
        self.assertEqual(table["conditional_se"], 1.)
        self.assertEqual(table["lower"], 0.)
        self.assertEqual(table["upper"], 1.)
        self.assertEqual(table["independent"], .5)
        self.assertEqual(table["large"], 1.)
        self.assertEqual(table["positive_D"], .5)
        self.assertEqual(table["negative_D"], .5)

    def test_alternate_coupling_shares_the_entire_m_column(self):
        first = [(100, 0, 100, 0), (0, 100, 0, 100)]
        other = [(100, 100, 100, 100), (0, 0, 0, 0)]
        self.assertEqual(compare(first, other, 100),
                         dict(changed_E=1., opposite_D=0., mean_abs_delta_E=1.))
        with self.assertRaisesRegex(ValueError, "factual column"):
            compare(first, other[::-1], 100)
