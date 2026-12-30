"""Counterexamples for interpreting losses and fractional audit capacity."""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction as F
import unittest

from lab import quota_mechanism as m
from lab import quota_stats as q
from tests.quota_examples import empty_block, example_block
from tests.test_quota_lottery import zero_tier


def wrong_order(number=0):
    """The non-target in scene A now has higher p."""
    b = example_block(number)
    p = list(b.probability)
    p[0], p[9] = p[9], p[0]
    order = dict(b.orders)
    for rule in ("quota_p", "history_p", "updated_p", "smooth_p", "weighted", "history_scene_p"):
        order[rule] = tuple(9 if i == 0 else 0 if i == 9 else i for i in order[rule])
    return replace(b, probability=p, orders=order)


def short_of_seats(number=0):
    """Both flags in scene A are targets. Only one seat goes to that scene."""
    b = example_block(number)
    online = list(b.online)
    online[0] = q.denominator(0)//10
    return replace(b, online=online)


class TestMechanisms(unittest.TestCase):
    def test_budget_and_scene_are_different_constraints(self):
        block = example_block()
        bounds = m.resolution([block])
        old = bounds["rules"]["history_flag"]
        new = bounds["rules"]["quota_flag"]
        self.assertEqual((old["block"], old["scene"], old["cell"], old["hits"]), (2, 1, 1, 1))
        self.assertEqual((new["block"], new["scene"], new["cell"], new["hits"]), (2, 2, 2, 0))
        self.assertEqual(bounds["primary_gain"], dict(scene=1, flag=0, ordering=0, total=1))
        constrained = m.capacity(short_of_seats(), q.PRIMARY, 5)
        self.assertEqual((constrained["shortage"], constrained["allocation"]), (1, 0))
        # This miss exhausts scene seats but an extra seat would displace another true hit.
        case = m.examples([short_of_seats()])["quota"]
        self.assertEqual((case["slot"], case["scene_seats"], case["scene_targets"]), (0, 1, 2))
        self.assertEqual(case["wasted_elsewhere"], 0)
        self.assertTrue(case["witness"]["target"])
        self.assertFalse(case["ordering"])

    def test_no_seat_in_a_scene_can_be_a_quota_miss(self):
        b = example_block()
        orders = dict(b.orders)
        orders["quota_p"] = orders["history_p"]
        orders["quota_flag"] = orders["within"] = orders["history_flag"]
        b = replace(b, orders=orders)
        case = m.examples([b])["quota"]
        self.assertEqual((case["slot"], case["scene_seats"], case["next_in_scene"]), (13, 0, 13))
        self.assertEqual(case["scene_extra_needed"], 1)
        self.assertEqual(case["wasted_elsewhere"], 1)
        self.assertFalse(case["witness"]["target"])

    def test_in_cell_miss_and_selection_of_largest(self):
        b = wrong_order()
        locations = m.examples([b])
        item = locations["ordering"]
        self.assertEqual(item["slot"], 9)
        self.assertEqual(item["witness"]["slot"], 0)
        self.assertGreater(item["witness"]["p"], item["candidate"]["p"])
        self.assertEqual(item["cell_seats"], item["cell_targets"])
        self.assertIsNone(locations["quota"])
        bigger = list(b.online)
        bigger[9] = -q.denominator(9)//4
        late = replace(b, number=7, online=bigger)
        self.assertEqual(m.examples([b, late])["ordering"]["absolute"], "1/4")
        self.assertEqual(m.examples([late, replace(late, number=1)])["ordering"]["number"], 1)

    def test_no_forced_case_or_displacement(self):
        self.assertEqual(set(m.examples([empty_block(0, 72)]).values()), {None})
        b = example_block()
        self.assertIsNone(m.examples([b])["ordering"])
        self.assertIsNone(m.examples([b])["quota"])
        self.assertIsNotNone(m.examples([b])["largest_control"])

    def test_map_and_support_accounting_keep_denominator(self):
        blocks = [example_block(), empty_block(1, 72)]
        r = m.robustness(blocks)
        self.assertEqual(r["maps"]["medium"]["net"], 1)
        self.assertEqual(r["without_map"]["medium"]["net"], 0)
        self.assertEqual(r["without_map"]["short"]["contribution_per_100"], 20)
        self.assertEqual(r["slices"]["zero_gap"]["targets"], 2)
        self.assertEqual(r["slices"]["no_support"]["targets"], 0)
        self.assertEqual(r["thresholds"]["pool_equal_excluded"], 32)
        self.assertEqual(r["thresholds"]["target_equal_included"], 2)
        self.assertEqual(m.scenes(blocks)[4]["rules"]["history_flag"]["target_blocks_without_seats"], 1)

    def test_flag_loss_separated_from_missing_scene_seats(self):
        b = zero_tier()
        order = dict(b.orders)
        seq = list(order["history_flag"])
        # Extend the constructed pool so an unflagged slot of the same scene
        # can consume its only seat in the historical zero-score tier.
        g, online = list(b.gap), list(b.online)
        g[21] = online[21] = 0
        for key in order:
            order[key] = (*order[key], 21)
        seq = [21, *seq]
        order["history_flag"] = seq
        order["history_p"] = [21, *b.orders["history_p"]]
        order["history_scene_p"] = [12, *[21 if i == 12 else i for i in b.orders["history_p"]]]
        new = replace(b, gap=g, online=online, orders=order)
        item = m.capacity(new, "history_flag", 5)
        self.assertEqual([item[k] for k in ("shortage", "allocation", "flag", "ordering")], [0, 0, 1, 0])
        self.assertEqual(m.capacity(new, "history_scene_p", 5)["hits"], 1)

    def test_fractional_capacity_only_on_the_next_slot(self):
        b = example_block()
        g, online = list(b.gap), list(b.online)
        g[39] = online[39] = q.denominator(39)//100
        orders = {k: [i for i in v if i != 39] for k, v in b.orders.items()}
        one = replace(b, gap=g, online=online, orders=orders)
        r = m.rounding([one])
        self.assertEqual((r["nominal"], r["spent"], r["unused"]), ("39/20", 1, "19/20"))
        self.assertEqual(F(r["rules"][q.PRIMARY]["fractional_hits"]), F(39, 20))
        self.assertEqual(r["rules"][q.CONTROL]["fractional_hits"], "19/20")
        self.assertEqual(r["fractional_net"], "1")
        self.assertEqual(r["rules"][q.PRIMARY]["integer_hits"], 1)
        self.assertIsNone(m.rounding([empty_block(0)])["fractional_per_100"])

    def test_leave_one_recounts_remaining_seats(self):
        blocks = [example_block(), empty_block(1, 72), empty_block(2, 19)]
        report = m.report(blocks)
        influence = report["leave_one_out"]
        self.assertEqual(influence["valid"], 3)
        self.assertEqual(influence["minimum"]["per_100"], 0)
        self.assertEqual(influence["maximum"]["per_100"], 50)
        self.assertEqual(influence["most_influential"]["omitted"], 1)
        self.assertEqual(influence["most_influential"]["change"], "30")
        self.assertEqual(m.leave_one([blocks[0]])["undefined"], 1)
        self.assertEqual(m.leave_one([empty_block(0)])["valid"], 0)


if __name__ == "__main__":
    unittest.main()
