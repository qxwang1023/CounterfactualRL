"""Native-environment checks of dense integer evaluation and the mean change."""
from unittest import TestCase

from lab.learn import Learning, QTable, experience, observe
from lab.world import boards, initial
from lab.write_replay import forecast
from tools.check_write_windows import Exact, accounting, charge


class NativeWindows(TestCase):
    def test_empty_and_changed_policy(self):
        for board in boards().values():
            start = initial(board)
            graph = Exact(start)
            q = QTable(Learning("exact",.45,.97,.28,.04,2000))
            self.assertAlmostEqual(graph.numerator(q)/graph.scale,
                                   forecast(q,start,backwards=True),places=13)
            a = observe(start).actions[0]
            audit = charge(q, experience(start,a))
            self.assertIn(a,audit["best_before"])
            self.assertNotIn(a,audit["best_after"])
            self.assertAlmostEqual(graph.numerator(q)/graph.scale,
                                   forecast(q,start,backwards=True),places=13)

    def test_zero_positions_stay_in_the_denominator(self):
        rows = {"target":[1.,-.5,-.3], "other":[0.,0.,.2], "unchanged":[0.,0.,0.]}
        means = {str(h):dict(abs_E=a/3) for h,a in zip([127,128,129],[1.,.5,.5])}
        scores = accounting(rows,means,"target")
        self.assertEqual(scores["positions"],3)
        self.assertAlmostEqual(scores["step"]["128"]["focus"],-1/6)
        self.assertEqual(scores["step"]["129"]["change"],0.)
        self.assertAlmostEqual(scores["step"]["129"]["rest"],.2/3)
        with self.assertRaises(ValueError):
            accounting({k:v for k,v in rows.items() if k!="unchanged"},means,"target")
