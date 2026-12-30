"""Tiny finite MDPs for 024. All actions and replay slots are explicit.

The two-step corridor is a teaching example. No seed or study map is used.
"""
from fractions import Fraction as F
from math import ceil
import unittest

from lab.learn import Learning, QTable, experience
from lab.probability import continuation, terminal_mass
from lab.storage import digest, read
from lab.world import Board, JAM, OUT, ROOT, WON, initial, legal, step
from lab.write_fork import q_key
from lab.write_replay import state_key
from tools import check_quota_cold as cold, check_quota_queues as second, screen_rank
from tools import screen_original, screen_replica, write_reference


class TestTwoSteps(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.params = Learning(**read(ROOT/"config/study.json")["learning"])

    def evaluate(self, sequence):
        """Reapply the six writes in four data structures and compare each update."""
        board = Board(("S.G",), "A", 2)
        start = initial(board)
        live = (start, step(start, "E").after)
        table = QTable(self.params)
        room, q = cold.Room(board.data()), {}
        graph = write_reference.Discrete(board.data())
        dense = write_reference.Table(graph)
        edges = screen_replica.Edges(board)
        flat = screen_replica.FlatQ(edges)
        for index, action in sequence:
            s = live[index]
            state = tuple(state_key(s))
            self.assertIn(action, legal(s))
            table.update(experience(s, action))
            cold.learn(room, q, room.moves(state)[action])
            dense.update(graph.rows[graph.id[state]][action])
            choices = edges.actions[edges.states.index(s)]
            flat.put(next(i for i in choices if edges.names[i] == action))
            self.assertEqual(dense.fingerprint(), digest(table.values()))
            self.assertEqual(flat.checksum(), dense.fingerprint())
            self.assertEqual(cold.signature(q), dense.fingerprint())
        self.assertEqual(table.updates, 6)
        self.assertEqual(dense.writes, flat.writes)
        self.assertEqual(dense.writes, table.updates)
        value = screen_original.forward_integer(start, table)
        self.assertEqual(value, cold.frozen(room, q))
        self.assertEqual(value, graph.success(dense))
        self.assertEqual(value, flat.success())
        self.assertAlmostEqual(continuation(table.freeze(), .02)(start), value/600**2, places=14)
        self.assertAlmostEqual(terminal_mass(start, table.freeze(), .02)[WON], value/600**2, places=14)
        return value, dense.fingerprint()

    def crossing(self, explore):
        """At t=1 replay E or write WAIT. Both subsequent queries use the second E."""
        room = cold.Room(dict(grid=["S.G"], target="A", limit=2))
        start = room.start
        east = room.moves(start)["E"]
        wait = room.moves(start)["WAIT"]
        first = cold.Tick((False, .1), east, 1, east, wait, (0,))
        q = {}
        cold.learn(room, q, first.real)
        paid, grid = cold.initialize(room, q, first)
        self.assertEqual(paid["M"]["E"], paid["M"]["WAIT"])
        self.assertEqual(paid["R"]["WAIT"], 0.)
        self.assertAlmostEqual(paid["R"]["E"], -.006975)
        middle = east[-1]
        second_tick = cold.Tick((False, .1), room.moves(middle)["E"], 2, room.moves(middle)["E"],
                                room.moves(middle)["WAIT"], (1 << 30,))
        self.assertIsNone(cold.observe_menu(room, grid, second_tick, 1))
        states = {}
        for k, table in grid.items():
            real = cold.action(room, table, middle, (False, .1))
            self.assertEqual(real, second_tick.source)
            self.assertEqual((real[1], real[-1][-1]), ("E", "won"))
            cold.learn(room, table, real)
            cold.learn(room, table, room.moves(middle)["WAIT"])
            states[k] = room.resume(real)
            self.assertEqual(states[k], start)
        third = {k: cold.action(room, grid[k], states[k], (explore, .1)) for k in ("MM", "RR")}
        self.assertEqual(third["MM"][1], "E")
        self.assertEqual(third["RR"][1], "E" if explore else "WAIT")
        tick = cold.Tick((explore, .1), third["MM"], 2, second_tick.source, second_tick.model, (1 << 30,))
        menu = cold.observe_menu(room, grid, tick, 2)
        self.assertEqual(menu, [2, 2, 3, 2, 0])
        values, hashes = {}, {}
        for k, table in grid.items():
            logged = third[k[1]*2]
            cold.learn(room, table, logged)
            cold.learn(room, table, tick.model)
            writes = [(0, "E"), (0, "WAIT" if k[0] == "M" else "E"), (1, "E"),
                      (1, "WAIT"), (0, logged[1]), (1, "WAIT")]
            values[k], hashes[k] = self.evaluate(writes)
            self.assertEqual(hashes[k], cold.signature(table))
        self.assertEqual(cold.payment(1, 2)["R"],
                         dict(charged=3, real=3, used=2, discarded=1, replay_writes=1, updates=6))
        good, bad = 594*592, 6*592
        self.assertEqual(values, dict(MM=good, MR=good, RM=good, RR=good if explore else bad))
        # The changed exploration draw is never in this record.
        visible = (menu, values["MM"]-values["RM"], hashes["MM"], hashes["RM"])
        return visible, F(values["MM"]-values["RR"], 600**2)

    def test_same_m_only_record_can_hide_two_different_labels(self):
        changed, gap = self.crossing(False)
        matched, zero = self.crossing(True)
        self.assertEqual(changed, matched)
        self.assertEqual(gap, F(348096, 360000))
        self.assertEqual(zero, 0)
        choices = [changed[0]]
        self.assertTrue(screen_rank.possible(choices))
        scale = 2**53
        p = 1-F(ceil(scale*(.28/(1+2/2000))), scale)
        self.assertEqual(screen_rank.split(1, choices), p)
        self.assertEqual(second.probability(1, choices), p)

    def test_terminal_precedence_and_bootstrap_mask(self):
        for cells, actions, terminal, reward in (("SG", ("E",), WON, .99),
                ("SG", ("WAIT",), OUT, -.01), ("SBDG", ("E", "PICK", "OPEN"), JAM, -1.01)):
            with self.subTest(actions=actions):
                board = Board((cells,), "A", len(actions))
                current = initial(board)
                room = cold.Room(board.data())
                for a in actions[:-1]:
                    current = step(current, a).after
                sample = experience(current, actions[-1])
                self.assertEqual((sample.after.status, sample.after.left, sample.reward),
                                 (terminal, 0, reward))
                # A poisoned terminal row would change the result if a bootstrap leaked in.
                table = QTable(self.params)
                table.rows[q_key(sample.after)] = {"WAIT": 1000.}
                self.assertEqual(table.update(sample), reward)
                pair = room.moves(tuple(state_key(current)))[actions[-1]]
                self.assertEqual(pair[-1], tuple(state_key(sample.after)))
                q = {pair[-1]: {"WAIT": 1000.}}
                self.assertIsNone(cold.boot(q, pair))
                self.assertEqual(cold.learn(room, q, pair), reward)
                self.assertEqual(room.resume(pair), room.start)

    def test_early_goal_preserves_all_unused_ticks(self):
        board = Board(("SG",), "A", 2)
        # Uniform at both states, so only WAIT then WAIT loses.
        mass = screen_original.forward_integer(initial(board), QTable(self.params))
        self.assertEqual(mass, 300*600+300*300)
        self.assertEqual(mass, cold.frozen(cold.Room(board.data()), {}))
        self.assertEqual(F(mass, 600**2), F(3, 4))


if __name__ == "__main__":
    unittest.main()
