import unittest

from tools import screen_omissions as audit
from tools.screen_rank import RATES
from tools.screen_read import Observed, Queue, denominator


def example():
    pool = tuple(range(20))
    search = (0, 3, 4, 6, 8, 11, 12, 13, 14, 17, 1, 2, 5, 7, 9, 10, 15, 16, 18, 19)
    orders = dict(weighted=pool, weighted_flag=search, history_flag=(0, 4, 3, *search[3:]))
    gaps = tuple((denominator(i)//100-1 if i == 3 else 0) for i in pool)
    q = Queue(31, "128", 128, pool, gaps, (), {"possible": dict.fromkeys(pool, 1)}, orders, ())
    truth = frozenset((0, 1, 3, 4, 5))
    delta = tuple(denominator(i)//20 if i in truth else 0 for i in pool)
    block = Observed(q, delta, truth, (17,)*20)
    curve = {}
    for rate in RATES:
        hits = {k: len(truth.intersection(v[:rate//5])) for k, v in orders.items()}
        curve[str(rate)] = dict(audits=20*rate//100, targets=5, hits=hits["weighted"],
                                controls={k: {"hits": v} for k, v in hits.items()})
    return [block], dict(curve=curve, primary=curve["10"])


class OmissionChecks(unittest.TestCase):
    def test_three_selected_sets_give_one_row_per_omitted_target(self):
        blocks, report = example()
        rows, buckets = audit.detail(blocks, report)
        self.assertEqual([r[0] for r in rows], [audit.links(31, i) for i in (1, 3, 4, 5)])
        self.assertEqual([x.startswith("**") for x in rows[0][4:7]], [False, True, True])
        self.assertEqual(rows[1][-2:], ["<+1.000", "+5.000"])
        self.assertEqual([sum(row[j] for row in buckets) for j in range(1, 5)], [5, 2, 2, 2])
        self.assertIn("#b=31&rule=weighted&k=10&s=1&lang=en", rows[0][0])
        self.assertNotIn("reveal", rows[0][0])

    def test_tie_in_hit_counts_can_hide_mutual_losses(self):
        rows = audit.totals(*example())
        self.assertEqual(rows[0][2:], [0, 0, 0, 0, 0, 5, 0, 0])
        self.assertEqual(rows[6][2:], [2, 1, 1, 1, 1, 2, 0, 0])
        self.assertEqual(rows[-1][2:], [20, 0, 5, 0, 0, 0, 0, 0])
        with self.assertRaisesRegex(ValueError, "unequal"):
            audit.overlap({1}, set(), {1})

    def test_threshold_sides_and_exact_zero(self):
        for n, text in [(0, "0"), (1, "<+0.001"), (-1, ">−0.001"), (-99999, ">−1.000"),
                        (-500001, "<−5.000"), (500001, ">+5.000")]:
            self.assertEqual(audit.decimals(n, 10_000_000), text)

    def test_reject_changed_totals_or_invalid_order(self):
        blocks, report = example()
        report["curve"]["10"]["controls"]["history_flag"]["hits"] += 1
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            audit.totals(blocks, report)
        with self.assertRaisesRegex(ValueError, "omission"):
            audit.detail(blocks, report)
        blocks[0].queue.orders["weighted"] = (0,)*20
        with self.assertRaisesRegex(ValueError, "invalid selection"):
            audit.detail(blocks, report)
