"""Fail closed at each 024 checkpoint. Exercise both implementations."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.storage import digest, write
from tests.quota_examples import fixture, synthetic_schedule
from tools import check_quota_queues as ref
from tools import quota_rank as rank
from tools import quota_seal as seal
from tools import screen_rank as old


def replay(schedule, docs, through="paid"):
    return ref.replay(docs, through, schedule.registration, schedule.experiment,
                      schedule.training, schedule.offset)


def accept(schedule, docs, through="paid"):
    chain = seal.Chain(schedule)
    for stage in seal.STAGES:
        chain.accept(stage, docs[stage])
        if stage == through:
            return chain
    raise RuntimeError("invalid stage")


class TestIndependentArithmetic(unittest.TestCase):
    def test_all_masks_actions_and_cut_points(self):
        combinations = 0
        for size in range(2, 5):
            for mask in range(1, 1 << size):
                for other in range(1, 1 << size):
                    if mask == other:
                        continue
                    for action in range(size):
                        combinations += 1
                        for h, clock in ((1, 1500), (36, 3000), (128, 4500)):
                            choices = [[h, size, mask, other, action]]
                            want = old.split(clock, choices)
                            self.assertEqual(ref.supports(choices), bool(want))
                            self.assertEqual(ref.probability(clock, choices), want)
                            self.assertEqual(ref.compact(want), old.compact(want))
        self.assertEqual(combinations, 978)

    def test_full_length_exact_counts_and_float_rounding(self):
        rows = [[h, 2, 1, 2, 0] for h in range(1, 129)]
        value = ref.probability(3000, rows)
        self.assertLess(value, 1)
        self.assertEqual(float(value), 1.0)
        self.assertEqual(value, old.split(3000, rows))
        self.assertEqual(ref.compact(value), old.compact(value))
        self.assertEqual(ref.probability(1500, []), 0)
        self.assertFalse(ref.supports([[1, 2, 1, 2, 1]]))

    def test_paired_offers_and_zero_tier_against_incremental_solver(self):
        coeff = ref.coefficients()
        self.assertEqual(coeff["history_flag"], old.HISTORY)
        self.assertEqual(coeff["smooth_flag"], rank.BASE)
        self.assertEqual(coeff["slope"], rank.SLOPE)
        for n in range(31):
            # Deterministic irregular capacities exercise exhausted scenes.
            scenes = ref.reg.permutations(10000+n, "scene")
            codes = [2*(i % 9)+int((i+n) % 7 < n % 8) if (5*i+n) % 11 else -1
                     for i in ref.reg.permutations(10000+n, "blind")]
            self.assertEqual(ref.allocation(codes, scenes, coeff), rank.allocate(codes, scenes))


class TestGateChain(unittest.TestCase):
    def test_schedule_validation(self):
        s = synthetic_schedule(2)
        self.assertEqual(s.index(10031), 0)
        self.assertEqual(s.task("rank", 10032)["seeds"], list(range(8, 16)))
        for change in (dict(training=s.training[:-1]), dict(training=(1,)*8),
                       dict(original=(10031,)), dict(timed=(18,)), dict(offset=True),
                       dict(experiment=s.registration)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(s, **change)
        for op in (lambda: s.task("audit", 0), lambda: s.task("visible", False),
                   lambda: s.task("screen", 10031), lambda: s.task("original", 10031)):
            with self.assertRaises(ValueError):
                op()

    def test_whole_blocks_and_zero_budget(self):
        sizes = (0, 19, 20, 39, 40, 59, 60, 72)
        s, docs, data = fixture(sizes)
        chain = accept(s, docs)
        counts = replay(s, docs)
        k = sum(x//20 for x in sizes)
        self.assertEqual((counts["eligible"], counts["seats"], counts["paid"]),
                         (sum(sizes), k, 13*k))
        self.assertLess(counts["distinct"], counts["paid"])
        for n, size in zip(s.numbers, sizes, strict=True):
            self.assertEqual(chain.entry("seats", n)["budgets"]["5"], size//20)
            self.assertEqual(chain.entry("paid", n)["purchases"], 13*(size//20))
            for p, (_, source) in data[n].items():
                chain.check_receipt(p, n, source)
                with self.assertRaisesRegex(ValueError, "conflicts with seal"):
                    chain.check_receipt(p, n, digest("different"))

    def test_no_precision_calls_or_R_reads_before_each_seal(self):
        s, docs, _ = fixture()
        with patch.object(ref, "probability", side_effect=AssertionError), \
                patch.object(old, "split", side_effect=AssertionError):
            subset = {"seats": docs["seats"]}
            self.assertEqual(replay(s, subset, "seats")["seats"], 3)
            accept(s, subset, "seats")
        with patch.object(ref, "check_paid", side_effect=AssertionError), \
                patch.object(seal, "rebuild_payments", side_effect=AssertionError):
            subset = {k: docs[k] for k in ("seats", "queues")}
            self.assertEqual(replay(s, subset, "queues")["orders"], 13)
            accept(s, subset, "queues")

    def test_order_cross_links_and_persistence(self):
        s, docs, _ = fixture((20, 72))
        chain = seal.Chain(s)
        with self.assertRaisesRegex(ValueError, "seal order"):
            chain.accept("queues", docs["queues"])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            for stage in seal.STAGES:
                path = folder/seal.filename(stage)
                write(path, docs[stage])
                chain.load(folder, stage)
                self.assertEqual(chain.signature(stage), docs[stage]["sha256"])
            write(path, docs["paid"], pretty=True)
            with self.assertRaisesRegex(ValueError, "noncanonical"):
                chain.load(folder, "paid")
        changed = deepcopy(docs)
        changed["seats"]["body"]["blocks"][1]["receipts"]["prefix"] = digest("other")
        changed["seats"]["sha256"] = digest(changed["seats"]["body"])
        for check in (accept, replay):
            with self.assertRaises(ValueError):
                check(s, changed)

    def test_both_checkers_reject_resigned_contradictions(self):
        s, docs, _ = fixture()
        for stage, where, replacement in (
                ("seats", ("budgets", "5"), 4),
                ("seats", ("number",), 1),
                ("seats", ("inputs", "future"), []),
                ("seats", ("quotas", "quota_flag", "2", 0), 9),
                ("seats", ("receipts", "visible"), digest("other tape")),
                ("queues", ("members", "2", "history_flag", 0), 72),
                ("queues", ("members", "5", "quota_p", 0), True),
                ("queues", ("members", "10", "weighted", 0), -1),
                ("queues", ("decision",), digest("other decision")),
                ("paid", ("purchases",), 38),
                ("paid", ("observations", 0, 1), 1),
                ("paid", ("observations", 0, 2), 1),
                ("paid", ("observations", 0, 6), digest("other table"))):
            changed = deepcopy(docs)
            part = changed[stage]["body"]["blocks"][0]
            for key in where[:-1]:
                part = part[key]
            part[where[-1]] = replacement
            changed[stage]["sha256"] = digest(changed[stage]["body"])
            for check in (accept, replay):
                with self.subTest(stage=stage, where=where, check=check.__name__), self.assertRaises(ValueError):
                    check(s, changed, stage)

    def test_missing_or_duplicate_purchase(self):
        s, docs, _ = fixture()
        for duplicate in (False, True):
            changed = deepcopy(docs)
            rows = changed["paid"]["body"]["blocks"][0]["observations"]
            if duplicate:
                rows.append(rows[0])
            else:
                rows.pop()
            changed["paid"]["sha256"] = digest(changed["paid"]["body"])
            for check in (accept, replay):
                with self.assertRaises(ValueError):
                    check(s, changed)


if __name__ == "__main__":
    unittest.main()
