"""Independent path, integer-value and proposal checks on development identities."""
from random import Random
from unittest import TestCase

from lab.storage import digest
from lab.world import boards
from tools import screen_capture as capture
from tools import screen_online as online
from tools import screen_replica as replica
from tools.screen_original import one_map
from tools.screen_visible import observe
from tools.write_reference import OtherWords, replay, trajectory
from tools.write_runtime import Guard, plan


class Streams(TestCase):
    def test_explicit_word_path(self):
        standard, flat = Random(91), Random(91)
        for i in range(1, 8000):
            self.assertEqual(standard.random(), replica.unit(flat))
            self.assertEqual(standard.randrange(i), replica.slot(flat, i))
        self.assertEqual(standard.getstate(), flat.getstate())

    def test_three_proposal_implementations_do_not_borrow_words(self):
        m, flat = Random(29), Random(29)
        a, b, c = OtherWords(71), Random(71), Random(71)
        for i in range(1600):
            left, right = 1+i % 3, 1+(i//3) % 3
            x, y, extra = replica.coupled(flat, left, right, b)
            words = []
            while True:
                word = m.getrandbits(32)
                words.append(word)
                index = word >> (32-left.bit_length())
                if index < left:
                    break
            before = a.extra
            self.assertEqual(x, index)
            self.assertEqual(a.pick(range(right), words), y)
            self.assertEqual(a.extra-before, extra)
            self.assertEqual(online.choose(words, right, c), (y, extra))
        self.assertEqual(m.getstate(), flat.getstate())
        self.assertEqual(a.getstate(), c.getstate())
        self.assertEqual(b.getstate(), c.getstate())


class ColdRebuild(TestCase):
    def test_development_map_agrees_across_four_paths(self):
        from lab.learn import Learning
        guard = Guard()
        name, seed = "medium", 11
        grid = capture.boards()[1]
        board = boards()[name]
        steps = (1500, 3000, 4500)
        checkpoints = (*steps, *(v+128 for v in steps))
        before, records, anchor = trajectory(grid, seed, checkpoints, guard)
        # The three independent learners read no reference values here.
        a, original = one_map(seed, board, name, Learning(**plan()["learning"]), guard)
        b, flat = replica.pair(replica.Edges(board), seed, name, guard)
        self.assertEqual(a, b)
        self.assertEqual(a, digest(anchor))
        for t, raw, other in zip(steps, original, flat, strict=True):
            points, diff, resets, proof, _ = observe(grid, before, records, t, [128], guard)
            paid, _ = online.audit_one(grid, name, seed, t, before[t], records, guard)
            full = replay(grid, name, seed, t, before[t], records, [0, 128], guard)
            values = [full["numerator"][128][k] for k in ("MM", "MR", "RM", "RR")]
            self.assertEqual(points[128], (values[0], values[2]))
            self.assertEqual(other["values"], values)
            self.assertEqual(raw["values"], values)
            self.assertEqual(diff, other["choices"])
            self.assertEqual(diff, raw["choices"])
            self.assertEqual(proof, raw["column"])
            self.assertEqual(online.proof(full), raw["proof"])
            self.assertEqual(raw["resets"], [resets, other["resets"]])
            self.assertEqual(paid, [values[3], full["first"]["action"], full["extra"],
                                    other["resets"], full["end_q"]["RR"]])
            self.assertEqual(other["q"], paid[-1])
