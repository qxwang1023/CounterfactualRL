"""Independent graph, integer evaluator and proposal-stream validation."""
from __future__ import annotations

from fractions import Fraction
from random import Random
from unittest import TestCase

from lab.learn import Frozen, stream
from lab.probability import terminal_mass
from lab.storage import read
from lab.world import ROOT, WON, boards, initial, legal, step
from lab.write_replay import state_key
from tools.write_reference import (BASE, Discrete, OtherWords, Table, WordLog, key_for,
                                   origin, weights)


class IndependentChecks(TestCase):
    def test_every_reachable_row_against_original_engine(self):
        maps = read(ROOT/"config/maps.json")
        for name, board in boards().items():
            graph = Discrete(maps[name])
            reached = {0: initial(board)}
            for s, key in enumerate(graph.states):
                state = reached[s]
                self.assertEqual(state_key(state), list(key))
                self.assertEqual(legal(state), graph.options[s])
                self.assertEqual(graph.is_live[s], not state.ended)
                for action in graph.options[s]:
                    ref = graph.rows[s][action]
                    actual = step(state, action)
                    self.assertEqual(actual.reward, ref.reward)
                    self.assertEqual(state_key(actual.after), list(graph.states[ref.dst]))
                    reached[ref.dst] = actual.after
            self.assertEqual(len(reached), len(graph.states))

    def test_exact_action_weights_and_absorbing_success(self):
        for n in (2, 3, 4):
            for mask in range(1, 2**n):
                best = tuple(i for i in range(n) if (mask >> i) & 1)
                actual = [Fraction(v, BASE) for v in weights(n, best)]
                expected = [Fraction(1, 50*n) + int(i in best)*Fraction(49, 50*len(best))
                            for i in range(n)]
                self.assertEqual(actual, expected)
        spec = dict(grid=["S.G"], target="A", limit=2)
        graph = Discrete(spec)
        self.assertEqual(Fraction(graph.success(Table(graph)), graph.denom), Fraction(1, 6))
        spec["limit"] = 3
        graph = Discrete(spec)
        # First-arrival successes are EE, WAIT E E or E WAIT E.
        p = Fraction(1, 6)+Fraction(1, 12)+Fraction(1, 18)
        self.assertEqual(Fraction(graph.success(Table(graph)), graph.denom), p)

    def test_greedy_ties_and_uniform_missing_rows(self):
        maps = read(ROOT/"config/maps.json")
        for name, board in boards().items():
            graph = Discrete(maps[name])
            table = Table(graph)
            rng = Random(11)
            for i in graph.layers:
                if i % 5:
                    table.values[i] = [rng.choice([0., 0., 1.]) for _ in graph.options[i]]
            from lab.world import Pose
            prefs = {(Pose(*graph.states[i][:5]), graph.states[i][-2]): table.best(i)
                     for i in table.values}
            chance = terminal_mass(initial(board), Frozen("exact", prefs), .02)[WON]
            self.assertAlmostEqual(graph.success(table)/graph.denom, chance, places=12)

    def test_recorded_word_boundaries_and_spill_are_independent(self):
        wordlog = WordLog(key_for(47, "alternative"))
        actual = stream(47, "alternative")
        other = OtherWords(key_for(23, "alternative"))
        for i in range(1, 1001):
            options = list(range(1+i%3))
            x, words = wordlog.pick(options)
            self.assertEqual(actual.choice(options), x)
            self.assertEqual(other.pick(options, words), x)
        self.assertEqual(wordlog.getstate(), actual.getstate())
        self.assertEqual(other.extra, 0)
        other.pick([0, 1], (2 << 30,))
        self.assertGreater(other.extra, 0)
        for n in (1, 2047, 2048, 2049, 4097, 6000):
            for i in range(min(2048, n)):
                self.assertEqual(origin(n, i), max(range(i+1, n+1, 2048)))
