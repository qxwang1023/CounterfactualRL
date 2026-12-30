"""Independent published-reader and original-file corruption tests."""
from __future__ import annotations

from base64 import b64encode
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zlib import compress

from lab.storage import digest, write
from tests.quota_witness import publish_toy
from tools import check_quota_math as audit


class TestRawWitness(unittest.TestCase):
    def test_independent_configuration(self):
        audit.configuration()
        names = ("visible", "prefix", "assign", "rank", "audit", "census",
                 "flat", "original", "screen", "price")
        self.assertEqual(tuple(audit.raw.GATES), names)
        self.assertEqual(tuple(audit.raw.GATES.values()),
                         (None, None, None, "seats", "queues", *("paid",)*5))
        task = dict(phase="original", number=11, part=7)
        self.assertEqual(audit.raw.name(task), "original-0011-7.json")

    def test_untrusted_compressed_inputs(self):
        raw = compress(b'{"a":4}')
        self.assertEqual(audit.raw.decode(b64encode(raw).decode()), {"a": 4})
        for data in (raw[:-1], raw+b"junk", raw+raw, compress(b'{"x":1,"x":2}'), compress(b'{"a": 4}'),
                     compress(b"A"*4_000_001)):
            with self.assertRaises(ValueError):
                audit.raw.decode(b64encode(data).decode())
        with self.assertRaises(ValueError):
            audit.raw.decode("!£.")

    def test_end_and_meter_bounds(self):
        stamp = "2024-01-01T00:00:01+08:00"
        value = dict(start=stamp, end=stamp, seconds=1.1, peak_mib=55,
                     components=dict(worker_peak_mib=85, nested=dict(ns=500)))
        self.assertEqual(audit.raw.runtime(value), [1_100_000_000, 85, stamp, stamp, digest(value)])
        for fields in (dict(end="2023-01-01T00:00:01+08:00"), dict(seconds=150),
                       dict(peak_mib=850), dict(components=dict(clock=-1)),
                       dict(components=dict(worker_peak_mib=850)), dict(components=dict(x=float("nan")))):
            with self.assertRaises(ValueError):
                audit.raw.runtime(value | fields)

    def test_one_public_dataset_all_independent_checks(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()
            ds = publish_toy(path)
            events = []
            answer = audit.audit(path, ds.roster, progress=events.append)
            self.assertEqual(answer["results"], ds.docs["results"]["sha256"])
            self.assertEqual(answer["direct_draws"], 20_000)
            self.assertEqual(answer["primary"]["net"], -2)
            self.assertGreater(len(events), 15)
            self.assertEqual(answer["checks"]["conditional_redraws"], {"ticket": 512, "regroup": 512})
            self.assertNotIn("receipts", answer["checks"])
            damaged = deepcopy(ds.docs["outcomes"])
            target = next(row for row in damaged["body"]["blocks"] if row["original"])
            target["original"].pop()
            write(path/"quota-outcomes.json", damaged)
            with self.assertRaisesRegex(ValueError, "digest"):
                audit.audit(path, ds.roster, quick=True)

    def test_tampered_payload_with_updated_raw_checksum(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp).resolve()
            ds = publish_toy(directory)
            task = ds.roster.task(ds.roster.offset, "visible")
            binding = audit.raw.binding(ds, task)
            body = dict(binding=binding, science=ds.receipts[task["number"]]["visible"],
                        payload=b64encode(compress(b'{"fake":true}')).decode(), runtime={})
            path = directory/"raw.json"
            write(path, dict(body=body, sha256=digest(body)))
            with self.assertRaisesRegex(ValueError, "scientific commitment"):
                audit.raw.entry(path, ds, task)
            body["binding"]["gate"] = digest("wrong")
            write(path, dict(body=body, sha256=digest(body)))
            with self.assertRaisesRegex(ValueError, "binding"):
                audit.raw.entry(path, ds, task)


if __name__ == "__main__":
    unittest.main()
