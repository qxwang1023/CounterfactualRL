from fractions import Fraction
import unittest

from lab.learn import Frozen, key, observe
from lab.probability import after_actions, continuation, terminal_mass
from lab.replay import cases
from lab.world import WON, Board, boards, initial, legal, step


def uniform_tree(s):
    if s.ended:
        return Fraction(s.status == WON)
    return sum(uniform_tree(step(s,a).after) for a in legal(s)) / len(legal(s))


class ProbabilityTests(unittest.TestCase):
    def test_rational_enumeration_matches_weighted_backwards_recursion(self):
        for horizon in range(1,7):
            s = initial(Board(("S.G",), "A", horizon))
            p = continuation(Frozen("exact", {}),1.0)
            self.assertAlmostEqual(p(s),float(uniform_tree(s)),places=14)
            if horizon == 2:
                self.assertAlmostEqual(p(s),1/6)

    def test_analytic_exploration_and_greedy_endpoints(self):
        s = initial(Board(("SG",), "A", 1))
        k = key(observe(s), "exact")
        good = Frozen("exact", {k: ("E",)})
        poor = Frozen("exact", {k: ("WAIT",)})
        self.assertEqual(continuation(good,0.0)(s), 1.0)
        self.assertEqual(continuation(poor,0.0)(s), 0.0)
        self.assertEqual(continuation(good,0.02)(s), 0.99)
        self.assertEqual(continuation(poor,0.02)(s), 0.01)
        with self.assertRaises(ValueError):
            continuation(good,-0.01)

    def test_irreversible_and_low_probability_are_distinct(self):
        s = cases()[0]["trace"].states[1]
        probabilities = after_actions(s,Frozen("exact", {}),0.02)
        self.assertEqual(probabilities["S"],0)
        self.assertGreater(probabilities["N"],0)
        self.assertEqual(probabilities["E"],probabilities["WAIT"])
        for board in boards().values():
            self.assertGreater(continuation(Frozen("exact", {}),1.0)(initial(board)),0)

    def test_forward_mass_matches_backward_sum_with_three_outcomes(self):
        s = initial(boards()["short"])
        for clock in ("exact", "pooled", "tail4"):
            policy = Frozen(clock, {key(observe(s), clock): ("E",)})
            for epsilon in (0, 0.02, 1):
                masses = terminal_mass(s, policy, epsilon)
                self.assertAlmostEqual(sum(masses.values()), 1.0, places=13)
                self.assertTrue(all(p > 0 for p in masses.values()))
                self.assertAlmostEqual(masses[WON], continuation(policy, epsilon)(s), places=13)
        for example in cases():
            end = example["trace"].last
            self.assertEqual(terminal_mass(end, policy, 0.02)[end.status], 1)

    def test_probability_forward_rejects_impossible_or_duplicate_preferences(self):
        start = initial(boards()["medium"])
        for actions in ((), ("PICK",), ("E", "E")):
            policy = Frozen("exact", {key(observe(start), "exact"): actions})
            with self.assertRaises(ValueError):
                terminal_mass(start, policy, 0.02)
