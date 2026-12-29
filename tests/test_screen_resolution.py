"""Small examples for the post-outcome ceilings and conditional order comparisons."""
from fractions import Fraction
from itertools import product
from unittest import TestCase

from tools.check_screen_resolution import pair_counts, tables
from tools.screen_resolution import Case, allocation, ceiling, comparisons, percent, summarize


def case(p, *, selected=False, split=False, target=False):
    return Case(Fraction(p), selected, split, target)


class AllocationTests(TestCase):
    def test_fixed_group_sizes_bound_hits_even_with_perfect_ranks(self):
        # Fixing the flag also prevents moving a seat between support groups.
        group = [case(1, split=True, target=True), case("3/4", split=True, target=True),
                 case("1/4", selected=True), case(0, selected=True)]
        other = [case(1, selected=True)]
        self.assertEqual(ceiling(group+other), 2)
        self.assertEqual(allocation(group),
                         dict(targets=2, seats=2, scene=2, support=1, hits=0))
        self.assertEqual(allocation(other)["scene"], 0)
        self.assertEqual(ceiling([]), 0)
        self.assertEqual(ceiling(group[:2]+other), 1)

    def test_exhaustive_selections_respect_each_bound(self):
        base = [(1, True), (1, False), (0, False), ("1/3", True)]
        outcomes = {}
        for mask in product((False, True), repeat=len(base)):
            rows = [case(p, selected=y, split=t, target=t) for (p, t), y in zip(base, mask, strict=True)]
            x = allocation(rows)
            key = (x["seats"], sum(r.selected and bool(r.p) for r in rows))
            outcomes.setdefault(key, []).append(x)
        for key, choices in outcomes.items():
            for x in choices:
                self.assertEqual(x["support"], max(c["hits"] for c in choices))
                self.assertEqual(x["scene"], max(c["hits"] for k, items in outcomes.items()
                                                 if k[0] == key[0] for c in items))

    def test_labels_are_consistent_with_native_coupling(self):
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            case(0, split=True)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            case(1, target=True)
        with self.assertRaisesRegex(ValueError, "exact"):
            Case(.5, True, True, True)
        with self.assertRaisesRegex(ValueError, "unexpected"):
            comparisons([], "outcome")


class ConditionalOrderTests(TestCase):
    def test_sorted_reference_matches_all_three_case_orders(self):
        options = tuple(product((Fraction(1, 4), Fraction(2, 3), Fraction(1)), (False, True)))
        for group in product(options, repeat=3):
            rows = [case(p, split=True, target=y) for p, y in group]
            x = comparisons(rows, "target")
            self.assertEqual(pair_counts(group), tuple(x[k] for k in ("pairs", "win", "tie", "loss", "positive")))

    def test_rejects_missing_or_duplicate_tables(self):
        doc = "\n".join("|heading|\n|---|\n"+"|entry|\n"*n for n in (5, 9, 10, 10, 10))
        self.assertEqual(len(tables(doc)), 5)
        for bad in (doc+doc, doc.replace("|entry|\n", "", 1), doc.replace("|entry|", "|entry", 1)):
            with self.assertRaises(ValueError):
                tables(bad)

    def test_exact_tie_and_difference_below_binary64_resolution(self):
        higher = Fraction(1, 2) + Fraction(1, 2**140)
        rows = [case(higher, split=True, target=True), case("1/2", split=True),
                case(higher), case("3/4"), case(0)]
        self.assertEqual(float(higher), .5)
        x = comparisons(rows, "target")
        self.assertEqual((x["n"], x["win"], x["loss"], x["tie"]), (4, 1, 1, 1))
        self.assertEqual(x["credit"], Fraction(1, 2))
        y = comparisons(rows, "after_split")
        self.assertEqual((y["n"], y["pairs"], y["win"]), (2, 1, 1))
        z = comparisons(rows, "split")
        self.assertEqual((z["pairs"], z["win"], z["tie"], z["loss"]), (4, 0, 1, 3))

    def test_weighting_by_group_or_pair_and_deleting_whole_blocks(self):
        positive = case("1/2", split=True, target=True)
        low = case("1/4")
        high = case("3/4")
        strong = comparisons([positive, low], "target")
        weak = comparisons([positive, high, high, high], "target")
        singleton = comparisons([positive], "target")
        block = strong.copy()
        block.update(weak)
        x = summarize([block, strong, singleton])
        self.assertEqual((x["groups"], x["blocks"], x["pairs"], x["valid"]), (3, 2, 5, 3))
        self.assertEqual((x["compared"], x["positive"]), (3, 4))
        self.assertEqual((x["pooled"], x["equal"]), (Fraction(2, 5), Fraction(2, 3)))
        self.assertEqual((x["low"], x["high"]), (Fraction(1, 4), 1))
        self.assertEqual(summarize([block, singleton])["valid"], 1)
        self.assertIsNone(summarize([block])["low"])

    def test_undefined_when_there_is_no_comparison(self):
        empty = comparisons([case(0)], "target")
        for groups in ([], [empty], [empty, empty]):
            summary = summarize(groups)
            for key in ("pooled", "equal", "low", "high"):
                self.assertEqual(percent(summary[key]), "—")
            self.assertEqual(summary["valid"], 0)
