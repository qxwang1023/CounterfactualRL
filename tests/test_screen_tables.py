"""Check bilingual headline arithmetic and text boundaries using deliberately tiny panels."""
from fractions import Fraction
from unittest import TestCase

from lab.screen_stats import Block, decision, summarize
from tools import screen_tables as tables


def data(t=2, k=7, a=1, lo=1., hi=3.):
    point = summarize([Block(72, t, k, a, {"weighted_flag": a})], cheap=("weighted_flag",))
    ci = dict(additional_per100={"uniform": dict(low=lo, high=hi, valid=20 if k else 0)})
    return dict(primary=point, intervals=ci, decision=decision(point, ci, verified=True))


class AuditTableTests(TestCase):
    def test_headline_direction_and_undefined_rates(self):
        good = data()
        self.assertIn("**1/2**", tables.headline(good, True))
        self.assertIn("0.19", tables.headline(good, False))
        self.assertIn("uncertain", tables.headline(data(lo=0.), False))
        self.assertIn("更少", tables.headline(data(a=0, lo=-3, hi=-1), True))
        empty = tables.headline(data(k=0, a=0), False)
        self.assertIn("No audits", empty)
        self.assertNotIn("100%", empty)
        self.assertIn("无真例", tables.headline(data(t=0, a=0), True))
        good["decision"] = "lower"
        with self.assertRaisesRegex(ValueError, "headline counts"):
            tables.headline(good, True)

    def test_exact_attribution_before_rounding(self):
        s = data()
        gap = 1-Fraction(7*2, 72)
        v = dict(map="short", step=1500, pool=72, possible=5, targets=2, selected=7, hits=1, missed=1,
                 terms_exact=dict(scene="1/3", support="2/5", ranking=str(gap-Fraction(11, 15)), total=str(gap)))
        s["strata"] = [v]
        final = tables.allocation(s)[-1]
        self.assertEqual(final[-1], tables.number(float(100*gap/7), signed=True))
        v["terms_exact"]["ranking"] = "0"
        with self.assertRaisesRegex(ValueError, "decomposition"):
            tables.allocation(s)

    def test_readme_replaces_only_its_own_section(self):
        before = "unchanged\n"+tables.START+"empty"+tables.END+"\nmore"
        text = tables.replaced(before, "summary")
        self.assertEqual(text, before.replace("empty", "\n\nsummary\n\n"))
        self.assertEqual(text, tables.replaced(text, "summary"))
        for malformed in ("", before+before, tables.END+tables.START):
            with self.assertRaises(ValueError):
                tables.replaced(malformed, "x")

    def test_unavailable_estimates_and_table_columns(self):
        self.assertEqual(tables.interval(dict(low=None, high=None, valid=0)), "—")
        with self.assertRaises(ValueError):
            tables.interval(dict(low=0, high=1, valid=0))
        with self.assertRaises(ValueError):
            tables.section("title", "note", "x / y", [[1]])
