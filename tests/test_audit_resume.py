"""Use four small, real cells so an extracted source tree can test audit recovery."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab import runner
from lab.storage import digest, read, write
from lab.world import ROOT
from tools import audit, audit_batches


class AuditRecovery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=ROOT, prefix=".test-audit-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.report = self.root / "report"
        self.run_dir = self.root / "runs/001"
        self.checkpoint = self.root / ".local/audit/report.json"
        cfg = dict(read(ROOT / "config/smoke.json"), name="study", budget=120,
                   intervals=2, episodes=3, methods=["A", "C1"])
        self.assertEqual(runner.execute(cfg, 1, root=self.root, quiet=True)["new"], 4)
        self.enterContext(patch.object(audit, "ROOT", self.root))
        self.enterContext(patch.object(audit, "locate",
                            side_effect=lambda name: self.run_dir if name == "study" else None))
        self.log = self.enterContext(redirect_stdout(StringIO()))

    def outputs(self):
        return {p.name: p.read_bytes() for p in self.report.glob("*")}

    def interrupt(self):
        replay = audit.check_endpoint
        calls = 0

        def break_third(*args):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise KeyboardInterrupt
            return replay(*args)

        with patch.object(audit, "check_endpoint", side_effect=break_third):
            with self.assertRaises(KeyboardInterrupt):
                audit.main(self.report)
        self.assertEqual(len(read(self.checkpoint)["entries"]), 2)

    def test_resume_mid_record_matches_fresh_reports_and_clears_checkpoint(self):
        self.interrupt()
        self.assertEqual(self.outputs(), {})
        audit.main(self.report, resume=True)
        self.assertIn("endpoints reused=2 recomputed=4", self.log.getvalue())
        resumed = self.outputs()
        self.assertEqual(set(resumed), {"audit.json", "endpoint-probabilities.csv"})
        self.assertEqual(read(self.checkpoint)["entries"], {})
        audit.main(self.report)
        self.assertEqual(self.outputs(), resumed)
        self.assertIn("endpoints reused=0 recomputed=6", self.log.getvalue())

    def test_stop_during_replay_keeps_existing_reports_and_flag(self):
        audit.main(self.report)
        before = self.outputs()
        flag = self.root / "STOP_REQUESTED"
        replay = audit.check_endpoint

        def stop(*args):
            flag.touch()
            return replay(*args)

        with patch.object(audit, "check_endpoint", side_effect=stop):
            with self.assertRaisesRegex(SystemExit, "STOP_REQUESTED"):
                audit.main(self.report)
        self.assertTrue(flag.is_file())
        self.assertEqual(self.outputs(), before)
        self.assertEqual(len(read(self.checkpoint)["entries"]), 1)

    def test_timeout_after_first_record_is_recoverable(self):
        replay = audit.check_endpoint
        with patch.object(audit_batches, "perf_counter", return_value=0) as clock:
            def slow(*args):
                clock.return_value = 166
                return replay(*args)

            with patch.object(audit, "check_endpoint", side_effect=slow):
                with self.assertRaisesRegex(SystemExit, "out of time"):
                    audit.main(self.report)
        self.assertEqual(self.outputs(), {})
        audit.main(self.report, resume=True)
        self.assertIn("endpoints reused=1 recomputed=5", self.log.getvalue())

    def test_short_batches_renew_time_but_obey_the_session_limit(self):
        batches = audit_batches.ReplayBatches(self.root, rebuild=False, resume=False)
        with patch.object(audit_batches, "BATCH_SIZE", 1), \
             patch.object(audit_batches, "perf_counter", return_value=0) as clock:
            batches.guard()
            clock.return_value = 140
            batches.finish_cell()
            self.assertTrue(self.checkpoint.exists())
            batches.guard()
            clock.return_value = 280
            batches.finish_cell()
            write(self.root / "STATE.json", dict(phase="active", deadline="2001-01-01T00:00:00+00:00"))
            with self.assertRaisesRegex(SystemExit, "out of time"):
                batches.guard()

    def test_changed_record_is_recomputed_and_corrupt_input_is_rejected(self):
        self.interrupt()
        path = self.run_dir / "cells/short-11-A.json"
        raw = read(path)
        raw["seconds"]["cell"] += 0.01
        write(path, raw)
        with self.assertRaisesRegex(ValueError, "corrupt result record"):
            audit.main(self.report, resume=True)
        raw["checksum"] = digest([raw["job"], raw["result"], raw["seconds"]])
        write(path, raw)
        audit.main(self.report, resume=True)
        self.assertIn("endpoints reused=1 recomputed=5", self.log.getvalue())

    def test_corrupt_checkpoint_requires_a_fresh_audit(self):
        self.interrupt()
        data = read(self.checkpoint)
        data["entries"].popitem()
        write(self.checkpoint, data)
        with self.assertRaisesRegex(ValueError, "without --resume"):
            audit.main(self.report, resume=True)
        self.assertEqual(self.outputs(), {})
        audit.main(self.report)
        self.assertIn("endpoints reused=0 recomputed=6", self.log.getvalue())

    def test_invalid_probability_mass_is_rejected_even_with_a_valid_checksum(self):
        self.interrupt()
        data = read(self.checkpoint)
        next(iter(data["entries"].values()))[1:] = [0.0, 0.8, 0.8]
        data["checksum"] = digest([data["code"], data["entries"]])
        write(self.checkpoint, data)
        with self.assertRaisesRegex(ValueError, "Invalid endpoint"):
            audit.main(self.report, resume=True)
        self.assertEqual(self.outputs(), {})

    def test_rebuild_and_new_code_cannot_reuse_a_report_checkpoint(self):
        self.interrupt()
        saved = self.checkpoint.read_bytes()
        audit.main(self.root / "rebuild", resume=True)
        self.assertEqual(self.checkpoint.read_bytes(), saved)
        self.assertIn("endpoints reused=0 recomputed=6", self.log.getvalue())
        with patch.object(audit_batches, "identity", return_value="changed"):
            audit.main(self.report, resume=True)
        self.assertEqual(self.log.getvalue().count("endpoints reused=0 recomputed=6"), 2)
