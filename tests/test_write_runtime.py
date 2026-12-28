"""Recovery, deadlines and audit linkage, using isolated fixtures and no formal training."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from lab.storage import read
from lab.world import ROOT
from lab.write_records import verify_record
from tools.write_runtime import Guard, Halt, immutable, plan


class GuardControls(TestCase):
    def setUp(self):
        self.work = TemporaryDirectory(dir=ROOT, prefix=".test-write-")
        self.scratch = Path(self.work.name)

    def tearDown(self):
        self.work.cleanup()

    def test_preserve_marker_and_enforce_wall_budget(self):
        t = [20.]
        guard = Guard(self.scratch, seconds=1000, clock=lambda: t[0])
        self.assertLessEqual(guard.until, 170.)
        t[0] = 170.
        with self.assertRaisesRegex(Halt, "time"):
            guard()
        stop = self.scratch/"STOP_REQUESTED"
        stop.touch()
        with self.assertRaisesRegex(Halt, "STOP_REQUESTED"):
            Guard(self.scratch)
        self.assertTrue(stop.is_file())

    def test_memory_limit_and_no_mixed_design(self):
        with patch("tools.write_runtime.peak_mib", return_value=850.):
            with self.assertRaisesRegex(Halt, "memory"):
                Guard(self.scratch)
        target = self.scratch/"design.json"
        immutable(target, {"id": 1})
        immutable(target, {"id": 1})
        with self.assertRaisesRegex(ValueError, "refusing"):
            immutable(target, {"id": 2})
        self.assertEqual(read(target), {"id": 1})

    def test_foreign_id_rejected_before_any_learned_data_are_read(self):
        task = dict(map="short", role="main", seed=11)
        with self.assertRaisesRegex(ValueError, "foreign job"):
            verify_record(dict(signature="x", job=task), "x", dict(task, seed=23), plan())
        with self.assertRaisesRegex(ValueError, "foreign job"):
            verify_record(dict(signature="old"), "new", task, plan())
