"""Separate reproducible training results from machine-specific measurements."""
import unittest

from lab.storage import digest
from tools import check_screen_rebuild as check
from tools import screen_evidence as evidence


def example(seconds=3, delta=0):
    outcomes = evidence.envelope(dict(
        schema=evidence.OUTCOME_FORMAT,
        checks={"counts": {"positions": 72}}, blocks=[{"difference": [[11, delta]]}]))
    clocks = evidence.envelope(dict(
        schema=evidence.COST_FORMAT, outcomes=outcomes["sha256"],
        phases={p: dict(timed_batches=1, scientific_index=digest(p), raw_index=digest([p, seconds]))
                for p in check.PHASES},
        batches=len(check.PHASES), measured_seconds=seconds, peak_mib=29))
    return outcomes, clocks


class SerialRetraining(unittest.TestCase):
    def test_new_times_and_raw_files_are_expected(self):
        changed = check.compare(example(5), example())
        self.assertFalse(changed["original_cost_ledger_identical"])
        self.assertEqual(changed["here_measured_seconds"], 5)
        self.assertTrue(check.compare(example(), example())["original_cost_ledger_identical"])

    def test_wrong_science_and_wrong_binding(self):
        with self.assertRaisesRegex(ValueError, "outcomes or work"):
            check.compare(example(delta=-1), example())
        with self.assertRaisesRegex(ValueError, "different reconstruction"):
            check.compare((example()[0], example(delta=1)[1]), example())
        new = example()
        new[1]["body"]["measured_seconds"] += 1
        with self.assertRaisesRegex(ValueError, "bad rebuild"):
            check.compare(new, example())

    def test_missing_or_wrong_phase_receipts(self):
        for issue in ("absent", "index", "batch", "total"):
            with self.subTest(issue=issue):
                data, clocks = example()
                body = clocks["body"]
                phases = body["phases"]
                if issue == "absent":
                    del phases["census"]
                elif issue == "index":
                    phases["order"]["scientific_index"] = digest("changed order")
                elif issue == "batch":
                    phases["original"]["timed_batches"] += 1
                else:
                    body["batches"] += 1
                with self.assertRaises(ValueError):
                    check.compare((data, evidence.envelope(body)), example())
