import unittest
from dataclasses import replace
from unittest.mock import patch

from lab.learn import Frozen, Learning, QTable, Trainer, experience, key, observe, stream
from lab.measure import evaluate, run_baseline, uniforms
from lab.oracle import Oracle
from lab.storage import read
from lab.world import ROOT, Board, boards, initial, step


class LearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = boards()["short"]
        cls.config = read(ROOT / "config" / "smoke.json")
        cls.hp = Learning(**cls.config["learning"])

    def test_one_update_with_and_without_bootstrap(self):
        # Use a pooled table so a timed-out next pose actually has high values.
        q = QTable(replace(self.hp, clock="pooled", alpha=1, gamma=0.5))
        s = initial(Board(("S.G",), "A", 3))
        pos = step(s, "E").after
        q.update(experience(pos, "E"))
        q.update(experience(s, "E"))
        row = q.rows[key(observe(s), q.params.clock)]
        self.assertAlmostEqual(row["E"], -0.01 + 0.5*0.99)
        q.update(experience(replace(s, left=1), "E"))
        self.assertAlmostEqual(row["E"], -0.01)
        q.update(experience(replace(pos, left=1), "E"))
        self.assertAlmostEqual(q.rows[key(observe(pos), "pooled")]["E"], 0.99)

    def test_observation_and_stream_isolation(self):
        view = observe(initial(self.board))
        self.assertEqual(view._fields, ("pose", "left", "actions"))
        self.assertNotEqual(key(view, "exact"), key(view._replace(left=2), "exact"))
        self.assertEqual(key(view, "tail4"), key(view._replace(left=5), "tail4"))
        self.assertNotEqual(key(view, "tail4"), key(view._replace(left=4), "tail4"))
        self.assertEqual(key(view, "pooled"), key(view._replace(left=1), "pooled"))
        self.assertNotEqual(stream(11, "evaluation").random(), stream(11, "behavior").random())
        self.assertEqual(uniforms(11, 4, 10), uniforms(11, 4, 10))

    def test_no_oracle_during_training_or_when_disabled(self):
        cfg = dict(self.config, budget=450)
        full = run_baseline(self.board, 11, cfg)
        with patch.object(Oracle, "__init__", side_effect=AssertionError("solver used")):
            pure = Trainer(self.board, 11, self.hp)
            for _ in range(cfg["budget"]):
                pure.tick()
            disabled = run_baseline(self.board, 11, cfg, diagnostics=False)
        self.assertEqual(disabled["nodes"], 0)
        self.assertEqual(full["q_hash"], disabled["q_hash"])
        self.assertEqual(pure.q.freeze().data(), disabled["policy"])
        for enabled, off in zip(full["points"], disabled["points"], strict=True):
            self.assertEqual({k: enabled[k] for k in off}, off)

    def test_frozen_rollout_does_not_mutate_training(self):
        trainer = Trainer(self.board, 23, self.hp)
        for _ in range(128):
            trainer.tick()
        policy = trainer.q.freeze()
        self.assertEqual(Frozen.from_data(policy.data()), policy)
        rng = trainer.rng.getstate()
        before = trainer.q.values()
        score = evaluate(self.board, policy, 0.1, uniforms(23, 20, self.board.limit), Oracle(self.board))
        self.assertEqual(score["episodes"], score["wins"] + score["critical"])
        self.assertEqual(trainer.rng.getstate(), rng)
        self.assertEqual(trainer.q.values(), before)
