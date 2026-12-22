import json
import unittest
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lab.measure import run_cell
from lab.evidence import episodes
from lab.publication import add_learned, build, make_manual, page
from lab.replay import cases, restore
from lab.storage import read
from lab.world import ROOT, boards, legal


class OfflineMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.external, self.targets, self.names = [], [], [], []
        self.branch_downloads = []
        self.scripts = 0
        self.policy = {}

    def handle_starttag(self, tag, attrs):
        row = dict(attrs)
        if "id" in row:
            self.ids.append(row["id"])
        if tag == "meta" and row.get("http-equiv", "").lower() == "content-security-policy":
            for directive in row.get("content", "").split(";"):
                if directive.strip():
                    name, *values = directive.split()
                    self.policy.setdefault(name.lower(), values)
        if tag == "script":
            self.scripts += 1
        if tag == "button" and "data-download" in row:
            self.branch_downloads.append(row["data-download"])
        for attr in ("src","href","action","srcset","poster","formaction"):
            if attr in row:
                if row[attr].startswith("#"):
                    self.targets.append(row[attr][1:])
                else:
                    self.external.append(row[attr])
        if "for" in row:
            self.targets.append(row["for"])
        if "aria-labelledby" in row:
            self.targets += row["aria-labelledby"].split()
        if tag in ("select","input"):
            self.names.append(row.get("id"))


class PublicationTests(unittest.TestCase):
    def test_single_file_contains_expected_controls_and_no_dependencies(self):
        html = page(make_manual())
        parser = OfflineMarkup()
        parser.feed(html)
        self.assertFalse(parser.external)
        self.assertFalse(set(parser.targets)-set(parser.ids))
        self.assertEqual(len(parser.ids),len(set(parser.ids)))
        self.assertTrue(all(parser.names))
        self.assertEqual(parser.scripts, 3)
        for directive in ("default-src", "connect-src", "base-uri", "form-action"):
            self.assertEqual(parser.policy[directive], ["'none'"])
        for name in ("tracks","play","reset","back","next","tape","choices","scrub",
                     "speed","load","file","save","branchDownloads","example","layout",
                     "budget","chart","probe","costs"):
            self.assertIn(name,parser.ids)
        self.assertEqual(parser.branch_downloads, ["1", "2"])
        self.assertIn("prefers-reduced-motion", html)
        self.assertNotIn("@@", html)
        self.assertNotIn("fetch(", html)
        self.assertNotIn("localStorage", html)

    def test_manual_payload_is_roundtrippable_and_json_is_inert(self):
        data = make_manual()
        data["note"] = "</script><script>not allowed</script>"
        html = page(data)
        content = html.split('<script type="application/json" id="payload">', 1)[1].split("</script>", 1)[0]
        self.assertNotIn("<",content)
        self.assertEqual(json.loads(content)["note"], data["note"])
        for c, original in zip(json.loads(content)["cases"], cases(), strict=True):
            self.assertEqual(restore(c["trace"]), original["trace"])
            self.assertIn(c["policy"],data["policies"])

    def test_successful_example_uses_world_legal_actions(self):
        cfg = read(ROOT / "config/smoke.json")
        data = make_manual()
        result = run_cell(boards()["short"], 11, cfg, "A")
        samples = episodes(boards()["short"], result, cfg, "real")
        i, good = next((i,tr) for i,tr in enumerate(samples) if tr.outcome=="won")
        code = add_learned(data,cfg,result,"short","real",i,good,False)
        self.assertEqual(code,"learned-win")
        example = data["cases"][-1]
        self.assertIn(example["alt"],legal(good.states[example["t"]-1]))
        self.assertNotEqual(example["alt"],good.actions[example["t"]-1])
        self.assertEqual(restore(example["trace"]),good)

    def test_no_results_builds_only_a_manual_fallback(self):
        with TemporaryDirectory(dir=ROOT, prefix=".test-") as tmp:
            root = Path(tmp).resolve()
            self.assertEqual(root.parent, ROOT)
            with patch("builtins.print"):
                build(root)
            pagefile = root / "report/index.html"
            self.assertIn("均匀策略",pagefile.read_text(encoding="utf-8"))
            self.assertFalse((root / "runs").exists())
