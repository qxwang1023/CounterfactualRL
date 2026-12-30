"""Control the random stream and every shortcut of the second redraw engine."""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from tests.quota_witness import publish_toy
from tools import check_quota_shuffle as q


class TestSeparateShuffle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            cls.ds = publish_toy(Path(tmp).resolve())
        cls.chooser = q.Selector(cls.ds.items, q.facts.queues.coefficients())

    def test_every_draw_and_summary(self):
        self.assertEqual(q.verify(self.ds), {"ticket": 512, "regroup": 512})
        self.assertEqual(q.verify(self.ds, quick=True), {"ticket": 0, "regroup": 0})

    def test_explicit_rejection_matches_reference_stream_including_next_draw(self):
        for n in (0, 1, 2, 3, 16, 72, 10240):
            a, b = Random(31), Random(31)
            x, y = list(range(n)), list(range(n))
            a.shuffle(x)
            q.shuffle(y, b.getrandbits)
            self.assertEqual(x, y)
            self.assertEqual(a.getrandbits(256), b.getrandbits(256))

    def test_repartition_preserves_trajectories_and_scene_ids(self):
        for name in ("ticket", "regroup"):
            seen, belongs = set(), {}
            for j, (order, scenes) in enumerate(self.chooser.blocks(name, q.SERIES[name])):
                self.assertEqual(tuple(scenes), self.ds.items[j].scenes)
                self.assertEqual(len(set(order)), 72)
                self.assertFalse(set(order) & seen)
                for i in order:
                    self.assertEqual(belongs.setdefault(i//9, j), j)
                seen.update(order)
                if name == "ticket":
                    self.assertEqual(set(order), set(range(72*j, 72*j+72)))
                else:
                    self.assertEqual([i % 9 for i in order], [u % 9 for u in self.ds.items[j].blind])
            self.assertEqual(len(seen), 288)
        with self.assertRaisesRegex(ValueError, "redraw seed"):
            list(self.chooser.blocks("ticket", 14513))

    def test_common_denominator_all_possible_marginal_priorities(self):
        w = q.facts.queues.coefficients()
        schedules = q.scaled(w)
        factors = set()
        for s, table in enumerate(schedules):
            for m in range(1, 9):
                for j, v in enumerate(table[m], start=1):
                    exact = w["smooth_flag"][s]*(1+w["slope"]*F(m+1-2*j, m+1))
                    factors.add(v/exact)
        self.assertEqual(len(factors), 1)
        self.assertGreater(factors.pop(), 0)

    def test_scene_ties_old_zero_tier_and_refill_without_replacement(self):
        # Three positive entries per scene in two scenes. Historical weights
        # are all zero, so the three tickets at the front remain the baseline.
        flags = {0, 9, 18, 1, 10, 19}
        p = tuple(F(i//9+1, 5) if i in flags else F(0) for i in range(72))
        labels = tuple(2*(i % 9)+int(i in flags) for i in range(72))
        b = replace(self.ds.items[0], labels=labels, p=p)
        w = dict(history_flag=[F(0)]*9, smooth_flag=[F(1, 10)]*9, slope=F(1, 2))
        chooser = q.Selector([b], w)
        old, refined, new, risk = chooser.choose(range(72), tuple(reversed(range(9))))
        self.assertEqual(old, [0, 1, 2])
        self.assertEqual(refined, [18, 19, 2])
        self.assertEqual(new, [1, 0, 10])
        self.assertEqual(risk, [19, 18, 10])
        self.assertEqual([x % 9 for x in new], [x % 9 for x in risk])

    def test_zero_seats_and_exhausted_flags(self):
        b = self.ds.items[0]
        p = tuple([F(0)]*71+[F(1, 2)])
        labels = tuple(2*(j % 9)+(j == 71) for j in range(72))
        weights = q.facts.queues.coefficients()
        chooser = q.Selector([replace(b, labels=labels, p=p)], weights)
        old, old_p, new, new_p = chooser.choose(range(72), range(9))
        self.assertEqual(old, old_p)
        self.assertEqual(new, [71, 0, 1])
        self.assertEqual(new_p, new)
        self.assertEqual(chooser.choose(range(19), range(9)), ([], [], [], []))


if __name__ == "__main__":
    unittest.main()
