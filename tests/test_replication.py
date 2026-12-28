"""Design integrity and interrupted-collection tests. No training, no local results."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from lab.storage import digest, read, write
from lab.world import ROOT
from tools.replicate import inspect_grid, process, target
from tools.replication_design import (LOCK, assignment, candidate_seeds, excluded,
                                      label, loaded, pilot_tasks, schedule, task, validate_lock)
from tools.replication_engine import METHODS, decode_path, encode_path, plans, subset_order
from tools.write_runtime import Halt


class Cohort(unittest.TestCase):
    def setUp(self):
        self.spec, self.p = plans()

    def test_no_reuse_and_no_outcome_fields(self):
        held = excluded(self.spec, self.p)
        self.assertEqual(len(held), 91)
        seeds = candidate_seeds(self.spec)
        self.assertEqual(seeds, list(range(7310001, 7311025)))
        self.assertFalse(set(held) & set(seeds))
        self.assertEqual(len(set(label(j) for j in pilot_tasks(self.spec))), 36)
        for field in ("recovery", "development", "pilot"):
            altered = deepcopy(self.spec)
            altered[field].append(610015)
            with self.assertRaises(ValueError):
                excluded(altered, self.p)

    def test_capacity_uses_worst_bill_and_nested_random_order(self):
        bill = {k: {"seconds": 1, "bytes": 1000} for k in (*METHODS, "exhaustive")}
        report = assignment(self.spec, bill, 30000, 230_000_000)
        expected = candidate_seeds(self.spec)
        self.assertEqual(report["training"], expected)
        self.assertEqual(report["dense"], subset_order(expected)[:512])
        self.assertEqual(report["exhaustive"], report["dense"][:4])
        self.assertEqual(report["anchor"], report["future"])
        self.assertEqual(report["trials"], 64)
        self.assertEqual(len(list(schedule(self.spec, report, "future"))), 3 * 128 * 8)
        limited = assignment(self.spec, bill, 3500, 230_000_000)
        self.assertEqual(limited["training"], expected[:512])
        with self.assertRaises(ValueError):
            assignment(self.spec, bill, 500, 230_000_000)
        with self.assertRaises(ValueError):
            assignment(self.spec, bill, 30000, 5000)

    def test_frozen_order_and_source_hashes(self):
        spec, _, sel, _ = loaded()
        self.assertEqual(list(schedule(spec, sel, "main"))[0]["seed"], 7310001)
        for field in ("training", "dense", "anchor", "future", "exhaustive"):
            changed = read(ROOT / LOCK)
            changed["design"]["selected"][field].reverse()
            changed["signature"] = digest(changed["design"])
            with self.assertRaises(ValueError):
                validate_lock(changed)

    def test_integer_sequence_length_range_and_trailing_data(self):
        original = [[0, 1, 2, 5], [1, 2, 3, 0]]
        encoded = encode_path(original, 5)
        self.assertEqual(decode_path(encoded, 5, 2), original)
        for n, length in ((5, 3), (5, 1), (4, 2)):
            with self.assertRaises(ValueError):
                decode_path(encoded, n, length)
        with self.assertRaises(ValueError):
            decode_path(encoded + "AAAA", 5, 2)


class SafeRestart(unittest.TestCase):
    """Use small constructed receipts to exercise restart and rejection."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir=ROOT, prefix=".test-replication-")
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name).resolve()
        self.spec, self.p = plans()
        self.seed = self.spec["development"][0]
        self.schedule = dict(training=[self.seed])
        self.inputs = (self.spec, self.p, self.schedule, "development")
        self.first = task("main", "short", self.seed, self.spec)

    def run_test_grid(self, **kwargs):
        return process("main", root=self.root, inputs=self.inputs, **kwargs)

    def test_stops_before_the_first_job(self):
        stop = self.root / "STOP_REQUESTED"
        stop.touch()
        with self.assertRaises(Halt):
            self.run_test_grid()
        self.assertTrue(stop.is_file())
        self.assertFalse((self.root / "runs").exists())

    def test_crash_cannot_leave_a_resumable_partial_record(self):
        def crash(*args):
            raise InterruptedError("no completed map")
        with self.assertRaises(InterruptedError):
            self.run_test_grid(worker=crash)
        self.assertFalse(target(self.root, self.spec, self.first).exists())
        status = inspect_grid(self.root, self.spec, self.schedule, "main", "development",
                              complete=False)
        self.assertEqual(status, dict(files=0, expected=3, missing=3))
        with self.assertRaises(ValueError):
            self.run_test_grid(verify=True)
        with self.assertRaises(ValueError):
            self.run_test_grid(seed=610015)
        with self.assertRaises(ValueError):
            self.run_test_grid(limit=0)

    def test_corruption_is_not_a_request_to_replace(self):
        def crash(*args):
            raise InterruptedError
        with self.assertRaises(InterruptedError):
            self.run_test_grid(worker=crash)
        path = target(self.root, self.spec, self.first)
        for bad in (
            dict(signature="different", task=self.first),
            dict(signature="development", task={**self.first, "seed": 11}),
            dict(signature="development", task=self.first, data={}, science="0"*64),
        ):
            write(path, bad)
            with self.assertRaises(ValueError):
                self.run_test_grid(worker=crash)
            self.assertEqual(read(path), bad)
        write(path.parent / "extra.json", {})
        with self.assertRaisesRegex(ValueError, "unexpected result"):
            self.run_test_grid()
