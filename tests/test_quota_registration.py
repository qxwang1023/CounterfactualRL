"""Portable sample checks. These tests never train the registered seeds."""
from __future__ import annotations

from copy import deepcopy
import unittest

from tools import check_quota_registration as witness
from tools import quota_registration as record


class TestSampleLock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = witness.load("quota-lock")

    def test_two_readers(self):
        _, design, signature = record.verify()
        self.assertEqual(signature, witness.check(self.data))
        self.assertEqual(design["chosen"], self.data["design"]["chosen"])
        self.assertEqual(len(design["tickets"]["blind"]), 1280)
        self.assertEqual(design["planning"]["detectable_per_100"], 1.174148)

    def test_time_is_not_the_binding_constraint(self):
        d = self.data["design"]
        above, selected = d["chosen"]["tiers_checked"][-2:]
        self.assertTrue(above["seconds"] < d["chosen"]["seconds_limit"])
        self.assertGreater(above["raw_bytes"], above["available_raw"])
        self.assertLessEqual(selected["raw_bytes"], selected["available_raw"])
        self.assertEqual(selected["size"], 10240)

    def test_size_check_survives_resigning_a_bad_summary(self):
        for field, value in (
                (("chosen", "training", 52), 9629901),
                (("chosen", "timed", 100), -1),
                (("chosen", "original", 50), 1280),
                (("chosen", "counts", "flat"), 1279),
                (("chosen", "tiers_checked", -2, "raw_bytes"), 0),
                (("costs", "assign", "seconds"), 0),
                (("receipts", 1, "phases", "audit", "outcome"), 0),
                (("receipts", 3, "phases", "audit", "units"), True),
                (("receipts", 0, "index"), False),
                (("planning", "se_per_100"), 0)):
            with self.subTest(field=field):
                d = deepcopy(self.data["design"])
                item = d
                for key in field[:-1]:
                    item = item[key]
                item[field[-1]] = value
                with self.assertRaises(ValueError):
                    witness.tier_check(d)

    def test_blind_order_cannot_be_reassigned_or_resigned(self):
        d = deepcopy(self.data["design"])
        rows = d["tickets"]["blind"]
        rows[3], rows[4] = rows[4], rows[3]
        d["tickets"]["by_tag"]["blind"] = witness.sha(rows)
        with self.assertRaisesRegex(ValueError, "anonymity"):
            witness.ticket_check(d)

    def test_inconsistent_historical_inventory_and_provenance(self):
        d = deepcopy(self.data["design"])
        d["pilot"]["identities"]["earlier"] -= 2048
        with self.assertRaisesRegex(ValueError, "earlier"):
            witness.seed_check(d)
        meta = d["provenance"]
        with self.assertRaises(ValueError):
            record.provenance(meta["pilot"], meta["measured_at"], meta["locked_at"], 1)
        with self.assertRaises(ValueError):
            record.provenance(meta["source"], meta["locked_at"], "2020-01-01T00:00:00+08:00", 1)


if __name__ == "__main__":
    unittest.main()
