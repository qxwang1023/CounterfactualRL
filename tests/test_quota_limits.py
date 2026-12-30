"""Physical restrictions and extreme-case selection in the second implementation."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import quota_mechanism as observed
from tests.quota_examples import empty_block, example_block
from tests.quota_witness import publish_toy
from tools import check_quota_limits as test


def item(b):
    return test.f.Item(b.number, b.blind, b.scenes, b.gap, b.online, b.probability, b.codes,
                       b.orders, b.pool, b.targets)


class TestIndependentLimits(unittest.TestCase):
    def test_all_cohort_slices_including_a_map_with_no_goal(self):
        blocks = [example_block(), empty_block(1, 72), empty_block(2, 15)]
        data = [item(b) for b in blocks]
        index = test.Index(data)
        self.assertEqual(index.scenes(), observed.scenes(blocks))
        self.assertEqual(index.robustness(data), observed.robustness(blocks))
        self.assertIsNone(index.scenes()[8]["rules"]["quota_p"]["recall_pct"])
        self.assertEqual(test.deletion(data), observed.leave_one(blocks))

    def test_nontransferable_capacity_and_rounding(self):
        blocks = [example_block(), empty_block(1, 70), empty_block(2, 7)]
        data = [item(b) for b in blocks]
        for rate in (2, 5, 10):
            self.assertEqual(test.ceilings(data, rate), observed.resolution(blocks, rate))
            self.assertEqual(test.fractions(data, rate), observed.rounding(blocks, rate))
        counts = test.fractions(data, 5)
        self.assertEqual(counts["nominal"], "117/20")
        self.assertEqual(counts["unused"], "17/20")
        self.assertEqual(counts["spent"], 5)

    def test_shortage_vs_ordering(self):
        data = item(example_block())
        self.assertTrue(test.case(data, "history_flag", 13)["quota"])
        wrong = test.case(data, "quota_flag", 13)
        self.assertTrue(wrong["ordering"])
        self.assertFalse(wrong["quota"])
        self.assertEqual(wrong["witness"]["slot"], 4)
        self.assertIsNone(test.extreme([data])["largest_primary"])

    def test_influence_undefined_and_tie_order(self):
        self.assertEqual(test.deletion([item(empty_block(4))])["undefined"], 1)
        first = item(example_block(5))
        second = replace(first, number=10)
        seq = test.extreme([second, first])
        self.assertEqual(seq["largest_control"]["number"], 5)
        self.assertEqual(seq["largest_control"]["slot"], 13)
        self.assertEqual(test.deletion([first, second])["most_influential"]["omitted"], 5)

    def test_rejects_modified_cause_but_intact_total(self):
        with TemporaryDirectory() as tmp:
            ds = publish_toy(Path(tmp).resolve())
        test.verify(ds)
        counts = ds.report["mechanism"]["ceilings"]["5"]["rules"]["history_flag"]
        counts["allocation"] += 1
        counts["ordering"] -= 1
        with self.assertRaisesRegex(ValueError, "capacity"):
            test.verify(ds)


if __name__ == "__main__":
    unittest.main()
