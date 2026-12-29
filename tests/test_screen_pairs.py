"""Checks for the scope of reverse-unlike after the first split."""
from copy import deepcopy
from unittest import TestCase

from lab.learn import Learning, Trainer
from lab.storage import read
from lab.world import ROOT, boards
from lab.write_fork import C1
from lab.write_grid import prefix
from tools import screen_capture as capture
from tools import screen_pair_engine as engine
from tools import screen_pairs as pairs
from tools.write_reference import replay, trajectory
from tools.write_runtime import Guard


class IndependentPairs(TestCase):
    def test_two_reversals_share_first_split_but_can_change_the_endpoint(self):
        # Isolated recovery panel, absent from all prospective estimates.
        name, seed, t = "medium", 8419917, 3000
        guard = Guard()
        trainer = Trainer(boards()[name], seed, Learning(**read(ROOT / "config/study.json")["learning"]), C1)
        pending = prefix(trainer, t, guard)
        cold = engine.at_clock(pending, name, seed, trainer, guard)
        graph = capture.boards()[1]
        before, records, _ = trajectory(graph, seed, (t,), guard)
        def original(**keywords):
            return replay(graph, name, seed, t, before[t], records, engine.WINDOWS, guard,
                          details=False, **keywords)
        first, reverse, fresh = original(), original(reverse=True), original(trial=12001)
        self.assertEqual(cold["split"], [x["first"]["action"] for x in (first, reverse, fresh)])
        for i, h in enumerate(engine.WINDOWS):
            p = first["numerator"][h]
            self.assertEqual(cold["native"][i], p["MM"]-p["RR"])
            self.assertEqual(cold["gap"][i], p["MM"]-p["RM"])
        m = first["numerator"][128]["MM"]
        self.assertEqual(cold["reverse"], m-reverse["numerator"][128]["RR"])
        self.assertEqual(cold["independent"], m-fresh["numerator"][128]["RR"])
        self.assertEqual(cold["placebo"], m-fresh["numerator"][128]["MM"])
        self.assertEqual(cold["independent"], cold["placebo"]+cold["fresh"])
        self.assertNotEqual(cold["reverse"], cold["greedy_only"])
        self.assertGreater(cold["changed"][0], cold["split"][1])
        self.assertLessEqual(cold["worst"], 1e-12)

    def test_changed_samples_respect_separation_clock(self):
        truth = {"secondary": {"first": [[4, None, 35, None]]}}
        for actual in ([4, 0, None, 35, 0, 1], [4, -1, 36, 40, 93, 1]):
            pairs.check_changes([actual], truth, 0, 18)
        for bad in ([4, 0, 35, None, 1, 0], [4, 1, None, 34, 0, 5],
                    [4, 1, None, None, 0, 0], [3, 1, 37, None, 2, 0],
                    [4, 1, 36, None, 94, 0], [4, 1, None, None, 1, 0]):
            with self.assertRaises(ValueError):
                pairs.check_changes([bad], truth, 0, 18)

    def test_nonzero_late_gap_and_changed_proposal_are_checked(self):
        features = {"secondary": {"choices": [], "gaps": {str(k): [] for k in engine.WINDOWS}}}
        truth = {"difference": [], "secondary": {
            k: [] for k in ("16", "64", "256", "512", "reverse", "independent", "fresh", "placebo", "first")}}
        item = dict(native=[0]*5, gap=[0]*5, split=[None]*3, choices=[], reverse=0, greedy_only=0,
                    independent=0, placebo=0, fresh=0, changed=[None, None, 0, 0], worst=0.)
        rows = [deepcopy(item) for _ in range(18)]
        result = pairs.aligned(rows, range(18), features, truth)
        self.assertEqual(result["changed"], [])
        rows[3]["native"][4] = 1
        with self.assertRaisesRegex(ValueError, "horizon"):
            pairs.aligned(rows, range(18), features, truth)
        truth["secondary"]["512"] = [[3, 1]]
        pairs.aligned(rows, range(18), features, truth)
        rows[1]["greedy_only"] = 1
        with self.assertRaisesRegex(ValueError, "unchanged trajectory"):
            pairs.aligned(rows, range(18), features, truth)
