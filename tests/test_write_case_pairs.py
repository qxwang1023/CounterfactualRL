"""Paired future IDs must stay aligned when the two couplings share one column."""
from math import sqrt
from statistics import stdev
from unittest import TestCase

from tools.check_write_case_pairs import differences, paired, report


class CasePairUncertainty(TestCase):
    def test_covariance_keeps_common_variation(self):
        x,y = [-2,1,0,8], [1,2,4,6]
        result = paired(x,y,10)
        self.assertEqual(result["delta"]["mean"],.15)
        expected = stdev(b-a for a,b in zip(x,y))/sqrt(len(x))/10
        self.assertAlmostEqual(result["delta"]["se"],expected,places=14)
        self.assertGreater(result["covariance_means"],0)
        self.assertGreater(paired(x,x,1)["primary"]["se"],0)
        self.assertEqual(paired(x,x,1)["delta"]["se"],0)
        self.assertEqual(paired(x,[-v for v in x],1)["delta"]["se"],
                         2*paired(x,x,1)["primary"]["se"])

    def test_separate_inherited_and_new_numbers(self):
        first = [[50,50,50,75,50,25]]*2
        second = [[50,50,50,100,50,100]]*2
        third = [[50,50,50,49,50,51]]*2
        pairs = differences(first+second+third,100,lambda:None)
        summary = report(pairs,200,2,lambda:None)
        self.assertTrue(summary["first"]["opposite_D_means"])
        self.assertFalse(summary["added"]["opposite_D_means"])
        self.assertEqual(summary["first"]["D"]["delta"]["mean"],.5)
        self.assertEqual(summary["blocks"],dict(size=2,n=2,opposite=1,starts=[5]))
        self.assertEqual(summary["all"]["D"]["equal"],2)

    def test_unpaired_inputs_or_missing_blocks_rejected(self):
        with self.assertRaises(ValueError):
            paired([1,2],[1],1)
        with self.assertRaises(ValueError):
            report({"D":([1,2,3],[1,2,3])},100,2,lambda:None)
        with self.assertRaises(ValueError):
            differences([[100,0,0,0,0,101]],100,lambda:None)
