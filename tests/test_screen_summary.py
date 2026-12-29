"""Small, analytically solvable sealed cohorts. No training or online data required."""
from fractions import Fraction
from unittest import TestCase

from lab.screen_stats import summarize
from lab.storage import digest
from tools import screen_evidence as evidence
from tools import screen_rank as rank
from tools import screen_read as reader
from tools import screen_summary as report
from tools.screen_dispatch import ordered_ids, prepare, public_row


def artificial(number, *, flagged, eligible=72):
    """Eight tied short/1500 positions have possible splits. All other scores are zero."""
    items = []
    for i in range(72):
        d = reader.denominator(i)
        gap = 0 if i < eligible else d//100
        decisions = [[1, 2, 1, 2, 0]] if flagged and not i % 9 else []
        items.append(public_row(i, gap, decisions, 128))
    anonymous, packet = prepare(number, items, 128)
    ranks = dict(permutation=anonymous, packet=digest(packet), lotteries=packet["lotteries"],
                 decision=rank.decide(packet))
    encoded = dict(gaps={"128": evidence.sparse([v["gap"] for v in items])},
                   choices=evidence.sparse([v["choices"] for v in items]))
    entry = dict(inputs=encoded, queues={"128": digest(ranks)},
                 selected={key: ordered_ids(ranks, key) for key in rank.RULES})
    return reader.decode_queue(number, entry, "128")


def mixed():
    q = artificial(0, flagged=True)
    a, *_, z = q.orders["weighted"][:8]
    d = [0]*72
    d[a], d[z] = reader.denominator(a)//20, -reader.denominator(z)//20
    first = tuple(1 if i % 9 == 0 else None for i in range(72))
    paths = {i: (1, 1, 2, 2, 0, 0) for i in range(0, 72, 9)}
    b = reader.attach(q, tuple(d), first=first, paths=paths)
    r = artificial(1, flagged=False, eligible=69)
    c = reader.attach(r, r.gap, first=(None,)*72, paths={})
    return [b, c]


class SyntheticAudit(TestCase):
    def test_precision_example_and_allocation_identity(self):
        blocks = mixed()
        result = report.estimate(blocks, 10)
        self.assertEqual((result["eligible"], result["targets"], result["audits"],
                          result["hits"], result["missed"]), (141, 2, 13, 1, 1))
        controls = result["controls"]
        self.assertEqual(controls["uniform"]["expected_or_observed"], "7/36")
        self.assertEqual(controls["same_stratum"]["expected_or_observed"], "7/4")
        self.assertEqual(controls["same_support"]["expected_or_observed"], "7/4")
        self.assertEqual(controls["uniform"]["additional_per100"], float(100*Fraction(29, 36)/13))
        self.assertEqual(result["coverage_percent"], 50)
        decomposition = report.allocation(blocks)
        self.assertEqual(len(decomposition), 9)
        self.assertEqual(decomposition[0]["terms_exact"],
                         dict(scene="14/9", support="0", ranking="-3/4", total="29/36"))
        self.assertEqual([row["terms_exact"]["total"] for row in decomposition[1:]], ["0"]*8)
        self.assertEqual(summarize([report.cell(b, detail=False) for b in blocks])["hits"], 1)

    def test_tie_case_selection_and_tail_diagnostics(self):
        blocks = mixed()
        b = blocks[0]
        item = report.tie_report(blocks)["rules"]["weighted"]
        self.assertEqual((item["minimum"], item["maximum"], item["exact"]), (1, 2, "7/4"))
        cases = report.example_indices(blocks)
        self.assertEqual(cases["hit"], [0, b.queue.orders["weighted"][0]])
        self.assertEqual(cases["omission"], [0, b.queue.orders["weighted"][7]])
        self.assertIn(cases["tied_target"][1], b.positive)
        self.assertNotIn(cases["tied_other"][1], b.positive)
        self.assertIn(cases["false_positive"][1], b.queue.selected("weighted"))
        spread = report.concentration(blocks)
        self.assertEqual((spread["target_seeds"], spread["target_blocks"]), (2, 1))
        self.assertEqual(spread["by_block"], {"0": 1, "2": 1})
        self.assertEqual(spread["leave_one_block_out_per100"][0], 0.)
        paths = report.path_groups(blocks)
        self.assertEqual((paths["1"]["targets"], paths["1"]["hits"]), (2, 1))
        self.assertEqual(paths["never"]["eligible"], 133)
        zones = report.zones(blocks)
        self.assertEqual(zones["slices"]["zero_gap"]["targets"], 2)
        self.assertEqual(zones["slices"]["no_split_possible"]["targets"], 0)
        self.assertEqual((zones["counts"]["positive"], zones["counts"]["negative"]), (1, 1))

    def test_changed_pairing_invalidates_pruning(self):
        a = mixed()[0]
        i = 1
        self.assertFalse(a.queue.scores["possible"][i])
        delta = list(a.delta)
        delta[i] = reader.denominator(i)//2
        with self.assertRaisesRegex(ValueError, "no split"):
            reader.attach(a.queue, tuple(delta), first=a.first)
        forged = list(a.first)
        forged[i] = 128
        with self.assertRaisesRegex(ValueError, "impossible decision"):
            reader.attach(a.queue, tuple(delta), first=tuple(forged))
        independent = reader.attach(a.queue, tuple(delta))
        groups = report.coupling({"128": [a], "reverse": [a], "independent": [independent],
                                  "placebo": [independent]})
        self.assertEqual(groups["independent"]["new"], 1)
        self.assertEqual(groups["independent"]["native_zero_targets"], 1)
        self.assertEqual(groups["reverse"]["lost"], 0)

    def test_undefined_and_full_budgets(self):
        q = artificial(0, flagged=False, eligible=0)
        obs = reader.attach(q, q.gap, first=(None,)*72, paths={})
        zero = report.estimate([obs], 10)
        self.assertIsNone(zero["yield_per100"])
        self.assertIsNone(zero["coverage_percent"])
        self.assertEqual(report.tie_report([obs])["rules"]["weighted"]["actual"], 0)
        self.assertEqual(report.example_indices([obs]), {})
        for b in mixed():
            a = report.cell(b, 100)
            self.assertEqual(a.hits, a.targets)
            self.assertEqual(a.uniform, a.hits)


class MalformedEvidence(TestCase):
    def test_bad_indices_timing_and_disagreements(self):
        valid = [0, 4, 1, 5, 2, 0, 0]
        self.assertEqual(reader.read_paths([valid]), {0: tuple(valid[1:])})
        for changed in ([False, 1, 0, None, 1, 0, 0], [0, 4, 0, 10, 1, 0, 0],
                        [72, 1, 1, 2, 2, 0, 0], [0, 2, 1, 2, 2, 0, 0],
                        [0, 1, 1, 2, 1, 1, 0], [0, 128, 1, None, 2, 0, 0],
                        [0, 3, 1, 6, 0, 0, 0], valid+[0]):
            with self.assertRaises(ValueError):
                reader.read_paths([changed])
        for data in ([[72, 1]], [[1, True]], [[1, 1], [1, -1]], [[1, 0]], [[0, 600**16+1]]):
            with self.assertRaises(ValueError):
                reader.margins(data)

    def test_nested_timings_and_invalid_values(self):
        self.assertEqual(evidence.total([{"A": {"x": 3}, "B": 0.8}, {"A": {}, "B": 0.4}]),
                         {"A": {"x": 3}, "B": 0.8+0.4})
        with self.assertRaises(ValueError):
            evidence.total([{"A": -1}])
        with self.assertRaises(ValueError):
            evidence.total([{"A": True}])
        self.assertEqual(evidence.sparse([0, -5, 0, 2, 0]), [[1, -5], [3, 2]])
