from fractions import Fraction
from itertools import product
from statistics import variance
from unittest import TestCase

from tools.check_write_futures import sign
from tools.write_repeat_analysis import analyze_paths, squared_parts, summarize_positions
from tools.write_stress import decode, packed, unpack


class RepeatedPaths(TestCase):
    def test_distinct_products_do_not_clip_negative_estimates(self):
        for sample in ([9, -9], [0, 0, 0], [2, 3, -1, 6, 9, -10], [10, 10, 10]):
            n = len(sample)
            x = [Fraction(v, 10) for v in sample]
            direct = sum(a*b for i, a in enumerate(x) for j, b in enumerate(x) if i != j)/(n*(n-1))
            out = squared_parts(sample, 10)
            self.assertEqual(out["distinct_product"], float(direct))
            self.assertEqual(out["within_variance"], float(variance(x)))
            self.assertEqual(out["second_moment"], float(sum(v*v for v in x)/n))
        self.assertEqual(squared_parts([10, -10], 10)["distinct_product"], -1)
        with self.assertRaises(ValueError):
            squared_parts([0], 1)

    def test_reversed_orientation_and_censoring(self):
        rows = [(100, 0, 100, 0), (0, 100, 0, 100)]
        result = analyze_paths(rows, [1, 128], 100, 128)
        self.assertEqual(result["split_D"], 1)
        self.assertEqual(result["split_F"], 0)
        self.assertEqual(result["abs_mean_E"], 0)
        self.assertEqual(result["abs_E"], 1)
        with self.assertRaisesRegex(ValueError, "before action"):
            analyze_paths(rows, [None, 16], 100, 16)
        x = analyze_paths([(1, 1, 0, 0)]*2, [30, None], 1, 16)
        self.assertEqual(x["action"], 0)
        self.assertEqual(x["D"], 1)
        self.assertEqual(x["E"], 0)

    def test_sign_units_and_tolerance(self):
        self.assertEqual(sign(1, 10**12), "zero")
        self.assertEqual(sign(2, 10**12), "small")
        self.assertEqual(sign(-1, 100), "negative")
        self.assertEqual(sign(1, 100), "positive")
        self.assertEqual(sign(99, 10000), "small")

    def test_generator_reversal_also_preserves_three_action_roundoff(self):
        # random() is an integer in [0,2**53) divided by 2**53.
        # Determine each boundary with the implementation's float operation.
        size = 1 << 53
        for menu in (1, 2, 3, 4):
            starts = [0]
            for rank in range(1, menu):
                lo, hi = 0, size
                while lo < hi:
                    k = (lo+hi)//2
                    if int((k/size)*menu) < rank:
                        lo = k+1
                    else:
                        hi = k
                starts.append(lo)
            starts.append(size)
            counts = [b-a for a, b in zip(starts, starts[1:])]
            self.assertEqual(counts, counts[::-1])
            self.assertEqual(sum(counts), size)
            self.assertLessEqual(max(counts)-min(counts), 1)

    def test_compact_values_reject_modified_metadata_and_extra_rows(self):
        d = 600**25
        trial = [0, 1, 2, d//2, d-1, d]
        block = dict(denominator=d, count=2, seed=17,
                     events=[dict(t=2, rows={"16": [trial, trial[::-1]]})])
        compact = packed(block)
        self.assertEqual(decode(compact), block)
        with self.assertRaises(ValueError):
            unpack(compact["compact"]["events"][0]["rows"]["16"], 1, d)
        compact["compact"]["seed"] += 1
        with self.assertRaisesRegex(ValueError, "checksum"):
            decode(compact)

    def test_bootstrap_preserves_seed_cluster_and_rejects_missing_positions(self):
        p = dict(maps=["a","b"], interventions=[5, 6],
                 bootstrap=dict(seed=123, draws=300, percentiles=[.025, .975]))
        seeds = [1, 2]
        rows = {k: {"effect": (1 if k[1] == "a" else -1)*k[0]}
                for k in product(seeds, p["maps"], p["interventions"])}
        sample = summarize_positions(rows, p, seeds, lambda: None, fields=["effect"])
        self.assertEqual(sample["ci95"]["effect"], [0., 0.])
        rows.pop((2,"a",5))
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            summarize_positions(rows, p, seeds, lambda: None, fields=["effect"])
