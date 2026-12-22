import itertools
import json
import unittest
from dataclasses import FrozenInstanceError, replace

from lab.world import ACTIONS, JAM, LIVE, OUT, WON, Board, State, boards, initial, legal, step
from lab.oracle import Oracle
from lab.replay import branch, cases, critical, diagnose, play, restore


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.board = boards()["short"]
        self.start = initial(self.board)
        self.oracle = Oracle(self.board)
        self.wrong, self.detour, self.equal = [c["trace"] for c in cases()]
        self.good = "E N PICK E S E E OPEN E E".split()

    def test_wait_only_costs_one_tick_with_slack(self):
        wasted = step(self.start, "WAIT")
        self.assertEqual(wasted.after.pose, self.start.pose)
        self.assertEqual(wasted.after.left, self.start.left - 1)
        self.assertAlmostEqual(wasted.reward, -0.01)
        self.assertEqual(play(wasted.after, self.good).outcome, WON)
        same, replan = branch(self.equal, 2, "WAIT", self.oracle)
        self.assertEqual((self.equal.outcome, same.outcome, replan.outcome), (WON, WON, WON))
        self.assertIsNone(critical(self.equal, self.oracle))

    def test_replay_times_out_but_replan_wins(self):
        same, plan = branch(self.detour, 6, "E", self.oracle)
        self.assertEqual(same.outcome, OUT)
        self.assertEqual(plan.outcome, WON)
        self.assertEqual(same.states[5], self.detour.states[5])
        self.assertEqual(plan.states[6], same.states[6])
        self.assertNotEqual(plan.states[6], self.detour.states[6])
        rows = diagnose(self.detour, self.oracle)
        self.assertEqual(rows[5]["kind"], "recoverable")
        self.assertEqual(critical(self.detour, self.oracle), 12)
        self.assertEqual((rows[11]["left"], rows[11]["after"]), (4, 6))
        self.assertEqual(rows[12]["kind"], "already_unreachable")

    def test_wrong_room_is_irreversible_before_jam(self):
        self.assertEqual(self.wrong.outcome, JAM)
        self.assertEqual(critical(self.wrong, self.oracle), 2)
        committed = self.wrong.states[2]
        self.assertEqual((committed.pose.latch, committed.pose.key), ("B", ""))
        self.assertFalse(self.oracle.feasible(committed))
        self.assertIsNone(self.oracle.plan(committed))
        self.assertIsNone(self.oracle.distance(self.wrong.last))
        self.assertEqual(legal(committed), ("PICK", "WAIT"))
        self.assertNotIn("E", legal(self.wrong.states[1]))
        self.assertIn("OPEN", legal(self.wrong.states[7]))
        self.assertAlmostEqual(self.wrong.transitions[-1].reward, -1.01)
        same, plan = branch(self.wrong, 2, "N", self.oracle)
        self.assertEqual((same.outcome, plan.outcome), ("unfinished", WON))
        self.assertEqual(len(same.actions), len(self.wrong.actions))
        self.assertEqual(len(plan.actions), 10)

    def test_last_step_counts_as_a_win_and_missed_deadline_does_not(self):
        exact = replace(self.board, limit=len(self.good))
        early = replace(exact, limit=exact.limit-1)
        trace = play(initial(exact), self.good)
        self.assertEqual((trace.last.status, trace.last.left), (WON, 0))
        self.assertEqual(Oracle(exact).plan(trace.last), ())
        self.assertTrue(Oracle(exact).feasible(trace.last))
        self.assertAlmostEqual(trace.transitions[-1].reward, 0.99)
        timeout = play(initial(early), self.good)
        self.assertEqual(timeout.outcome, OUT)
        self.assertFalse(Oracle(early).feasible(timeout.last))
        self.assertEqual(Oracle(early).distance(timeout.last), 1)
        self.assertIsNone(critical(timeout, Oracle(early)))

    def test_unsolvable(self):
        board = Board(("S#G",), "B", 5)
        s = initial(board)
        solver = Oracle(board)
        self.assertIsNone(solver.distance(s))
        self.assertIsNone(solver.plan(s))
        self.assertIsNone(critical(play(s, ["WAIT"]*5), solver))

    def test_absorbing_goal_jam_timeout(self):
        for t in (self.equal, self.detour, self.wrong):
            for a in ACTIONS:
                change = step(t.last, a)
                self.assertIs(change.after, t.last)
                self.assertEqual(change.reward, 0)
                self.assertFalse(legal(t.last))
            self.assertEqual(play(t.last, self.good).actions, ())

    def test_invalid_actions_take_time_and_unknown_commands_raise(self):
        for a in ("N", "OPEN", "PICK"):
            result = step(self.start, a)
            self.assertEqual(result.event, "invalid")
            self.assertEqual(result.after, step(self.start, "WAIT").after)
        with self.assertRaises(ValueError):
            step(self.start, "JUMP")

    def test_every_identity_and_split_restoration(self):
        for case in cases():
            trace = case["trace"]
            original = trace.export(37)
            self.assertEqual(restore(json.loads(json.dumps(original))), trace)
            for i, a in enumerate(trace.actions):
                same, _ = branch(trace, i+1, a, self.oracle)
                self.assertEqual(same, trace)
                suffix = play(trace.states[i], trace.actions[i:])
                self.assertEqual(suffix.states, trace.states[i:])
                self.assertEqual(suffix.transitions, trace.transitions[i:])
                for other in ACTIONS:
                    copy, plan = branch(trace, i+1, other, self.oracle)
                    self.assertEqual(copy.states[:i+1], trace.states[:i+1])
                    self.assertEqual(plan.states[i+1], step(trace.states[i], other).after)
                    self.assertEqual(plan.outcome == WON, self.oracle.feasible(plan.states[i+1]))
            self.assertEqual(trace.export(37), original)
        with self.assertRaises(FrozenInstanceError):
            self.start.pose.x = 8

    def test_malformed_imports_and_off_by_one(self):
        for value in (0, len(self.wrong.actions)+1):
            with self.assertRaises(ValueError):
                branch(self.wrong, value, "E", self.oracle)
        for key, bad in (("seed", True), ("environment", "other"), ("actions", ["TELEPORT"])):
            with self.assertRaises(ValueError):
                restore(dict(self.wrong.export(), **{key: bad}))
        corrupt = self.equal.export()
        corrupt["states"][1]["left"] = 0
        with self.assertRaises(ValueError):
            restore(corrupt)

    def test_horizons_and_legal_branch_counts(self):
        for board, minimum in zip(boards().values(), [10, 14, 19], strict=True):
            o = Oracle(board)
            self.assertEqual(o.distance(initial(board)), minimum)
            self.assertEqual(board.limit - minimum, 6)
            counts = {len(legal(State(board, p, board.limit))) for p in o.edges}
            self.assertEqual(counts, {2, 3, 4})
            self.assertEqual(play(initial(board), o.plan(initial(board))).outcome, WON)


class ExhaustiveTests(unittest.TestCase):
    def test_enumerate_every_short_sequence(self):
        # Independent finite enumeration with no action mask or graph memoization.
        for grid, target in [(("S.G", ".#."), "A"), (("SAG",), "A"),
                             (("SADG",), "A"), (("SADG",), "B"), (("S#G",), "A")]:
            board = Board(grid, target, 5)
            s = initial(board)
            solver = Oracle(board)
            first = None
            for n in range(6):
                for seq in itertools.product(ACTIONS, repeat=n):
                    if play(s, seq).outcome == WON and first is None:
                        first = n
                self.assertEqual(solver.feasible(replace(s, left=n)), first is not None)
            self.assertEqual(first, solver.distance(s))

    def test_deadline_dp_including_invalid_actions(self):
        # Independently propagate exact finite-horizon values for all reachable states.
        for board in boards().values():
            solver = Oracle(board)
            previous = set()
            for budget in range(1, board.limit+1):
                current = set()
                for p in solver.edges:
                    s = State(board, p, budget)
                    for action in ACTIONS:
                        nxt = step(s, action).after
                        if nxt.status == WON or (nxt.status == LIVE and nxt.pose in previous):
                            current.add(p)
                            break
                    self.assertEqual(solver.feasible(s), p in current)
                previous = current
