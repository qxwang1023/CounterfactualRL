"""Exact path explanations and the semantics of an omitted discovery."""
from unittest import TestCase

from lab.storage import read
from lab.world import ROOT
from tests.test_screen_summary import mixed
from tools import screen_examples as cases
from tools.screen_capture import boards
from tools.screen_path import explain, trace
from tools.write_reference import Table
from tools.write_runtime import Guard


class Attribution(TestCase):
    def test_a_late_greedy_change_can_have_exactly_no_effect(self):
        g = boards()[0]
        a, b = Table(g), Table(g)
        s = next(k for k in g.layers if g.states[k][-2] == 1
                 and all(g.states[j][-1] != "won" for j in g.targets[k]))
        a.values[s] = [1.] + [0.]*(len(g.options[s])-1)
        info = explain(g, a, b)
        self.assertEqual(info["policy_differences"], 1)
        self.assertEqual(info["nonzero"], 0)
        self.assertEqual(info["numerator"], 0)
        self.assertGreater(info["leading"]["reach"], 0)

    def test_one_initial_difference_and_swapping_the_reference(self):
        g = boards()[1]
        a, b = Table(g), Table(g)
        a.values[0] = [float(key == "WAIT") for key in g.options[0]]
        info = explain(g, a, b)
        self.assertEqual(info["leading"]["reach"], 1.)
        self.assertEqual(info["leading"]["prefix_count"], 1)
        self.assertNotEqual(info["numerator"], 0)
        self.assertEqual(info["numerator"], -explain(g, b, a)["numerator"])
        self.assertEqual(info["leading"]["numerator"], g.success(a)-g.success(b))

    def test_historical_example_traces_every_frozen_frame(self):
        g = boards()[1]
        data = trace(g, "medium", 7310502, 4500, Guard())
        older = read(ROOT / "config/replication-reference.json")["body"]["events"]
        self.assertEqual(data["profiles"][128], older["medium/7310502/4500"])
        self.assertEqual((len(data["profiles"]), len(data["frames"])), (129, 128))
        self.assertEqual(data["first"]["action"], 19)
        for h, row in enumerate(data["frames"], 1):
            slot, origin, m, r, left, right, pm, pr = row
            self.assertEqual(origin, 4500+h - (4500+h-1-slot) % 2048)
            for i, action, j in (m, r, left, right, pm, pr):
                actual = g.rows[g.id[tuple(data["states"][i])]][action]
                self.assertEqual(list(g.states[actual.dst]), data["states"][j])
            if h < 19:
                self.assertEqual([m, left, pm], [r, right, pr])
        profile = data["explanation"]
        self.assertEqual(profile["direct"]["numerator"], 0)
        self.assertGreater(profile["online"]["numerator"]*100, 95*g.denom)
        self.assertGreater(len(data["critical_updates"]["touched"]), 0)
        for key, item in profile.items():
            self.assertEqual(item["positive"]+item["negative"], item["numerator"], key)
            lead = item["leading"]
            if lead:
                self.assertEqual(lead["numerator"], lead["prefix_count"]*lead["suffix_difference"])
                self.assertAlmostEqual(100*lead["numerator"]/g.denom,
                                       lead["reach"]*lead["advantage_pp"])

    def test_same_score_can_admit_or_miss_an_actual_target(self):
        blocks = mixed()
        pair = cases.same_score_targets(blocks, 10)
        self.assertTrue(pair["same_block"])
        self.assertIn(pair["hit"][1], blocks[0].queue.selected("weighted"))
        self.assertNotIn(pair["missed"][1], blocks[0].queue.selected("weighted"))
        roles = cases.roster(blocks)
        self.assertEqual(roles["planned"]["omission"], roles["supplementary"]["equal_score_missed"]["row"])
        self.assertNotIn("smaller_budget_omission", roles["supplementary"])
