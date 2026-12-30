"""Check the actual paid schedule and the measured 5 percent shortcuts."""
from collections import Counter
import unittest
from unittest.mock import patch

from lab.storage import digest
from tools import quota_blind as blind
from tools import quota_cost as costs
from tools import quota_online as paid
from tools import quota_rank as rank
from tools import screen_visible as visible
from tools.screen_capture import boards
from tools.screen_rank import CLOCKS, possible
from tools.write_reference import trajectory


def no_stop(**kwargs):
    pass


class ChargingTests(unittest.TestCase):

    def test_repeat_the_same_selection_for_every_rule(self):
        d = {"selected": {k: {"5": [0, 1, 2]} for k in rank.RULES}}
        runs = []

        def sample(g, name, seed, t, before, records, guard):
            runs.append((name, seed, t))
            return [27, None, 0, 2, "1"*64], dict(frozen=.01, continuation=.02)

        with patch.object(paid, "trajectory", return_value=(dict.fromkeys(CLOCKS), [], {})), \
             patch.object(paid, "audit_one", side_effect=sample):
            outputs, times = paid.audit(list(range(610001, 610009)), 11, d, no_stop)
        paid.verify_audits(11, d, outputs)
        self.assertEqual(len(runs), 39)
        self.assertEqual(sorted(Counter(runs).values()), [13, 13, 13])
        self.assertEqual(len(times["by_rule"]), 13)
        self.assertTrue(all(v["frozen"] == .03 for v in times["by_rule"].values()))
        outputs["random"][2][1] += 1
        with self.assertRaisesRegex(ValueError, "repeated"):
            paid.verify_audits(11, d, outputs)

    def test_zero_budget_executes_no_online_path(self):
        d = {"selected": {k: {"5": []} for k in rank.RULES}}
        with patch.object(paid, "trajectory", side_effect=AssertionError), \
             patch.object(paid, "audit_one", side_effect=AssertionError):
            outputs, times = paid.audit(list(range(610001, 610009)), 77, d, no_stop)
        paid.verify_audits(77, d, outputs)
        self.assertFalse(any(outputs.values()))
        self.assertEqual(times["recreate_facts"], 0)
        self.assertTrue(all(not any(v.values()) for v in times["by_rule"].values()))

    def test_census_rejects_other_data_and_incomplete_blocks(self):
        for values in ([0, 1], [1]*8, dict(seeds=list(range(8)), selections=[])):
            with self.assertRaisesRegex(ValueError, "census process failed"):
                paid.isolated_census(values, no_stop)

    def test_price_design_is_period_and_predecessor_balanced(self):
        sequences = [costs.cycle(i) for i in range(8)]
        for order in sequences:
            self.assertCountEqual(order, costs.RULES)
        for period in zip(*sequences):
            self.assertCountEqual(period, costs.RULES)
        pairs = Counter((u, v) for order in sequences for u, v in zip(order, order[1:]))
        self.assertEqual((len(pairs), set(pairs.values())), (56, {1}))

    def test_partial_only_when_the_identity_can_change(self):
        codes = [-1, 3, 3, 3, 2, 5, 8, 8, 8]
        order = [5, 2, 1, 4, 3, 6, 7, 8]
        self.assertFalse(costs.contested(order, codes, 0))
        self.assertFalse(costs.contested(order, codes, 1))
        self.assertEqual(costs.contested(order, codes, 2), {3})
        self.assertEqual(costs.contested(order, codes, 4), {3})
        self.assertFalse(costs.contested(order, codes, 6))

    def test_m_snapshots_end_at_the_right_draw(self):
        g = boards()[0]
        # Historical development seed. Verify every documented cutoff.
        seen = []
        original = blind.Noise

        class Counted(original):
            def pair(self):
                seen.append(1)
                return super().pair()

        with patch.object(blind, "Noise", Counted):
            stream = blind.stream(g, 610015, no_stop)
            actual = []
            for t in CLOCKS:
                clock, row, _ = next(stream)
                self.assertEqual((clock, len(seen)), (t, t+128))
                actual.append(row)
            _, anchor, _ = next(stream)
            self.assertEqual(len(seen), 6000)
        before, records, reference = trajectory(g, 610015, CLOCKS+blind.ENDS, no_stop)
        self.assertEqual(anchor, digest(reference))
        for t, row in zip(CLOCKS, actual, strict=True):
            points, menus, resets, proof, _ = visible.observe(g, before, records, t, (128,), no_stop)
            self.assertEqual(row, dict(points=[list(points[128])], choices=menus,
                                       resets=resets, proof=proof))

    def test_projection_cannot_read_nontransition_fields(self):
        """Mask all draws and outcome-like attributes of a real historical suffix."""
        g = boards()[1]
        t = 4500
        before, records, _ = trajectory(g, 7310502, (t,), no_stop)
        original = visible.project(g, records, t, 128)

        class Guarded:
            __slots__ = ("real", "model", "source", "n")

            def __init__(self, row):
                self.real, self.model = row.real, row.model
                if row.n == t:
                    self.n, self.source = row.n, row.source

            def __getattr__(self, name):
                raise AssertionError("unexpected field: " + name)

        masked = [None]*t + [Guarded(item) for item in records[t:t+129]]
        hidden = visible.project(g, masked, t, 128)
        self.assertEqual(hidden, original)
        a, b = (visible.replay(before[t], tape, (128,), no_stop)[:3] for tape in (hidden, original))
        self.assertEqual(a, b)
        self.assertTrue(a[1])
        for k in costs.RULES:
            points, flag, changes, checks = costs.replay(before[t], hidden, collect=k in costs.FULL)
            self.assertEqual(points, a[0][128])
            self.assertEqual(flag, possible(a[1]))
            if k in costs.FULL:
                self.assertEqual(changes, a[1])
            self.assertLessEqual(checks, 128)


if __name__ == "__main__":
    unittest.main()
