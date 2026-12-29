"""Guard the prospective data cut, immutable identities and resource selection."""
import base64
from copy import deepcopy
from unittest import TestCase
import zlib

from lab.storage import digest
from tools import screen_batch as batch
from tools import screen_protocol as protocol
from tools.screen_pilot import schedule
from tools.screen_rank import BLOCK


class Records(TestCase):
    def setUp(self):
        self.seeds = list(range(11, 19))
        self.job = batch.job("visible", 0, self.seeds)
        self.binding = batch.bindings(self.job, "a"*64, {}, None)
        self.cost = dict(start="2026-01-01T01:00:00+00:00", end="2026-01-01T01:00:01+00:00",
                         seconds=1., peak_mib=32, components={"example": 1.})
        self.result = {"finite": [0, 600**25]}
        self.doc = batch.receipt(self.binding, self.result, self.cost)

    def test_job_identity_and_time_are_separate(self):
        later = batch.receipt(self.binding, self.result, dict(self.cost, seconds=3.))
        self.assertEqual(self.doc["body"]["science"], later["body"]["science"])
        self.assertNotEqual(self.doc["sha256"], later["sha256"])
        self.assertEqual(batch.restore(later, self.binding)[0], self.result)
        for key, value in (("number", 1), ("seeds", self.seeds[::-1]), ("phase", "order"), ("part", True)):
            other = deepcopy(self.binding)
            other["task"][key] = value
            with self.assertRaisesRegex(ValueError, "identity"):
                batch.restore(self.doc, other)

    def test_bad_receipts_and_rehashed_bad_payloads(self):
        doc = deepcopy(self.doc)
        doc["body"]["payload"] = batch.pack({"fake": True})
        with self.assertRaisesRegex(ValueError, "checksum"):
            batch.restore(doc, self.binding)
        doc["sha256"] = digest(doc["body"])
        with self.assertRaisesRegex(ValueError, "scientific digest"):
            batch.restore(doc, self.binding)
        for payload in [b"", zlib.compress(b"{}") + b"extra", zlib.compress(b'{"x":0,"x":1}'),
                        zlib.compress(b"[]")[:-1], zlib.compress(b" "*(batch.MAX_BYTES+1))]:
            with self.assertRaisesRegex(ValueError, "compressed"):
                batch.unpack(base64.b64encode(payload).decode("ascii"))

    def test_missing_seal_missing_parents_and_wrong_time_fail(self):
        for phase in protocol.POST:
            task = batch.job(phase, 1, self.seeds)
            parents = dict.fromkeys(batch.PARENTS[phase], "1"*64)
            with self.assertRaisesRegex(ValueError, "seal"):
                batch.bindings(task, "2"*64, parents, None)
            with self.assertRaisesRegex(ValueError, "input phase"):
                batch.bindings(task, "2"*64, {}, "3"*64)
        with self.assertRaisesRegex(ValueError, "seal"):
            batch.bindings(self.job, "a"*64, {}, "2"*64)
        for mutation in ({"seconds": 150}, {"peak_mib": 850}, {"components": {"x": -1}},
                         {"start": "2026-01-01"}):
            with self.assertRaises(ValueError):
                batch.receipt(self.binding, self.result, {**self.cost, **mutation})


class FixedAssignment(TestCase):
    def test_all_proposed_seeds_and_panels_are_disjoint(self):
        plan = protocol.plan_data()
        prior = protocol.history(plan)
        self.assertEqual(prior["prior_count"], 608)
        altered = deepcopy(plan)
        altered["selection"]["candidate_first"] = 7310002
        with self.assertRaisesRegex(ValueError, "overlap"):
            protocol.history(altered)
        jobs = list(schedule(plan))
        self.assertEqual(len(jobs), 2*(len(protocol.PHASES)+protocol.ORIGINAL_PARTS-1))
        self.assertEqual(len(set(batch.label(j["phase"], j["number"], j["part"]) for j in jobs)), len(jobs))
        self.assertTrue(all(k >= 10000 for k in [job["number"] for job in jobs]))

    def test_time_space_and_priority_have_no_outcome_argument(self):
        plan = protocol.plan_data()
        costs = {k: dict(seconds=1., bytes=100) for k in protocol.PHASES}
        best = protocol.assignment(plan, costs, 240_000_000, 50_000)
        self.assertEqual(len(best["training"]), 4096)
        self.assertEqual(len(best["secondary_blocks"]), 512//BLOCK)
        self.assertEqual(protocol.subset(4096, 512)[:8], protocol.subset(4096, 64))
        costs["original"]["seconds"] = 70.
        adjusted = protocol.assignment(plan, costs, 240_000_000, 50_000)
        self.assertEqual(len(adjusted["training"]), 2048)
        self.assertEqual(adjusted["training"], best["training"][:2048])
        for remaining, time in ((1000, 36000), (240_000_000, 100)):
            with self.assertRaisesRegex(ValueError, "No complete"):
                protocol.assignment(plan, costs, remaining, time)
