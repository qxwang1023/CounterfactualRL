"""Lossless display transport. The queue packet must not carry outcome columns."""
from copy import deepcopy
from unittest import TestCase

from lab import screen_wire as wire
from tools.screen_dispatch import prepare, public_row


class Boundaries(TestCase):
    def setUp(self):
        self.rows = [public_row(i, 0, [], 128) for i in range(72)]
        self.rows[6].update(gap=-wire.DENOMINATORS[2]+1, choices=[[128, 2, 1, 2, 1]])
        self.order, self.packet = prepare(24, self.rows, 128)

    def send(self, **options):
        return wire.pack(self.rows, self.order, self.packet["lotteries"], **options)

    def test_lossless_nonfloating_values_and_copies(self):
        out = self.send()
        self.assertEqual(set(out), {"choices", "gaps", "horizon", "reverse", "lotteries"})
        self.assertEqual(out["gaps"], [[6, str(-600**25+1)]])
        self.rows[6]["choices"][0].append(2)
        self.assertEqual(out["choices"], [[6, [[128, 2, 1, 2, 1]]]])
        self.assertEqual([wire.ALPHABET.index(x) for x in out["lotteries"][0]], self.order)
        self.assertEqual(len(set(wire.ALPHABET)), 72)

    def test_forbidden_data_cannot_enter_serialized_input(self):
        backup = deepcopy(self.rows)
        for params in [dict(first_action=None), dict(step=1500.), dict(gap=False), dict(map=True),
                       dict(choices=[[4, 3, 1, 2, 0, 4]]), dict(choices=[[4, 3, 1, 2, True]]),
                       dict(choices=[[129, 2, 1, 2, 1]])]:
            with self.subTest(fields=params):
                self.rows = deepcopy(backup)
                self.rows[3].update(params)
                with self.assertRaises(ValueError):
                    self.send()
        self.rows = backup
        with self.assertRaises(ValueError):
            self.send(horizon=64)
        with self.assertRaises(ValueError):
            self.send(reverse=1)
        with self.assertRaises(ValueError):
            wire.encode([False, *range(1, 72)])
        with self.assertRaises(ValueError):
            wire.encode([*range(71), 0])
