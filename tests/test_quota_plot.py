"""Reader figures check the factorial identities, component clocks and labels."""
from copy import deepcopy
import unittest
from xml.etree import ElementTree

from lab import quota_plot as plot, quota_prices, quota_stats
from tests.quota_examples import empty_block, example_block, fake_row


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = [example_block(0), empty_block(1, 20)]
        cls.stats = quota_stats.report(sample, 2)
        cls.clock = quota_prices.report(sample, [fake_row(sample[0], 1), fake_row(sample[1], 0, True)],
                                        (1, 0), (1,))

    def accessible(self, svg):
        root = ElementTree.fromstring(svg)
        self.assertEqual(root.attrib["role"], "img")
        self.assertEqual(root.attrib["aria-labelledby"], "title detail")
        self.assertTrue(root.findtext("{*}title"))
        self.assertTrue(root.findtext("{*}desc"))
        width, height = map(int, root.attrib["viewBox"].split()[2:])
        for item in root.iter():
            self.assertIn(item.tag.rpartition("}")[2], ("svg", "style", "title", "desc", "text",
                                                        "rect", "circle", "path"))
            if item.tag.endswith("rect"):
                for axis, dimension, edge in (("x", "width", width), ("y", "height", height)):
                    x = float(item.attrib[axis])
                    length = float(item.attrib[dimension])
                    self.assertGreaterEqual(x, 0)
                    self.assertGreaterEqual(length, 0)
                    self.assertLessEqual(x+length, edge)
        self.assertNotIn("None", svg)
        return root

    def test_both_languages_bind_the_same_data(self):
        def shape(svg):
            return [(x.tag, x.attrib) for x in self.accessible(svg).iter()]
        for fn, info in ((plot.preview, self.stats), (plot.timing, self.clock)):
            chinese, english = (fn(info, zh) for zh in (True, False))
            self.assertEqual(shape(chinese), shape(english))
            self.assertRegex(chinese, "[一-龥]")
            self.assertNotRegex(english, "[一-龥]")
            self.assertEqual(fn(info, False), english)

    def test_no_claim_when_no_targets_or_seats(self):
        for n in (0, 40):
            sample = quota_stats.report([empty_block(0, n)], 1)
            svg = plot.preview(sample, True)
            self.accessible(svg)
            self.assertIn("无法估计主比较", svg)
        self.assertEqual(plot.number(-0.00001), "> −0.01")
        self.assertEqual(plot.number(0.125), "0.12")
        self.assertEqual(plot.number(0.375), "0.38")
        self.assertEqual(plot.number(0, signed=True), "0.00")
        self.assertEqual(plot.interval({"limits": None}), "—")

    def test_gain_and_contrast_checks_are_separate(self):
        value = deepcopy(self.stats)
        value["panels"]["5"]["comparisons"]["primary"]["gained"] += 1
        with self.assertRaisesRegex(ValueError, "gain/loss"):
            plot.preview(value, True)
        for field in plot.ESTIMATES:
            broken = deepcopy(self.stats)
            broken["bootstrap"]["estimates"][field]["net"] -= 1
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "contrast"):
                plot.preview(broken, False)

    def test_direction_uses_exact_bounds(self):
        value = deepcopy(self.stats)
        primary = value["bootstrap"]["estimates"]["primary"]
        primary["ci95"]["limits"] = [0.000001, 5]
        primary["ci95"]["exact"] = ["1/1000000", "5"]
        primary["direction"] = "positive"
        svg = plot.preview(value, False)
        self.assertIn("Higher yield with new quotas", svg)
        self.assertIn("&lt; 0.01", svg)
        primary["direction"] = "inconclusive"
        with self.assertRaisesRegex(ValueError, "rounded"):
            plot.preview(value, False)

    def test_pricing_and_performance_must_balance(self):
        for key, reason in (("precise", "flag"), ("wall_ns", "clock"), ("replay_ns", "clock")):
            other = deepcopy(self.clock)
            other["matched"]["results"]["quota_flag"]["work"][key] += 1
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, reason):
                plot.timing(other, True)
        other = deepcopy(self.clock)
        other["matched"]["results"]["history_p"]["end_to_end"] -= 1
        with self.assertRaisesRegex(ValueError, "cost identity"):
            plot.timing(other, False)
        other = deepcopy(self.clock)
        other["equal_time"]["quota_flag"]["1"]["net"] -= 1
        with self.assertRaisesRegex(ValueError, "scenario"):
            plot.timing(other, False)
