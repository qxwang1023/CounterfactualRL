from hashlib import sha256
import unittest
from time import perf_counter

from lab.design import Method
from lab.learn import Frozen, Learning, Trainer, key, observe
from lab.probability import continuation
from lab.replay import play
from lab.storage import read
from lab.world import ROOT, boards, initial
from tools.drift import UpdateLog, first_difference, restore_preference, switches
from tools.history import recover


class SourceDiffTests(unittest.TestCase):
    def test_replacements_inserts_and_deletions_reconstruct_bytes(self):
        base = b"alpha\nold\nskip\nend\n"
        target = "alpha\n中文\nend\nnew\n".encode()
        h = sha256(target).hexdigest()
        index = {h: dict(file="example.py", base=sha256(base).hexdigest(),
                         changes=[[1, 2, "中文\n"], [2, 3, ""], [4, 4, "new\n"]])}
        self.assertEqual(recover("example.py", h, base, index), target)
        self.assertEqual(recover("example.py", h, target, {}), target)
        for wrong in (b"", base[:-1]):
            with self.assertRaises(ValueError):
                recover("example.py", h, wrong, index)
        with self.assertRaises(ValueError):
            recover("example.py", h, base, {})
        index[h]["changes"][0][2] = "invalid\n"
        with self.assertRaises(ValueError):
            recover("example.py", h, base, index)
        index[h]["changes"][0][1] = 3
        with self.assertRaises(ValueError):
            recover("example.py", h, base, index)


class DriftTests(unittest.TestCase):
    def test_restore_only_the_preference_before_divergence(self):
        s0 = initial(boards()["short"])
        left = play(s0, ("E", "N", "PICK"))
        right = play(s0, ("E", "S", "PICK"))
        self.assertEqual(first_difference(left, right), 2)
        with self.assertRaises(ValueError):
            first_difference(left, left)
        k = key(observe(left.states[1]), "exact")
        a = Frozen("exact", {k: ("N",)})
        b = Frozen("exact", {k: ("S",), key(observe(s0), "exact"): ("E",)})
        restored = restore_preference(a, b, left.states[1])
        self.assertEqual(restored.preferences[k], ("N",))
        self.assertEqual(restored.preferences[key(observe(s0), "exact")], ("E",))
        self.assertEqual(b.preferences[k], ("S",))

    def test_logged_and_plain_training_agree_after_each_real_step(self):
        board = boards()["short"]
        params = Learning(**read(ROOT / "config/study.json")["learning"])
        method = Method.parse("B2T")
        observed, plain = [Trainer(board, 11, params, method) for _ in range(2)]
        observed.q = UpdateLog(params)
        for _ in range(250):
            self.assertEqual(observed.tick(), plain.tick())
        early = observed.q.freeze()
        s0 = initial(board)
        exact_at_ticks = {}
        q0 = observed.q.updates
        for tick in range(251, 263):
            observed.q.begin_tick(tick)
            self.assertEqual(observed.tick(), plain.tick())
            self.assertEqual(observed.q.values(), plain.q.values())
            exact_at_ticks[plain.q.updates-q0] = continuation(plain.q.freeze(), 0.02)(s0)
        journal = observed.q.entries
        self.assertEqual(sum(event["source"] == "replay" for _, event in journal), 8)
        _, curve = switches(journal, early, observed.q.freeze(), key(observe(s0), "exact"),
                            s0, 0.02, perf_counter()+15)
        self.assertEqual(len(curve), 21)
        for idx, probability in exact_at_ticks.items():
            self.assertAlmostEqual(curve[idx], probability, places=13)
