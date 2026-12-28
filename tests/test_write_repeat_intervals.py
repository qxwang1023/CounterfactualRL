"""Small independent or exhaustive fixtures for the repeated-continuation interval audit."""
from itertools import permutations, product
from random import Random
from unittest import TestCase

from tools.check_write_repeat_intervals import (cut_sums, divisors, endpoints, evaluate,
                                                 pair_moments, resamples)
from tools.write_coupling import compare
from tools.write_repeat_analysis import INTERVALS, analyze_paths, paired_difference


class RepeatIntervals(TestCase):
    def test_cuts_with_ties_and_signed_inputs(self):
        a = [0, 2, -30, 2, 7]
        b = [-4, -4, 3, 0, 2]
        costs = [sum(abs(x-y) for x,y in zip(a,p)) for p in permutations(b)]
        self.assertEqual(cut_sums(a,b), (min(costs), max(costs),
                                         sum(abs(x-y) for x,y in product(a,b))))
        self.assertEqual(cut_sums([7]*3,[7]*3), (0,0,0))
        with self.assertRaises(ValueError):
            cut_sums([0], [])

    def test_pair_moments_and_negative_products(self):
        a = [2,-2,1,-1]
        square, cross = pair_moments(a)
        self.assertEqual(square, sum((x-y)**2 for i,x in enumerate(a) for y in a[:i]))
        self.assertEqual(cross, 2*sum(x*y for i,x in enumerate(a) for y in a[:i]))
        self.assertLess(cross, 0)

    def test_rejects_inconsistent_columns_before_split(self):
        rows = [(5,5,9,9,5,9), (3,3,2,2,3,2)]
        self.assertEqual(evaluate(rows, [(None,6),(None,None)], 20, 4)["primary"]["abs_E"], 0)
        rows[1] = (3,3,2,2,3,1)
        with self.assertRaises(ValueError):
            evaluate(rows, [(None,6),(None,None)], 20, 4)

    def test_integer_groups_cover_every_interval(self):
        rng = Random(903)
        for den in (100, 600**25):
            count = 33
            rows = [[rng.randrange(den+1) for _ in range(6)] for _ in range(count)]
            rows[0] = [den, 0, den, 0, 0, den]
            units = divisors(count, 2*den)
            exact = evaluate(rows, [(2,1)]*count, 2*den, 16)
            a = [r[:4] for r in rows]
            b = [[r[0],r[4],r[2],r[5]] for r in rows]
            first = analyze_paths(a,[2]*count,den,16)
            second = analyze_paths(b,[1]*count,den,16)
            difference = paired_difference(first,second,compare(a,b,den))
            self.assertEqual(set(units["primary"]), set(INTERVALS))
            self.assertEqual(set(units["difference"]), set(difference))
            for key,saved in zip(("primary","reverse","difference"),(first,second,difference)):
                self.assertEqual(set(units[key]),set(exact[key]))
                for k,scale in units[key].items():
                    self.assertAlmostEqual(exact[key][k]/scale, saved[k], places=13)

    def test_rejection_and_rational_ranks(self):
        plan = dict(seed=42,draws=200,percentiles=[.025,.975])
        for n in (16,19,64):
            rng = Random(42)
            check = [bytes(rng.randrange(n) for _ in range(n)) for _ in range(200)]
            self.assertEqual(resamples(plan,n,lambda: None), check)
        self.assertEqual(endpoints([0,100], [bytes([0]),bytes([1])], 1, lambda: None), [2.5,97.5])
        self.assertEqual(endpoints([-15,15],[bytes([1,0])]*7,2,lambda:None), [0,0])
