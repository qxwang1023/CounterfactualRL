"""Hand checks, timing mistakes and a historical comparison independent of the fresh records."""
from __future__ import annotations

import math
from random import Random
import unittest

from lab.replication_stats import (analyze, category, contrast, decision, influence,
                                   intervals, screening, spells, timeline)
from lab.storage import read
from lab.world import ROOT
from tools.replication_engine import plans


class ReplicationEstimates(unittest.TestCase):
    def test_three_different_questions(self):
        # Fixing both columns gives opposite signed errors. The two errors partially cancel.
        c = contrast([.6, .8, .8, .2])
        self.assertAlmostEqual(c["D"], .4)
        self.assertAlmostEqual(c["FM"], -.2)
        self.assertAlmostEqual(c["FR"], .6)
        self.assertAlmostEqual(c["F"], .2)
        self.assertAlmostEqual(c["E"], .2)
        self.assertAlmostEqual((c["abs_EM"] + c["abs_ER"]) / 2, .4)
        self.assertEqual(contrast([.5, .75, .75, .5])["abs_E"], 0)
        with self.assertRaises(ValueError):
            contrast([.4, .3, float("nan"), 1])

    def test_cutpoints_and_conditional_denominators(self):
        self.assertEqual(category(.01, .01, .01), "same")
        self.assertEqual(category(-.01, .01, .01), "reversal")
        self.assertEqual(category(.01, .009, .01), "miss")
        self.assertEqual(category(0., -.01, .01), "false_alarm")
        self.assertEqual(category(.009, .009, .01), "neither")
        _, p = plans()
        rows = [dict(D=a, F=b) for a, b in [(0., 0.), (.05, 0.), (-.05, .009),
                                               (-.01, .01), (.01, .01), (0., -.01)]]
        info = screening(rows, "F", p)
        self.assertEqual([info[k] for k in ("total", "eligible", "online", "fixed",
                                            "online_tail", "missed_tail", "zero_tail")],
                         [6, 2, 4, 3, 2, 2, 1])
        self.assertEqual(decision([0, .0099], .01), "below")
        self.assertEqual(decision([.0101, 1], .01), "above")
        for bounds in ((0, .01), (.01, .5), (.01, .01)):
            self.assertEqual(decision(bounds, .01), "uncertain")

    def test_duplicate_and_missing_are_not_zero(self):
        _, p = plans()
        rows = [(s, name, t, [0, 0, 0, 0]) for s in (11, 23) for name in p["maps"]
                for t in p["interventions"]]
        rows[0] = (11, "short", 1500, [1, 0, 1, 0])
        rows[1] = (11, "short", 3000, [0, 1, 0, 1])
        report = analyze(rows, [11, 23], p, lambda: None)
        self.assertEqual(report["overall"]["mean"]["E"], 0.)
        self.assertEqual(report["overall"]["mean"]["abs_E"], 1/9)
        self.assertEqual(report["influence"]["without"], 0.)
        self.assertEqual(report["overall"]["tail"], 2)
        self.assertEqual(report["largest"], [11, "short", 1500])
        self.assertEqual(report["panels"]["short/1500"]["n"], 2)
        for bad in (rows[:-1], rows[::-1], rows[:-1] + [rows[0]]):
            with self.assertRaises(ValueError):
                analyze(bad, [11, 23], p, lambda: None)
        self.assertIsNone(influence({11: 0., 23: 0.})["share"])
        self.assertEqual(influence({23: .5, 11: .5})["seed"], 11)

    def test_streamed_whole_seed_draws_and_empty_ratios(self):
        spec = dict(seed=91, draws=101, percentiles=[.025, .975])
        summary = intervals({"x": [2, 10], "u": [0, 1], "v": [0, 2], "z": [0, 0]},
                            spec, lambda: None, ratios={"hit": ("u", "v"), "none": ("u", "z")})
        rng = Random(91)
        bitpairs = [(rng.randrange(2), rng.randrange(2)) for _ in range(101)]
        expected = sorted(2 + 4 * sum(row) for row in bitpairs)
        self.assertEqual(summary["x"]["ci"], [(expected[2] + expected[3])/2,
                                               (expected[97] + expected[98])/2])
        self.assertEqual(summary["hit"], dict(ci=[.5, .5],
                                              defined=101-bitpairs.count((0, 0))))
        self.assertEqual(summary["none"], dict(ci=None, defined=0))

    def test_prior_study_from_public_four_cells_only(self):
        old = read(ROOT / "config/write-display.json")["body"]
        _, p = plans()
        seeds = old["seeds"]
        rows = []
        for seed in seeds:
            for name in p["maps"]:
                for t in p["interventions"]:
                    event = old["events"][f"{name}/{seed}/{t}"]
                    pt = next(v for v in event["points"] if v["h"] == 128)
                    rows.append((seed, name, t, [pt[k] for k in ("MM", "MR", "RM", "RR")]))
        stats = analyze(rows, seeds, p, lambda: None, bootstrap=True)
        table = stats["overall"]
        self.assertEqual((stats["seeds"], table["n"], table["tail"]), (64, 576, 12))
        self.assertEqual(table["both_zero_tail"], 6)
        self.assertEqual(stats["largest"], [610015, "short", 1500])
        self.assertAlmostEqual(stats["influence"]["share"], .23494887083301075)
        self.assertEqual(stats["decision"], "uncertain")
        self.assertEqual([round(100 * table["mean"][k], 3) for k in ("D", "F", "abs_E")],
                         [-.535, .149, 1.010])
        self.assertEqual([round(100*x, 3) for x in stats["intervals"]["abs_E"]["ci"]],
                         [.408, 1.720])
        self.assertTrue(math.isclose(stats["influence"]["without"], .007848504419669609))


class FullSteps(unittest.TestCase):
    def test_just_reached_five_and_missed_by_every_checkpoint(self):
        rows = [[0] * 4 for _ in range(513)]
        for h in (1, 3, 4, 5, 129):
            rows[h] = [5, 0, 5, 0]
        rows[4] = [0, 90, 0, 90]
        report = timeline(rows, 100)
        self.assertEqual(report["bouts"], [[1, 1], [3, 5], [129, 129]])
        self.assertEqual((report["first_high"], report["first_below"], report["high"]), (1, 2, 5))
        self.assertEqual((report["peak_h"], report["peak"], report["loss"]), (4, -.9, .9))
        self.assertFalse(report["caught"])
        self.assertFalse(report["censored"])
        self.assertEqual(report["sparse_h"], 0)

    def test_right_censoring_ties_and_bad_origin(self):
        rows = [[0] * 4 for _ in range(513)]
        rows[-2:] = [[10, 0, 0, 0], [10, 0, 0, 0]]
        report = timeline(rows, 100)
        self.assertTrue(report["censored"] and report["caught"])
        self.assertIsNone(report["first_below"])
        self.assertEqual((report["peak_h"], report["sparse_h"]), (511, 512))
        self.assertEqual(report["loss"], 0)
        with self.assertRaises(ValueError):
            timeline(rows[1:], 100)
        with self.assertRaises(ValueError):
            timeline(rows[::-1], 100)
        with self.assertRaises(ValueError):
            spells([3, 3])
