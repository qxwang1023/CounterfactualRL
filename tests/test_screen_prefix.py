"""Prefix causality, sparse updates and exact ancestor propagation."""
from __future__ import annotations

from itertools import product
from types import SimpleNamespace
from unittest import TestCase

from tools import check_screen_prefix as audit
from tools import screen_prefix as model
from tools.screen_capture import boards
from tools.screen_visible import observe
from tools.write_reference import trajectory


def fork():
    # Both children can win in one step. Swapping their policies can cancel at the root.
    return SimpleNamespace(children=[(1, 2), (3, 4), (3, 4), (), ()],
                           parents=[(), (0,), (0,), (1, 2), (1, 2)], backward=(2, 1, 0),
                           rewards=[(0., 0.), (1., 0.), (1., 0.), (), ()],
                           zeros=((0., 0.), (0., 0.), (0., 0.), (), ()),
                           terminal=[0, 0, 0, 1, 0], denominator=600**2)


def exact(rows):
    def left(row):
        return 300 if row[0] == row[1] else 594 if row[0] > row[1] else 6
    w = left(rows[0])
    return w*left(rows[1]) + (600-w)*left(rows[2])


class SparseEndpoints(TestCase):
    def test_two_changes_with_a_shared_parent_can_exactly_cancel(self):
        graph = fork()
        choices = ((0., 0.), (1., 0.), (0., 1.))
        variants = [list(rows)+[(), ()] for rows in product(choices, repeat=3)]
        for main, other in product(variants, repeat=2):
            shadow = {i: y for i, (x, y) in enumerate(zip(main, other)) if x != y}
            points, (dirty, popped, changed) = model.endpoints(graph, main, shadow)
            self.assertEqual(points, (exact(main), exact(other)))
            self.assertLessEqual(dirty, popped)
            self.assertLessEqual(changed, popped)
            self.assertLessEqual(popped, 3)
        main = [*choices, (), ()]
        points, counts = model.endpoints(graph, main, {1: choices[2], 2: choices[1]})
        self.assertEqual(points[0], points[1])
        self.assertEqual(counts, (2, 3, 2))

    def test_one_different_bootstrap_target_and_row_retirement(self):
        table = model.Columns(fork())
        table.put(1, 0, paired=True, source=1)
        self.assertEqual(table.shadow[1], (0., 0.))
        table.put(0, 0, paired=True)
        self.assertEqual(table.shadow[0], (0., 0.))
        self.assertGreater(table.main[0][0], 0.)
        self.assertEqual(table.observe(7, 0, 1, (0,)), (7, 2, 1, 3, 1))
        table.put(2, 1, paired=True)
        self.assertEqual(table.revisions, 2)
        # The same write rounds two slightly different values to the same result.
        table.shadow[2] = (2**-100, 0.)
        table.put(2, 0, paired=True)
        self.assertNotIn(2, table.shadow)

    def test_exact_same_table_needs_no_second_sweep(self):
        g = fork()
        (mm, rm), work = model.endpoints(g, list(g.zeros), {2: (1., 1.)})
        self.assertEqual((mm, rm), (180000, 180000))
        self.assertEqual(work, (0, 0, 0))


class Limited:
    """Count high-level draws, independently of rejection words."""

    def __init__(self, rng, tag, limit):
        self.count = 0
        self.rng, self.tag, self.limit = rng, tag, limit

    def take(self):
        self.count += 1
        if self.count > self.limit[0]*(2 if self.tag == "behavior" else 1):
            raise AssertionError("future draw")

    def random(self):
        self.take()
        return self.rng.random()

    def randrange(self, width):
        self.take()
        return self.rng.randrange(width)


class PrefixClock(TestCase):
    def test_no_future_draws_at_each_yield_and_no_retroactive_changes(self):
        channels, bound = {}, [0]

        def limited(seed, tag):
            channels[tag] = Limited(model.noise(seed, tag), tag, bound)
            return channels[tag]

        stream = model.stream(model.graph("medium"), 7310502, audit.PIVOTS, audit.LAGS, lambda: None,
                              random_stream=limited)
        saved = {}
        for t in audit.PIVOTS:
            for h in audit.LAGS:
                bound[0] = t+h
                frame = next(stream)
                saved[t, h] = frame
                self.assertEqual((frame.clock, frame.horizon), (t, h))
                self.assertEqual([channels[k].count for k in ("behavior", "source", "alternative")],
                                 [2*(t+h), t+h, t+h])
        self.assertIsNone(next(stream, None))
        direct = model.stream(model.graph("medium"), 7310502, audit.PIVOTS, (128,), lambda: None)
        self.assertEqual(list(direct), [saved[t, 128] for t in audit.PIVOTS])
        with self.assertRaisesRegex(ValueError, "overlapping"):
            next(model.stream(model.graph("short"), 7310502, [1, 9], [8], lambda: None))

    def test_old_m_only_stream_against_full_snapshot_replay(self):
        seed = 610015
        h = audit.LAGS
        stamps = (*audit.PIVOTS, *(t+h[-1] for t in audit.PIVOTS))
        g = boards()[1]
        before, facts, _ = trajectory(g, seed, stamps, lambda: None)
        stream = model.stream(model.graph("medium"), seed, audit.PIVOTS, h, lambda: None)
        for t in audit.PIVOTS:
            values, menus, resets, *_ = observe(g, before, facts, t, h, lambda: None)
            for lag in h:
                frame = next(stream)
                self.assertEqual(frame.points, values[lag])
                self.assertEqual(frame.source_age, t-facts[t].origin)
                self.assertEqual([list(x) for x in frame.menus], [r for r in menus if r[0] <= lag])
            self.assertEqual(frame.resets, resets)
        self.assertIsNone(next(stream, None))

    def test_impossible_receipt_and_changed_scope(self):
        sample = dict(training=list(range(8)), secondary_blocks=[])
        valid = dict.fromkeys(audit.FIELDS, 0)
        valid.update(frames="a"*64, settings=1, positions=72, endpoints=72,
                     full_updates=72*257, shadow_updates=72, dense_states=5)
        self.assertEqual(audit.total([valid], sample)["positions"], 72)
        for bad in ({"shadow_updates": 71}, {"reevaluated": 6}, {"longest_source_age": 2048},
                    {"changed_suffixes": 1}, {"unexpected": 1}, {"block": False}, {"frames": "0"}):
            with self.assertRaises(ValueError):
                audit.total([{**valid, **bad}], sample)
