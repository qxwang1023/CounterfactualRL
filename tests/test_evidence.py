import unittest

from lab.evidence import compare, diagnostic_draws, episodes, policy_at
from lab.measure import run_cell
from lab.oracle import Oracle
from lab.replay import cases
from lab.storage import read
from lab.world import ROOT, boards


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = dict(read(ROOT / "config/smoke.json"), budget=600)
        cls.board = boards()["short"]
        cls.result = run_cell(cls.board, 23, cls.cfg, "C1")

    def test_two_saved_endpoint_policies_reproduce_evaluation(self):
        for axis in ("real", "total"):
            traces = episodes(self.board, self.result, self.cfg, axis)
            self.assertEqual(len(traces), self.cfg["episodes"])
            self.assertTrue(all(t.last.ended for t in traces))
        self.assertNotEqual(policy_at(self.result, "real"), policy_at(self.result, "total"))

    def test_all_actions_are_paired_with_the_actual_post_action(self):
        policy = policy_at(self.result, "real")
        t = cases()[0]["trace"]
        oracle = Oracle(self.board)
        tape = diagnostic_draws(25)
        answers = compare(t, 2, oracle, policy, 0.02, tape)
        actions = answers["candidates"]
        self.assertEqual(len(actions), 7)
        self.assertEqual(answers["decision"]["kind"], "critical")
        self.assertEqual((actions["S"]["wins"], actions["S"]["gains"], actions["S"]["losses"]),
                         (0, 0, 0))
        self.assertEqual(actions["N"]["suffix"], "unfinished")
        self.assertTrue(actions["N"]["viable"])
        self.assertFalse(actions["E"]["legal"])
        self.assertEqual(actions["WAIT"]["wins"], actions["E"]["wins"])
        for v in actions.values():
            self.assertEqual(v["wins"] - actions["S"]["wins"], v["gains"] - v["losses"])
            self.assertEqual(v["n"], 96)
