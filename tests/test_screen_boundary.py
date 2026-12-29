"""The privacy challenge itself must detect an attempted read of private information."""
from types import SimpleNamespace
from unittest import TestCase

from tools.screen_boundary import Bounded, Trap, hidden_records


class VisibilityTests(TestCase):
    def test_restricted_accessor(self):
        rows = [SimpleNamespace(n=i, real=i, model=i+1, source=i, draws=[i]) for i in range(10)]
        guarded = Bounded(rows, 3, 2)
        self.assertEqual(len(guarded), 6)
        self.assertEqual(guarded[3].source, 3)
        self.assertEqual(guarded[5].model, 6)
        for index in (0, -1, 2, 6, True, slice(0, 4)):
            with self.assertRaises(AssertionError):
                guarded[index]
        with self.assertRaises(AttributeError):
            getattr(guarded[4], "draws")
        with self.assertRaises(AttributeError):
            getattr(guarded[4], "source")

    def test_lag_zero_contains_a_future_field(self):
        rows = hidden_records("022")
        self.assertEqual(len(rows), 4608)
        future = [v for v in rows.values() if v["initial"]["first_action"] is not None]
        self.assertEqual(len(future), 1652)
        self.assertTrue(all(v["initial"]["h"] == 0 and v["first_action"] > 0 for v in future))
        guarded = Trap(dict(points=[[0, 0]], choices=[]), future[0])
        for name in ("RR", "MR", "seed", "initial", "first_action", "action_R"):
            with self.assertRaises(AssertionError):
                guarded[name]
        self.assertEqual(guarded["points"], [[0, 0]])
