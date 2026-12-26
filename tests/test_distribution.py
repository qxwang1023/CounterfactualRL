"""The public surface must work without local helper files or Git metadata."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.storage import digest
from lab.world import ROOT
from tools.check_release import check_links
from tools.distribution import public_names, record_group, check_group
from tools.tables import headline


class PublicSurfaceTests(unittest.TestCase):
    def test_allowed_files_do_not_include_private_session_data(self):
        # A source-only milestone intentionally omits the published run records.
        names = public_names()
        for name in ("README.md", "README.zh-CN.md", "CITATION.cff", ".github/workflows/verify.yml",
                     "report/fork.en.svg", "report/index.html", "runs/001/parameters.json"):
            self.assertIn(name, names)
        for name in ("MORNING.md", "STATE.json", ".local/output.md", "runs/011/parameters.json",
                     ".github/workflows/deploy.yml", "acceptance-new.json"):
            self.assertNotIn(name, names)

    def test_local_files_and_wrong_case_cannot_mask_broken_public_links(self):
        with TemporaryDirectory(dir=ROOT, prefix=".test-public-") as tmp:
            base = Path(tmp)
            file = base / "guide.md"
            (base / "Result.md").write_text("ok", encoding="utf8")
            (base / "private.md").write_text("local", encoding="utf8")
            published = {(base / "Result.md").relative_to(ROOT).as_posix()}
            file.write_text("[Public](Result.md)", encoding="utf8")
            self.assertEqual(check_links(file, published), 1)
            for href in ("private.md", "result.md", "x\\file.md", "../../outside.md"):
                file.write_text(f"[Bad]({href})", encoding="utf8")
                with self.assertRaises(ValueError, msg=href):
                    check_links(file, published)

    def test_raw_group_binds_full_names_and_bytes(self):
        name = "runs/003/cells/a.json"
        item = sha256(b"{}\n").hexdigest()
        expected = dict(files=1, sha256=digest({name: item}))
        self.assertEqual(record_group({name: item}), expected)
        check_group("003", {name: item}, expected)
        for changed in ({}, {name: sha256(b"{}").hexdigest()}, {name.upper(): item}):
            with self.assertRaisesRegex(ValueError, "003"):
                check_group("003", changed, expected)

    def test_bilingual_headline_counts_seeds_including_ties(self):
        row = dict(mean=-.2, low=-.4, high=0, positive=1, negative=2, n=5)
        data = dict(config=dict(budget=7500), views={
            axis: {"all": {"pairs": {"C1-B1": row}}} for axis in ("real", "total")
        })
        for zh in (False, True):
            result = headline(data, zh)
            self.assertEqual(result.count("7,500"), 2)
            self.assertEqual(result.count("1 / 2 / 2"), 2)
            self.assertIn("−0.2000", result)
            self.assertIn("[−0.4000, +0.0000]", result)
