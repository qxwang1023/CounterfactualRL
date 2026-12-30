"""Compare cumulative curves with sequential purchases and paid timings."""
from copy import deepcopy
from fractions import Fraction as F
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from lab import quota_prices
from tests.quota_examples import example_block, empty_block, fake_row
from tests.quota_witness import publish_toy
from tools import check_quota_bills as check


def direct(block):
    return check.f.Item(block.number, block.blind, block.scenes, block.gap, block.online,
                        block.probability, block.codes, block.orders, block.pool, block.targets)


class TestCumulativeBill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            cls.data = publish_toy(Path(tmp).resolve())

    def test_clocks_of_real_branches_match(self):
        self.assertEqual(check.verify(self.data), check.f.key(self.data.body("timing")["accounting"]))
        fake = deepcopy(self.data)
        fake.body("costs")["blocks"][0]["branch"][0][0] += 5000
        with self.assertRaisesRegex(ValueError, "phase summaries"):
            check.verify(fake)

    def test_rejects_wrong_panel_and_work(self):
        case = deepcopy(self.data)
        case.body("costs")["blocks"][0]["diagnostic"]["order"].reverse()
        with self.assertRaisesRegex(ValueError, "timing order"):
            check.validate(case)
        case = deepcopy(self.data)
        case.body("costs")["blocks"][0]["diagnostic"]["measured"][-1][-2] += 1
        with self.assertRaisesRegex(ValueError, "workload"):
            check.validate(case)

    def test_equal_budget_on_variable_costs_and_empty_sets(self):
        g = Random(807)
        blocks = [example_block(j) if j % 3 else empty_block(j, j) for j in range(71)]
        rows = [fake_row(v, v.number % 8) for v in blocks]
        for b, row in zip(blocks, rows, strict=True):
            d = row["diagnostic"]
            d["prices"] = [g.randrange(1, 1000000) if i in b.pool else 0 for i in range(72)]
            for v in d["measured"]:
                v[0] = g.randrange(1, 3000000)
                v[4] = g.randrange(1, 1000000)
        panel = [(direct(b), r) for b, r in zip(blocks, rows, strict=True)]
        for rule in check.CONTROLS:
            for factor in (F(1, 2), F(1), F(2)):
                for penalty in (True, False):
                    self.assertEqual(check.parity(panel, rule, factor, penalty),
                                     quota_prices.paired_totals(blocks, rows, rule, factor, penalty))

    def test_extra_sort_fee_paid_once_on_extension(self):
        block = direct(example_block())
        row = fake_row(example_block())
        plain = check.curve(block, row, "quota_p", F(1, 2), False)
        extra = check.curve(block, row, "quota_p", F(1, 2), True)
        self.assertEqual([x-y for x, y in zip(extra, plain, strict=True)], [0]*3+[5]*38)
        for residue, expected in ((4, 2), (5, 2), (6, F(11, 5)), (10, 3), (15, 4)):
            bought = check.affordable(block, row, "quota_p", extra, extra[2]+residue, F(1, 2))
            self.assertEqual(bought[0], int(expected))
            self.assertEqual(F(bought[4]), expected)

    def test_excludes_hashing_from_paid_and_audits(self):
        x = [(direct(example_block()), fake_row(example_block()))]
        old = check.actual(x)
        x[0][1]["branch"][0][3] += 10**12
        self.assertEqual(check.actual(x), old)
        x[0][1]["branch"][0][2] += 500
        current = check.actual(x)
        self.assertEqual(current["results"]["history_flag"]["paid"]-old["results"]["history_flag"]["paid"],
                         500)


if __name__ == "__main__":
    unittest.main()
