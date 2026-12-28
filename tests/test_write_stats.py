"""Synthetic arithmetic controls, free of new confirmation results."""
from __future__ import annotations

from math import fsum
from random import Random
from unittest import TestCase

from lab.write_grid import job_for, jobs_for
from lab.write_stats import (SeedResampler, analyze, direction, percentile, read_events,
                             scores, summarize)
from tools.write_runtime import plan
from tools.write_study import choose


def noop():
    pass


def point(mm, mr, rm, rr, h=128):
    return dict(h=h, MM=mm, MR=mr, RM=rm, RR=rr)


class Contrasts(TestCase):
    def setUp(self):
        self.p = plan()
        self.p["bootstrap"]["draws"] = 100

    def test_columns_rows_and_signs(self):
        # D=.25; M lock=-.25, R lock=-.25; E=.5.
        actual = scores(point(.5, 0, .75, .25), -.25, self.p)
        self.assertEqual([actual[k] for k in ("D", "FM", "FR", "F", "E", "EM", "ER")],
                         [.25, -.25, -.25, -.25, .5, .5, .5])
        self.assertEqual([actual[k] for k in ("opposite", "large", "opposite_M",
                                              "opposite_R", "opposite_now")], [1]*5)
        asymmetric = scores(point(1, .25, .75, .5), 0., self.p)
        self.assertEqual([asymmetric[k] for k in ("F", "EM", "ER")], [0., .25, .75])
        self.assertEqual(asymmetric["opposite_R"], 1)
        self.assertEqual(asymmetric["eligible"], 0)
        self.assertEqual(asymmetric["opposite"], 0)
        self.assertEqual(asymmetric["eligible_now"], 0)

    def test_tolerance_is_not_rounding(self):
        p = self.p
        for x, label in [(0, "zero"), (1e-12, "zero"), (-1.1e-12, "small"),
                         (-.0099, "small"), (.01, "positive"), (-.01, "negative")]:
            self.assertEqual(direction(x, p), label)
        row = scores(point(1e-14, 0., 0., 0.), -.05, p)
        self.assertEqual((row["zero_D"], row["exact_zero_D"], row["opposite_now"]), (1, 0, 0))
        self.assertGreater(row["abs_E"], 0.)
        self.assertEqual(scores(point(.1, 0, 0, 0), 0., p)["large"], 1)
        self.assertEqual(scores(point(.01, 0, 0, 0), -.01, p)["opposite_now"], 1)

    def test_absolute_before_means_and_resample_whole_seeds(self):
        seeds = [11, 23]
        rows = {}
        for s in seeds:
            for i, a in enumerate([point(1, 0, 1, 0), point(0, 1, 0, 1), point(0, 0, 0, 0)]):
                rows[s, "any", i] = scores(a if s == 11 else point(0, 0, 0, 0), 0., self.p)
        sampler = SeedResampler(self.p["bootstrap"], seeds, noop)
        summary = summarize(rows, self.p, seeds, sampler)
        self.assertEqual(summary["mean"]["E"], 0.)
        self.assertEqual(summary["mean"]["abs_E"], 1/3)
        self.assertEqual(summary["counts"]["zero_E"], 4)
        self.assertEqual(summary["ci95"]["abs_E"], [0., 2/3])
        self.assertEqual(summary["largest"]["seed"], 11)
        self.assertEqual(summary["largest"]["share"], 1.)
        self.assertEqual(summary["largest"]["without"], 0.)
        rows.pop((23, "any", 1))
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            summarize(rows, self.p, seeds, sampler)

    def test_random_indices_and_quantiles(self):
        b = self.p["bootstrap"]
        xs = [0., .11, .23, .58, 1.]
        sampler = SeedResampler(b, list(range(5)), noop)
        rng = Random(b["seed"])
        reference = sorted(fsum(xs[rng.randrange(5)] for _ in range(5))/5
                           for _ in range(b["draws"]))
        low = reference[2]+.475*(reference[3]-reference[2])
        high = reference[96]+.525*(reference[97]-reference[96])
        self.assertAlmostEqual(sampler.interval(xs)[0], low)
        self.assertAlmostEqual(sampler.interval(xs)[1], high)
        self.assertEqual(percentile([0., 1.], .25), .25)

    def test_incomplete_or_repeated_units_not_silently_kept(self):
        p = self.p
        ids = [11, 23]
        data = []
        for s in ids:
            for m in p["maps"]:
                events = [dict(t=t, points=[point(0, 0, 0, 0, h) for h in p["horizons"]])
                          for t in p["interventions"]]
                data.append(dict(job=job_for("main", s, m), result=dict(events=events)))
        for bad in (data[1:], [*data, data[0]]):
            with self.assertRaises(ValueError):
                read_events(bad, p, ids)
        grid = read_events(data, p, ids)
        stats, _ = analyze(grid, p, {"seeds": ids}, p["horizons"], noop)
        ref = stats["groups"]["128"]["all"]
        self.assertEqual(ref["events"], 18)
        self.assertEqual(ref["n"], 2)
        self.assertEqual(ref["largest"]["share"], None)
        self.assertEqual(ref["counts"]["zero_D"], 18)

    def test_choice_is_independent_of_results_and_replications_are_blocked(self):
        worst = {r: dict(seconds=100, bytes=100) for r in ("main", "reverse", "future")}
        sel = choose(self.p, dict(worst=worst), 11000, 250000000)
        self.assertEqual(len(sel["seeds"]), 32)
        self.assertEqual(sel["seeds"], self.p["candidates"][:32])
        self.assertEqual(len(list(jobs_for(self.p, sel, "main"))), 96)
        sel["repeats"] = 17
        future = list(jobs_for(self.p, sel, "future"))
        self.assertEqual(len(future), 8*3*3)
        self.assertEqual([(j["first"], j["count"]) for j in future[:3]], [(1,8), (9,8), (17,1)])
