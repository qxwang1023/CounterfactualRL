"""Public numeric excerpts must reconcile from the portable evidence."""
from __future__ import annotations

from copy import deepcopy
import re
import unittest

from lab import quota_lottery, quota_mechanism, quota_opportunities, quota_prices, quota_robustness
from lab import quota_sensitivity, quota_stats
from tests.quota_examples import empty_block, example_block, fake_row
from tools import quota_rank
from tools import quota_tables as tables


def sample(block):
    """One hand-built block and a full roster of identical redraws, for display tests only."""
    def guard():
        pass

    blocks, clocks = [block], [fake_row(block)]
    stats = quota_stats.report(blocks, 1)
    panel = stats["panels"]["5"]
    size = panel["seats"]
    hits = [panel["rules"][key]["hits"] for key in tables.FOUR]
    draws = {kind: quota_sensitivity.summarize(kind, [[i, size, *hits] for i in order])
             for kind, order in quota_sensitivity.TRIALS.items()}
    ties = {r: quota_lottery.report(blocks, quota_rank.FLAG_WEIGHT, int(r)) for r in tables.RATES}
    full, work = {}, {}
    for key in ("history", "quota"):
        full[key], work[key] = quota_opportunities.explain(blocks, key, guard)
    costs = quota_opportunities.implementation(blocks, clocks, work, guard)
    opportunities = dict(full=full, timed=deepcopy(full), cost=costs)
    robust = dict(ceilings=quota_robustness.ceilings(blocks),
                  subsets=[quota_robustness.map_subset(blocks, mask) for mask in range(1, 8)],
                  resampling=quota_robustness.effects(blocks, stats["bootstrap"]["estimates"]))
    unique = len(set().union(*(block.selected(key) for key in tables.METHODS)))
    audits = dict(seats_per_rule=size, purchases=size*13, unique=unique, repeated=size*13-unique,
                  census_positions=72)
    return dict(stats=stats, ties=ties, audits=audits, mechanism=quota_mechanism.report(blocks),
                clock=quota_prices.report(blocks, clocks, (0,), ()), opportunities=opportunities,
                robustness=robust, redraws=draws)


def figures(s):
    """Extract all numerical cells from Markdown data rows."""
    lines = s.splitlines()
    data = []
    for i, line in enumerate(lines):
        if not line.startswith("| ") or set(line) <= set("| :-"):
            continue
        if i+1 < len(lines) and lines[i+1].startswith("| ---"):
            continue
        cells = line.strip("|").split("|")
        data.append([re.findall(r"[−+-]?\d[\d,]*(?:\.\d+)?(?:e[+\-]?\d+)?", c) for c in cells])
    return data


class TablesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = sample(example_block())
        cls.inputs = {file: "Preface\n"+tables.START+"\nOld\n"+tables.END+"\nFooter\n"
                      for file in tables.READMES.values()}

    def test_bilingual_numbers_and_publication(self):
        files = tables.outputs(self.example, self.inputs)
        self.assertEqual(files, tables.outputs(self.example, files))
        for name, text in files.items():
            self.assertTrue(text.endswith("\n"))
            self.assertNotIn("None", text)
            self.assertTrue(all(line == line.rstrip() for line in text.splitlines()))
            if name in self.inputs:
                self.assertTrue(text.startswith("Preface\n"))
                self.assertTrue(text.endswith("\nFooter\n"))
                self.assertNotIn("Old\n", text)
                self.assertIn("**+50.00**", text)
        cn, en = (files[tables.DOCS[lang]] for lang in (True, False))
        self.assertRegex(cn, "[一-龥]")
        self.assertNotRegex(en.replace("[中文](quota-tables.md)", ""), "[一-龥]")
        self.assertGreater(len(figures(en)), 150)
        self.assertEqual(figures(cn), figures(en))
        self.assertIn("`quota_p`", en)
        self.assertIn("The primary interval favors", files[tables.READMES[False]])

    def test_zero_budget_and_no_target(self):
        for n in (0, 19, 40):
            text = tables.outputs(sample(empty_block(0, n)), self.inputs)
            self.assertIn("不可判定", text[tables.READMES[True]])
            self.assertIn("undefined", text[tables.READMES[False]])
            self.assertIn("—", text[tables.DOCS[True]])
            self.assertNotIn("None", text[tables.DOCS[False]])
            self.assertEqual(*(figures(text[key]) for key in tables.DOCS.values()))

    def test_rejects_accounting_changes(self):
        tests = (
            ("stats/cohort/seeds", "cohort"), ("stats/panels/5/seats", "invalid counts"),
            ("stats/panels/10/zero_budget_blocks", "budget distribution"),
            ("ties/5/rules/history_p/observed", "capacity"),
            ("mechanism/ceilings/5/rules/weighted/ordering", "capacity"),
            ("stats/panels/5/comparisons/ordering_at_old/common", "paired accounting"),
            ("mechanism/scenes/0/rules/random/seats", "scene partition"),
            ("audits/unique", "actual branch"), ("stats/bootstrap/zero_seat_draws", "paired resampling"),
            ("opportunities/full/history/total/net", "fixed seats"),
            ("opportunities/timed/quota/total/precise", "work"),
            ("robustness/subsets/6/net/primary", "full subset"),
            ("clock/matched/results/quota_flag/paid", "end-to-end"),
            ("clock/equal_time/quota_flag/1/net", "time budget"),
        )
        for path, message in tests:
            with self.subTest(path=path):
                record = deepcopy(self.example)
                parts = path.split("/")
                obj = record
                for k in parts[:-1]:
                    obj = obj[int(k) if isinstance(obj, list) else k]
                obj[parts[-1]] += 1
                with self.assertRaisesRegex(ValueError, message):
                    tables.outputs(record, self.inputs)

    def test_numerical_boundaries_and_bad_markers(self):
        self.assertEqual(tables.num("1/8"), "0.12")
        self.assertEqual(tables.delta("-3/8", 2), "−0.38")
        self.assertEqual(tables.num("0"), "0.00")
        self.assertEqual(tables.num(None), "—")
        self.assertEqual(tables.percent(None), "—")
        start, end = tables.START, tables.END
        part = start+"\nValid\n"+end
        for s in (start, end+start, start+end+end, start+start+end, "", "Missing"):
            with self.assertRaisesRegex(ValueError, "README markers"):
                tables.replace(s, part)
            with self.assertRaisesRegex(ValueError, "excerpt"):
                tables.replace(part, s)
        with self.assertRaisesRegex(ValueError, "unsafe"):
            tables.table(["a"], [["b|c"]])
        with self.assertRaisesRegex(ValueError, "width"):
            tables.table(["a"], [["b", "c"]])


if __name__ == "__main__":
    unittest.main()
