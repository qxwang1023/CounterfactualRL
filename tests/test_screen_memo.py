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


class ExecutionLedger(unittest.TestCase):
    def test_interruptions_do_not_count_prior_units_twice(self):
        from tools.check_screen_memo import attempts
        log = [dict(prefix=0, end=1, seconds=3, timeout=2, reuse=False),
               dict(prefix=1, end=1, seconds=2, timeout=2, reuse=True),
               dict(prefix=1, end=2, seconds=4, timeout=None, reuse=True)]
        self.assertEqual(attempts(log, 1, [1, 4]), ([2, 2], 9))
        for replacement in (dict(prefix=0), dict(reuse=False), dict(seconds=3), dict(timeout=3)):
            with self.assertRaises(ValueError):
                attempts(log[:-1]+[{**log[-1], **replacement}], 1, [1, 4])

    def test_reuse_counts_are_strict(self):
        from tools.check_screen_memo import verify_stats
        row = dict(calls=864, reused=640, step_calls=3000, step_reused=2300)
        verify_stats(row)
        for field, value in (("calls", 863), ("reused", True), ("reused", 864), ("step_calls", 2300)):
            with self.assertRaisesRegex(ValueError, "counts"):
                verify_stats({**row, field: value})

    def test_cold_proof_binds_only_the_correct_pair(self):
        from tools.check_screen_memo import cold_proof
        task = dict(number=7, part=1)
        changes = [[17, 9], [18, 12], [35, 6], [36, 11]]
        data = dict(registration="x", inputs={"seal": "y"}, blocks={"7": {"changed": changes}})
        info = dict(cold="a"*64, worst=0.)
        proof = cold_proof(task, data, info)
        changes[0][1] = changes[-1][1] = 0
        self.assertEqual(cold_proof(task, data, info), proof)
        self.assertNotEqual(cold_proof(task, data, {**info, "cold": "b"*64}), proof)
        changes[2][1] = 0
        self.assertNotEqual(cold_proof(task, data, info), proof)
