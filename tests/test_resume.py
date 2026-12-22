from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab import runner
from lab.storage import atomic, read, write
from lab.world import ROOT


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(dir=ROOT, prefix=".test-")
        self.root = Path(self.temp.name).resolve()
        self.assertEqual(self.root.parent, ROOT)
        self.addCleanup(self.temp.cleanup)
        self.cfg = dict(read(ROOT / "config/smoke.json"), budget=120, intervals=2, episodes=3)

    def run_batch(self, **kwargs):
        return runner.execute(self.cfg, 1, resume=True, root=self.root, quiet=True, **kwargs)

    def test_resume_skip_and_new_identity(self):
        first = self.run_batch(max_batches=1)
        self.assertEqual(first["reason"], "batch limit")
        resumed = self.run_batch()
        self.assertEqual((resumed["new"], resumed["reused"]), (1, 1))
        self.assertEqual(self.run_batch()["new"], 0)
        self.cfg["budget"] += 60
        self.assertEqual(self.run_batch()["run"], "002")
        with patch.object(runner, "VERSION", "different"):
            self.assertEqual(self.run_batch()["run"], "003")

    def test_stop_between_batches_keeps_file(self):
        flag = self.root / "STOP_REQUESTED"

        def request_stop(*_args):
            flag.touch()

        with patch.object(runner, "checkpoint", side_effect=request_stop):
            result = self.run_batch()
        self.assertEqual((result["reason"], result["new"]), ("STOP_REQUESTED", 1))
        self.assertTrue(flag.is_file())
        self.assertEqual(self.run_batch()["new"], 0)

    def test_expired_session_and_delivery_unlock(self):
        session = dict(phase="active", deadline="2001-01-01T00:00:00+00:00")
        write(self.root / "STATE.json", session)
        self.assertEqual(self.run_batch()["reason"], "time")
        session["phase"] = "delivered"
        write(self.root / "STATE.json", session)
        self.assertEqual(self.run_batch()["new"], 2)

    def test_global_acceptance_time_and_minute_cap(self):
        write(self.root / "STATE.json", dict(phase="active", deadline="2100-01-01T00:00:00+00:00",
              acceptance_at="2001-01-01T00:00:00+00:00"))
        self.assertEqual(self.run_batch()["reason"], "time")
        for minutes in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                runner.remaining(self.root, minutes)
        self.assertEqual(runner.execute(self.cfg, 1e-8, root=self.root)["new"], 0)

    def test_interrupt_leaves_only_prior_commit(self):
        original = runner.run_cell

        def break_cell(board, seed, *args, **kwargs):
            if seed == 23:
                raise KeyboardInterrupt
            return original(board, seed, *args, **kwargs)
        with patch.object(runner, "run_cell", side_effect=break_cell):
            with self.assertRaises(KeyboardInterrupt):
                self.run_batch()
        self.assertEqual(self.run_batch()["reused"], 1)
        path = self.root / "runs/001/cells/short-23-A.json"
        data = read(path)
        data["result"]["points"][1]["wins"] = 999
        write(path, data)
        with self.assertRaises(ValueError):
            self.run_batch()

    def test_atomic_failure_keeps_old_content(self):
        path = self.root / "data.json"
        atomic(path, "before")
        with patch("lab.storage.os.replace", side_effect=OSError("interrupt")):
            with self.assertRaises(OSError):
                atomic(path, "after")
        self.assertEqual(path.read_text(), "before")
        self.assertEqual(list(self.root.glob("*.tmp")), [])
