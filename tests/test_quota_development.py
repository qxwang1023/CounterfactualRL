"""Hand-counted examples for the allocator before collecting any new positions."""
import unittest
from fractions import Fraction as F

from tools.quota_development import (
    Candidate, allocation, block, expected_hits, fit, historical_counts, priority, signed_pairs,
)


class DevelopmentTests(unittest.TestCase):

    def test_pair_contrast_is_invariant_to_permutation(self):
        cell = [Candidate(0, F(1, 4), 0), Candidate(9, F(1, 4), 1),
                Candidate(18, F(1, 2), 1), Candidate(27, F(3, 4), 0)]
        # The first two are tied. One win, two losses, two equal-label pairs.
        self.assertEqual(signed_pairs(cell), -1)
        self.assertEqual(signed_pairs(cell[::-1]), -1)
        self.assertEqual(expected_hits(cell, 0), 0)
        self.assertEqual(expected_hits(cell, 1), 0)
        self.assertEqual(expected_hits(cell, 3), F(3, 2))
        self.assertEqual(expected_hits(cell, 4), 2)

    def test_weight_conservation_and_capacity(self):
        for m in range(1, 9):
            for slope in [F(0), F(3, 5), F(1)]:
                w = F(7, 39)
                costs = [priority(w, slope, m, j) for j in range(1, m+1)]
                self.assertEqual(sum(costs), m*w)
                self.assertEqual(costs, sorted(costs, reverse=True))
                self.assertGreater(costs[-1], 0)
        self.assertEqual(allocation(0, "old", [0, 1, 0], 4, [F(1)]*3, F(0)), {1: 1})
        self.assertEqual(allocation(0, "old", [2, 0], 0, [F(1)]*2, F(0)), {})

    def test_reallocation_can_hurt_while_precision_helps(self):
        # 40 eligible, two seats. Two flagged positions in each of scenes 0 and 5.
        flagged = [Candidate(i, F(1 if i < 9 else 3, 4), int(i >= 9)) for i in (0, 5, 9, 14)]
        fillers = [Candidate(i, F(0), 0) for i in range(40) if i not in (0, 5, 9, 14)]
        b = block("old", 0, flagged + fillers)
        self.assertEqual((len(b.pool), b.seats), (40, 2))
        self.assertEqual(historical_counts(b), {9})
        sizes = list(map(len, b.flags))
        w = [F(1, 5)] + [F(3, 20)]*8
        self.assertEqual(allocation(0, "old", sizes, 2, w, F(0)), {0: 2})
        self.assertEqual(allocation(0, "old", sizes, 2, w, F(3, 5)), {0: 1, 5: 1})
        # In fixed ticket order the two seats select both non-targets.
        self.assertEqual(sum(b.flags[j][0].target for j in (0, 5)), 0)
        self.assertEqual(sum(expected_hits(b.flags[j], 1) for j in (0, 5)), 2)
        # The old allocation buys both candidates either way.
        self.assertEqual(expected_hits(b.flags[0], 2), 1)

    def test_slope_uses_all_eligible_flag_pairs(self):
        columns = [Candidate(i, F(1, 4), 0) for i in range(9)]
        columns += [Candidate(9, F(1, 2), 1), Candidate(18, F(3, 4), 1)]
        model = fit([block("old", 0, columns)])
        self.assertEqual(model.pairs[0], 3)
        self.assertEqual(model.signed[0], 2)
        self.assertEqual(model.weighted_pairs, F(9, 19))
        self.assertEqual(model.slope, F(57, 313))
        self.assertEqual(fit([block("old", 0, columns)]*100).slope, 1)
        columns[0] = Candidate(0, F(1), 0)
        self.assertEqual(fit([block("old", 0, columns)]).slope, 0)

    def test_invalid_old_evidence(self):
        item = Candidate(0, F(1), 1)
        with self.assertRaises(ValueError):
            block("old", 0, [item, item])
        with self.assertRaises(ValueError):
            block("old", 0, [Candidate(0, F(0), 1)])
        with self.assertRaises(ValueError):
            fit([block("old", 0, [item])])


if __name__ == "__main__":
    unittest.main()
