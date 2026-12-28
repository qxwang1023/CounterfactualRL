"""Independent small samples for the post-registration screening intervals."""
from fractions import Fraction
from itertools import product
import unittest

from tools.replication_screening import coverage, empirical, evaluate, ratio_bounds


def enumerate_samples(pairs):
    valid = []
    n = len(pairs)
    for draw in product(pairs, repeat=n):
        hits = sum(a for a,_ in draw)
        eligible = sum(b for _,b in draw)
        if eligible:
            valid.append(Fraction(hits, eligible))
    valid.sort()
    return [str(valid[(q*len(valid)-1)//40]) for q in (1,39)], 1-len(valid)/n**n


class Screening(unittest.TestCase):
    def test_direct_enumeration_and_empty_condition(self):
        self.assertIsNone(empirical([(0,0)]*4, lambda: None))
        for pairs in ([(0,0),(1,1),(0,1)], [(0,0),(2,4),(3,5),(0,0)],
                      [(0,0),(2,3),(1,3),(2,4),(1,1)], [(0,0),(0,0),(1,3),(1,3)],
                      [(0,0),(1,7),(1,7),(2,6),(2,6)]):
            expected, omitted = enumerate_samples(pairs)
            row = empirical(pairs, lambda: None)
            self.assertEqual(row["quantiles"], expected)
            self.assertAlmostEqual(row["empty_probability"], omitted)
            self.assertEqual(row["remaining"], 0.)

    def test_quantile_brackets_include_equalities_and_omissions(self):
        middle = Fraction(1,2)
        self.assertEqual(ratio_bounds({middle: 39},40),[(0, middle),(middle, middle)])
        self.assertEqual(ratio_bounds({middle: 97},100),[(0, middle),(middle, 1)])
        self.assertEqual(ratio_bounds({middle: 98},100),[(middle, middle)]*2)
        # Six of 26 defined draws have denominator one. Three are exactly
        # zero and three exactly one, already enough to fix both tails.
        pairs = [(0,0),(1,1),(0,1)]
        certified = empirical(pairs,lambda: None,limit=1)
        self.assertEqual(certified["quantiles"],enumerate_samples(pairs)[0])
        self.assertEqual(certified["remaining"],20/26)
        # With both active seeds at 1/2, the same unresolved mass can move
        # both quantiles. Only a complete or tighter count can certify them.
        middle_only = [(0,0),(1,2),(1,2)]
        with self.assertRaisesRegex(ValueError,"undetermined"):
            empirical(middle_only,lambda: None,limit=2)
        self.assertEqual(empirical(middle_only,lambda: None)["quantiles"],["1/2"]*2)

    def test_condition_on_the_total_not_on_a_typical_seed(self):
        report = coverage([(1,1),(0,4),(0,0)], lambda: None)
        self.assertEqual(report["rate"],.2)
        self.assertEqual(report["contributing_seeds"],2)
        self.assertEqual(report["largest_cluster"],4)
        self.assertEqual(report["leave_one"],[0.,1.])
        self.assertEqual(coverage([(1,1),(0,0)],lambda: None)["leave_defined"],1)
        self.assertIsNone(coverage([(0,0)]*2,lambda: None)["rate"])

    def test_thresholds_are_inclusive_for_both_signs(self):
        for values in ([5,0,5,0],[0,5,0,5]):
            row = evaluate(values,100)
            self.assertTrue(all(row[k] for k in ("online","large","missed","large_missed","blind","tail")))
            self.assertFalse(row["both"] or row["opposite"])
        fixed = evaluate([1,0,3,0],100)  # D = 1%, F = -1%.
        self.assertTrue(fixed["opposite"] and fixed["both"])
        self.assertFalse(fixed["missed"] or fixed["large"])
        self.assertTrue(evaluate([5*10**10,0,5*10**10+1,0],10**12)["blind"])
        self.assertFalse(evaluate([5*10**10,0,5*10**10+2,0],10**12)["blind"])


if __name__ == "__main__":
    unittest.main()
