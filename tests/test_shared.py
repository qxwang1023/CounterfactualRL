"""A matched-input robustness check. No current behavior choices from model learners."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.learn import Trainer
from lab.measure import run_cell
from lab.runner import execute
from lab.storage import read
from lab.world import ROOT, boards


class SharedInputTests(unittest.TestCase):
    def setUp(self):
        cfg = read(ROOT / "config/validation.json")
        self.cfg = dict(cfg, name="shared", shared=True, seeds=[11], maps=["short"],
                        methods=["A", "B1", "B1T", "C1", "M4", "R4"],
                        budget=1200, intervals=4, episodes=4)

    def test_matched_actions_and_episode_boundaries_after_resume(self):
        with TemporaryDirectory(dir=ROOT, prefix=".test-") as tmp:
            base = Path(tmp).resolve()
            self.assertEqual(base.parent, ROOT)
            first = execute(self.cfg, 1, root=base, max_batches=1, quiet=True)
            second = execute(self.cfg, 1, root=base, resume=True, quiet=True)
            self.assertEqual((first["new"], second["reused"], second["new"]), (1, 1, 5))
            folder = base / "runs/001/cells"
            a = read(folder/"short-11-A.json")["result"]
            self.assertEqual(len(a["behavior"]), self.cfg["budget"])
            for path in folder.glob("*.json"):
                r = read(path)["result"]
                self.assertEqual(a["behavior_hash"], r["behavior_hash"])
                self.assertEqual((a["points"][-1]["train_wins"], a["points"][-1]["train_episodes"]),
                                 (r["points"][-1]["train_wins"], r["points"][-1]["train_episodes"]))
                if r["method"] != "A":
                    self.assertNotIn("behavior", r)

    def test_non_baseline_requires_the_tape_and_rejects_invalid_commands(self):
        board = boards()["short"]
        with self.assertRaises(ValueError):
            run_cell(board, 11, self.cfg, "C1")
        with self.assertRaises(ValueError):
            run_cell(board, 11, self.cfg, "B1", behavior="0"*1200)
        with self.assertRaises(ValueError):
            run_cell(board, 11, self.cfg, "B1", behavior="5")

    def test_behavior_actions_are_forced_only_on_real_transitions(self):
        board = boards()["short"]
        a = run_cell(board, 11, self.cfg, "A")
        normal = run_cell(board, 11, dict(self.cfg, shared=False), "A")
        self.assertEqual(a["q_hash"], normal["q_hash"])
        original = Trainer.tick
        actions = []

        def tracked(trainer, forced=None):
            actions.append(forced)
            return original(trainer, forced)
        with patch.object(Trainer, "tick", tracked):
            r = run_cell(board, 11, self.cfg, "R4", behavior=a["behavior"])
        self.assertTrue(all(what is not None for what in actions))
        self.assertEqual(len(actions), 1200)
        self.assertEqual(r["points"][-1]["simulated"], 4800)
