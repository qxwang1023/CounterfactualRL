import json
import unittest
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lab.measure import run_cell
from lab.evidence import episodes
from lab.publication import add_learned, build, make_manual, page
from lab.oracle import Oracle
from lab.replay import branch, cases, restore
from lab.storage import read
from lab.world import ROOT, boards, legal


class OfflineMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.external, self.targets, self.names = [], [], [], []
        self.branch_downloads = []
        self.scripts = 0
        self.policy = {}
        self.elements = {}

    def handle_starttag(self, tag, attrs):
        row = dict(attrs)
        if "id" in row:
            self.ids.append(row["id"])
            self.elements[row["id"]] = tag, row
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
        for attr in ("aria-labelledby", "aria-describedby", "aria-controls"):
            if attr in row:
                self.targets += row[attr].split()
        if tag in ("select","input"):
            self.names.append(row.get("id"))


class PublicationTests(unittest.TestCase):
    def test_replay_landmarks_and_compact_files_have_named_controls(self):
        markup = OfflineMarkup()
        markup.feed(page(make_manual()))
        for name in ("beforeFork", "afterFork", "endFrame", "compactOriginal", "toolsToggle"):
            tag, attrs = markup.elements[name]
            self.assertEqual((tag, attrs["type"]), ("button", "button"))
        toggle = markup.elements["toolsToggle"][1]
        self.assertEqual((toggle["aria-expanded"], toggle["aria-controls"]), ("false", "fileTools"))
        self.assertIn("margins", markup.elements["scrub"][1]["aria-controls"].split())
        self.assertEqual(markup.elements["margins"][1]["aria-describedby"], "marginHelp")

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
                     "budget","chart","probe","costs","selfCheck","checkPanel","checkStatus",
                     "checkRows","closeCheck"):
            self.assertIn(name,parser.ids)
        self.assertEqual(parser.branch_downloads, ["1", "2"])
        self.assertIn("prefers-reduced-motion", html)
        self.assertNotIn("@@", html)
        self.assertNotIn("fetch(", html)
        self.assertNotIn("localStorage", html)

    def test_offline_check_starts_on_request_and_announces_its_result(self):
        parser = OfflineMarkup()
        html = page(make_manual())
        parser.feed(html)
        tag, button = parser.elements["selfCheck"]
        self.assertEqual((tag, button["type"]), ("button", "button"))
        self.assertEqual(button["aria-controls"], "checkPanel")
        self.assertEqual(button["aria-expanded"], "false")
        self.assertIn("hidden", parser.elements["checkPanel"][1])
        status = parser.elements["checkStatus"][1]
        self.assertEqual((status["role"], status["aria-live"]), ("status", "polite"))
        self.assertEqual(parser.elements["closeCheck"][0], "button")
        self.assertIn('一键离线自检', html)
        self.assertIn((ROOT / "web/selfcheck.js").read_text(encoding="utf-8"), html)

    def test_download_review_has_its_own_three_file_picker_and_status(self):
        parser = OfflineMarkup()
        html = page(make_manual())
        parser.feed(html)
        tag, button = parser.elements["reviewDownloads"]
        self.assertEqual((tag, button["type"], button["aria-controls"]), ("button", "button", "reviewPanel"))
        self.assertEqual(button["aria-expanded"], "false")
        self.assertIn("hidden", parser.elements["reviewPanel"][1])
        self.assertEqual(parser.elements["reviewStatus"][1]["role"], "status")
        self.assertEqual(parser.elements["reviewRows"][0], "ol")
        tag, picker = parser.elements["reviewFiles"]
        self.assertEqual((tag, picker["type"]), ("input", "file"))
        self.assertIn("multiple", picker)
        self.assertIn(".json", picker["accept"])
        self.assertNotIn("multiple", parser.elements["file"][1])
        self.assertIn("复核下载文件", html)
        self.assertIn((ROOT / "web/review.js").read_text(encoding="utf-8"), html)

    def test_acceptance_export_is_local_and_distinct_from_trajectory_downloads(self):
        parser = OfflineMarkup()
        html = page(make_manual())
        parser.feed(html)
        self.assertIn("exportAcceptance", parser.ids)
        tag, button = parser.elements["exportAcceptance"]
        self.assertEqual((tag, button["type"]), ("button", "button"))
        self.assertNotIn("data-download", button)
        self.assertIn(button["aria-describedby"], parser.ids)
        self.assertEqual(parser.elements["acceptanceNotice"][1]["role"], "status")
        self.assertIn("导出验收报告", html)
        self.assertIn((ROOT / "web/acceptance.js").read_text(encoding="utf-8"), html)
        self.assertEqual(parser.policy["connect-src"], ["'none'"])

    def test_acceptance_import_has_an_isolated_picker_and_analysis_panel(self):
        parser = OfflineMarkup()
        html = page(make_manual())
        parser.feed(html)
        self.assertIn("importAcceptance", parser.ids)
        tag, button = parser.elements["importAcceptance"]
        self.assertEqual((tag, button["type"], button["aria-controls"]), ("button", "button", "analysisPanel"))
        self.assertEqual(button["aria-expanded"], "false")
        tag, picker = parser.elements["acceptanceFile"]
        self.assertEqual((tag, picker["type"]), ("input", "file"))
        self.assertIn(".json", picker["accept"])
        self.assertNotIn("multiple", picker)
        self.assertIn("hidden", parser.elements["analysisPanel"][1])
        self.assertEqual(parser.elements["analysisStatus"][1]["role"], "status")
        for name in ("analysisFindings", "analysisChecks", "analysisFiles"):
            self.assertEqual(parser.elements[name][0], "ol")
        self.assertIn("导入验收报告", html)
        for name in ("report-analysis.js", "report-import.js"):
            self.assertIn((ROOT / "web" / name).read_text(encoding="utf-8"), html)
        self.assertFalse(parser.external)

    def test_saved_pair_uses_its_own_single_file_picker_and_optional_panel(self):
        parser = OfflineMarkup()
        parser.feed(page(make_manual()))
        self.assertIn("compareAcceptance", parser.ids)
        tag, button = parser.elements["compareAcceptance"]
        self.assertEqual((tag, button["type"], button["aria-controls"]), ("button", "button", "pairPanel"))
        self.assertEqual(button["aria-expanded"], "false")
        self.assertIn("hidden", parser.elements["pairPanel"][1])
        tag, picker = parser.elements["comparisonFile"]
        self.assertEqual((tag, picker["type"]), ("input", "file"))
        self.assertIn(".json", picker["accept"])
        self.assertNotIn("multiple", picker)
        self.assertEqual(parser.elements["pairStatus"][1]["role"], "status")
        self.assertEqual(parser.elements["pairChanges"][0], "ul")
        self.assertEqual(parser.elements["closePair"][0], "button")
        self.assertEqual(parser.policy["connect-src"], ["'none'"])

    def test_report_panels_do_not_inherit_the_study_comparison_grid(self):
        parser = OfflineMarkup()
        parser.feed(page(make_manual()))
        study = set(parser.elements["comparison"][1]["class"].split())
        for name in ("pairPanel", "retestPanel", "originalsPanel"):
            classes = set(parser.elements[name][1]["class"].split())
            self.assertFalse(classes & study, name)
            self.assertIn("report-comparison", classes)

    def test_report_originals_are_an_explicit_independent_three_file_check(self):
        parser = OfflineMarkup()
        html = page(make_manual())
        parser.feed(html)
        self.assertIn("verifyOriginals", parser.ids)
        tag, attrs = parser.elements["verifyOriginals"]
        self.assertEqual((tag, attrs["type"], attrs["aria-controls"]), ("button", "button", "originalsPanel"))
        self.assertEqual(attrs["aria-expanded"], "false")
        self.assertIn("hidden", attrs)
        self.assertEqual(attrs["aria-describedby"], "originalsHelp")
        tag, attrs = parser.elements["originalsFiles"]
        self.assertEqual((tag, attrs["type"]), ("input", "file"))
        self.assertIn("multiple", attrs)
        self.assertIn(".json", attrs["accept"])
        self.assertIn("hidden", parser.elements["originalsPanel"][1])
        self.assertEqual(parser.elements["originalsStatus"][1]["role"], "status")
        self.assertEqual(parser.elements["originalsRows"][0], "ol")
        self.assertIn((ROOT / "web/report-originals.js").read_text(encoding="utf-8"), html)
        self.assertEqual(parser.policy["connect-src"], ["'none'"])

    def test_diagnostic_jumps_are_explicit_and_have_a_return_path(self):
        parser = OfflineMarkup()
        parser.feed(page(make_manual()))
        for name in ("reportJump", "reportContext"):
            self.assertIn("hidden", parser.elements[name][1])
        for name, target in (("reportJump", "lab"), ("returnToReport", "analysisPanel")):
            tag, attrs = parser.elements[name]
            self.assertEqual((tag, attrs["type"], attrs["aria-controls"]), ("button", "button", target))
        self.assertEqual(parser.elements["reportJumpNotice"][1]["role"], "status")
        self.assertEqual(parser.elements["returnToReport"][1]["aria-describedby"], "reportFocus")

    def test_retest_download_is_initially_disabled_and_has_its_own_receipt(self):
        parser = OfflineMarkup()
        parser.feed(page(make_manual()))
        self.assertIn("exportRetest", parser.ids)
        tag, attrs = parser.elements["exportRetest"]
        self.assertEqual((tag, attrs["type"]), ("button", "button"))
        self.assertIn("disabled", attrs)
        self.assertEqual(attrs["aria-describedby"], "retestHelp")
        self.assertEqual(parser.elements["retestReceipt"][1]["role"], "status")

    def test_retest_summary_is_separate_from_the_imported_verdict(self):
        parser = OfflineMarkup()
        html = page(make_manual())
        parser.feed(html)
        self.assertIn("hidden", parser.elements["retestPanel"][1])
        self.assertEqual(parser.elements["retestStatus"][1]["role"], "status")
        self.assertEqual(parser.elements["retestChanges"][0], "ul")
        self.assertIn("本页复测", html)
        self.assertIn((ROOT / "web/report-retest.js").read_text(encoding="utf-8"), html)
        self.assertEqual(parser.policy["connect-src"], ["'none'"])

    def test_embedded_offline_check_includes_independent_fork_snapshots(self):
        data = make_manual()
        data["cases"][0]["trace"]["seed"] = 71
        html = page(data)
        packed = json.loads(html.split('id="payload">', 1)[1].split("</script>", 1)[0])
        self.assertNotIn("selfCheck", data)
        checks = packed["selfCheck"]
        self.assertEqual(set(checks), {c["id"] for c in data["cases"]})
        for c in data["cases"]:
            original = restore(c["trace"])
            expected = branch(original, c["t"], c["alt"], Oracle(original.last.board))
            for actual, trace in zip(checks[c["id"]], expected, strict=True):
                self.assertEqual(actual["seed"], c["trace"]["seed"])
                self.assertEqual(restore(actual), trace)
        self.assertEqual([(restore(d).outcome, len(d["states"])) for d in checks["wrong"]],
                         [("unfinished", 9), ("won", 11)])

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

    def test_missing_study_preserves_a_previous_index_and_announces_it(self):
        with TemporaryDirectory(dir=ROOT, prefix=".test-") as tmp:
            root = Path(tmp).resolve()
            self.assertEqual(root.parent, ROOT)
            index = root / "report/index.html"
            index.parent.mkdir()
            index.write_bytes(b"previous report")
            with patch("builtins.print") as notice:
                build(root)
            self.assertEqual(index.read_bytes(), b"previous report")
            self.assertIn("without rebuilding", notice.call_args.args[0])
