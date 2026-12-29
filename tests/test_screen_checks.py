import unittest
from types import SimpleNamespace

from lab import screen_sheet
from tools.screen_checks import changed_seats
from tools.screen_rank import RATES
from tools.screen_read import Queue


def unit(order, flag, positives):
    pool = tuple(range(len(order)))
    assert set(pool) == set(order) == set(flag)
    q = Queue(0, "128", 128, pool, (), (), {}, dict(weighted=order, weighted_flag=flag), ())
    return SimpleNamespace(queue=q, positive=set(positives))


class ChangedTests(unittest.TestCase):
    def setUp(self):
        ordered = tuple(range(20))
        self.blocks = [unit(ordered, ordered[::-1], (0, 1, 19)),
                       unit(ordered[::-1], ordered, (1,)),
                       unit(ordered, ordered, (0, 19))]
        self.bound = screen_sheet.reallocations(dict(
            rates=RATES, rules=["weighted", "weighted_flag"],
            blocks=[{"orders": [u.queue.orders["weighted"], u.queue.orders["weighted_flag"]]}
                    for u in self.blocks]))
        self.curve = {}
        for rate in RATES:
            size = 20*rate//100
            def total(k):
                return sum(len(u.positive.intersection(u.queue.orders[k][:size])) for u in self.blocks)
            self.curve[str(rate)] = dict(audits=size*len(self.blocks), hits=total("weighted"),
                                         controls=dict(weighted_flag=dict(hits=total("weighted_flag"))))

    def test_cancel_identical_slots_and_preserve_both_directions(self):
        z = changed_seats(self.blocks, self.bound, self.curve)
        self.assertEqual(z["10"], dict(changed=4, retained=2, seats=6, common_hits=1, primary_only=2, flag_only=2,
                                       different_blocks=2, better_blocks=1, worse_blocks=1))
        self.assertEqual(z["0"]["common_hits"], 0)
        self.assertEqual(z["100"]["common_hits"], 6)
        self.assertEqual(z["100"]["changed"], 0)

    def test_rejects_post_outcome_changes_in_the_bound(self):
        self.bound["10"]["changed"] += 1
        with self.assertRaisesRegex(ValueError, "pre-outcome"):
            changed_seats(self.blocks, self.bound, self.curve)
        self.bound["10"]["changed"] -= 1
        self.curve["10"]["hits"] -= 1
        with self.assertRaisesRegex(ValueError, "totals"):
            changed_seats(self.blocks, self.bound, self.curve)
