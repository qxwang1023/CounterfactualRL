from itertools import product
from unittest import TestCase

from tools.check_write_split import scores, errors, sign
from tools.check_write_split_audit import delete_each


class RepeatSignChecks(TestCase):
    def test_sign_comes_only_from_other_ids(self):
        for seq in product(range(-2,3),repeat=4):
            calc = scores(seq)
            held = [x*sign(sum(seq[:i]+seq[i+1:])) for i,x in enumerate(seq)]
            odd_even = [x*sign(sum(seq[1-i%2::2])) for i,x in enumerate(seq)]
            self.assertEqual(calc, dict(abs_E=sum(map(abs,seq)), abs_mean_E=abs(sum(seq)),
                                        leave_one=sum(held), odd_even=sum(odd_even)))

    def test_zero_and_negative_scores_are_retained(self):
        self.assertEqual(scores([0,0]), dict(abs_E=0, abs_mean_E=0, odd_even=0, leave_one=0))
        self.assertEqual(scores([1,-1]), dict(abs_E=2, abs_mean_E=0, odd_even=-2, leave_one=-2))
        self.assertEqual(scores([2,0,0,0])["leave_one"], 0)
        for bad in ([], [1], [1,2,3], [0.,1.]):
            with self.assertRaises(ValueError):
                scores(bad)

    def test_expected_score_under_independent_signs(self):
        # X is -2 or +3 equiprobably. E[X] is +1/2. Totals use 4 IDs in each sample.
        grid = [scores(v) for v in product((-2,3),repeat=4)]
        target = 2*len(grid)
        self.assertGreater(sum(r["abs_mean_E"] for r in grid),target)
        for name in ("odd_even","leave_one"):
            self.assertLess(sum(r[name] for r in grid),target)

    def test_same_m_and_distinct_r_rows(self):
        rows = [(9,3,5,0,8,10), (0,0,0,0,0,0)]
        self.assertEqual(errors(rows,"primary",10), [11,0])
        self.assertEqual(errors(rows,"reverse",10), [-4,0])
        with self.assertRaises(ValueError):
            errors(rows,"reverse",9)

    def test_deleting_each_id_exposes_near_ties(self):
        rows = [(1,0,1,0,0,0), (0,1,0,1,0,0)]
        values, detail = delete_each(rows,1,reverse=False)
        self.assertEqual(values["abs_mean_E"],0)
        self.assertEqual(values["leave_one"],-1)
        self.assertEqual(detail["different_score"],2)
        values, detail = delete_each(rows,1,reverse=True)
        self.assertEqual(values["abs_mean_E"],.5)
        self.assertEqual(values["leave_one"],0)
        self.assertEqual(detail["nonzero_held_with_tie"],1)
