"""A rerun may have different clock costs, never different scientific evidence."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from lab.storage import digest
from lab.world import ROOT
from tools import quota_rebuild as rerun


def bundle(clock):
    result = dict(body={"hits": 3}, sha256=digest({"hits": 3}))
    timing = dict(body=dict(results=result["sha256"], cost=clock))
    timing["sha256"] = digest(timing["body"])
    return dict(results=result, timing=timing)


class TestRebuild(unittest.TestCase):
    def test_machine_specific_costs_survive(self):
        reference, other = bundle(10), bundle(11)
        report = rerun.compare(reference, other)
        self.assertFalse(report["same_clock_table"])
        self.assertEqual(report["original_timing"], reference["timing"]["sha256"])
        self.assertEqual(report["replicated_timing"], other["timing"]["sha256"])
        self.assertTrue(rerun.compare(reference, reference)["same_clock_table"])

    def test_different_or_detached_evidence(self):
        before = bundle(100)
        changed = deepcopy(before)
        changed["results"]["body"]["hits"] -= 1
        with self.assertRaisesRegex(ValueError, "scientific results"):
            rerun.compare(before, changed)
        other = bundle(99)
        other["timing"]["body"]["results"] = digest("wrong")
        with self.assertRaisesRegex(ValueError, "another study"):
            rerun.compare(before, other)

    def test_reject_main_worktree_and_invalid_scratch(self):
        with self.assertRaisesRegex(ValueError, "separate"):
            rerun.finish(SimpleNamespace(root=ROOT, schedule=None), ROOT/"config", create=True)
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            with patch.object(rerun, "ROOT", base):
                scratch = base/".local"/"check"
                scratch.mkdir(parents=True)
                for wrong in (base, base/".local", scratch, scratch.parent/"other"):
                    with self.assertRaises(ValueError):
                        rerun.isolated(wrong)
                (scratch/"runs").mkdir()
                (scratch/"config").mkdir()
                self.assertEqual(rerun.isolated(scratch), scratch)


if __name__ == "__main__":
    unittest.main()
