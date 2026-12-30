"""Compare the isolated coordinate simulator to keys/1 and an earlier public cohort."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction as F
from random import Random
from types import SimpleNamespace
import unittest

from lab import quota_mechanism as mechanism
from lab.storage import digest, read
from lab.world import ROOT, boards, initial, legal, step
from lab.write_replay import state_key
from tests.quota_examples import empty_block, example_block
from tools import check_quota_cold as cold
from tools import quota_extremes as case
from tools import screen_original as original


class TestColdSimulator(unittest.TestCase):
    def test_all_reachable_state_action_pairs(self):
        layouts = read(ROOT/"config/maps.json")
        for name, board in boards().items():
            room = cold.Room(layouts[name])
            self.assertEqual(room.start, tuple(state_key(initial(board))))
            seen = {initial(board)}
            pending = list(seen)
            checked = 0
            while pending:
                current = pending.pop()
                state = tuple(state_key(current))
                branches = room.moves(state)
                self.assertEqual(tuple(branches), legal(current))
                for action in branches:
                    move = step(current, action)
                    child = tuple(state_key(move.after))
                    self.assertEqual(branches[action], (state, action, move.reward, child))
                    self.assertEqual(room.resume(branches[action]), room.start if move.after.ended else child)
                    checked += 1
                    if not move.after.ended and move.after not in seen:
                        seen.add(move.after)
                        pending.append(move.after)
            self.assertGreater(checked, 100)

    def test_ties_and_partial_admission_of_rejected_words(self):
        # One word rejected under size 2 yet accepted under size 3.
        options = ["a", "b", "c"]
        selected = cold.right_proposal(options, [2 << 30, 0], Random(77))
        self.assertEqual(selected, ("c", 0))
        spill = Random(55)
        old = spill.getstate()
        chosen, used = cold.right_proposal(options[:2], [3 << 30, 2 << 30], spill)
        reference = Random()
        reference.setstate(old)
        self.assertEqual(chosen, reference.choice(options[:2]))
        self.assertGreaterEqual(used, 1)
        self.assertEqual(spill.getstate(), reference.getstate())

    def test_historical_learner_and_original_forward_values(self):
        old = read(ROOT/"config/screen-lock.json")["design"]["chosen"]
        # Only a public 023 training identity. Never initialize a new 024 learner here.
        seed = old["training"][0]
        self.assertEqual(seed, 8420001)
        guard = cold.f.Watch("historical cold test")
        data, details = cold.recover(seed, 0, (0, 5), guard)
        source, _ = original.rebuild([seed], guard)
        self.assertEqual(data["anchors"], source["anchors"])
        self.assertEqual(len(data["traces"]), 2)
        for j, (row, original_row) in enumerate(zip(data["positions"], source["rows"], strict=True)):
            self.assertEqual(row, {k: original_row[k] for k in row})
            self.assertEqual(details[j]["choices"], original_row["choices"])
        for trace in data["traces"]:
            j = trace["slot"]
            check = case.trace(seed, j, source["rows"][j], details[j]["path"], guard)
            self.assertEqual(digest(trace), digest(check))

    def test_backward_integer_evaluator_and_copies(self):
        room = cold.Room(read(ROOT/"config/maps.json")["short"])
        q = {}
        start = cold.frozen(room, q)
        self.assertGreater(start, 0)
        a = room.moves(room.start)["WAIT"]
        cold.learn(room, q, a)
        retained = q.copy()
        memory = cold.signature(q)
        cold.learn(room, q, a)
        self.assertNotEqual(memory, cold.signature(q))
        self.assertEqual(memory, cold.signature(retained))
        self.assertEqual(F(retained[room.start]["WAIT"]), F(.45*(-.01)))


class TestExtremeCases(unittest.TestCase):
    def test_no_substitute_when_no_target(self):
        rows = [empty_block(0, 72)]
        cases = mechanism.examples(rows)
        links, jobs = case.shortlist(rows, cases)
        self.assertEqual(links, dict.fromkeys(case.CASES))
        self.assertEqual(jobs, {})

    def test_preserve_multiple_case_roles_and_detect_tampering(self):
        block = example_block(7)
        cases = mechanism.examples([block])
        links, tasks = case.shortlist([block], cases)
        self.assertEqual(links["largest_control"]["missed"], 13)
        self.assertEqual(links["largest_control"]["direct_swap_net"], 1)
        self.assertEqual(set(sum(tasks.values(), [])), {0, 13})
        changed = deepcopy(cases)
        changed["largest_control"]["slot"] = 9
        with self.assertRaisesRegex(ValueError, "extreme-case"):
            case.shortlist([block], changed)

    def test_forced_target_for_target_exchange_cannot_gain(self):
        from dataclasses import replace
        b = example_block(12)
        actual = list(b.online)
        actual[0] = cold.f.denominator(0)//20
        more = replace(b, online=actual)
        cases = mechanism.examples([more])
        links, _ = case.shortlist([more], cases)
        self.assertTrue(links["largest_control"]["selected_target"])
        self.assertEqual(links["largest_control"]["direct_swap_net"], 0)

    def test_task_identity_in_the_independent_selector(self):
        block = example_block(0)
        item = cold.f.Item(block.number, block.blind, block.scenes, block.gap, block.online,
                           block.probability, block.codes, block.orders, block.pool, block.targets)
        cases = mechanism.examples([block])
        dataset = SimpleNamespace(items=[item], report={"mechanism": {"cases": cases}},
                                  roster=SimpleNamespace(offset=0))
        links, tasks = cold.subset_expected(dataset)
        direct, chosen = case.shortlist([block], cases)
        self.assertEqual(direct, links)
        self.assertEqual(chosen, {k: sorted(v) for k, v in tasks.items()})


if __name__ == "__main__":
    unittest.main()
