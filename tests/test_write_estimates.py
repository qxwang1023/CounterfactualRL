"""Integer audit controls using exactly representable samples and threshold cases."""
from fractions import Fraction
from random import Random
from unittest import TestCase

from tools.check_write_estimates import linear, score
from tools.write_runtime import plan


class EstimateControls(TestCase):
    def test_integer_geometry(self):
        rng = Random(23)
        p = plan()
        for _ in range(101):
            x = [rng.randrange(601) for _ in range(4)]
            y = score(x, x, 600, p)
            a, b, c, d = [Fraction(v, 600) for v in x]
            direct = a-d
            fixed = ((a-c)+(b-d))/2
            self.assertEqual(Fraction(y["D"], 1200), direct)
            self.assertEqual(Fraction(y["F"], 1200), fixed)
            self.assertEqual(Fraction(y["E"], 1200), direct-fixed)
            self.assertEqual(Fraction(y["abs_E"], 1200), abs(direct-fixed))
            self.assertEqual(y["opposite_now"], 0)

    def test_one_five_and_tiny_edges(self):
        p = plan()
        x = score([6, 0, 18, 0], [0, 0, 6, 6], 600, p)
        self.assertEqual(x["eligible"], 1)
        self.assertEqual(x["opposite"], 1)
        self.assertEqual(x["opposite_now"], 1)
        small = score([1, 0, 0, 0], [0]*4, 10**13, p)
        self.assertEqual(small["math_zero_D"], 0)
        self.assertEqual(small["zero_D"], 1)
        self.assertEqual(score([60, 0, 0, 0], [0]*4, 600, p)["large"], 1)
        self.assertEqual(linear([2, 6, 1], ".025"), Fraction(21, 20))
