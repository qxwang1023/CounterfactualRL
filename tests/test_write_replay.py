"""The future tape fixes samples, never a learner's precomputed TD."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from lab.learn import experience
from lab.world import Board, initial
from lab.write_fork import Arm, check_trainer, q_key
from lab.write_replay import (CELLS, ObservedQ, OnlinePath, apply_pair, check_stream, collect, diagnose,
                              run_event)
from tests.test_write_fork import trainer


def guard():
    pass


def snapshot(native, t):
    while native.real < t-1:
        native.tick()
    before = Arm.copy_of(native)
    before.start()
    return before


class ReplayControls(TestCase):
    def test_crossed_columns_recompute_bootstrap(self):
        s = initial(Board(("S.G",), "A", 2))
        real = experience(s, "E")
        pending = snapshot(trainer(s.board), 1)
        qs = {name: Arm.copy_of(pending).q for name in CELLS}
        for name, q in qs.items():
            q.rows.clear()
            q.update(experience(real.after, "E" if name[0] == "M" else "WAIT"))
        paths = []
        for name in ("MM", "RR"):
            actual = ObservedQ(qs[name])
            actual.update(real)
            paths.append(OnlinePath([], actual.audit, {}, {}))
        apply_pair(qs, *paths, 0, real, real)
        for name in CELLS:
            self.assertAlmostEqual(qs[name].rows[q_key(s)]["E"],
                                   .18996075 if name[0] == "M" else -.0045, places=15)
        self.assertNotEqual(paths[0].audit[0][-1], paths[1].audit[0][-1])

    def test_graph_controls_and_no_evaluation_during_training(self):
        t = trainer("short", 11)
        before = snapshot(t, 60)
        untouched = Arm.copy_of(before)
        with patch("lab.write_replay.terminal_mass", side_effect=AssertionError), \
                patch("lab.write_replay.continuation", side_effect=AssertionError):
            source, a, b = collect(before, "short", 11, [0, 16], guard, anchor=t)
        out = diagnose(before, source, a, b, [0, 16], guard, backwards=True)
        zero, delayed = out["points"]
        self.assertEqual(zero["MM"], zero["MR"])
        self.assertEqual(zero["RR"], zero["RM"])
        self.assertEqual(delayed["h"], 16)
        self.assertEqual(out["checks"], dict(self_updates=64, crossed_updates=64, backward_cells=8))
        self.assertEqual(len(a.ticks), 16)
        check_trainer(before, untouched)
        b.audit[17] = b.audit[16]
        with self.assertRaisesRegex(ValueError, "self replay mismatch at RR, update offset 18"):
            diagnose(before, source, a, b, [0, 16], guard)

    def test_rejects_reordered_missing_or_shifted_experiences(self):
        t = trainer("short", 11)
        before = snapshot(t, 10)
        _, path, other = collect(before, "short", 11, [0, 16], guard)
        path.ticks[1], path.ticks[2] = path.ticks[2], path.ticks[1]
        with self.assertRaisesRegex(ValueError, "broken real sequence"):
            check_stream(path, before, guard)
        path.ticks.pop()
        with self.assertRaisesRegex(ValueError, "incomplete online"):
            check_stream(path, before, guard)
        item = other.ticks[0]
        other.ticks[0] = replace(item, query=replace(item.query, inserted=item.query.inserted+1))
        with self.assertRaisesRegex(ValueError, "wrong source"):
            check_stream(other, before, guard)

    def test_same_write_resets_and_zero_horizon(self):
        t = trainer(Board(("SG",), "A", 1))
        before = snapshot(t, 1)
        for letter in ("M", "R"):
            out = run_event(before, "tiny", 11, [0, 16, 128], guard, backwards=True,
                            writes=(letter, letter))
            self.assertTrue(out["source"]["reset"])
            self.assertIsNone(out["decision"])
            self.assertEqual(out["tapes"]["M"], out["tapes"]["R"])
            self.assertEqual(len(set(out["end_q"].values())), 1)
        out = run_event(before, "tiny", 11, [0], guard, backwards=True)
        self.assertEqual(out["points"][0]["h"], 0)
        self.assertEqual(out["checks"]["self_updates"], 0)
