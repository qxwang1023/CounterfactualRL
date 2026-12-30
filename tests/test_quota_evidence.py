"""Check the census projection even when the outer checksum was recomputed."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.storage import canonical, digest, write
from tests.quota_projection import toy
from tools import quota_evidence as q


def sign(chain, truth, costs):
    body = truth["body"]
    body["metadata"] = q.metadata(chain, body["blocks"])
    truth["sha256"] = digest(body)
    costs["body"]["previous"] = truth["sha256"]
    costs["sha256"] = digest(costs["body"])


class TestPortableOutcomes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chain, cls.outcomes, cls.costs = toy()

    def test_file_round_trip_including_zero_seats(self):
        chain, outcomes, costs = self.chain, self.outcomes, self.costs
        proof = q.validate(chain, outcomes, costs)
        self.assertEqual([len(b.pool) for b in proof.blocks], [72, 39, 19, 0])
        self.assertEqual([b.seats() for b in proof.blocks], [3, 1, 0, 0])
        self.assertEqual([len(b.targets) for b in proof.blocks], [18, 10, 5, 0])
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name, doc in chain.seals.items():
                write(root/q.seal.filename(name), doc)
            write(root/q.FILES["outcomes"], outcomes)
            target = root/q.FILES["costs"]
            write(target, costs)
            recovered = q.published(chain.schedule, root)
            self.assertEqual(recovered.signatures, proof.signatures)
            self.assertEqual(recovered.blocks, proof.blocks)
            target.write_bytes((canonical(costs)+" \n").encode())
            with self.assertRaisesRegex(ValueError, "noncanonical"):
                q.published(chain.schedule, root)

    def test_detects_incomplete_rosters_and_detached_costs(self):
        chain, a, b = self.chain, deepcopy(self.outcomes), deepcopy(self.costs)
        b["body"]["previous"] = chain.signature("paid")
        b["sha256"] = digest(b["body"])
        with self.assertRaisesRegex(ValueError, "digest costs"):
            q.validate(chain, a, b)
        a["body"]["blocks"].reverse()
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "incomplete evidence"):
            q.validate(chain, a, b)
        a["body"]["blocks"].reverse()
        b["body"]["blocks"].pop()
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "incomplete evidence"):
            q.validate(chain, a, b)

    def test_proof_refuses_impossible_and_displaced_events(self):
        for j, replacement, message in ((1, 10, "not supported"), (1, False, "shape"),
                                        (4, 8, "range"), (5, 1, "range"), (6, 0, "range"),
                                        (7, 1, "range"), (8, 129, "range"), (9, -1, "endpoint"),
                                        (10, 10**100, "endpoint"), (4, 1, "derived receipt flat")):
            with self.subTest(j=j, replacement=replacement):
                chain, a, b = self.chain, deepcopy(self.outcomes), deepcopy(self.costs)
                a["body"]["blocks"][0]["splits"][0][j] = replacement
                sign(chain, a, b)
                with self.assertRaisesRegex(ValueError, message):
                    q.validate(chain, a, b)
        a["body"]["blocks"][0]["splits"].pop(0)
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "missing action"):
            q.validate(chain, a, b)

    def test_checks_every_paid_endpoint(self):
        chain, a, b = self.chain, deepcopy(self.outcomes), deepcopy(self.costs)
        obs = chain.seals["paid"]["body"]["blocks"][0]["observations"]
        i = next(v[0] for v in obs if v[3] is not None)
        source = a["body"]["blocks"][0]
        action = next(v for v in source["splits"] if v[0] == i)
        action[2] += 1
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "paid path"):
            q.validate(chain, a, b)
        action[2] -= 1
        diff = next(v for v in source["difference"] if v[0] == i)
        diff[1] -= 1
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "paid and census"):
            q.validate(chain, a, b)

    def test_receipts_bind_reconstruction_parts_and_screen_work(self):
        chain, a, b = self.chain, deepcopy(self.outcomes), deepcopy(self.costs)
        rows = a["body"]["blocks"]
        rows[1]["original"][1], rows[1]["original"][2] = rows[1]["original"][2], rows[1]["original"][1]
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "derived receipt original"):
            q.validate(chain, a, b)
        rows[1]["original"][1], rows[1]["original"][2] = rows[1]["original"][2], rows[1]["original"][1]
        check = b["body"]["blocks"][0]["diagnostic"]["measured"][0]
        check[-3] -= 1
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "derived receipt screen"):
            q.validate(chain, a, b)
        check[-3] += 1
        rows[2]["sources"]["price"] = rows[0]["sources"]["price"]
        sign(chain, a, b)
        with self.assertRaisesRegex(ValueError, "outcome coverage"):
            q.validate(chain, a, b)

    def test_phase_and_inventory_balance(self):
        chain, a = self.chain, deepcopy(self.outcomes)
        for field, value in (("units", 1), ("max_ns", 150_000_000_000), ("bytes", 1),
                             ("peak_mib", 851), ("clock_digest", None)):
            with self.subTest(field=field):
                b = deepcopy(self.costs)
                b["body"]["metadata"]["phases"]["census"][field] = value
                sign(chain, a, b)
                with self.assertRaisesRegex(ValueError, "accounting|storage"):
                    q.validate(chain, a, b)

    def test_canonical_exact_ratios_only(self):
        self.assertEqual(q.ratio("a/11"), q.F(10, 17))
        for value in (1, "1", "0/1", "2/2", "2/4", "A/11", "4/1", "1/2/3"):
            with self.assertRaises(ValueError):
                q.ratio(value)


if __name__ == "__main__":
    unittest.main()
