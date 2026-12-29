"""Check that early menu decisions retain the fixed binary queues."""
from fractions import Fraction
import unittest

from tools import check_screen_math as math
from tools import check_screen_work as work


class Stops(unittest.TestCase):
    def test_equal_menus_do_not_end_a_scan(self):
        self.assertEqual(work.first_possible([], 1), (0, 128, 0))

    def test_history_zero_never_asks_for_a_menu(self):
        def poison():
            raise AssertionError("requested a menu")
            yield
        self.assertEqual(work.first_possible(poison(), 0), (0, 0, 0))

    def test_exploration_and_nested_rank_cells(self):
        def changes():
            yield [1, 2, 1, 2, 1]  # M could only explore to pick action 1.
            yield [4, 2, 3, 1, 0]  # All compatible exploit ranks still pick 0.
            yield [7, 2, 1, 3, 0]
            raise AssertionError("read past a decisive mask")
        c = Fraction(23, 155)
        self.assertEqual(work.first_possible(changes(), c), (c, 7, 3))

    def test_last_pair_has_a_cost_even_if_positive(self):
        self.assertEqual(work.first_possible([[128, 2, 1, 2, 0]], 3), (3, 128, 1))

    def test_finite_grid_all_masks(self):
        for width in range(2, 5):
            for left in range(1, 2**width):
                for right in range(1, 2**width):
                    if left == right:
                        continue
                    for action in range(width):
                        row = [[59, width, left, right, action]]
                        positive = math.probability(1500, row, False) > 0
                        self.assertEqual(work.first_possible(row, 1),
                                         (int(positive), 59 if positive else 128, 1), row)

    def test_ties_retain_the_registered_shuffle(self):
        order = work.stable_order([5, 1, 4, 2], {1: 0, 2: 1, 4: 0, 5: 1})
        self.assertEqual(order, [5, 2, 1, 4])

    def test_counts_include_an_ineligible_row_and_zero_weight_strata(self):
        data = dict(gaps={"128": [[0, math.DEN[0]//100]]},
                    choices=[[0, [[7, 2, 1, 2, 0]]], [1, [[3, 2, 1, 2, 0]]]])
        q = math.reconstruct(8, data)
        item = dict(inputs=data, queues={"128": q.commitment},
                    selected={k: v[:7] for k, v in q.orders.items()})
        x = work.block(8, item)
        self.assertEqual((x["rows"], x["eligible"]), (72, 71))
        self.assertEqual(x["weighted_flag_comparisons"], 70*128 + 7 + 3)
        self.assertEqual(x["history_flag_comparisons"], 23*128 + 7)
        self.assertEqual(x["history_flag_skipped"], 48)
        self.assertEqual(x["history_flag_stopped"], 1)
        item["selected"]["weighted_flag"].reverse()
        with self.assertRaisesRegex(ValueError, "order"):
            work.block(8, item)
