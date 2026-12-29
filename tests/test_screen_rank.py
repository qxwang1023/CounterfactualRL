"""Independent finite-grid and schema tests for the isolated audit queue."""
from itertools import product
from unittest import TestCase

from tools import screen_rank as queue
from tools.check_write_match import N, edges
from tools.screen_visible import factor


class ChoiceCounts(TestCase):
    def test_binary64_cuts_against_monotone_search(self):
        for width in range(1, 5):
            self.assertEqual(queue.CUTS[width], edges(width))
            for index, cut in enumerate(queue.CUTS[width][1:-1], 1):
                self.assertEqual(int(cut/N*width), index)
                self.assertEqual(int((cut-1)/N*width), index-1)

    def test_all_greedy_subsets_and_both_couplings(self):
        for width in range(2, 5):
            bits = range(1, 1 << width)
            for left, right, action, reverse in product(bits, bits, range(width), (False, True)):
                args = width, left, right, action
                for n in (1501, 3128, 4628):
                    joint, marginal = factor(*args, n, reverse)
                    self.assertEqual(queue.count(n, *args, reverse), (joint, marginal))
                    self.assertEqual(queue.possible([[1, *args]], reverse), joint < marginal)
                    self.assertEqual(bool(queue.split(n-1, [[1, *args]], reverse)), joint < marginal)


class VisibleSchema(TestCase):
    def setUp(self):
        self.row = dict(map=1, step=4500, gap=0, choices=[[10, 3, 1, 2, 0]])

    def test_reject_hidden_columns_including_on_initial_records(self):
        queue.validate_row(self.row, 128)
        for field in ("seed", "random", "rng", "draws", "words", "first_action", "first_greedy",
                      "first_visit", "RR", "MR", "D", "E", "action_R", "end_q", "dense",
                      "decision", "results", "summary", "tag", "h", "debug"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                queue.validate_row({**self.row, field: None}, 128)

    def test_reject_invalid_masks_times_and_noncanonical_types(self):
        for failure in (dict(map=True), dict(step=1500.), dict(gap=False), dict(gap=1.0),
                        dict(gap=queue.DENOMINATORS[1]+1), dict(choices=()),
                        dict(choices=[[128, 2, 1, 2, 1, 12345]]),
                        dict(choices=[[1, 2, 1, 2, 0], [1, 2, 1, 2, 0]])):
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                queue.validate_row({**self.row, **failure}, 128)
        for row in ([0, 3, 1, 2, 0], [129, 3, 1, 2, 0], [1, 3, 1, 0, 2], [1, 2, 1, 4, 0],
                    [2, 2, 1, 1, 1], [3, 2, 1, 2, True], [2, 4, 1, 2, 4], [1, 2, 1, 2, -1]):
            with self.subTest(row=row), self.assertRaises(ValueError):
                queue.validate_row(dict(self.row, choices=[row]), 128)
