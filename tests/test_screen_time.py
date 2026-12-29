"""Check time-to-seat scenarios by exhaustive finite-population enumeration."""
from fractions import Fraction
from itertools import combinations, product
from unittest import TestCase

from tools.check_screen_time import Reserve, continued, needed, sensitivity, uniform_extension


class ExtraSeats(TestCase):
    def test_exact_expected_yield_of_two_stage_sampling(self):
        labels = (0, 1, 1, 0, 1, 0, 0)
        first_draws = list(product(combinations(range(3), 1), combinations(range(3, 7), 2)))
        starting = Fraction(2, 3) + Fraction(1, 2)
        for extra in range(5):
            actual = []
            for left, right in first_draws:
                initial = left+right
                rest = set(range(7))-set(initial)
                for extended in combinations(rest, extra):
                    actual.append(sum(labels[i] for i in initial+extended))
            self.assertEqual(uniform_extension(starting, 3, 4, extra), Fraction(sum(actual), len(actual)))
        self.assertEqual(needed(starting, 3, 4, 2), 2)
        self.assertEqual(needed(starting, 3, 4, 3), 4)
        self.assertEqual(needed(starting, 3, 4, 1), 0)

    def test_break_even_exact_integer_prices_and_saturation(self):
        rows = [Reserve((0, 1, 0), 1, 1), Reserve((1, 0), 1, 1)]
        clocks = dict(uniform_seconds=.2, menus=.01, weighted=.09, flagged=.02, all_queues=.7)
        result = sensitivity(rows, clocks)
        active = result["scenarios"]
        self.assertEqual(result["uniform_extra_to_match"], 3)
        self.assertEqual(active["weighted"]["extra_slots"], 1)
        self.assertEqual(active["weighted"]["exact"], "11/9")
        self.assertAlmostEqual(active["weighted"]["break_even_ms"], 100/3)
        self.assertEqual(active["all_queues"]["extra_slots"], 3)
        self.assertEqual(active["all_queues"]["expected_hits"], 2)
        self.assertEqual(active["weighted_flag"]["extra_slots"], 0)
        self.assertEqual(active["weighted_flag"]["hits"], 1)

    def test_extending_only_label_blind_order(self):
        rows = [Reserve((0, 0, 1), 1, 0), Reserve((), 0, 0), Reserve((1, 1, 0, 0), 2, 2),
                Reserve((1, 1), 1, 1)]
        self.assertEqual(list(continued(rows)), [0, 0, 1, 1, 0])
        clocks = dict(uniform_seconds=.04, menus=0., weighted=.04, flagged=.01, all_queues=.5)
        result = sensitivity(rows, clocks)["scenarios"]["weighted_flag"]
        self.assertEqual((result["extra_slots"], result["hits"]), (3, 4))
        clocks.update(weighted=.001)
        self.assertEqual(sensitivity(rows, clocks)["scenarios"]["weighted_flag"]["extra_slots"], 0)

    def test_zero_denominator_and_empty_pool_rules(self):
        self.assertEqual(uniform_extension(Fraction(1), 1, 0, 0), 1)
        self.assertIsNone(needed(Fraction(), 0, 9, 0))
        self.assertEqual(sensitivity([Reserve((), 0, 0)], {})["scenarios"], {})
        with self.assertRaises(ValueError):
            Reserve((1, 1, 1), 1, 0)
        with self.assertRaises(ValueError):
            uniform_extension(Fraction(), 1, 2, 3)
