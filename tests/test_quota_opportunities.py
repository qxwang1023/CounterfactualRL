"""Fixed allocations, exact extension risk and the work required to rank them."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as F
from itertools import combinations_with_replacement, product
import unittest

from lab import quota_opportunities as cell, quota_prices as prices
from lab.storage import canonical
from tests.quota_examples import empty_block, example_block, fake_row
from tools import check_quota_opportunities as audit, quota_opportunities as driver


def as_item(block):
    return audit.f.Item(block.number, block.blind, block.scenes, block.gap, block.online, block.probability,
                        block.codes, block.orders, block.pool, block.targets)


def step():
    pass


class OpportunityTests(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(set(driver.specification()["pairs"]), {"history", "quota"})

    def test_nested_example(self):
        tag, row, law = cell.part([2, 0, 1], 1, (F(2, 3), F(2, 3), F(1, 3)), {0})
        self.assertEqual(tag, "mixed_scores")
        self.assertEqual((row["gained"], row["lost"], row["swaps"]), (1, 0, 1))
        self.assertEqual(row["expected_flag"], F(1, 3))
        self.assertEqual(row["expected_p"], F(1, 2))
        self.assertEqual(law, {0: F(5, 6), 1: F(1, 6)})
        self.assertEqual((row["wins"], row["ties"], row["losses"]), (1, 1, 0))

    def test_changing_names_but_never_the_count(self):
        p = (F(1, 10), F(2, 10))
        for targets, expected in ((set(), "no_target"), ({0, 1}, "all_targets")):
            name, row, law = cell.part([0, 1], 1, p, targets)
            self.assertEqual((name, row["swaps"], row["precise"]), (expected, 1, 2))
            self.assertEqual(law, {0: 1})
        name, row, law = cell.part([0, 1], 1, p[:1]*2, {1})
        self.assertEqual((name, row["swaps"], row["ties"], row["precise"]), ("one_score", 0, 1, 2))
        self.assertEqual(law, {0: 1})

    def test_control_can_win_every_nonzero_difference(self):
        _, row, law = cell.part([1, 0], 1, (F(3, 4), F(1, 4)), {1})
        self.assertEqual((row["lost"], row["losses"]), (1, 1))
        self.assertEqual(law, {-1: F(1, 2), 0: F(1, 2)})

    def test_every_binary_target_pattern_for_up_to_four_positions_and_three_scores(self):
        for m in range(2, 5):
            for scores in combinations_with_replacement(range(1, 4), m):
                for bits in product((0, 1), repeat=m):
                    for k in range(1, m):
                        mask = {i for i in range(m) if bits[i]}
                        tag, row, law = cell.part(range(m), k, [F(x, 4) for x in scores], mask)
                        before, after, reference = audit.enumerate_cell(tuple(zip(scores, bits, strict=True)), k)
                        self.assertEqual(law, reference, (m, k, scores, bits, tag))
                        self.assertEqual((row["expected_flag"], row["expected_p"]), (before, after))

    def test_eight_positions_and_one_boundary_tie(self):
        pattern = ((1, 0), (1, 1), (2, 1), (2, 0), (2, 1), (2, 1), (3, 0), (3, 1))
        for k in (1, 3):
            p = [F(x, 4) for x, y in pattern]
            _, row, law = cell.part(range(8), k, p, {i for i, (_, y) in enumerate(pattern) if y})
            uniform, exact, ref = audit.enumerate_cell(pattern, k)
            self.assertEqual((row["expected_flag"], row["expected_p"], law), (uniform, exact, ref))

    def test_invalid_group_sizes_and_probabilities(self):
        for ids, k, p in (([], 0, []), ([0, 0], 1, [F(1, 2)]), ([0], 2, [F(1, 2)]),
                          ([0], 1, [F(0)]), (range(9), 1, [F(1, 3)]*9)):
            with self.assertRaisesRegex(ValueError, "flagged cell"):
                cell.part(ids, k, p, set())

    def test_full_empty_and_unallocated_capacity(self):
        for size in (0, 19, 20, 72):
            for method in cell.PAIRS:
                b = empty_block(4, size)
                result, work = cell.explain([b], method, step)
                self.assertEqual(result["seats"], result["unflagged_seats"])
                self.assertIsNone(result["total"]["concordance"])
                self.assertEqual(work, {4: 0})
                self.assertEqual(result["shared"]["support"], [0, 0])
                self.assertEqual(result["shared"]["sign"]["zero"], 1)

    def test_recomputed_shortlists_require_the_same_ticket(self):
        b = example_block()
        # Changing the ticket leaves all the codes and seat counts intact.
        changed = replace(b, blind=b.blind[::-1])
        with self.assertRaisesRegex(ValueError, "wrong in-cell selection"):
            cell.explain([changed], "quota", step)

    def test_paired_clocks_include_the_actual_paid_once(self):
        blocks = [example_block(), empty_block(1, 72), empty_block(2)]
        records = [fake_row(b, j) for j, b in enumerate(blocks)]
        items = [as_item(b) for b in blocks]
        counts = {}
        for family in cell.PAIRS:
            result, counts[family] = cell.explain(blocks, family, step)
            ref = audit.count(items, family, step)
            self.assertEqual((result, counts[family]), ref)
        self.assertEqual(counts, {"history": {0: 0, 1: 0, 2: 0}, "quota": {0: 4, 1: 0, 2: 0}})
        measured = records[0]["diagnostic"]["measured"]
        measured[prices.TIMED.index("quota_p")][0] += 7
        measured[prices.TIMED.index("quota_lazy")][0] -= 3
        records[0]["branch"][prices.RULES.index("quota_p")][2] += 2
        priced = cell.implementation(blocks, records, counts, step)
        comparator = audit.check_costs(list(zip(items, records, strict=True)), counts)
        self.assertEqual(canonical(priced), canonical(comparator))
        self.assertEqual(priced["history_p"]["partial_cell"]["blocks"], 0)
        a = priced["quota_p"]["partial_cell"]["extra_ns"]
        b = priced["quota_lazy"]["partial_cell"]["extra_ns"]
        self.assertEqual(a["total_ns"]["median"], 9)
        self.assertEqual(b["total_ns"]["median"], -1)
        self.assertEqual(b["total_ns"]["negative"], 1)
        self.assertEqual(a["paid_ns"], b["paid_ns"])
        self.assertEqual(priced["quota_p"]["all"]["seats"], 5)
        self.assertIsNone(priced["history_p"]["partial_cell"]["hits_per_second"]["total_ns"]["history_p"])
        bad = deepcopy(records)
        bad[0]["diagnostic"]["measured"][prices.TIMED.index("quota_lazy")][7] = 0
        with self.assertRaisesRegex(ValueError, "observed exact work"):
            cell.implementation(blocks, bad, counts, step)


if __name__ == "__main__":
    unittest.main()
