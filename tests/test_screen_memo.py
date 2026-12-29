"""The supplement may reuse only identical immutable forecast inputs."""
from dataclasses import replace
from types import SimpleNamespace
import unittest

from lab import probability, write_replay
from lab.learn import Frozen
from lab.world import Board, initial, legal
from tools import screen_memo as memo


class MemoTests(unittest.TestCase):
    def setUp(self):
        self.start = initial(Board(("SG",), "A", 3))
        self.actions = legal(self.start)
        self.k = self.start.pose, self.start.left
        self.table = SimpleNamespace(freeze=lambda: Frozen("exact", {self.k: tuple(self.actions)}))

    def test_same_contents_across_copies_and_live_mutation(self):
        original = write_replay.forecast(self.table, self.start, backwards=True)
        with memo.reuse() as cache:
            def evaluate(table):
                return write_replay.forecast(table, self.start, backwards=True)
            self.assertEqual(evaluate(self.table), original)
            self.assertEqual(evaluate(SimpleNamespace(freeze=self.table.freeze)), original)
            self.assertEqual(cache.hits, 1)
            self.actions = ("WAIT",)
            cold = memo.FORECAST(self.table, self.start, backwards=True)
            self.assertEqual(evaluate(self.table), cold)
            self.assertNotEqual(cold, original)
            self.assertEqual(cache.hits, 1)
            self.assertEqual(cache.reset()["calls"], 3)
            self.assertEqual(evaluate(self.table), cold)
            self.assertEqual(cache.hits, 0)

    def test_key_covers_the_board_full_clock_and_ordered_actions(self):
        s = self.start
        p = self.table.freeze()
        original = memo.identity(s, p, True, .02)
        variants = [memo.identity(replace(s, board=Board(("SG",), "B", 3)), p, True, .02),
                    memo.identity(replace(s, left=1), p, True, .02),
                    memo.identity(s, p, True, .03), memo.identity(s, p, False, .02),
                    memo.identity(s, replace(p, clock="pooled"), True, .02),
                    memo.identity(s, Frozen("exact", {self.k: self.actions[::-1]}), True, .02)]
        self.assertEqual(len({original, *variants}), 7)
        p.preferences.clear()
        self.assertEqual(original, memo.identity(s, self.table.freeze(), True, .02))

    def test_eviction_and_error_restoration(self):
        with self.assertRaisesRegex(RuntimeError, "interrupt"):
            with memo.reuse() as cache:
                with self.assertRaisesRegex(ValueError, "already active"):
                    with memo.reuse():
                        self.fail("nested scope allowed")
                for i in range(memo.LIMIT+1):
                    table = SimpleNamespace(freeze=lambda: Frozen("exact", {(self.k[0], 100+i): ("WAIT",)}))
                    write_replay.forecast(table, self.start, backwards=False)
                self.assertEqual(len(cache.tables), memo.LIMIT)
                self.assertEqual(cache.hits, 0)
                raise RuntimeError("interrupt")
        self.assertFalse(cache.tables)
        self.assertIs(write_replay.forecast, memo.FORECAST)
        self.assertIs(probability.step, memo.TRANSITION)

    def test_transition_cache_has_state_and_action_as_keys(self):
        s = self.start
        with memo.reuse() as cache:
            for state in (s, replace(s, left=1)):
                for action in self.actions:
                    self.assertEqual(probability.step(state, action), memo.TRANSITION(state, action))
                    self.assertEqual(probability.step(state, action), memo.TRANSITION(state, action))
            self.assertEqual(cache.reset()["step_reused"], 2*len(self.actions))
            self.assertEqual(cache.reset()["step_calls"], 0)
