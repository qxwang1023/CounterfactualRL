"""Hand examples and direct uncompressed paired draws for 024."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from fractions import Fraction as F
from random import Random
import unittest

from lab import quota_stats as q
from lab.storage import digest, read
from lab.world import ROOT
from tests.quota_examples import empty_block, example_block


class TestAccounting(unittest.TestCase):
    def test_registered_contrasts(self):
        plan = read(ROOT/"config/quota-plan.json")
        self.assertEqual(plan["rules"], list(q.RULES))
        self.assertEqual(plan["mechanism"]["order"], list(q.FOUR))
        self.assertEqual(plan["mechanism"]["contrasts"],
                         {k: list(v) for k, v in q.CONTRASTS.items() if k != "primary"})
        self.assertEqual(plan["primary"]["rule"], q.PRIMARY)
        self.assertEqual(plan["primary"]["control"], q.CONTROL)
        self.assertEqual(plan["bootstrap"]["seed"], q.SEED)
        self.assertEqual(plan["bootstrap"]["draws"], q.DRAWS)

    def test_hand_interaction_both_paths(self):
        b = example_block()
        self.assertEqual(q.inference_rows([b]), [(2, 2, 1, 1, 0, 2)])
        self.assertEqual(b.targets, {9, 13})
        self.assertEqual(b.found("quota_p"), {9, 13})
        sample = q.bootstrap(q.inference_rows([b]), draws=100)
        actual = {name: v["net"] for name, v in sample["estimates"].items()}
        self.assertEqual(actual, dict(primary=1, allocation_at_lottery=-1, ordering_at_old=0,
                                      allocation_at_p=1, ordering_at_new=2, interaction=2))
        self.assertEqual(q.panel([b], 2)["zero_budget_blocks"], 1)
        self.assertIsNone(q.panel([b], 2)["rules"]["quota_p"]["per_100"])
        self.assertEqual(q.panel([b], 10)["rules"]["history_p"]["hits"], 2)
        primary = q.panel([b], 5)["comparisons"]["primary"]
        self.assertEqual([primary[k] for k in ("gained", "lost", "common", "both_missed")], [1, 0, 1, 0])
        self.assertEqual(primary["swapped_each_way"], 1)
        self.assertEqual(primary["per_100"], 50)

    def test_retains_no_target_blocks_and_seat_floor(self):
        blocks = [example_block(), empty_block(1, 72), empty_block(2, 19)]
        counts = q.summarize_cohort(blocks)
        table = q.panel(blocks, 5)
        self.assertEqual(counts["zero_target_blocks"], 2)
        self.assertEqual(counts["target_seeds"], 1)
        self.assertEqual(counts["targets_per_seed"]["2"], 1)
        self.assertEqual(table["by_seats"], {"0": 1, "2": 1, "3": 1})
        self.assertEqual(table["seats"], 5)
        self.assertEqual(table["comparisons"]["primary"]["per_100"], 20)
        self.assertEqual(table["comparisons"]["primary"]["draws"], 2)
        self.assertEqual(table["rules"]["quota_p"]["recall_pct"], 100)
        self.assertIsNone(q.panel([blocks[1]], 5)["rules"]["quota_p"]["recall_pct"])

    def test_integer_thresholds_on_every_map(self):
        b = empty_block(0, 72)
        for j in (0, 3, 6):
            d = q.denominator(j)
            gaps, online = list(b.gap), list(b.online)
            probability = list(b.probability)
            probability[j] = F(1, 3)
            for sign in (-1, 1):
                gaps[j] = sign*(d//100-1)
                online[j] = sign*d//20
                x = replace(b, gap=gaps, online=online, probability=probability)
                self.assertIn(j, x.targets)
                online[j] -= sign
                self.assertNotIn(j, replace(x, online=online).targets)
                self.assertIn(j, x.targets)  # Constructor took an immutable copy.
                gaps[j] = sign*d//100
                with self.assertRaisesRegex(ValueError, "outside-pool"):
                    replace(x, gap=gaps)

    def test_rejects_moved_seats_and_bad_rosters(self):
        b = example_block()
        for rows in ([], [b], [b, b], [example_block(1), b]):
            with self.assertRaisesRegex(ValueError, "blocks"):
                q.coverage(rows, 2)
        moves = list(b.orders["quota_p"])
        moves[0], moves[1] = moves[1], moves[0]
        with self.assertRaisesRegex(ValueError, "cell"):
            replace(b, orders={**b.orders, "quota_p": moves})
        with self.assertRaisesRegex(ValueError, "split support"):
            replace(b, probability=[F(0)]*72)
        with self.assertRaisesRegex(ValueError, "tickets"):
            replace(b, blind=(False, *range(1, 72)))
        with self.assertRaisesRegex(ValueError, "integer numerators"):
            replace(b, gap=(False, *b.gap[1:]))
        with self.assertRaises(TypeError):
            b.orders["within"] = b.orders["quota_p"]


class TestInference(unittest.TestCase):
    def test_nonconstant_denominator_and_shared_rng(self):
        rows = [(1, 1, 0, 0, 0, 1), (3, 0, 0, 0, 0, 0), (0, 3, 0, 0, 0, 0)]
        count = 320
        g = Random(q.SEED)
        direct = []
        for _ in range(count):
            drawn = [rows[g.randrange(3)] for _ in range(3)]
            direct.append(tuple(map(sum, zip(*drawn))))
        self.assertEqual(list(q.sample_totals(rows, count)), direct)
        sample = q.bootstrap(rows, draws=count)
        self.assertEqual(sample["resampling"], digest(sorted(Counter(direct).items())))
        primary = sample["estimates"]["primary"]
        self.assertEqual(primary["per_100"], 25)
        valid = sorted(F(100*(x[5]-x[2]), x[0]) for x in direct if x[0])
        self.assertLess(len(valid), count)
        self.assertEqual(primary["ci95"]["valid"], len(valid))
        self.assertEqual(primary["ci95"]["limits"], [0, 100])
        self.assertEqual(primary["direction"], "inconclusive")

    def test_all_undefined_and_no_target(self):
        for row, undefined in [((0, 0, 0, 0, 0, 0), 37), ((1, 0, 0, 0, 0, 0), 0)]:
            s = q.bootstrap([row], draws=37)
            self.assertEqual(s["zero_seat_draws"], undefined)
            for v in s["estimates"].values():
                self.assertEqual(v["direction"], "undefined")
                self.assertEqual(v["ci95"]["valid"], 37-undefined)

    def test_repeated_totals_have_no_field_carry(self):
        for b in (1, 8, 11, 37, 1280):
            rows = [(72, 72, 72, 1, 3, 0)]*b
            self.assertEqual(next(q.sample_totals(rows, 1)), tuple(v*b for v in rows[0]))
        for row in [(0, 0, 1, 1, 1, 1), (0, 1, 0, 1, 0, 1), (3, 73, 0, 0, 0, 0), (True, 1, 1, 1, 1, 1)]:
            with self.assertRaises(ValueError):
                q.bootstrap([row], draws=1)

    def test_strict_zero_endpoint_and_exact_linear_interpolation(self):
        ci = q.interval({F(-1): 1, F(1): 20}, 95)
        self.assertEqual(ci["exact"][0], "0")
        self.assertEqual(q.support(ci, seats=3, targets=1), "inconclusive")
        for x, want in ((F(1, 10**14), "positive"), (F(-1, 10**14), "negative")):
            narrow = q.interval({x: 20}, 95)
            self.assertEqual(narrow["limits"], [0, 0])
            self.assertEqual(q.support(narrow, seats=3, targets=1), want)
        hist = {F(-4): 2, F(3): 1, F(5): 2}
        self.assertEqual(q.percentile(hist, F(3, 8)), F(-1, 2))
        self.assertEqual(q.percentile(hist, F(1)), F(5))

    def test_full_draw_count_exact_reversal(self):
        row = q.bootstrap([(2, 1, 1, 0, 1, 0)])
        self.assertEqual(row["draws"], 20000)
        self.assertEqual(row["estimates"]["primary"]["direction"], "negative")
        self.assertEqual(row["estimates"]["primary"]["ci95"]["exact"], ["-50", "-50"])


if __name__ == "__main__":
    unittest.main()
