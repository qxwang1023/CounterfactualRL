"""Numerical and structural tests for the descriptive robustness supplement."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import quota_robustness as calc, quota_stats as stats
from lab.storage import canonical, digest
from tests.quota_examples import empty_block, example_block
from tests.quota_witness import publish_toy
from tools import check_quota_robustness as check, quota_evidence as evidence
from tools import quota_robustness as produce
from tools.quota_seal import Schedule


class ExactCounts(unittest.TestCase):
    def test_exhaustive_small_samples(self):
        for length in range(1, 6):
            for row in product((-2, 0, 1), repeat=length):
                expected = Counter(map(sum, product(row, repeat=length)))
                self.assertEqual(calc.ordered_counts(row), expected)
                self.assertEqual(check.convolve(row, lambda: None), expected)
                self.assertEqual(check.last_draw(row, lambda: None), expected)

    def test_nontrivial_rank_interpolation(self):
        record = calc.distribution([-1, 1], [1, 1])
        self.assertEqual(record["sign"], {"negative": "0.25", "zero": "0.5", "positive": "0.25"})
        self.assertEqual(record["intervals"]["ci95"]["exact"], ["-185/2", "185/2"])
        # Only the simulation error relative to the supplied Monte Carlo limits is reported.
        trial = dict(net=0, ci95=dict(exact=["-100", "90"]), ci99=dict(exact=["-100", "100"]))
        paired = calc.distribution([-1, 1], [1, 1], trial)
        self.assertEqual(paired["intervals"]["ci95"]["minus_registered"], ["15/2", "5/2"])
        self.assertEqual(paired["intervals"]["ci99"]["exact"], ["-197/2", "197/2"])
        self.assertEqual(check.limits({-2: 1, 0: 2, 2: 1}, 2, F(1, 40)), [F(-185, 2), F(185, 2)])

    def test_missing_denominator_draws_and_variable_budget(self):
        empty = calc.distribution([0, 0], [0, 0])
        self.assertEqual(empty["support_size"], 0)
        self.assertIsNone(empty["intervals"])
        self.assertTrue(all(v is None for v in empty["sign"].values()))
        mixed = calc.distribution([0, 1], [0, 1])
        self.assertEqual(mixed["valid_support"], [1, 2])
        self.assertEqual(mixed["sign"], {"negative": "0", "zero": "0", "positive": "1"})
        self.assertIsNone(mixed["intervals"])
        unequal = calc.distribution([-1, 1], [1, 3])
        self.assertEqual(unequal["sign"], calc.distribution([-1, 1], [1, 1])["sign"])
        self.assertIsNone(unequal["intervals"])

    def test_strict_sign_and_degenerate_vectors(self):
        self.assertEqual(calc.ordered_counts([-2]*7), {-14: 7**7})
        self.assertEqual(calc.distribution([0]*4, [3]*4)["sign"]["zero"], "1")
        self.assertNotEqual(calc.probability(1, 1280**1280), "0")
        for sample, budgets in (([], []), ([False], [1]), ([1], [0]), ([1], [False]),
                                ([7], [3]), ([1, 1], [1])):
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                calc.distribution(sample, budgets)


class MapConstraints(unittest.TestCase):
    def test_only_joint_constraint_causes_loss(self):
        # Two seats (short early, medium late), goals on the crossed scenes.
        old = empty_block(0, 40)
        order = (0, 5, *(i for i in range(40) if i not in {0, 5}))
        scores = list(old.probability)
        online = list(old.online)
        for j in (0, 2, 3, 5):
            scores[j] = F(1, 2)
        for j in (2, 3):
            online[j] = stats.denominator(j)//20
        block = stats.Block(0, old.gap, online, scores, old.blind, old.scenes,
                            {k: order for k in stats.RULES})
        rows = calc.ceilings([block])
        for row in rows.values():
            self.assertEqual(row["ceilings"], dict(block=2, map=2, time=2, scene=0, cell=0, hits=0))
            self.assertEqual(row["mean_loss"], dict(map="1", time="1"))
            self.assertEqual(row["map_first"], [0, 2])
            self.assertEqual(row["time_first"], [0, 2])

    def test_restrict_full_queue_before_cutoff(self):
        block = empty_block(0, 72)
        self.assertEqual(block.selected("history_flag"), (0, 1, 2))
        # None of the three existing seats is in the retained map.
        isolated = calc.map_subset([block], 4)
        self.assertEqual(isolated["maps"], ["long"])
        self.assertEqual((isolated["eligible"], isolated["seats"], isolated["unused_twentieths"]),
                         (24, 1, 4))
        mixed = calc.map_subset([example_block(0), empty_block(1)], 7)
        self.assertEqual(mixed["hits"]["quota_p"], 2)
        self.assertEqual(mixed["zero_budget_blocks"], 1)
        self.assertEqual(mixed["net"]["primary"], 1)
        for mask in (0, False, 8):
            with self.assertRaises(ValueError):
                calc.map_subset([block], mask)

    def test_published_mixed_budget_copy_and_resigned_errors(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            ds = publish_toy(base/"config")
            s = ds.roster
            schedule = Schedule(s.registration, s.experiment, s.training, s.timed, s.original, s.offset)
            proof = produce.run(root=base, schedule=schedule, create=True)
            self.assertEqual(produce.run(root=base, schedule=schedule), proof)
            self.assertEqual(canonical(check.f.public(base/"config", "diagnostics")), canonical(proof))
            for direct in (False, True):
                receipt = check.verify(ds, proof, direct=direct)
                self.assertEqual((receipt["blocks"], receipt["effects"], receipt["subsets"]), (4, 12, 7))
            for path in (("subsets", 0, "order_digest"), ("subsets", 3, "seats"),
                         ("ceilings", "history_p", "mean_loss", "map"),
                         ("resampling", "estimates", "primary", "frequencies"), ("results",)):
                changed = deepcopy(proof)
                target = changed["body"]
                for k in path[:-1]:
                    target = target[k]
                target[path[-1]] = digest("changed")
                changed["sha256"] = digest(changed["body"])
                with self.subTest(path=path), self.assertRaises(ValueError):
                    check.verify(ds, changed)
            observed = deepcopy(ds.docs["results"])
            observed["body"]["experiment"] = digest("other study")
            observed["sha256"] = digest(observed["body"])
            data = evidence.published(schedule, base/"config", root=base)
            with self.assertRaisesRegex(ValueError, "changed"):
                produce.reconstruct(data, observed, root=base)


if __name__ == "__main__":
    unittest.main()
