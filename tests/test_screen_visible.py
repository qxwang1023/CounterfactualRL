"""Information cut, accounting and finite-grid counterexamples on historical seeds."""
from dataclasses import fields, replace
from fractions import Fraction
from unittest import TestCase

from lab.storage import read
from lab.world import ROOT
from tools.check_write_match import multiplicity
from tools.screen_visible import Observation, Tape, check_window, observe, project, replay, risk
from tools.write_reference import Discrete, trajectory


class CompatibleChoices(TestCase):
    def test_two_action_hand_count_and_an_exploration_only_record(self):
        # Eight ranks per variate, epsilon 1/4. Both tables explore in two
        # rows of the 8 x 8 grid. The remaining six rows always disagree.
        def count(action):
            return multiplicity(("a", "b"), ("a",), ("b",), action, .25, size=8)
        self.assertEqual(count("a"), (8, 56))
        self.assertEqual(count("b"), (8, 8))
        self.assertEqual(1 - Fraction(*count("a")), Fraction(6, 7))
        self.assertEqual(1 - Fraction(*count("a"))**2, Fraction(48, 49))
        self.assertEqual(1 - Fraction(*count("b")), 0)

    def test_changed_greedy_set_need_not_allow_a_split(self):
        self.assertEqual(risk(1500, []), 0)
        self.assertEqual(risk(1500, [[1, 2, 1, 2, 1]]), 0)
        self.assertGreater(risk(1500, [[1, 2, 1, 2, 0]]), 0)
        # With three legal actions, both greedy lists offer action 0 in
        # their first bin. The reverse coupling moves it to different bins.
        point = [[2, 3, 3, 5, 0]]
        self.assertEqual(risk(1500, point), 0)
        self.assertGreater(risk(1500, point, reverse=True), 0)


class RecordedColumn(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = Discrete(read(ROOT / "config/maps.json")["medium"])
        cls.t = 4500
        cls.before, cls.facts, _ = trajectory(cls.graph, 7310502, (4500, 4628), lambda: None)

    def test_projected_inputs_exclude_private_draws_and_later_frames(self):
        self.assertEqual([f.name for f in fields(Observation)], ["real", "model"])
        self.assertEqual([f.name for f in fields(Tape)],
                         ["step", "answer", "source", "resume", "frames"])
        g, facts, t = self.graph, self.facts, self.t
        window = project(g, facts, t, 128)
        cut = list(facts[:t + 129])
        for i in range(t, len(cut)):
            cut[i] = replace(cut[i], draws=None, words=None, options=None, best=None, priority=None)
        self.assertEqual(window, project(g, cut, t, 128))
        forged = replace(window, frames=(facts[t+1], *window.frames[1:]))
        with self.assertRaisesRegex(ValueError, "unprojected"):
            replay(self.before[t], forged, [128], lambda: None)
        with self.assertRaisesRegex(ValueError, "window"):
            project(g, cut, t, 129)

    def test_reference_column_and_strict_zero_with_positive_risk(self):
        t = self.t
        before = self.before[t].fingerprint()
        points, differences, resets, _, _ = observe(
            self.graph, self.before, self.facts, t, [16, 128], lambda: None)
        # Historical values enter only the verification, after replay.
        counts = read(ROOT / "config/replication-reference.json")["body"]["events"]
        mm, _, rm, _ = counts["medium/7310502/4500"]
        self.assertEqual(points[128], (mm, rm))
        self.assertEqual(mm, rm)
        self.assertGreater(risk(t, differences), 0)
        self.assertGreater(resets, 0)
        self.assertEqual(before, self.before[t].fingerprint())
        short = project(self.graph, self.facts, t, 16)
        values, diff, *_ = replay(self.before[t], short, [16], lambda: None)
        self.assertEqual(diff, [v for v in differences if v[0] <= 16])
        self.assertEqual(points[16], values[16])

    def test_origin_wrap_and_episode_reset_are_checked(self):
        facts = self.facts.copy()
        k = self.t+1
        facts[k] = replace(facts[k], origin=facts[k].origin-2048)
        with self.assertRaisesRegex(ValueError, "source identity"):
            check_window(self.graph, facts, self.t, 128)
        tape = project(self.graph, self.facts, self.t, 128)
        frames = list(tape.frames)
        last = next(i for i, row in enumerate(frames) if not self.graph.is_live[row.real.dst])
        frames[last+1] = frames[last+2]
        with self.assertRaisesRegex(ValueError, "transition or reset"):
            replay(self.before[self.t], replace(tape, frames=tuple(frames)), [128], lambda: None)
