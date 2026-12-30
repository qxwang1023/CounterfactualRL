"""The public surface must work without local helper files or Git metadata."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.storage import digest
from lab.world import ROOT
from tools.check_release import check_links
from tools.distribution import PROFILES, public_names, record_group, check_group, inspect_files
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

    def test_public_manifest_has_no_git_dependency(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            content = b"independent\n"
            (root/"README.md").write_bytes(content)
            records = {f"{i:03d}": record_group({}) for i in range(1, len(PROFILES)+1)}
            names = ["README.md", "runs/001/parameters.json"]
            path = root/names[1]
            path.parent.mkdir(parents=True)
            path.write_bytes(b"{}\n")
            entries = {name: sha256((root/name).read_bytes()).hexdigest() for name in names}
            records["001"] = record_group({names[1]: entries[names[1]]})
            summary = inspect_files(root, names, records)
            self.assertEqual(summary["sha256"], digest(entries))
            self.assertEqual(summary["bytes"], len(content)+3)
            self.assertEqual(summary["entries"], entries)
            self.assertEqual(inspect_files(root, reversed(names), records), summary)
            for bad in ("runs/011/cells/a.json", "report/notes.md", "../README.md", "MORNING.md",
                        "versions/001/README.md", ".local/example.json", "tools/.private/config.json",
                        "tools\\probe.py", "README.md", "report/not-supplied.html", "config/absent.json"):
                with self.subTest(name=bad), self.assertRaises(ValueError):
                    inspect_files(root, [*names, bad], records)
            path.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "001"):
                inspect_files(root, names, records)
            (root/"STOP_REQUESTED").touch()
            with self.assertRaisesRegex(SystemExit, "STOP_REQUESTED"):
                inspect_files(root, names, records)
            self.assertTrue((root/"STOP_REQUESTED").is_file())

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
