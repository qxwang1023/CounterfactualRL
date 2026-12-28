from random import Random
from unittest import TestCase

from lab.storage import read
from lab.world import ROOT
from tools.write_reference import Discrete, Table
from tools.write_time_engine import Incremental, describe, forward, gap, moment, parents


class IntermediateTimes(TestCase):
    def test_equality_under_ties_early_success_and_late_failure(self):
        rng = Random(11991)
        for layout in read(ROOT/"config/maps.json").values():
            g = Discrete(layout)
            q = Table(g)
            incr = Incremental(g, q, parents(g))
            self.assertEqual(incr.values[0], g.success(q))
            self.assertEqual(incr.values[0], forward(g, q))
            self.assertTrue(any(state[-1] == "won" and state[-2] > 0 for state in g.states))
            self.assertTrue(any(state[-1] == "timeout" for state in g.states))
            for n in range(160):
                index = rng.choice(g.layers)
                edge = rng.choice(tuple(g.rows[index].values()))
                q.update(edge)
                if n % 5 == 0:
                    # Deliberately introduce or remove ties without touching a parent.
                    q.values[index] = [rng.randrange(2) for _ in q.values[index]]
                value = incr.update(index, q)
                self.assertEqual(value, forward(g, q))
                self.assertEqual(value, g.success(q))
            self.assertGreater(incr.revised, 0)

    def test_transient_during_real_write_does_not_count_as_a_full_step(self):
        errors = [0, 5, 0, -9, 2, 0, 5, 5, 6, 5, 0, 0, 5]
        info = describe(errors, 100, (0,2,3,6), primary=3)
        self.assertEqual(info["first_any"], moment(1))
        self.assertEqual(info["first"], 2)
        self.assertEqual(info["first_large"], 3)
        self.assertEqual(info["large_steps"], 3)
        self.assertEqual(info["large_spells"], 2)
        self.assertEqual(info["primary_spell"], [3,4])
        self.assertEqual(info["temporary_large"], 2)
        self.assertEqual(info["neighborhood"], [.02,.05,.06])
        self.assertEqual(info["large_at"], [3,6])
        self.assertEqual(info["peak_after_step"], 4)

    def test_window_censoring_and_zero(self):
        info = describe([0]*1025, 1)
        for key in ("first", "last", "first_large", "first_any", "peak_after_step", "primary_spell"):
            self.assertIsNone(info[key])
        self.assertEqual(info["large_steps"], 0)
        self.assertEqual(gap([3,3,1,1]), 0)
        self.assertEqual(gap([3,0,3,0]), 6)
        self.assertEqual(moment(0), {"h":0, "stage":"initial"})
        self.assertEqual(moment(2), {"h":1, "stage":"model"})
        self.assertEqual(moment(3), {"h":2, "stage":"real"})
        with self.assertRaises(ValueError):
            describe([0]*1024, 10)
        with self.assertRaises(ValueError):
            describe([1]*1025, 10)

    def test_equal_mass_propagation_can_hide_policy_changes(self):
        g = Discrete(read(ROOT/"config/maps.json")["short"])
        q = Table(g)
        idx = next(s for s in g.layers if g.states[s][-2] == 1 and
                   not any(g.states[d][-1] == "won" for d in g.targets[s]))
        incr = Incremental(g, q, parents(g))
        before = incr.values[0]
        q.values[idx] = [1.] + [0.]*(len(g.targets[idx])-1)
        self.assertEqual(incr.update(idx, q), before)
        self.assertEqual(incr.revised, 1)
        self.assertEqual(incr.values[0], forward(g,q))
