"""Arithmetic and failure boundaries of the two reversal readings."""
from dataclasses import replace
from fractions import Fraction
from unittest import TestCase

from tools import check_screen_pairs as tally
from tools import screen_read as reader


def pair():
    q = reader.Queue(7, "reverse", 128, tuple(range(20)), (0,)*72, ((),)*72,
                     {}, {"weighted": tuple(range(20))}, ())
    first = (3,)*4+(None,)*68
    def results(effects):
        numbers = [v*reader.denominator(i)//100 for i, v in enumerate(effects)]
        y = frozenset(i for i, x in enumerate(effects) if abs(x) >= 5)
        return reader.Observed(q, tuple(numbers+[0]*(72-len(numbers))), y, first)
    a, b = results([5, -8, 3, 0]), results([4, 8, -5, 0])
    changes = [[i, b.delta[i], 4, 5, i+1, 2] for i in range(4)]
    return a, b, changes


class ReversalCounts(TestCase):
    def test_same_factual_value_necessary_for_all_arms(self):
        self.assertEqual(tally.common_column(100, [-25, 0, 75]), (75, 75))
        self.assertEqual(tally.common_column(100, [-99, -55]), (0, 1))
        for bad in ([51, -50], [101], [False], [0.5]):
            with self.assertRaises(ValueError):
                tally.common_column(100, bad)

    def test_shared_positive_opposite_sign_and_one_lost_hit(self):
        report = tally.report(*tally.comparison(*pair()))
        self.assertEqual(report["counts"]["different"], 3)
        self.assertEqual(report["counts"]["changed_paths"], 4)
        self.assertEqual(report["counts"]["same_targets"], 1)
        self.assertEqual(report["counts"]["reversed_sign"], 2)
        self.assertEqual(report["counts"]["losses"], 1)
        self.assertEqual(report["counts"]["gains"], 1)
        self.assertEqual(report["reverse"]["hits"], 2)
        self.assertEqual(report["greedy_only"]["hits"], 1)
        self.assertEqual(report["greedy_only"]["exact_uniform"], "1/5")
        self.assertEqual(report["greedy_only"]["additional_per100"], 40)
        self.assertEqual(report["largest_in_pool"]["slot"], 1)
        self.assertEqual(report["largest_in_pool"]["difference_pp"], 16.)

    def test_first_split_or_selection_change_invalidates_comparison(self):
        a, b, changed = pair()
        with self.assertRaisesRegex(ValueError, "unexplained"):
            tally.comparison(a, b, changed[1:])
        with self.assertRaisesRegex(ValueError, "first split"):
            tally.comparison(a, replace(b, first=(None,)*72), changed)
        with self.assertRaisesRegex(ValueError, "decision"):
            tally.comparison(a, replace(b, queue=replace(b.queue, number=5)), changed)

    def test_zero_slots_and_no_targets(self):
        a, _, _ = pair()
        small = replace(a, queue=replace(a.queue, pool=(1, 2), orders={"weighted": (1, 2)}),
                        positive=frozenset(), delta=(0,)*72)
        totals, ref, cases = tally.comparison(small, small, [])
        self.assertEqual(ref["reverse"], Fraction(0))
        result = tally.report(totals, ref, cases)
        self.assertIsNone(result["largest_in_pool"])
        self.assertIsNone(result["greedy_only"]["coverage"])
        self.assertIsNone(result["reverse"]["additional_per100"])
