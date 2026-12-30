"""Conditional ticket and seed regrouping with unequal, floored block budgets."""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction as F
from hashlib import sha256
from random import Random
import unittest

from lab import quota_sensitivity as redraw
from lab import quota_stats as stats
from lab.storage import read
from lab.world import ROOT
from tests.quota_examples import capture, empty_block, example_block
from tests.test_quota_lottery import zero_tier
from tools import quota_rank as rank
from tools import quota_blind as blind
from tools import screen_rank as prior
from tools.screen_capture import projected


def mixed(size, n):
    rows = projected(capture(size, variant=n), 128)
    blind_order = blind.lottery(n, "blind")
    first = blind.offer_packet(n, rows)
    allocated = rank.assign(first)
    data = rank.rank(blind.precision_packet(n, rows, allocated))
    orders = {key: [blind_order[i] for i in seq] for key, seq in data["orders"].items()}
    risk = [F(0)]*72
    for slot in orders["history_flag"]:
        risk[slot] = prior.split(rows[slot]["step"], rows[slot]["choices"])
    gaps = [row["gap"] for row in rows]
    observed = [stats.denominator(i)//20 if p and i % 3 == 1 else gaps[i] for i, p in enumerate(risk)]
    return stats.Block(n, gaps, observed, risk, blind_order, first["scenes"], orders)


def score(blocks):
    return redraw.Ranker(blocks, prior.HISTORY, rank.BASE, rank.SLOPE)


def slow(blocks, ids, scene_order):
    labels = [blocks[i//72].codes[i % 72] for i in ids]
    p = [blocks[i//72].probability[i % 72] for i in ids]
    locked = rank.allocate(labels, list(scene_order))
    k = locked["seats"]["5"]
    scored = sorted((i for i, c in enumerate(labels) if c >= 0), key=lambda i: -p[i])
    result = []
    for tag in ("history_flag", "quota_flag"):
        order = locked["orders"][tag]
        for positions in (order, rank.refill(order, scored, labels)):
            result.append([ids[i] for i in positions[:k]])
    return tuple(result)


class ConditionalAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blocks = [mixed(v, 10012+i) for i, v in enumerate([0, 17, 20, 39, 40, 57, 60, 72])]
        cls.engine = score(cls.blocks)

    def test_keys_and_design(self):
        p = read(ROOT/"config/quota-plan.json")["diagnostics"]["reshuffle"]
        for name, seq in redraw.TRIALS.items():
            self.assertEqual(p[name+"_trials"], [seq.start, seq.stop-1])
            self.assertEqual(p[name+"_label"], redraw.LABELS[name])
            self.assertEqual(len(seq), 512)
            with self.assertRaises(ValueError):
                redraw.key(name, seq.stop)
        self.assertEqual(redraw.dense_ranks([F(0), F(1), F(1)-F(1, 2**160), F(1)]), (0, 2, 1, 2))

    def test_reproduce_the_original_queues_and_zero_tier(self):
        self.engine.verify(self.blocks)
        special = [example_block(), replace(zero_tier(), number=1), empty_block(2, 72)]
        score(special).verify(special)
        self.assertFalse(hasattr(self.engine, "targets"))
        self.assertFalse(hasattr(self.engine, "seeds"))
        with self.assertRaisesRegex(ValueError, "panel"):
            self.engine.verify(self.blocks[1:])

    def test_all_nine_positions_travel_together(self):
        b = self.engine.count
        rng = Random(int(sha256(b"quota-regroup-024|14513").hexdigest(), 16))
        expected = list(range(b*8))
        rng.shuffle(expected)
        rows = self.engine.panels("regroup", 14513)
        identity = []
        for block, slots in zip(self.blocks, rows, strict=True):
            restored = [None]*72
            for j, i in zip(block.blind, slots, strict=True):
                restored[j] = i
            for base in range(0, 72, 9):
                values = restored[base:base+9]
                seed = values[0]//9
                self.assertEqual(values, [9*seed+j for j in range(9)])
                identity.append(seed)
        self.assertEqual(identity, expected)

    def test_ticket_order_is_global_per_trial(self):
        rng = Random(int(sha256(b"quota-ticket-024|14001").hexdigest(), 16))
        for j, slots in enumerate(self.engine.panels("ticket", 14001)):
            perm = list(range(72))
            rng.shuffle(perm)
            self.assertEqual(slots, [j*72+i for i in perm])

    def test_crosscheck_on_irregular_capacities(self):
        facts = redraw.outcome_vector(self.blocks)
        counts = {k: set() for k in redraw.TRIALS}
        for name, seq in redraw.TRIALS.items():
            for trial in (*seq[:5], seq[-1]):
                hits, k = [0]*4, 0
                queues = list(self.engine.redraw(name, trial))
                for n, rows in enumerate(self.engine.panels(name, trial)):
                    expected = slow(self.blocks, rows, self.blocks[n].scenes)
                    self.assertEqual(queues[n], expected)
                    k += len(expected[0])
                    for r, order in enumerate(expected):
                        hits[r] += sum(facts[i] for i in order)
                actual = redraw.trial_totals(self.engine, name, trial, facts)
                self.assertEqual(actual, [trial, k, *hits])
                counts[name].add(k)
        self.assertEqual(counts["ticket"], {sum(b.seats() for b in self.blocks)})
        self.assertGreater(len(counts["regroup"]), 1)

    def test_empty_and_partial_trial_lists(self):
        summary = redraw.report([empty_block(0)], prior.HISTORY, rank.BASE, rank.SLOPE)
        for name, table in summary.items():
            item = table["estimates"]["primary"]
            self.assertEqual(item["per_100"]["valid"], 0)
            self.assertEqual(item["net"]["zero"], 512)
            with self.assertRaisesRegex(ValueError, "incomplete"):
                redraw.summarize(name, table["rows"][:-1])
        bad = [[i, 1, 0, 0, 0, 1] for i in redraw.TRIALS["ticket"]]
        bad[10][1] = 2
        with self.assertRaisesRegex(ValueError, "membership"):
            redraw.summarize("ticket", bad)


if __name__ == "__main__":
    unittest.main()
