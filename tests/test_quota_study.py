"""Control-flow tests on synthetic records, with no training or online branches."""
from __future__ import annotations

from contextlib import chdir
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.runner import one_writer
from lab.storage import digest, read, write
from lab.world import ROOT
from tests import quota_examples as examples
from tools import quota_batch as unit
from tools import quota_blind as blind
from tools import quota_rank as rank
from tools import quota_seal as seal
from tools import quota_study as study
from tools import check_quota_queues as observed
from tools.quota_store import Ledger
from tools.write_runtime import Halt


def fake_worker(job, parents, guard):
    phase, n = job["phase"], job["number"]
    raw = {k: (v,) for k, v in parents.items()}
    if phase == "audit":
        raw["visible"] = examples.capture(72, n % 4),
    result = examples.outputs(phase, n, raw, 72)
    if phase != "audit":
        return result, {}
    return result, dict(by_rule={
        name: dict(restore=0.0, continuation=0.001, frozen=0.0, fingerprint=0.0) for name in rank.RULES})


class TestStore(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.schedule = examples.synthetic_schedule(2)
        self.runs = read(ROOT/"config/quota-plan.json")["runs"]
        self.ledger = Ledger(self.root, self.schedule, self.runs, 1_000_000)
        self.sample = study.Study(self.ledger)
        simulated = patch.object(study, "work", fake_worker)
        simulated.start()
        self.addCleanup(simulated.stop)

    def first(self, phase):
        return self.ledger.path(next(self.schedule.tasks(phase)))

    def through(self, stage, *, seal_last=True):
        for key in seal.STAGES:
            for phase in unit.GATES[key]:
                self.sample.run(phase)
            if key != stage or seal_last:
                self.sample.seal(key, create=True)
            if key == stage:
                return

    def test_complete_two_blocks_and_reopen(self):
        self.through("paid")
        status = self.sample.inventory()
        self.assertEqual(10, sum(v["present"] for v in status["phases"]))
        self.assertEqual(self.ledger.limit-status["raw_left"], sum(v["bytes"] for v in status["phases"]))
        other = study.Study(self.ledger)
        other.connect("paid")
        for tag in seal.STAGES:
            self.assertEqual(self.sample.chain.signature(tag), other.seal(tag))
        summary = other.run("audit", verify=True)
        self.assertEqual((summary["new"], summary["reused"]), (0, 2))
        self.assertEqual(summary["scientific"], other.run("audit")["scientific"])

    def test_forward_only_and_missing_predecessors(self):
        for phase in ("rank", "audit", "census", "price", "prefix", "assign"):
            with self.subTest(phase=phase), self.assertRaises(ValueError):
                self.sample.run(phase)
            self.assertFalse(self.ledger.folder(phase).exists())
        self.sample.run("visible", limit=1)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.sample.run("prefix")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.sample.seal("seats", create=True)
        self.assertFalse((self.ledger.config/seal.filename("seats")).exists())

    def test_future_files_forbid_a_new_seal(self):
        self.through("seats", seal_last=False)
        self.ledger.folder("census").mkdir()
        with self.assertRaisesRegex(ValueError, "downstream"):
            self.sample.seal("seats", create=True)
        self.assertFalse((self.ledger.config/seal.filename("seats")).exists())

    def test_no_branch_until_all_order_receipts(self):
        self.through("seats")
        self.sample.run("rank", limit=1)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.sample.seal("queues", create=True)
        with self.assertRaisesRegex(ValueError, "missing"):
            self.sample.run("audit")
        self.assertFalse(self.ledger.folder("audit").exists())
        self.sample.run("rank")
        self.sample.seal("queues", create=True)
        self.sample.run("audit", limit=1)
        with self.assertRaisesRegex(ValueError, "missing"):
            self.sample.run("census")
        self.assertFalse(self.ledger.folder("census").exists())

    def test_quarantine_preserves_bytes_and_refuses_other_names(self):
        self.sample.run("visible", limit=1)
        path = self.first("visible")
        partial = path.with_name("."+path.name+".m1i2v3x4.tmp")
        stray = path.with_name("unrelated.tmp")
        partial.write_bytes(b"unfinished data")
        stray.write_bytes(b"other")
        before = self.ledger.remaining()
        with self.assertRaisesRegex(ValueError, "unrecognized or incomplete"):
            self.sample.run("visible")
        moved = self.sample.isolate("visible")
        self.assertEqual(len(moved), 1)
        self.assertFalse(partial.exists())
        self.assertEqual(stray.read_bytes(), b"other")
        self.assertEqual((self.ledger.quarantine_dir()/moved[0]["file"]).read_bytes(), b"unfinished data")
        self.assertEqual(before, self.ledger.remaining())
        self.assertEqual(self.ledger.rejected_bytes(), len(b"unfinished data"))
        self.assertTrue(path.is_file())
        with self.assertRaises(ValueError):
            self.sample.run("visible")

    def test_budget_and_no_partial_manifest(self):
        small = Ledger(self.root, self.schedule, self.runs, 1)
        with self.assertRaisesRegex(ValueError, "manifest exceeds"):
            study.Study(small).run("visible")
        self.assertFalse(small.folder("visible").exists())
        enough_header = Ledger(self.root, self.schedule, self.runs, 400)
        with self.assertRaisesRegex(Halt, "storage allowance"):
            study.Study(enough_header).run("visible")
        self.assertFalse(self.first("visible").exists())
        self.assertLessEqual(enough_header.remaining(), 400)

    def test_recover_empty_directory_after_interrupted_manifest(self):
        directory = self.ledger.folder("visible")
        directory.mkdir(parents=True)
        temp = directory/".manifest.json.lqwx_r09.tmp"
        temp.write_bytes(b"incomplete")
        with self.assertRaisesRegex(ValueError, "unexpected file"):
            self.sample.run("visible")
        files = self.sample.isolate("visible")
        self.assertEqual(files[0]["bytes"], len(b"incomplete"))
        self.assertEqual(self.sample.inventory()["phases"][0]["present"], 0)
        self.assertEqual(self.sample.run("visible", limit=1)["new"], 1)
        self.assertTrue((directory/"manifest.json").is_file())

    def test_recover_seal_and_read_a_relative_path(self):
        self.through("seats", seal_last=False)
        directory = self.ledger.config
        directory.mkdir(parents=True)
        path = directory/seal.filename("seats")
        fragment = path.with_name("."+path.name+".12345678.tmp")
        fragment.write_bytes(b"draft")
        with self.assertRaisesRegex(ValueError, "unresolved atomic fragment"):
            self.sample.seal("seats", create=True)
        self.assertFalse(path.exists())
        self.assertEqual(self.sample.isolate("seats")[0]["bytes"], 5)
        expected = self.sample.seal("seats", create=True)
        with chdir(self.root):
            self.assertEqual(observed.read_doc(Path("config"), "seats")["sha256"], expected)
        with self.assertRaisesRegex(ValueError, "unknown checkpoint"):
            observed.read_doc(directory, "../other")

    def test_header_changed_or_empty_foreign_folder(self):
        self.sample.run("visible", limit=1)
        manifest = self.ledger.folder("visible")/"manifest.json"
        original = read(manifest)
        changed = dict(original, order=digest("different order"))
        write(manifest, changed)
        with self.assertRaisesRegex(ValueError, "different manifest"):
            self.sample.run("visible")
        self.assertEqual(changed, read(manifest))
        self.assertEqual(self.sample.isolate("prefix"), [])

    def test_record_rejected_without_destructive_repair(self):
        self.sample.run("visible", limit=1)
        path = self.first("visible")
        data = read(path)
        data["body"]["binding"]["task"]["seeds"].reverse()
        data["sha256"] = digest(data["body"])
        write(path, data)
        raw = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "identity changed"):
            self.sample.run("visible")
        self.assertEqual(self.sample.isolate("visible"), [])
        self.assertEqual(path.read_bytes(), raw)

    def test_detect_replacement_before_next_unit(self):
        self.through("seats")
        path = self.ledger.config/seal.filename("seats")
        path.write_bytes(path.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError, "replaced"):
            self.sample.run("rank")
        self.assertFalse(self.ledger.folder("rank").exists())
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            study.Study(self.ledger).connect("seats")

    def test_recheck_other_block_after_sealing_in_same_process(self):
        self.through("queues")
        # The sparse prefix of the final block is not a direct parent of the
        # first R branch. It still has to match before that branch can start.
        path = self.ledger.path(self.schedule.task("prefix", 10032))
        data = read(path)
        data["body"]["science"] = digest("other prefix")
        data["sha256"] = digest(data["body"])
        write(path, data)
        with self.assertRaisesRegex(ValueError, "scientific digest"):
            self.sample.run("audit", limit=1)
        self.assertFalse(self.ledger.folder("audit").exists())

    def test_writer_exclusion_and_stop(self):
        with one_writer(self.ledger.runs):
            with self.assertRaisesRegex(RuntimeError, "already holds"):
                self.sample.run("visible")
        flag = self.root/"STOP_REQUESTED"
        flag.write_bytes(b"synthetic")
        with self.assertRaisesRegex(Halt, "STOP_REQUESTED"):
            self.sample.run("visible")
        self.assertEqual(flag.read_bytes(), b"synthetic")
        self.assertFalse(self.ledger.folder("visible").exists())

    def test_stop_after_first_atomic_commit(self):
        flag = self.root/"STOP_REQUESTED"

        def signal(progress):
            self.assertEqual(progress["seen"], 1)
            self.assertEqual(progress["event"], "unit")
            flag.touch()

        with self.assertRaisesRegex(Halt, "STOP_REQUESTED"):
            self.sample.run("visible", progress=signal)
        self.assertTrue(flag.exists())
        self.assertEqual(self.ledger.inventory("visible")["present"], 1)
        self.assertTrue(self.first("visible").is_file())

    def test_resume_after_progress_failure(self):
        def fail(_):
            raise ArithmeticError("after commit")

        with self.assertRaisesRegex(ArithmeticError, "after commit"):
            self.sample.run("visible", progress=fail)
        path = self.first("visible")
        original = path.read_bytes()
        other = study.Study(self.ledger)
        summary = other.run("visible", limit=1)
        self.assertEqual((summary["new"], summary["reused"]), (1, 1))
        self.assertEqual(original, path.read_bytes())
        self.assertEqual(summary["scientific"], other.run("visible", verify=True)["scientific"])

    def test_cold_one_block_matches_reference_and_cannot_publish(self):
        self.through("paid")
        folder = self.root/"cold"
        folder.mkdir()
        ledger = Ledger(folder, self.schedule, self.runs, 1_000_000)
        cold = study.Study(ledger, reference=self.ledger.config, single=10032)
        for phase in ("visible", "prefix", "assign", "rank", "audit"):
            result = cold.run(phase)
            self.assertEqual(result["new"], 1)
        cold.connect("paid")
        with self.assertRaisesRegex(ValueError, "full run"):
            cold.seal("paid", create=True)
        with self.assertRaisesRegex(ValueError, "cold block"):
            cold.run("visible", number=10031)
        self.assertFalse(ledger.config.exists())


class TestVisibleInterface(unittest.TestCase):
    def test_masked_fields_not_read_or_forwarded(self):
        class Restricted(dict):
            def __getitem__(self, key):
                if key not in {"number", "phase", "visible", "assign"}:
                    raise AssertionError("unexpected read of " + key)
                return super().__getitem__(key)

        rows = examples.capture()
        common = dict(MR="forbidden", RR="forbidden", first_action=12, seed=99, filename="label")
        calls = []

        def invoke(packet):
            calls.append(deepcopy(packet))
            return (rank.assign if packet["stage"] == "assign" else rank.rank)(packet), {}

        with patch.object(blind, "run_worker", invoke):
            for fields in ({}, common, dict(zip(common, reversed(list(common.values()))))):
                job = Restricted(number=10031, phase="assign", seeds=[0]*8, **fields)
                source = Restricted(visible=rows, **fields)
                allocation, _ = study.work(job, source, lambda: None)
                job["phase"] = "rank"
                source["assign"] = allocation
                study.work(job, source, lambda: None)
        self.assertEqual(calls[:2], calls[2:4])
        self.assertEqual(calls[:2], calls[4:])
        for packet in calls:
            for row in packet["rows"]:
                self.assertEqual(set(row), {"map", "step", "gap", "choices"})
            self.assertFalse(set(common).intersection(packet))


if __name__ == "__main__":
    unittest.main()
