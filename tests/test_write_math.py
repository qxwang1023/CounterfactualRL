"""Small hand controls. No stored study outcomes or training seeds."""
from fractions import Fraction
import unittest

from lab.learn import Learning, QTable, experience, key, observe
from lab.probability import continuation, terminal_mass
from lab.world import Board, JAM, OUT, Pose, State, WON, initial

PARAMS = Learning("exact", .45, .97, .28, .04, 2000)


def row(q, s):
    return q.rows[key(observe(s), "exact")]


class HandControls(unittest.TestCase):
    def test_two_paths_from_one_paid_alternative(self):
        # Only E, E wins. After E at time 2 the unseen time-1 row has W, E, WAIT.
        s = initial(Board(("S.G",), "A", 2))
        real = experience(s, "E")
        answer = experience(s, "WAIT")
        for name, second, values, success in (
            ("M", answer, (-.0045, -.0045), Fraction(1, 6)),
            ("R", real, (-.006975, 0.), Fraction(1, 300)),
        ):
            with self.subTest(write=name):
                q = QTable(PARAMS)
                q.update(real)
                q.update(second)
                for a, value in zip(("E", "WAIT"), values, strict=True):
                    self.assertAlmostEqual(row(q, s)[a], value, places=15)
                policy = q.freeze()
                self.assertAlmostEqual(terminal_mass(s, policy, .02)[WON], float(success), places=15)
                self.assertAlmostEqual(continuation(policy, .02)(s), float(success), places=15)
                self.assertEqual(q.updates, 2)

    def test_same_future_sample_different_bootstrap(self):
        s = initial(Board(("S.G",), "A", 2))
        real = experience(s, "E")
        for action, target in (("E", .18996075), ("WAIT", -.0045)):
            q = QTable(PARAMS)
            q.update(experience(real.after, action))
            q.update(real)
            self.assertAlmostEqual(row(q, s)["E"], target, places=15)

    def test_all_three_terminal_kinds_ignore_even_occupied_successor_row(self):
        board = Board(("SADG",), "B", 4)
        jam = State(board, Pose(1, 0, "A", False, "A"), 2)
        start = initial(Board(("SG",), "A", 1))
        for s, a, status, expected in (
            (start, "E", WON, .4455), (start, "WAIT", OUT, -.0045),
            (jam, "OPEN", JAM, -.4545)
        ):
            with self.subTest(status=status):
                q = QTable(PARAMS)
                item = experience(s, a)
                self.assertEqual(item.after.status, status)
                q.rows[key(observe(item.after), "exact")] = {"WAIT": 10000.}
                q.update(item)
                self.assertAlmostEqual(row(q, s)[a], expected, places=15)
