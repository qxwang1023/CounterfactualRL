"""Small enumerations bound every prefix of the probability polynomial."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
from itertools import product
from math import comb
import unittest

from tools import replication_lattice as lattice


def guard():
    pass


class ConditionalBootstrap(unittest.TestCase):
    def test_all_ordered_draws_and_exact_bins(self):
        population = [0,1,1,3]
        empirical = Counter(sum(row) for row in product(population,repeat=4))
        values,error,steps = lattice.accumulate(population,12,guard)
        self.assertEqual([row["draws"] for row in steps],[2,4])
        for k,y in enumerate(values):
            self.assertEqual(y*4**4,lattice.SCALE*empirical[k])
        for q in lattice.QUANTILES:
            ranks = [k for k in sorted(empirical) if sum(v for j,v in empirical.items() if j<=k)>=q*4**4]
            self.assertEqual(lattice.inverse(values,error,q,12),(ranks[0],ranks[0]))

    def test_coefficients_have_separate_base_digits(self):
        unit = lattice.SCALE
        for poly in ([unit], [0,unit], [unit//3,unit-unit//3], [1,unit-2,1]):
            expected = [0]*(2*len(poly)-1)
            for i,v in enumerate(poly):
                for j,w in enumerate(poly):
                    expected[i+j] += v*w
            actual,error = lattice.square(poly,0,99,guard)
            self.assertEqual(actual,[v//unit for v in expected])
            self.assertLessEqual(unit-sum(actual),error)
        with self.assertRaisesRegex(ValueError,"mass"):
            lattice.square([unit,1],0,1,guard)

    def test_omitting_the_high_tail_does_not_change_lower_coefficients(self):
        short,err,_ = lattice.accumulate([0,2,3,5],6,guard)
        long,_,_ = lattice.accumulate([0,2,3,5],20,guard)
        self.assertEqual(short,long[:7])
        self.assertEqual(lattice.inverse(short,err,Fraction(39,40),20),(7,20))

    def test_bounded_roundoff_against_a_binomial_law(self):
        # 64 seeds induce fractional lower coefficients after repeated squares.
        n = 64
        values,error,_ = lattice.accumulate([0]*32+[1]*32,n,guard)
        self.assertLess(len(values),n+1)
        values += [0]*(n+1-len(values))
        represented = exact = 0
        for k,y in enumerate(values):
            exact += comb(n,k)
            represented += y
            self.assertLessEqual(represented*(2**n),exact*lattice.SCALE)
            self.assertGreaterEqual((represented+error)*(2**n),exact*lattice.SCALE)

    def test_dropping_zero_high_terms_preserves_all_rounded_coefficients(self):
        n = 128
        sample = [0]*122 + [2]*3 + [3]*2 + [11]
        compact,_,_ = lattice.accumulate(sample,11*n,guard)
        values = [sample.count(j)*(lattice.SCALE//n) for j in range(12)]
        error = 0
        for _ in range(7):
            values,error = lattice.square(values,error,n*11,guard)
        self.assertLess(len(compact),len(values))
        self.assertEqual(values,compact+[0]*(len(values)-len(compact)))

    def test_non_integral_seed_scores_are_bracketed(self):
        # Half the seeds take one of two nearby values. Every grid tick is small.
        lo,hi = Fraction(7,100000),Fraction(28,100000)
        result = lattice.envelope([lo]*256+[hi]*256,guard)
        for row,q in zip(result["quantiles"],lattice.QUANTILES,strict=True):
            mass = 0
            for count in range(513):
                mass += comb(512,count)
                if mass >= q*2**512:
                    break
            answer = (lo*(512-count)+hi*count)/512
            left,right = row["micro_pp"]
            self.assertLessEqual(left,answer*10**8)
            self.assertGreaterEqual(right,answer*10**8)

    def test_unsupported_n_or_unbounded_weights(self):
        for population in ([0]*3,[0,1,2,3],[-1]*4):
            with self.assertRaises(ValueError):
                lattice.accumulate(population,2,guard)


if __name__ == "__main__":
    unittest.main()
