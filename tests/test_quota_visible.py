"""Exercise M coverage on synthetic receipts. No learner, branch or outcome access."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.storage import digest, read, write
from lab.world import ROOT
from tests import quota_examples as examples
from tools import check_quota_visible as audit
from tools import quota_study as study
from tools import screen_batch as codec
from tools.quota_store import Ledger


class TestVisible(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        schedule = examples.synthetic_schedule(3)
        self.roster = audit.f.Roster(schedule.registration, schedule.experiment, schedule.training,
                                     (), (), 1_000_000, schedule.offset)
        ledger = Ledger(self.root, schedule, read(ROOT/"config/quota-plan.json")["runs"], 1_000_000)
        self.study = study.Study(ledger)
        self.files = [ledger.path(t) for t in schedule.tasks("visible")]
        self.sim = patch.object(study, "work", return_value=(examples.capture(), {}))
        self.sim.start()
        self.addCleanup(self.sim.stop)

    def verify(self, **kwargs):
        return audit.verify(self.root, self.roster, **kwargs)

    def test_interruption_and_recovery(self):
        result = self.study.run("visible", limit=2)
        before = [p.read_bytes() for p in self.files[:2]]
        report = self.verify(expect=result["scientific"])
        self.assertEqual(report, dict(schema="quota-visible-coverage/1",
                         registration=self.roster.registration, experiment=self.roster.experiment,
                         phase="visible", blocks=2, total_blocks=3, missing_blocks=1, seeds=16,
                         total_seeds=24, positions=144, scientific=result["scientific"]))
        self.assertEqual(before, [p.read_bytes() for p in self.files[:2]])
        self.assertFalse(self.files[2].exists())
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.study.run("prefix")
        full = self.study.run("visible")
        self.assertEqual((full["new"], full["reused"]), (1, 2))
        self.assertEqual(self.verify(expect=full["scientific"])["missing_blocks"], 0)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.verify(expect=result["scientific"])

    def test_no_later_stage_or_scores(self):
        self.study.run("visible", limit=1)
        later = self.study.ledger.folder("census")/"cells"
        later.mkdir(parents=True)
        (later/"unreadable.json").write_bytes(b"invalid")
        with (patch.object(audit.f.queues, "probability", side_effect=AssertionError),
              patch.object(audit.f.queues, "codes", side_effect=AssertionError),
              patch.object(audit.f, "read", side_effect=AssertionError)):
            self.assertEqual(self.verify()["blocks"], 1)

    def test_empty_missing_or_extra_file(self):
        with self.assertRaisesRegex(ValueError, "M directory"):
            self.verify()
        self.study.run("visible", limit=2)
        a, _, c = self.files
        c.write_bytes(a.read_bytes())
        a.unlink()
        with self.assertRaisesRegex(ValueError, "without gaps"):
            self.verify()
        a.write_bytes(c.read_bytes())
        c.rename(c.with_suffix(".tmp"))
        with self.assertRaisesRegex(ValueError, "without gaps"):
            self.verify()

    def test_manifest_and_block_address(self):
        self.study.run("visible", limit=2)
        a, b, _ = self.files
        b.write_bytes(a.read_bytes())
        with self.assertRaisesRegex(ValueError, "assignment to block"):
            self.verify()
        path = a.parents[1]/"manifest.json"
        write(path, dict(read(path), count=2))
        with self.assertRaisesRegex(ValueError, "manifest"):
            self.verify()

    def test_changed_during_read(self):
        self.study.run("visible", limit=1)
        original = audit.receipt

        def change(path, expected):
            signature = original(path, expected)
            self.study.run("visible", limit=1)
            return signature

        with patch.object(audit, "receipt", change), self.assertRaisesRegex(ValueError, "changed"):
            self.verify()

    def test_clock_excluded_but_checked(self):
        result = self.study.run("visible", limit=1)
        path = self.files[0]
        body = read(path)["body"]
        for seconds in (0.125, 150):
            body["runtime"]["seconds"] = seconds
            write(path, dict(body=body, sha256=digest(body)))
            if seconds == 150:
                with self.assertRaisesRegex(ValueError, "elapsed clock"):
                    self.verify()
            else:
                self.verify(expect=result["scientific"])

    def test_rejects_repacked_invalid_windows(self):
        self.study.run("visible", limit=1)
        path = self.files[0]
        body = read(path)["body"]
        for edit in (dict(points=[[0, True]]), dict(choices=[[129, 2, 2, 1, 0]]),
                     dict(choices=[[8, 2, 2, 1, 0], [8, 2, 2, 1, 1]]),
                     dict(proof="damaged"), dict(unexpected=True)):
            data = examples.capture()
            data["rows"][0].update(edit)
            write(path, codec.receipt(body["binding"], data, body["runtime"]))
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, "M "):
                self.verify()

    def test_checksum_and_scientific_digest(self):
        self.study.run("visible", limit=1)
        path = self.files[0]
        doc = read(path)
        doc["body"]["science"] = "0"*64
        write(path, doc)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.verify()
        doc["sha256"] = digest(doc["body"])
        write(path, doc)
        with self.assertRaisesRegex(ValueError, "scientific commitment"):
            self.verify()

    def test_local_paths_only(self):
        self.assertEqual(audit.location(None), ROOT)
        for value in (Path("."), Path(".local"), Path("runs"), Path(".local/../runs")):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "local replay"):
                audit.location(value)


if __name__ == "__main__":
    unittest.main()
