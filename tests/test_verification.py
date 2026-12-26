"""Regression tests for the checks that run from a public checkout or ZIP."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.world import ROOT
from tools import verify
from tools.check_rebuild import compare_reports, require_interpreter


class DistributionChecks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=ROOT, prefix=".test-verify-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def test_exact_file_set_and_bytes_required(self):
        supplied = self.base / "supplied"
        rebuilt = self.base / "rebuilt"
        for folder in (supplied, rebuilt):
            folder.mkdir()
            (folder / "index.html").write_bytes(b"one\ntwo\n")
        self.assertEqual(compare_reports(supplied, rebuilt), 1)
        (rebuilt / "index.html").write_bytes(b"one\r\ntwo\r\n")
        with self.assertRaisesRegex(ValueError, "changed.*index.html"):
            compare_reports(supplied, rebuilt)
        self.assertEqual((supplied / "index.html").read_bytes(), b"one\ntwo\n")
        (rebuilt / "index.html").unlink()
        (rebuilt / "extra.csv").touch()
        with self.assertRaisesRegex(ValueError, "extra.csv.*index.html"):
            compare_reports(supplied, rebuilt)

    def test_empty_and_incomplete_rebuilds_cannot_pass(self):
        for folder in (self.base / "one", self.base / "two"):
            folder.mkdir()
        with self.assertRaisesRegex(ValueError, "empty"):
            compare_reports(self.base / "one", self.base / "two")
        (self.base / "one" / "drift.svg").touch()
        with self.assertRaisesRegex(ValueError, "drift.svg"):
            compare_reports(self.base / "one", self.base / "two")

    def test_full_check_explains_the_python_minor_version(self):
        require_interpreter([3, 14], (3, 14, 6))
        with self.assertRaisesRegex(ValueError, r"Python 3\.14.*without --full"):
            require_interpreter([3, 14], (3, 13, 8))

    def test_rejects_missing_ambiguous_and_outside_fixture_paths(self):
        sample = self.base / ".local" / "trace-check-Qw1e2R"
        sample.mkdir(parents=True)
        message = f"Node test fixtures: {sample.relative_to(self.base)}\n"
        self.assertEqual(verify.fixture_directory(self.base, message), sample)
        for result in ("", message * 2, "Node test fixtures: ../test",
                       "Node test fixtures: .local/trace-check-aaaaaa",
                       "Node test fixtures: .local/trace-check-Qw1e2R/../other"):
            with self.subTest(result=result):
                with self.assertRaises(ValueError):
                    verify.fixture_directory(self.base, result)

    def test_stop_prevents_the_next_command(self):
        (self.base / "STOP_REQUESTED").touch()
        with patch.object(verify, "ROOT", self.base), patch("subprocess.run") as start:
            with self.assertRaisesRegex(SystemExit, "STOP_REQUESTED"):
                verify.run("python", "run.py", "smoke")
            start.assert_not_called()
        self.assertTrue((self.base / "STOP_REQUESTED").exists())

    def test_python_only_skips_node_and_regular_check_skips_full_rebuild(self):
        with patch.object(verify, "run", return_value="") as run:
            verify.check(python_only=True, full=False)
        calls = [x.args for x in run.call_args_list]
        self.assertIn(("python", "tools/check_release.py"), calls)
        self.assertIn(("python", "-m", "unittest", "discover"), calls)
        self.assertFalse(any("node" in x or "tools/check_engine.py" in x
                             or "tools/check_rebuild.py" in x for x in calls))
