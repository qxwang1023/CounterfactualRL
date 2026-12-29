"""Test the one-pair explanation with a tiny finite law and one old 022 event."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product
import unittest

from tools import check_screen_witness as audit
from tools import screen_witness as variants
from tools.screen_capture import boards
from tools.screen_path import trace
from tools.write_runtime import Guard


def all_menus():
    for legal in ("AB", "BCA", "DCBA"):
        for mask in range(1, 1 << len(legal)):
            yield (tuple(legal), tuple(a for i, a in enumerate(legal) if mask >> i & 1))


class ConditionalMenuTests(unittest.TestCase):
    def test_all_unequal_menu_combinations_on_eight_ranks(self):
        for left, right, eps in product(all_menus(), all_menus(), (.25, .625, 1.)):
            counts = Counter()
            for u, v in product(range(8),repeat=2):
                def act(menus):
                    group = menus[int(u/8 >= eps)]
                    return group[int(v/8*len(group))]
                counts[act(left),act(right)] += 1
            for observed in left[0]:
                cells = variants.partition(left,right,observed,eps,size=8)
                self.assertEqual({v.action: v.count for v in cells},
                                 {b:n for (a,b), n in counts.items() if a==observed})
                for v in cells:
                    self.assertEqual(variants.choose(*left,eps,*v.pair,8),observed)
                    self.assertEqual(variants.choose(*right,eps,*v.pair,8),v.action)

    def test_exact_grid_using_independent_piecewise_constant_intervals(self):
        for left, right in product(all_menus(),all_menus()):
            for n in (1501,4628):
                eps = max(.04,.28/(1+(n-1)/2000))
                for observed in left[0]:
                    cells = variants.partition(left,right,observed,eps)
                    self.assertEqual({v.action:v.count for v in cells},audit.action_counts(left,right,observed,n))

    def test_uniform_lag_is_not_weighted_by_the_number_of_ranks(self):
        stable = dict(observed=["A","B"],trials=[["B",7,1,5]])
        rows = [dict(stable,lag=h) for h in range(1,129)]
        rows[2]["trials"] = [["B",1,1,5],["C",1,1,-4]]
        rows[4]["trials"] = [["B",3,1,5],["A",6,1,0],["C",9,1,-5]]
        summary = audit.summarize(rows,100,5)
        a,b = summary["flip_exact_hex"].split("/")
        self.assertEqual(Fraction(int(a,16),int(b,16)),(Fraction(1,2)+Fraction(1,3))/128)
        self.assertEqual(summary["changing_lags"],[3,5])
        self.assertEqual(summary["first_label_change"],dict(lag=3,original="B",other="C",delta=-4))
        self.assertEqual((summary["minimum"],summary["maximum"]),(-5,5))

    def test_no_split_and_first_divergence_in_the_prior_sample(self):
        guard = Guard()
        example = trace(boards()[1],"medium",7310502,4500,guard)
        self.assertEqual(example["first"]["action"],19)
        first = variants.experiment(example,0,guard)
        self.assertEqual(first["no_split"]["changed"][0],19)
        self.assertEqual(first["no_split"]["gap"],0)
        audit.inspect_piece(example,first,0)
        second = variants.experiment(example,1,guard)
        audit.inspect_piece(example,second,1)
        choices = second["rows"][2]
        self.assertGreater(len(choices["trials"]),1)
        self.assertNotEqual(*choices["observed"])
        corrupt = deepcopy(second)
        corrupt["rows"][2]["trials"][0][1]+=1
        with self.assertRaisesRegex(ValueError,"mass"):
            audit.inspect_piece(example,corrupt,1)
        corrupt = deepcopy(first)
        corrupt["no_split"]["changed"] = []
        with self.assertRaisesRegex(ValueError,"identical actions"):
            audit.inspect_piece(example,corrupt,0)
