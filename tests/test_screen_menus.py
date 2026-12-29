"""Regression tests for the timing supplement's matched M-only passes."""
from collections import Counter
from types import SimpleNamespace
import unittest

from lab.storage import read
from tools import screen_menus as menus
from tools import screen_rank as rank
from tools.screen_visible import Observation, Tape


class Graph:
    denom = 10000
    options = ((0, 1),)
    reset = [0]

    def __init__(self):
        self.visits, self.writes, self.gap = [], [], 10

    def success(self, table):
        self.writes.append(table.n)
        return 5000 if table.first == "answer" else 5000-self.gap


class Stub:
    def __init__(self, graph):
        self.graph = graph
        self.n = 0

    def copy(self):
        return Stub(self.graph)

    def update(self, edge):
        if self.n == 0:
            self.first = edge
        self.n += 1

    def best(self, state):
        self.graph.visits.append((self.first, self.n, state))
        return (0,) if self.first == "answer" else (0, 1)


class Menus(unittest.TestCase):
    def setUp(self):
        frames = tuple(Observation(SimpleNamespace(action=int(h == 0), dst=0), "model")
                       for h in range(128))
        self.tape = Tape(1500, "answer", "source", 0, frames)

    def test_equal_writes_different_menu_work(self):
        for rule, steps in zip(menus.RULES, (128, 2, 2, 0), strict=True):
            g = Graph()
            before = Stub(g)
            points, changes, score = menus.replay_one(before, self.tape, rule, 0)
            self.assertEqual(points, (5000, 4990))
            self.assertEqual(len(changes), 128 if rule == "weighted" else 0)
            self.assertEqual(len(g.visits), 2*steps)
            self.assertEqual(before.n, 0)
            self.assertEqual(g.writes, [257, 257])
            if rule == "weighted":
                self.assertEqual(score, rank.WEIGHTS[0]*rank.split(1500, changes))
            else:
                self.assertEqual(score, rank.WEIGHTS[0] if rule == "weighted_flag" else rank.HISTORY[0])

    def test_zero_history_needs_no_menu(self):
        g = Graph()
        tape = Tape(3000, "answer", "source", 0, self.tape.frames)
        _, changes, score = menus.replay_one(Stub(g), tape, "history_flag", 1)
        self.assertEqual((g.visits, changes, score), ([], [], 0))
        self.assertEqual(g.writes, [257, 257])

    def test_exact_one_point_still_pays_for_replay(self):
        for rule in menus.RULES:
            g = Graph()
            g.gap = 100
            _, _, score = menus.replay_one(Stub(g), self.tape, rule, 0)
            self.assertIsNone(score)
            self.assertEqual(g.writes, [257, 257])

    def test_balanced_order(self):
        plan = read(menus.ROOT / menus.PLAN)
        sequence = menus.balanced_orders(plan, 64)
        self.assertEqual(len(sequence), 64)
        for slot in zip(*sequence, strict=True):
            self.assertEqual(Counter(slot), {r: 16 for r in menus.RULES})
        counts = Counter(p for row in sequence for p in zip(row, row[1:]))
        self.assertEqual(counts, {(a, b): 16 for a in menus.RULES for b in menus.RULES if a != b})
        plan["cycles"] = [list(range(i, 4))+list(range(i)) for i in range(4)]
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            menus.balanced_orders(plan, 64)

    def test_pairwise_differences_and_strict_wins(self):
        def case(x, y):
            return dict(ns={k: [x, 0] if k == "weighted" else [y, 1] for k in menus.RULES})
        summary = menus.summarize([case(10, 5), case(80, 80), case(15, 16), case(40, 30)])
        self.assertEqual(summary["weighted_flag"],
                         dict(wall_ns=131, process_ns=4, median_saved_ns=2.5, faster=2))
        self.assertEqual(summary["weighted"]["faster"], 0)

    def test_swapped_timing_job_and_corrupt_clock_are_rejected(self):
        rules = list(menus.RULES)
        row = dict(number=7, order=rules, queue="a"*64, replay="b"*64, ns={k: [5, 3] for k in rules})
        entry = dict(queues={"128": "a"*64})
        menus.verify_row(row, 7, rules, entry)
        with self.assertRaisesRegex(ValueError, "misbound"):
            menus.verify_row(row, 9, rules, entry)
        row["ns"]["weighted"][1] = -1
        with self.assertRaisesRegex(ValueError, "nanosecond"):
            menus.verify_row(row, 7, rules, entry)
