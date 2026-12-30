"""Scope and receipt rules for the isolated, destructive-in-the-child-only exercise."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from lab.storage import digest
from lab.world import ROOT
from tools import check_quota_blind as privacy
from tools import quota_batch as unit
from tools import quota_ready as ready
from tools import quota_recovery as exercise
from tools import quota_seal as seal


class TestEngineeringPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = ready.record.verify()
        saved = patch.object(ready.record, "verify", return_value=cls.record)
        saved.start()
        cls.addClassCleanup(saved.stop)

    def test_roles_names_and_immutable_source(self):
        locked = self.record[1]["chosen"]
        used = set(locked["training"])
        orders = set(range(locked["blocks"])) | set(range(10000, 10004))
        for role, count in (("recovery", 17), ("integration", 35), ("engineering", 44)):
            _, s = ready.fixture(role)
            self.assertTrue(used.isdisjoint(s.training))
            self.assertTrue(orders.isdisjoint(s.numbers))
            self.assertEqual(count, sum(len(list(s.tasks(k))) for k in unit.PHASES))
            self.assertEqual(s.registration, ready.LOCK_SIGNATURE)
            used.update(s.training)
            orders.update(s.numbers)
            self.assertEqual(s, ready.fixture(role)[1])
        self.assertEqual(len(used)-len(locked["training"]), 64)
        with self.assertRaisesRegex(ValueError, "unknown"):
            ready.fixture("formal")

    def test_scoped_marker_and_interruption(self):
        for bad in (ROOT, ROOT/".local", ROOT/"runs"/"044", ROOT/".local"/"private",
                    ROOT/".local"/"private"/".."/"other"):
            with self.subTest(path=bad), self.assertRaises(ValueError):
                exercise.scoped(bad)
        self.assertEqual(exercise.scoped(ROOT/".local"/"tests"/"fixture"),
                         ROOT/".local"/"tests"/"fixture")
        self.assertNotEqual(exercise.EXIT_AT_REPLACE, 0)

    def test_cannot_substitute_other_scope_or_omit_a_step(self):
        _, spec = ready.fixture("recovery")
        token = dict(role="recovery", experiment=spec.experiment,
                     units={p: len(list(spec.tasks(p))) for p in unit.PHASES},
                     seals={s: digest(["seal", s]) for s in seal.STAGES},
                     science={p: digest(["work", p]) for p in unit.PHASES})
        ready.verify_fixture("recovery", token)
        with self.assertRaises(ValueError):
            ready.verify_fixture("integration", token)
        for field, key, wrong in (("units", "flat", False), ("units", "original", 7),
                                  ("science", "rank", "not a checksum"), ("seals", "paid", None)):
            copy = deepcopy(token)
            copy[field][key] = wrong
            with self.subTest(field=field, key=key), self.assertRaises(ValueError):
                ready.verify_fixture("recovery", copy)

    def test_hidden_field_canaries_and_older_controls(self):
        blocks = privacy.development()
        sample = privacy.masking(blocks[263], lambda: None, worker=False)
        self.assertEqual(sample["changed_views"], 3)
        self.assertEqual(sample["rejected"], len(privacy.HIDDEN)*4)
        result = privacy.original(blocks[:3], lambda: None)
        self.assertEqual(result["blocks"], 3)
        self.assertIn("history_flag", result["methods"])

    def test_cannot_use_missing_implementation(self):
        with patch.object(ready, "ROOT", Path(__file__).resolve()):
            with self.assertRaisesRegex(ValueError, "not registered"):
                ready.registered()


if __name__ == "__main__":
    unittest.main()
