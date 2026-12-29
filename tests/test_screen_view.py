"""Markup and display tests independent of the measured hit count."""
from hashlib import sha256
from html.parser import HTMLParser
import json
import unittest
import xml.etree.ElementTree as tree

from lab import screen_plot, screen_view
from tests.test_publication import OfflineMarkup


class TextPacket(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = None
        self.data = {}
        self.hashes = {}

    def handle_starttag(self, tag, attrs):
        row = dict(attrs)
        if "data-sha" in row:
            self.active = row["id"]
            self.data[self.active] = ""
            self.hashes[self.active] = row["data-sha"]

    def handle_data(self, data):
        if self.active:
            self.data[self.active] += data

    def handle_endtag(self, tag):
        if tag in ("script", "template"):
            self.active = None


def chart(n=3):
    rates = (0, 2, 5, 10, 15, 20, 25, 50, 100)
    rows = {}
    for r in rates:
        k = 72*r//100
        y = min(k, n)
        a = n*k/72
        rows[str(r)] = dict(eligible=72, hits=y, missed=n-y, targets=n, audits=k,
                            coverage_percent=100*y/n if n else None,
                            controls=dict(uniform=dict(hits=a, additional_per100=100*(y-a)/k if k else None),
                                          weighted_flag=dict(hits=y, additional_per100=0 if k else None)))
    ci = dict(valid=20000, low=0., high=10.)
    return dict(primary=rows["10"], curve=rows,
                intervals=dict(additional_per100=dict(uniform=ci, weighted_flag=ci)))


class PresentationTests(unittest.TestCase):
    def test_audit_navigation_only_accepts_named_sibling_links(self):
        from tools.check_release import local_navigation

        def valid(text, name="screen"):
            markup = OfflineMarkup()
            markup.feed(text)
            markup.close()
            return local_navigation(markup, name)

        home = '<a id="home" href="index.html">Home</a>'
        prior = '<a id="previous" href="replication.html">Prior</a>'
        self.assertTrue(valid(home+prior))
        self.assertTrue(valid(home+'<a href="#queue">Queue</a>'+prior))
        self.assertFalse(valid(prior+home))
        self.assertFalse(valid(home))
        self.assertFalse(valid(home+prior+prior))
        self.assertFalse(valid(home+'<img id="previous" src="replication.html">'))
        for change in ('target="_blank"', 'download', 'ping="out"'):
            self.assertFalse(valid(home+prior.replace("<a ", "<a "+change+" ")))
        for destination in ("../replication.html", "//example.invalid/", "replication.html?x"):
            self.assertFalse(valid(home+prior.replace("replication.html", destination)))
        entry = '<a id="writeLink" href="write.html">Four cells</a>'+screen_view.entry_link()
        self.assertTrue(valid(entry, "index"))
        self.assertFalse(valid(entry.replace('id="screenStudy"', 'id="other"'), "index"))
        self.assertFalse(valid(entry.replace("screen.html", "missing.html"), "index"))

    def test_html_placeholders_do_not_reprocess_packets_or_activate_markup(self):
        # Include literal delimiters. Payloads are inserted once, never used as HTML.
        packets = dict(before={"order": "M</script><i>visible</i>&+@@"},
                       after={"outcome": "真值 </template><script>@@DATA@@ <b>x</b> &"})
        html = screen_view.page(packets)
        markup = OfflineMarkup()
        markup.feed(html)
        self.assertEqual(markup.scripts, 2)
        self.assertNotIn("visible</i>", html)
        self.assertNotIn("<b>x</b>", html)
        self.assertEqual(markup.external, ["index.html", "replication.html"])
        self.assertEqual(len(set(markup.ids)), len(markup.ids))
        self.assertTrue(all(markup.names))
        self.assertLessEqual(set(markup.targets), set(markup.ids))
        for name in ("default-src", "connect-src", "base-uri", "form-action"):
            self.assertEqual(markup.policy[name], ["'none'"])
        self.assertEqual(markup.elements["afterAudit"][0], "template")
        self.assertEqual(markup.elements["screenData"][1]["type"], "application/json")
        self.assertEqual(markup.elements["reveal"][1]["aria-expanded"], "false")
        for key in ("overview", "findings", "observed", "saveTruth", "blockResult"):
            self.assertIn("hidden", markup.elements[key][1])
        reader = TextPacket()
        reader.feed(html)
        for key, part in (("screenData", "before"), ("afterAudit", "after")):
            packet = reader.data[key]
            self.assertEqual(sha256(packet.encode("utf-8")).hexdigest(), reader.hashes[key])
            self.assertEqual(json.loads(packet), packets[part])
            self.assertFalse(set("<>&").intersection(packet))

    def test_only_large_integers_become_strings(self):
        n = 2**53
        values = [False, None, n-1, -n+1, n, -n, 1.5, {"one": 1, "full": 600**25}]
        self.assertEqual(screen_view.wire(values),
                         [False, None, n-1, -n+1, str(n), str(-n), 1.5, {"one": 1, "full": str(600**25)}])
        self.assertIs(type(screen_view.wire(values)[0]), bool)

    def test_observation_columns_are_explicit_and_use_exact_signed_strings(self):
        block = dict(science={}, separated=[[2, 1, 0, None, 1, 0, 0]], secondary={},
                     difference=[[2, -600**16], [4, 1]], notes="ignore")
        self.assertEqual(screen_view.observations({"blocks": [block]}), [
            dict(first=[[2, 1]], difference=[[2, str(-600**16)], [4, "1"]])])

    def test_svg_without_targets_and_invalid_primary(self):
        for n in (0, 3):
            for language in (False, True):
                source = screen_plot.preview(chart(n), language)
                parsed = tree.fromstring(source)
                self.assertEqual(parsed.get("role"), "img")
                self.assertEqual(len(parsed.findall("{*}polyline")), 3)
                for part in ("nan", "None", "inf%", "href="):
                    self.assertNotIn(part, source)
                self.assertIn("—" if n == 0 else "100.0%", source)
        values = chart()
        values["primary"] = values["curve"]["5"]
        with self.assertRaises(ValueError):
            screen_plot.preview(values, True)
