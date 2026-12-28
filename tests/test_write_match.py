"""Finite-grid and path checks for a fixed M action record."""
from fractions import Fraction
from itertools import combinations, product
from unittest import TestCase

from lab.storage import read
from lab.world import ROOT
from tools.check_write_match import N, bounds, edges, multiplicity, trace
from tools.write_reference import ORDER, Discrete, replay, trajectory
from tools.write_runtime import Guard


def enumerate_pairs(legal, m, r, observed, eps, reverse, size):
    matches = 0
    compatible = 0
    for x, y in product(range(size), repeat=2):
        choices = legal if x/size < eps else m
        other = legal if x/size < eps else r
        if reverse and choices != other:
            other = other[::-1]
        if choices[int(y/size*len(choices))] == observed:
            compatible += 1
            matches += other[int(y/size*len(other))] == observed
    return matches, compatible


class Matching(TestCase):
    def test_grid_count_matches_complete_enumeration(self):
        legal = ("a", "b", "c", "d")
        masks = [subset for n in range(1,5) for subset in combinations(legal,n)]
        for m,r,a,reverse in product(masks, masks, legal, (True,False)):
            actual = multiplicity(legal,m,r,a,.28,reverse,size=8)
            self.assertEqual(actual, enumerate_pairs(legal,m,r,a,.28,reverse,8))

    def test_three_actions_keep_the_binary64_cut(self):
        branch = (N-1)//3
        self.assertEqual(edges(3), (0,branch+1,2*branch+1,N))
        self.assertEqual(int((edges(3)[2]/N)*3), 2)
        self.assertEqual(int(((edges(3)[2]-1)/N)*3), 1)
        for width in range(1,5):
            cuts = edges(width)
            masses = [y-x for x,y in zip(cuts,cuts[1:])]
            self.assertEqual(masses, masses[::-1])

    def test_exploration_only_and_complementary_greedy_actions(self):
        legal = ("L","R","-")
        m,r = ("L",),("R",)
        a,b = multiplicity(legal,m,r,"-",.08)
        self.assertEqual(a,b)
        c,d = multiplicity(legal,m,r,"L",.08)
        self.assertEqual(c, a)
        self.assertGreater(d,c)
        self.assertLess(Fraction(c,d), Fraction(1,20))

    def test_bounds_when_actions_do_not_split(self):
        q, v = Fraction(3,4), Fraction(1,4)
        self.assertEqual(bounds(0,q,v), dict(mean_abs_E_upper=0.,mean_D_lower=.5, mean_D_upper=.5))
        self.assertEqual(bounds(1,q,v), dict(mean_abs_E_upper=.5,mean_D_lower=-.25, mean_D_upper=.75))
        for p in (Fraction(1,4), Fraction(3,4)):
            envelope = bounds(p,q,v)
            for mr,rr in product((0,1),repeat=2):
                d = q-((1-p)*v+p*rr)
                gap = abs(p*(q+v-mr-rr)/2)
                self.assertLessEqual(envelope["mean_D_lower"],d)
                self.assertGreaterEqual(envelope["mean_D_upper"],d)
                self.assertLessEqual(gap, envelope["mean_abs_E_upper"])

    def test_first_action_in_dev_replay(self):
        grid = Discrete(read(ROOT/"config/maps.json")["medium"])
        guard = Guard()
        t = 1500
        before, facts, _ = trajectory(grid,11,[t],guard)
        events, exact = {}, {}
        for role,hs in (("main",[0,16,128,512]),("reverse",[0,128])):
            sample = replay(grid,"medium",11,t,before[t],facts,hs,guard,reverse=role=="reverse")
            events[role] = sample
            exact[role] = {h:tuple(row[k] for k in ORDER) for h,row in sample["numerator"].items()}
        audit = trace(grid,t,before[t],facts,events,exact,guard)
        for role in events:
            result = audit[role][str(max(exact[role]))]
            self.assertEqual(result["first"]["action"], events[role]["first"]["action"])
            self.assertEqual(audit[role]["0"]["split"],0.)
            self.assertAlmostEqual(result["split"]+result["match"],1.)
