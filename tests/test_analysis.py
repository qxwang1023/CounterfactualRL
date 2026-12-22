import unittest

from lab.analysis import extremes, paired, seed_averages, summarize_cell, summary, trapezoids
from lab.measure import run_cell
from lab.storage import read
from lab.world import ROOT, boards


class ReductionTests(unittest.TestCase):
    def test_area_uses_actual_cost_and_keeps_endpoints(self):
        self.assertAlmostEqual(trapezoids([0, 2, 9, 10], [0, 1, 0, 1]), 0.5)
        self.assertEqual(trapezoids([0, 2, 4], [1, 1, 1]), 1.0)
        with self.assertRaises(ValueError):
            trapezoids([0, 2, 2], [0, 0, 0])

    def test_map_average_precedes_resampling(self):
        a = [dict(map=m, seed=s, auc=v) for m, s, v in
             [("short", 1, 1), ("short", 2, 0.5), ("long", 1, 0.5), ("long", 2, 0)]]
        b = [dict(r, auc=0.5) for r in a[::-1]]
        self.assertEqual(seed_averages(a, "auc"), {1: 0.75, 2: 0.25})
        stats = paired(a, b)
        self.assertEqual(stats["n"], 2)
        self.assertEqual((stats["low"], stats["high"]), (-0.25, 0.25))
        self.assertEqual(stats["mean"], 0)
        self.assertEqual(extremes(a, b)[0][0]["auc"], 0)
        with self.assertRaises(ValueError):
            paired(a, b[1:])

    def test_uncrossed_threshold_stays_missing_and_counts_checked(self):
        cfg = dict(read(ROOT / "config/smoke.json"), budget=60, intervals=2)
        record = run_cell(boards()["short"], 11, cfg, "C2")
        times = record.pop("seconds")
        obj = dict(job=dict(map="short", seed=11, method="C2"), result=record, seconds=times)
        real, total = summarize_cell(obj, cfg)
        self.assertEqual((real["sim"], total["sim"]), (120, 40))
        self.assertIsNone(summary([real])["median_first"])
        self.assertEqual(summary([total])["reached"], 0)
        record["points"][-1]["updates"] -= 1
        with self.assertRaises(ValueError):
            list(summarize_cell(obj, cfg))
