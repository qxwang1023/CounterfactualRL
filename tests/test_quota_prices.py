"""024 charge the same time envelope separately in each block."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction as F
from random import Random
import unittest

from lab import quota_prices as q
from lab.storage import digest, read
from lab.world import ROOT
from tests.quota_examples import empty_block, example_block
from tools import quota_cost


def fake_row(block, period=0, original=False):
    measured = []
    for method in q.TIMED:
        k = q.selected_work(block, method)
        again = k if method == "quota_lazy" else 0
        measured.append([20, 17, 10, 5, 2, 3, 72*128+again*128, k, again])
    return dict(number=block.number, visible=[140, 10, 40, 20, 210, 7, 3, 6, 7, 9],
                shared=[40, 7, 12, 1, 2, 3, 6, 35, 100, 50, 160, 44],
                allocation=[1]*5, original=[32]*8 if original else [],
                branch=[[5, 12, 4, 90] if block.seats() else [0]*4 for _ in q.RULES],
                diagnostic=dict(order=quota_cost.cycle(period), measured=measured, setup=[200, 100],
                                prices=[10 if i in block.pool else 0 for i in range(72)]))


class TestClockAccounting(unittest.TestCase):
    def test_registered_cost_rules_and_supported_pricing(self):
        plan = read(ROOT/"config/quota-plan.json")
        clocks = next(x for x in plan.values() if isinstance(x, dict) and "timed" in x)
        self.assertEqual(list(q.TIMED), clocks["timed"])
        self.assertEqual(list(q.CONTROL_COSTS), clocks["comparators"])
        self.assertEqual(list(map(float, q.FACTORS)), clocks["price_sensitivity"])
        self.assertEqual(q.ns(0.000000023), 23)
        for value in (True, -1, 150, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                q.ns(value)

    def test_complete_cells_need_no_sort_and_shortcuts_cannot_move_seats(self):
        b = example_block()
        self.assertEqual(q.selected_work(b, "history_p"), 0)
        self.assertEqual(q.selected_work(b, "quota_p"), 4)
        self.assertEqual(q.selected_work(b, "quota_lazy"), 4)
        self.assertEqual(q.selected_work(b, "weighted"), 40)
        self.assertEqual(q.selected_work(b, "smooth_flag"), 0)
        row = fake_row(b, original=True)
        q.validate(b, row, 0, True)
        bad = deepcopy(row)
        bad["diagnostic"]["measured"][1][-2] = 2
        with self.assertRaisesRegex(ValueError, "work history_p"):
            q.validate(b, bad, 0, True)
        bad = deepcopy(row)
        bad["diagnostic"]["measured"][1][-3] -= 1
        with self.assertRaisesRegex(ValueError, "work history_p"):
            q.validate(b, bad, 0, True)
        bad = deepcopy(row)
        bad["diagnostic"]["measured"][-1][-1] -= 1
        with self.assertRaisesRegex(ValueError, "work quota_lazy"):
            q.validate(b, bad, 0, True)
        bad = deepcopy(row)
        bad["diagnostic"]["prices"][40] = 4
        with self.assertRaisesRegex(ValueError, "pricing"):
            q.validate(b, bad, 0, True)
        with self.assertRaisesRegex(ValueError, "pricing"):
            q.validate(b, row, 1, True)
        with self.assertRaisesRegex(ValueError, "original"):
            q.validate(b, row, 0, False)

    def test_shared_generation_once_and_exclude_worker_overhead(self):
        blocks = [example_block(), empty_block(1, 9)]
        rows = [fake_row(blocks[0], 1), fake_row(blocks[1], 0, True)]
        value = q.report(blocks, rows, (1, 0), (1,))
        self.assertEqual(value["phases"]["visible"]["through_anchor"], 420)
        self.assertEqual(value["phases"]["original"], 256)
        self.assertEqual(value["phases"]["pricing"], dict(positions=49, total=490))
        live = value["matched"]
        self.assertEqual((live["common"], live["seats"]), (300, 2))
        for name, metrics in live["results"].items():
            self.assertEqual(metrics["end_to_end"], 300+40+21, name)
        self.assertEqual(live["results"]["quota_lazy"]["hits"], 2)
        self.assertEqual(live["results"]["history_p"]["hits"], 1)
        self.assertEqual(live["primary_minus_comparator"]["quota_lazy"]["end_to_end"]["equal"], 2)
        self.assertEqual(value["equal_time"]["history_flag"]["1"]["net"], 1)
        self.assertEqual(digest(value), digest(q.report(blocks, rows, (1, 0), (1,))))
        with self.assertRaisesRegex(ValueError, "diagnostic panel"):
            q.report(blocks, rows, (1, 1), (1,))
        with self.assertRaisesRegex(ValueError, "diagnostic panel"):
            q.report(blocks, rows, (0, 1), (1,))

    def test_untimed_rows_cannot_enter_panel(self):
        b = example_block()
        row = fake_row(b)
        with self.assertRaisesRegex(ValueError, "clock row"):
            q.validate(b, row, None, False)
        del row["diagnostic"]
        q.validate(b, row, None, False)
        for key, index in (("visible", 4), ("visible", 5), ("shared", 1), ("allocation", 2)):
            bad = deepcopy(row)
            bad[key][index] += 500
            with self.assertRaises(ValueError):
                q.validate(b, bad, None, False)
        with self.assertRaisesRegex(ValueError, "no registered"):
            q.report([b], [row], (), ())


class TestMatchedTime(unittest.TestCase):
    def test_no_cheap_skip_in_the_middle(self):
        rule = [2, 0, 1]
        prices = [100, 2, 9]
        targets = {0, 1}
        v = q.purchase(rule, targets, prices, 65, 6, 1)
        self.assertEqual(v, dict(seats=1, hits=0, extra=0, spent=15, remainder=50,
                                 fractional_seats=F(3, 2), fractional_hits=F(1, 2)))
        # Charge once only when extending, preserving whole-seat spending.
        self.assertEqual(q.purchase(rule, targets, prices, 65, 6, 1, extension=30)["fractional_hits"],
                         F(1, 5))
        self.assertEqual(q.purchase(rule, targets, prices, 65, 6, 1, extension=60)["fractional_hits"], 0)
        done = q.purchase(rule, targets, prices, 200, 6, 1, extension=20)
        self.assertEqual((done["seats"], done["hits"], done["spent"], done["remainder"]),
                         (3, 2, 137, 63))
        for bad in (0, -1, False):
            with self.assertRaisesRegex(ValueError, "unpriced"):
                q.purchase([0], {0}, [bad], 10, 0, 0)
        with self.assertRaisesRegex(ValueError, "spending"):
            q.purchase(rule, targets, prices, 14, 6, 1)

    def test_scaled_units_and_extension_proxy(self):
        b = example_block()
        r = fake_row(b)
        # Only the old rule buys slot 0 at K. Its higher price frees an
        # identical amount in the new rule's envelope. The next refined
        # seat is slot 0, so integer purchasing stops short.
        r["diagnostic"]["prices"][0] = 25
        for f in q.FACTORS:
            cap, offers = q.paired_budget(b, r, "history_flag", f)
            self.assertEqual(F(cap, f.denominator), 170+35*f)
            self.assertEqual(offers["history_flag"]["remainder"], 0)
            self.assertEqual(offers["quota_p"]["fractional_seats"], 2+F(15, 25))
            self.assertEqual(offers["quota_p"]["seats"], 2)
        v = q.paired_totals([b], [r], "history_flag", F(1), True)
        self.assertEqual(v["rules"]["quota_p"]["fractional_seats"], 2.4)
        self.assertEqual(v["rules"]["history_flag"]["fractional_seats"], 2)
        self.assertEqual(v["net"], 1)
        self.assertEqual(v["fractional_net"], 1)

    def test_independent_cumulative_prices_and_no_cross_block_borrowing(self):
        rng = Random(274)
        for i in range(48):
            b = example_block(i) if i % 2 else empty_block(i, i)
            row = fake_row(b)
            prices = [rng.randrange(1, 41) if j in b.pool else 0 for j in range(72)]
            row["diagnostic"]["prices"] = prices
            for v in row["diagnostic"]["measured"]:
                v[0] = rng.randrange(5, 80)
            other = q.CONTROL_COSTS[i % 4]
            for f in q.FACTORS:
                cap, result = q.paired_budget(b, row, other, f)
                totals = {}
                for name in (q.PRIMARY, other):
                    base = 150+q.screen(row, name)[0]
                    totals[name] = [base+f*sum(prices[x] for x in b.orders[name][:k])
                                    for k in range(len(b.pool)+1)]
                ceiling = max(v[b.seats()] for v in totals.values())
                self.assertEqual(ceiling, F(cap, f.denominator))
                for name, xs in totals.items():
                    bought = max(k for k, price in enumerate(xs) if price <= ceiling)
                    cost = xs[bought]
                    self.assertEqual(result[name]["seats"], bought)
                    self.assertEqual(F(result[name]["spent"], f.denominator), cost)
                    extra = 0 if bought == len(b.pool) else F(ceiling-cost, xs[bought+1]-cost)
                    self.assertEqual(result[name]["fractional_seats"], bought+extra)


if __name__ == "__main__":
    unittest.main()
