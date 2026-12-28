"""Controls for the C1 fork. All training seeds here are historical development seeds."""
from fractions import Fraction
from random import Random
from unittest import TestCase

from lab.learn import CAPACITY, Learning, Trainer, select
from lab.storage import read
from lab.world import Board, ROOT, boards, initial
from lab.write_fork import (Arm, C1, check_trainer, future_streams, inserted_at,
                            paired_ranks, paired_tick, split)


def trainer(layout="short", seed=11):
    board = boards()[layout] if isinstance(layout, str) else layout
    return Trainer(board, seed, Learning(**read(ROOT/"config/study.json")["learning"]), C1)


class Scripted:
    def __init__(self, *values):
        self.values = list(values)

    def getrandbits(self, k):
        if k != 32:
            raise AssertionError(k)
        return self.values.pop(0) << 30


class Pairing(TestCase):
    def test_reversed_behavior_keeps_even_the_finite_float_rank_probabilities(self):
        # Random.random() outputs multiples of 2^-53. Baseline int(tie*n) is monotone,
        # so locating every rank boundary counts the entire grid with no sampling.
        from tools.write_reference import Discrete
        lengths = set()
        for board in read(ROOT/"config/maps.json").values():
            graph = Discrete(board)
            for i in graph.layers:
                lengths.update(range(1,len(graph.options[i])+1))  # possible greedy subsets
        self.assertEqual(lengths, {1,2,3,4})
        size = 1 << 53
        for n in lengths:
            options = tuple(range(n))
            bounds = []
            for rank in range(n+1):
                lo, hi = 0, size
                while lo < hi:
                    mid = (lo+hi)//2
                    if select(options, options, .02, .5, mid/size) < rank:
                        lo = mid+1
                    else:
                        hi = mid
                bounds.append(lo)
            counts = [hi-lo for lo,hi in zip(bounds,bounds[1:])]
            self.assertEqual(sum(counts), size)
            self.assertEqual(counts, counts[::-1])
            self.assertLessEqual(max(counts)-min(counts),1)

    def test_exact_conditional_marginals_all_menu_sizes(self):
        # The high two bits of each fresh proposal are uniform in {0,1,2,3}.
        # Ignore proposals both reject. Upon one acceptance the remaining
        # independent draws, whether shared or overflow, are uniform.
        for n in (1, 2, 3):
            for m in (1, 2, 3):
                mass = [[Fraction() for _ in range(m)] for _ in range(n)]
                for word in range(4):
                    i, j = (word >> (2 - size.bit_length()) for size in (n, m))
                    if i >= n and j >= m:
                        continue
                    a = [i] if i < n else range(n)
                    b = [j] if j < m else range(m)
                    for x in a:
                        for y in b:
                            mass[x][y] += Fraction(1, 4*len(a)*len(b))
                total = sum(map(sum, mass))
                self.assertEqual([sum(row)/total for row in mass], [Fraction(1, n)]*n)
                self.assertEqual([sum(column)/total for column in zip(*mass)], [Fraction(1, m)]*m)

    def test_r_rejection_does_not_borrow_next_m_word(self):
        class Last:
            def randrange(self, limit):
                return limit-1
        a, b = Scripted(2, 0), Scripted(2, 0)
        self.assertEqual(paired_ranks(a, b, Last(), 3, 2), (2, 1))
        self.assertEqual(a.values, [0])
        self.assertEqual(b.values, [0])
        self.assertEqual(paired_ranks(a, b, Last(), 2, 2), (0, 0))
        a, b = Scripted(2, 3, 0, 1), Scripted(2, 3, 0, 1)
        self.assertEqual(paired_ranks(a, b, Last(), 2, 3), (0, 2))
        self.assertEqual(a.values, [1])
        self.assertEqual(b.values, [1])

    def test_original_choice_and_generator_state(self):
        a, b, spill, native = Random(37), Random(37), Random(11), Random(37)
        for t in range(9000):
            n, m = 1 + t % 3, 1 + (t//3) % 3
            i, j = paired_ranks(a, b, spill, n, m)
            self.assertEqual(i, native.choice(tuple(range(n))))
            self.assertLess(j, m)
            if n == m:
                self.assertEqual(i, j)
        self.assertEqual(a.getstate(), native.getstate())
        self.assertEqual(b.getstate(), native.getstate())


class Branch(TestCase):
    def test_ring_insertion_wrap_and_wrong_replacement(self):
        t = trainer()
        for _ in range(CAPACITY):
            t.tick()
        branch = Arm.copy_of(t)
        branch.start()
        branch.settle(branch.ask_native())
        t.tick()
        check_trainer(t, branch)
        self.assertEqual(inserted_at(2049, 0), 2049)
        self.assertEqual(inserted_at(2049, 1), 2)
        self.assertEqual(inserted_at(4500, 0), 4097)
        self.assertEqual(inserted_at(4500, 403), 4500)
        self.assertEqual(inserted_at(4500, 404), 2453)
        branch.buffer[0], branch.buffer[1] = branch.buffer[1], branch.buffer[0]
        with self.assertRaisesRegex(ValueError, "replay ring"):
            check_trainer(t, branch)

    def test_reset_pending_and_double_charge(self):
        t = trainer(Board(("SG",), "A", 1))
        snapshot = Arm.copy_of(t)
        move = snapshot.start()
        self.assertTrue(move.sample.after.ended)
        self.assertEqual(snapshot.s, move.sample.state)
        self.assertEqual(snapshot.episodes, 0)
        self.assertEqual((snapshot.q.updates, snapshot.sim), (1, 0))
        with self.assertRaisesRegex(ValueError, "unsettled tick"):
            snapshot.start()
        m, r, q = split(snapshot)
        self.assertNotEqual(q.answer.action, q.entry.sample.action)
        self.assertEqual(m.s, initial(t.board))
        self.assertEqual(m.episodes, 1)
        self.assertEqual(m.s, r.s)
        self.assertEqual((r.sim, r.replays, r.q.updates), (1, 1, 2))
        self.assertEqual(snapshot.sim, 0)
        self.assertEqual(snapshot.q.updates, 1)
        self.assertEqual(t.real, 0)
        t.tick()
        check_trainer(t, m)
        m.s = move.sample.after  # intentional omission of reset
        with self.assertRaisesRegex(ValueError, "environment"):
            check_trainer(t, m)
        snapshot.ask_native()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            snapshot.ask_native()

    def test_equal_writes_and_mutable_state_isolation(self):
        t = trainer()
        for _ in range(83):
            t.tick()
        saved = Arm.copy_of(t)
        saved.start()
        untouched = Arm.copy_of(saved)
        for option in ("M", "R"):
            a, b, _ = split(saved, (option, option))
            check_trainer(a, b)
            spill = future_streams(a, b, 11, "short", saved.real, 0)
            for _ in range(64):
                left, right = paired_tick(a, b, spill, reverse=True)
                self.assertEqual(left, right)
                check_trainer(a, b)
            check_trainer(saved, untouched)
            self.assertIsNot(a.q.rows, b.q.rows)
            self.assertIsNot(a.q.covered, b.q.covered)
            self.assertIsNot(a.buffer, b.buffer)
            self.assertIsNot(a.rng, b.rng)
            a.q.rows[next(iter(a.q.rows))]["WAIT"] = 1e6
            self.assertNotEqual(a.q.rows, b.q.rows)

    def test_r_continues_without_skipping_simulation(self):
        t = trainer("medium", 23)
        before = Arm.copy_of(t)
        before.start()
        m, r, _ = split(before)
        self.assertEqual(m.bill(), dict(real=1, charged=1, used=1, discarded=0, replay_writes=0, updates=2))
        self.assertEqual(r.bill(), dict(real=1, charged=1, used=0, discarded=1, replay_writes=1, updates=2))
        spill = future_streams(m, r, 23, "medium", 1, 0)
        t.tick()
        for n in range(2, 131):
            a, b = paired_tick(m, r, spill)
            self.assertEqual(a.query.slot, b.query.slot)
            self.assertEqual((m.sim, r.sim, r.replays, r.q.updates), (n, n, 1, 2*n))
            t.tick()
        check_trainer(t, m)
