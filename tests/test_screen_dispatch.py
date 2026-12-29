"""Queue fairness and end-to-end checks of the isolated pipe."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from tools import screen_rank as rank
from tools.screen_dispatch import ordered_ids, prepare, public_row, queue, run_worker, shuffled


def example():
    rows = []
    for i in range(72):
        choices = [[1, 4, 1, 2, 0]] if i % 5 else []
        gap = rank.DENOMINATORS[(i % 9)//3] // 1000 * (i % 13 - 3)
        rows.append(public_row(i, gap, choices, 128))
    return rows


class Allocation(TestCase):
    def test_small_pool_and_zero_denominator(self):
        for remaining in (0, 1, 9, 10, 11, 70):
            rows = example()
            for i, row in enumerate(rows):
                den = rank.DENOMINATORS[row["map"]]
                # Exactly one point is ineligible, one integer unit less is eligible.
                row["gap"] = (den//100 - int(i < remaining)) * (1 if i%2 else -1)
            _, packet = prepare(0, rows, 128)
            decision = rank.decide(packet)
            self.assertEqual(len(decision["pool"]), remaining)
            self.assertEqual(decision["k"]["10"], remaining//10)
            for rule in rank.RULES:
                self.assertEqual(decision["selected"][rule]["0"], [])
                self.assertEqual(decision["selected"][rule]["100"], decision["orders"][rule])

    def test_same_pool_same_integer_k_and_stratum_seats(self):
        rows = example()
        for index in (0, 1, 99):
            permutation, packet = prepare(index, rows, 128)
            d = rank.decide(packet)
            result = dict(permutation=permutation, decision=d)
            for rate in rank.RATES:
                k = len(d["pool"])*rate//100
                first = ordered_ids(result, "weighted", rate)
                for rule in rank.RULES:
                    actual = ordered_ids(result, rule, rate)
                    self.assertEqual(len(actual), len(set(actual)))
                    self.assertEqual(len(actual), k)
                    self.assertEqual(sorted(d["orders"][rule]), d["pool"])
                    self.assertEqual(actual, ordered_ids(result, rule, 100)[:k])
                    if rule in ("within", "within_possible"):
                        self.assertEqual([v % 9 for v in first], [v % 9 for v in actual])
                    if rule == "within_possible":
                        self.assertEqual([rank.possible(rows[v]["choices"]) for v in first],
                                         [rank.possible(rows[v]["choices"]) for v in actual])

    def test_all_tied_queues_use_independent_lotteries(self):
        rows = [public_row(i, 0, [], 128) for i in range(72)]
        permutation, packet = prepare(3, rows, 128)
        d = rank.decide(packet)
        self.assertEqual(d["ties"]["weighted"], [[0, 72]])
        self.assertEqual(d["ties"]["random"], [[0, 72]])
        self.assertEqual(d["orders"]["weighted"], list(range(72)))
        self.assertEqual(d["orders"]["random"], shuffled(3, "random"))
        self.assertNotEqual(d["orders"]["random"], d["orders"]["weighted"])
        self.assertNotEqual(permutation, shuffled(4, "blind"))

    def test_fractional_order_is_not_rounded_to_a_tie(self):
        choices = [[h, 2, 1, 2, 0] for h in range(1, 100)]
        p = rank.split(1500, choices)
        q = rank.split(1500, choices[:-1])
        self.assertEqual(float(p), float(q))
        self.assertGreater(p, q)
        self.assertNotEqual(rank.compact(p), rank.compact(q))
        a, b = rank.compact(p).split("/")
        self.assertEqual(Fraction(int(a, 16), int(b, 16)), p)

    def test_order_position_and_unknown_columns(self):
        rows = example()
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaisesRegex(ValueError, "reordered"):
            prepare(0, rows, 128)
        _, packet = prepare(1, example(), 128)
        for bad in ({"hidden": 1}, {"horizon": True}, {"reverse": 0}, {"rows": packet["rows"][1:]}):
            with self.assertRaises(ValueError):
                rank.decide({**packet, **bad})
        for field in rank.LOTTERIES:
            changed = deepcopy(packet)
            changed["lotteries"][field][0] = changed["lotteries"][field][1]
            with self.assertRaisesRegex(ValueError, "permutation"):
                rank.decide(changed)


class IsolatedProcess(TestCase):
    def test_direct_and_isolated_results_identical(self):
        rows = example()
        for reverse in (False, True):
            perm, packet = prepare(3, rows, 128, reverse=reverse)
            result, cost = queue(3, rows, 128, reverse=reverse)
            self.assertGreater(cost["worker_seconds"], 0)
            self.assertEqual(result["permutation"], perm)
            self.assertEqual(result["decision"], rank.decide(packet))
            self.assertEqual(queue(3, rows, 128, reverse=reverse)[0], result)

    def test_unknown_nested_or_top_level_data_rejected_by_worker(self):
        _, packet = prepare(1, example(), 128)
        with self.assertRaisesRegex(ValueError, "packet columns"):
            run_worker(dict(packet, seed=1))
        packet["rows"][0]["first_action"] = 4
        with self.assertRaisesRegex(ValueError, "row columns"):
            run_worker(packet)

    def test_io_guard(self):
        for event in ("open", "import", "os.listdir", "socket.connect", "subprocess.Popen"):
            with self.assertRaises(PermissionError):
                rank.deny_io(event, ())
        with self.assertRaisesRegex(ValueError, "duplicate"):
            rank.unique_object([("map", 1), ("map", 1)])
