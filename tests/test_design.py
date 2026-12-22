import unittest
from unittest.mock import patch

from lab.design import Method
from lab.learn import Learning, Trainer, experience
from lab.measure import run_cell
from lab.oracle import Oracle
from lab.storage import read
from lab.world import ROOT, boards, legal


class DesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = read(ROOT / "config/validation.json")
        cls.small = dict(cls.cfg, budget=240, intervals=4, episodes=4)
        cls.board = boards()["short"]

    def test_matched_budgets_at_every_point(self):
        for k in (1, 2, 4):
            for axis in ("real", "total"):
                replay = f"B{k}" + ("T" if axis == "total" else "")
                for model in ("C", "D"):
                    records = [run_cell(self.board, 11, self.small, name)
                               for name in (replay, f"{model}{k}")]
                    curves = [[r["points"][i] for i in r["views"][axis]] for r in records]
                    for j, (b, c) in enumerate(zip(*curves, strict=True)):
                        self.assertEqual(b["replayed"], c["simulated"])
                        self.assertEqual(c["simulated"], k * c["real"])
                        self.assertEqual((b["simulated"], c["replayed"]), (0, 0))
                        for row in (b, c):
                            cost = row["real"] + (row["simulated"] if axis == "total" else 0)
                            self.assertEqual(cost, 60 * j)
                            self.assertEqual(row["updates"], row["real"] +
                                             row["replayed"] + row["simulated"])

    def test_branches_use_only_alternatives_of_reached_real_snapshots(self):
        for family in ("C", "D"):
            trainer = Trainer(self.board, 37, Learning(**self.cfg["learning"]), Method(family, 4))
            for _ in range(80):
                with patch("lab.learn.experience", wraps=experience) as recorder:
                    trainer.tick()
                calls = [call.args for call in recorder.call_args_list]
                self.assertEqual(len(calls), 5)
                for s, a in calls[1:]:
                    self.assertIn(a, legal(s))
                    self.assertTrue(any(row.sample.state == s and row.sample.action != a
                                        and a in row.alternatives for row in trainer.buffer))
            self.assertEqual(len(trainer.buffer), 80)

    def test_every_method_is_independent_of_diagnostics(self):
        for name in self.cfg["methods"] + ["M4", "R4"]:
            full = run_cell(self.board, 23, self.small, name)
            with patch.object(Oracle, "__init__", side_effect=AssertionError("planner leaked")):
                off = run_cell(self.board, 23, self.small, name, diagnostics=False)
            self.assertEqual(off["nodes"], 0)
            self.assertEqual((full["q_hash"], full["policy"]), (off["q_hash"], off["policy"]))
            for a, b in zip(full["points"], off["points"], strict=True):
                self.assertEqual({k: a[k] for k in b}, b)

    def test_depth_and_breadth_have_exactly_the_same_transition_cost(self):
        cfg = read(ROOT / "config/depth.json")
        results = []
        for name in cfg["methods"]:
            r = run_cell(self.board, 37, self.small, name)
            self.assertIn("48", r["other_endpoints"])
            results.append(r["points"][-1])
        c, m = results
        self.assertEqual(c["branch_starts"], 4 * self.small["budget"])
        self.assertLess(m["branch_starts"], c["branch_starts"])
        self.assertGreater(m["branch_starts"], self.small["budget"])
        for k in ("real", "simulated", "updates"):
            self.assertEqual(c[k], m[k])

    def test_schedule_refuses_unmatched_checkpoints(self):
        for bad in ("C3", "B2X", "T", "A2"):
            with self.assertRaises(ValueError):
                Method.parse(bad)
        with self.assertRaises(ValueError):
            Method.parse("C4").schedule(99, 3)

    def test_reversal_is_local_and_never_changes_the_charged_sample_count(self):
        hp = Learning(**self.cfg["learning"])
        trainers = [Trainer(self.board, 37, hp, Method.parse(a)) for a in ("M4", "R4")]
        orders = []
        for trainer in trainers:
            with patch.object(trainer.q, "update", wraps=trainer.q.update) as calls:
                trainer.tick()
            seq = [item.args[0] for item in calls.call_args_list]
            self.assertEqual(len(seq), 5)
            orders.append(seq)
        self.assertEqual(orders[0][0], orders[1][0])
        self.assertEqual(orders[0][1:], orders[1][1:][::-1])
        for trainer in trainers:
            for _ in range(300):
                trainer.tick()
            self.assertEqual((trainer.sim, trainer.q.updates), (1204, 1505))
            self.assertGreater(trainer.sim_terminals, 0)
