"""Independent checks against simple sums, not just one archived answer."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction as F
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from lab import quota_stats
from tests.quota_witness import publish_toy
from tools import check_quota_facts as facts
from tools import check_quota_intervals as ci


class TestIndependentIntervals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            cls.study = publish_toy(Path(tmp).resolve())

    def test_all_panels_and_complete_uncertainty(self):
        proof = ci.verify(self.study)
        self.assertEqual(proof["totals"][:2], [4, 33])
        self.assertEqual(proof["draws"], 20_000)
        self.assertEqual(proof["estimates"]["primary"]["direction"], "negative")
        self.assertEqual(proof["estimates"]["primary"]["ci95"]["exact"], ["-100", "-100/3"])
        self.assertGreater(proof["zero_seat_draws"], 0)

    def test_packed_vs_direct_varying_denominators(self):
        random = Random(41)
        for length in (1, 7, 17, 57):
            rows = []
            for _ in range(length):
                k, t = random.randrange(4), random.randrange(5)
                hits = [random.randrange(min(k, t)+1) for _ in range(4)]
                rows.append((k, t, *hits))
            result = ci.bootstrap(rows, count=150, seed=42)
            fast = quota_stats.bootstrap(rows, draws=150, seed=42)
            self.assertEqual(result, fast)

    def test_segment_boundaries_and_strict_directions(self):
        self.assertEqual(ci.quantile([0, 1, 5, 10], F(2, 5)), F(9, 5))
        self.assertEqual(ci.quantile([0, 1, 5, 10], F(1)), 10)
        self.assertEqual(ci.quantile([0], F(99, 100)), 0)
        for pair, expected in (((0, 1), "inconclusive"), ((-2, 0), "inconclusive"),
                               ((-1, 1), "inconclusive"), ((1, 2), "positive"), ((-1, -1), "negative")):
            interval = {"valid": 1, "exact": list(map(str, pair))}
            self.assertEqual(ci.direction(interval, 1, 1), expected)
            self.assertEqual(ci.direction(interval, 0, 1), "undefined")
            self.assertEqual(ci.direction(interval, 1, 0), "undefined")

    def test_signed_but_inconsistent_annotations_fail(self):
        study = deepcopy(self.study)
        study.report["statistics"]["panels"]["5"]["comparisons"]["primary"]["lost"] += 1
        with self.assertRaisesRegex(ValueError, "paired table"):
            ci.verify(study)
        study = deepcopy(self.study)
        study.report["audits"]["unique"] += 1
        with self.assertRaisesRegex(ValueError, "aggregate auditing"):
            facts.coverage(study)
        study = deepcopy(self.study)
        study.body("costs")["metadata"]["raw_left"] += 1
        with self.assertRaisesRegex(ValueError, "unbalanced storage"):
            facts.coverage(study)

    def test_second_reader_rejects_crossed_replica_ids(self):
        study = deepcopy(self.study)
        n = study.items[0].number
        obs = study.row("outcomes", n)
        paths = [[0, None, 0, 0, 0] for _ in range(72)]
        for row in obs["splits"]:
            paths[row[0]] = row[4:9]
        facts.verify_sources(study, n, paths)
        paths[obs["splits"][0][0]][2] += 1
        with self.assertRaisesRegex(ValueError, "flat paths"):
            facts.verify_sources(study, n, paths)

    def test_independent_record_shape(self):
        for b in self.study.items:
            self.assertEqual(len(b.orders), 13)
            self.assertEqual(len(b.picks("quota_p")), b.budget(5))
            self.assertEqual(b.pool, set().union(*b.orders.values()))
            self.assertEqual(len(b.blind), 72)
            self.assertEqual(len({*b.scenes}), 9)


if __name__ == "__main__":
    unittest.main()
