"""Known contrasts for fixed-record transfer to new paired futures."""
from collections import Counter, defaultdict
from unittest import TestCase

from tools.check_write_fresh import fixed, group, losses


class FreshEvaluation(TestCase):
    def test_fixed_input_stays_constant_across_paths(self):
        q = fixed((70, 10, 60, 70))
        self.assertEqual(q,dict(FM=20,FR=-120,F=-50,D=0,zero=0))
        scores = losses(q["D"],q["F"],[-150,50],200)
        self.assertEqual(scores["original"],100)
        self.assertEqual(scores["fresh"],200)
        self.assertEqual(scores["mean"],0)
        self.assertEqual(scores["opposite"],1)
        self.assertEqual(scores["eligible"],2)

    def test_thresholds_and_noneligible_predictions(self):
        a = losses(0,0,[0,1,-1,2,-2,10,-10],200)
        self.assertEqual(a["material"],4)
        self.assertEqual(a["miss"],4)
        self.assertEqual(a["eligible"],0)
        self.assertEqual(a["opposite"],0)
        self.assertEqual(a["large"],2)
        with self.assertRaises(ValueError):
            losses(0,0,[0,201],200)

    def test_resampling_uses_the_whole_balanced_training_seed(self):
        values = defaultdict(Counter)
        # At seed 1 the observed D is always zero. At seed 2 the locked
        # M contrast is zero yet the online difference is one on both draws.
        for s,row,ds in ((1,(20,20,20,20),[0,0]), (2,(100,0,100,0),[200,200])):
            constants = fixed(row)
            for _ in range(9):
                for key,x in constants.items():
                    values[s,key].update(losses(constants["D"],x,ds,200),positions=1)
        draws = [bytes([0,0]),bytes([1,1])]
        table = group(values,draws,[1,2],2,200,lambda:None)
        self.assertEqual(table["positions"],18)
        self.assertEqual(table["trials"],36)
        m = table["comparisons"]["FM"]
        self.assertEqual(m["fresh"],dict(mean=.5,ci95=[.025,.975]))
        self.assertEqual(m["minus_zero"]["fresh"]["mean"],0)
        self.assertEqual(m["minus_D"]["fresh"]["mean"],.5)
        self.assertEqual(m["counts"]["miss"],18)
        values[1,"F"]["positions"] -= 1
        with self.assertRaises(ValueError):
            group(values,draws,[1,2],2,200,lambda:None)
