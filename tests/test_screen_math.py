"""Independent audit arithmetic, including real old nonzero outcomes and cutoff ties."""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations, product
from statistics import mean, pstdev
from unittest import TestCase

from lab.screen_stats import bootstrap
from lab.storage import digest, read
from lab.world import ROOT
from tools import check_screen_math as audit
from tools import screen_rank as rank
from tools import screen_read as reader
from tools import screen_summary as report
from tools.screen_dispatch import ordered_ids, prepare, public_row
from tools.screen_evidence import sparse


def historical(data, labels, n):
    """Block from 022 only, with a disjoint development lottery tag."""
    features = data["features"]
    rows, delta = [], []
    for i in range(72):
        key = f"{('short','medium','long')[i % 9//3]}/{7310001+8*n+i//9}/{audit.CLOCK[i]}"
        mm, mr, rm, rr = labels[key]
        rows.append(public_row(i, mm-rm, features["choices"].get(key, []), 128))
        delta.append(mm-rr)
    number = 40000+n
    permutation, packet = prepare(number, rows, 128)
    out = dict(packet=digest(packet), permutation=permutation, lotteries=packet["lotteries"],
               decision=rank.decide(packet))
    inputs = dict(gaps={"128": sparse([r["gap"] for r in rows])},
                  choices=sparse([r["choices"] for r in rows]))
    item = dict(inputs=inputs, queues={"128": digest(out)},
                selected={k: ordered_ids(out, k) for k in rank.RULES})
    q = reader.decode_queue(number, item, "128")
    second = audit.reconstruct(number, inputs)
    if second.commitment != item["queues"]["128"]:
        raise AssertionError("independent queue digest changed")
    return reader.attach(q, tuple(delta)), second


class Independent(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.development = read(ROOT / "config/screen-development.json")["body"]
        cls.labels = read(ROOT / "config/replication-reference.json")["body"]["events"]

    def test_all_counts_recomputed_from_cell_search(self):
        for width in range(2, 5):
            masks = range(1, 2**width)
            for a, b, i, flip in product(masks, masks, range(width), (True, False)):
                change = [[128, width, a, b, i]]
                self.assertEqual(audit.probability(3000, change, flip), rank.split(3000, change, flip))

    def test_exact_lottery_law_agrees_with_enumeration(self):
        groups = [(4, 3, 2), (5, 2, 2), (3, 0, 2), (1, 1, 1), (0, 0, 0)]
        values = [[sum(v < t for v in selection) for selection in combinations(range(n), k)]
                  for n, t, k in groups]
        all_hits = sorted(map(sum, product(*values)))
        result = audit.lottery_law(groups)
        self.assertEqual(result["support"], [min(all_hits), max(all_hits)])
        self.assertEqual(result["expectation"], str(Fraction(sum(all_hits), len(all_hits))))
        self.assertAlmostEqual(result["sd"], pstdev(all_hits))
        self.assertAlmostEqual(float(Fraction(result["expectation"])), mean(all_hits))
        self.assertEqual(result["central_95"], [all_hits[len(all_hits)//40-1],
                                                all_hits[39*len(all_hits)//40-1]])

    def test_profiles_and_ratios_on_historical_targets(self):
        pairs = [historical(self.development, self.labels, i) for i in (0, 1, 5, 41, 62)]
        blocks, blind = zip(*pairs)
        self.assertEqual(sum(len(v.positive) for v in blocks), 9)
        for percent in audit.SCHEDULE:
            rows = [audit.count(i, v, sparse(b.delta), percent)
                    for i, (b, v) in enumerate(pairs)]
            correct = report.estimate(blocks, percent)
            audit.check_points(rows, correct)
            if percent == 10:
                altered = deepcopy(correct)
                altered["controls"]["uniform"]["hits"] += 1.
                with self.assertRaisesRegex(ValueError, "uniform"):
                    audit.check_points(rows, altered)
                primary = rows
        bounds = bootstrap([report.cell(b) for b in blocks], cheap=report.CHEAP, draws=1600)
        check = audit.resample(primary, bounds, iterations=1600)
        self.assertEqual(check["comparisons"], 13)
        wrong = deepcopy(bounds)
        wrong["additional_per100"]["best_cheap"]["low"] -= .001
        with self.assertRaisesRegex(ValueError, "resampling bounds"):
            audit.resample(primary, wrong, iterations=1600)

    def test_rare_failures_and_repeating_identical_blocks(self):
        book = [historical(self.development, self.labels, i) for i in (41, 5, 5, 5)]
        rows = [audit.count(i, q, sparse(b.delta), 2) for i, (b, q) in enumerate(book)]
        original = [b for b, _ in book]
        estimate = audit.check_points(rows, report.estimate(original, 2))
        self.assertLess(estimate["hits"], estimate["targets"])
        limits = bootstrap([report.cell(b, 2) for b in original], cheap=report.CHEAP, draws=500)
        self.assertEqual(audit.resample(rows, limits, iterations=500)["distinct_profiles"], 2)
