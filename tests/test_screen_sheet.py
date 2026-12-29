"""Label-blind limits on the difference between two equal-length audit lists."""
from itertools import product
from unittest import TestCase

from lab.screen_sheet import reallocations


class Replacements(TestCase):
    def test_enumerate_all_possible_assignments(self):
        pairs = [("0123", "3102"), ("012", "102")]
        data = dict(rules=["weighted", "weighted_flag"], rates=[0, 50, 100],
                    blocks=[dict(orders=pair) for pair in pairs])
        table = reallocations(data)
        self.assertEqual(table["0"], dict(seats=0, changed=0, different_blocks=0))
        self.assertEqual(table["100"], dict(seats=7, changed=0, different_blocks=0))
        self.assertEqual(table["50"], dict(seats=3, changed=2, different_blocks=2))
        gains = []
        for labels in product((0, 1), repeat=7):
            gains.append(labels[0]-labels[3]+labels[4]-labels[5])
        self.assertEqual(max(gains), table["50"]["changed"])
        self.assertEqual(min(gains), -table["50"]["changed"])

    def test_same_set_in_a_different_order_and_repeated_seat(self):
        data = dict(rules=["weighted", "weighted_flag"], rates=[50, 100],
                    blocks=[dict(orders=["abcd", "badc"])])
        self.assertEqual(reallocations(data)["50"]["changed"], 0)
        data["blocks"][0]["orders"][1] = "bbcd"
        with self.assertRaisesRegex(ValueError, "repeated seat"):
            reallocations(data)
