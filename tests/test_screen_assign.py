"""Conditional behavior reassignment, zero support, and the original R simulator."""
from fractions import Fraction
from itertools import product
from unittest import TestCase

from tools import screen_assign as sample
from tools.screen_capture import boards
from tools.screen_visible import risk
from tools.write_runtime import Guard


class Rectangles(TestCase):
    def test_partition_is_exact_and_one_to_one(self):
        for width, epsilon in product((2, 3, 4), (.25, .5, 1.)):
            legal = tuple(range(width))
            for mask in range(1, 1 << width):
                best = tuple(i for i in legal if mask >> i & 1)
                def original(u, v):
                    menu = legal if u/8 < epsilon else best
                    return menu[int(v/8*len(menu))]
                for action in legal:
                    points = sample.rectangles(legal, best, action, epsilon, size=8)
                    expected = [(u, v) for u, v in product(range(8), repeat=2) if original(u, v) == action]
                    self.assertEqual([points.pair(i) for i in range(points.total)], expected)
                    with self.assertRaises(ValueError):
                        points.pair(points.total)

    def test_real_grid_draws_always_reproduce_observed_action(self):
        group = (0, 1, 2)
        eps = .28/(1+1500/2000)
        item = sample.rectangles(group, (0, 2), 1, eps)
        self.assertEqual(item.favorite_width, 0)
        inputs = [(item, group, (0, 2), 1, eps)]*128
        a = sample.draw("test-only", 15, inputs)
        self.assertTrue(all(u < eps and int(v*3) == 1 for u, v in a))
        self.assertEqual(a, sample.draw("test-only", 15, inputs))
        self.assertNotEqual(a, sample.draw("other", 15, inputs))

    def test_signed_histogram_and_wilson(self):
        rows = [[None, 0], [1, 5], [1, -5], [2, 6]]
        info = sample.describe(rows, 100, 0, "3/4")
        self.assertEqual((info["splits"], info["hits"], info["positive"], info["negative"]), (3, 3, 2, 1))
        self.assertEqual(info["largest_trial"], 3)
        self.assertEqual(info["mean_pp"], 1.5)
        self.assertEqual(info["distribution"], [[-5, 1], [0, 1], [5, 1], [6, 1]])
        self.assertEqual(sample.wilson(0, 32)[0], 0.)
        self.assertEqual(sample.wilson(32, 32)[1], 1.)
        with self.assertRaisesRegex(ValueError, "without a split"):
            sample.describe([[None, 5]], 100, 0, "3/4")
        with self.assertRaisesRegex(ValueError, "outside split"):
            sample.describe([[1, 0]], 100, 0, "0")

    def test_original_learner_and_exact_zero(self):
        guard = Guard()
        for seed in (7310003, 7310502):
            views = sample.experiment(boards()[1], "medium", seed, 4500, "historical-check", 0, 4, guard)
            self.assertEqual(len(views["outcomes"]), 4)
            value = Fraction(views["p"])
            if seed == 7310003:
                self.assertEqual(value, risk(4500, []))
                self.assertEqual(views["outcomes"], [[None, views["gap"]]]*4)
            else:
                self.assertGreater(value, 0)
                self.assertEqual(views["gap"], 0)
