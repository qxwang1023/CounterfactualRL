"""Reader commitments can be issued before any paid branch exists."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab import quota_sheet as sheet
from lab.screen_wire import encode
from lab.storage import canonical, digest, read, write
from tests.quota_examples import fixture
from tools import quota_blind, quota_rank
from tools import quota_sheet as reader, quota_seal as seal


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule, cls.docs, _ = fixture((0, 19, 20, 72))
        cls.history = sheet.model(sheet.ROOT)
        cls.runs = read(sheet.ROOT/"config/quota-plan.json")["runs"]

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root/sheet.COMMITMENT
        for k in ("seats", "queues"):
            write(self.root/"config"/seal.filename(k), self.docs[k])
        write(self.root/"config/quota-development.json", read(sheet.ROOT/"config/quota-development.json"))

    def build(self):
        return reader.reconstruct(self.root, self.schedule, self.history, lambda: None)

    def test_initial_only_and_no_hidden_columns(self):
        visits = []
        def allowed(path):
            self.assertIn(path.name, ("quota-seats.json", "quota-queues.json"))
            visits.append(path.name)
            return read(path)
        with patch.object(seal, "read", side_effect=allowed):
            actual = self.build()
        self.assertEqual(visits, ["quota-seats.json", "quota-queues.json"])
        self.assertEqual(actual, sheet.sheet(self.root, count=4, offset=self.schedule.offset))
        self.assertEqual(actual["totals"]["eligible"], 111)
        self.assertEqual(actual["totals"]["budgets"], {"2": 1, "5": 4, "10": 10})
        self.assertEqual(actual["rules"], list(quota_rank.RULES))
        for n, item in zip(self.schedule.numbers, actual["blocks"], strict=True):
            self.assertEqual(set(item), {"layers", "gaps", "changes", "scenes", "within", "random",
                                         "assignment", "decision"})
            blind = quota_blind.lottery(n, "blind")
            self.assertEqual(item["layers"], "".join(str(i % 9) for i in blind))
            self.assertEqual(item["within"], encode(quota_blind.lottery(n, "within")))
            self.assertEqual(item["random"], encode(quota_blind.lottery(n, "random")))
            self.assertEqual(item["scenes"], "".join(map(str, quota_blind.lottery(n, "scene"))))
        self.assertNotIn("<", canonical(actual))
        def keys(item):
            if isinstance(item, dict):
                yield from item
                for value in item.values():
                    yield from keys(value)
            elif isinstance(item, list):
                for child in item:
                    yield from keys(child)
        banned = ("seed", "file", "label", "paid", "first_", "proof", "path", "RR", "MR")
        self.assertFalse(any(k.startswith(banned) for k in keys(actual)))

    def test_paid_or_census_bytes_cannot_change_view(self):
        before = self.build()
        for name in reader.LATER:
            (self.root/"config"/("quota-"+name+".json")).write_bytes(b"invalid")
        self.assertEqual(self.build(), before)
        with self.assertRaisesRegex(ValueError, "precede purchases"):
            reader.check_order(self.root, self.runs)

    def test_no_backdated_or_repeated_issuance(self):
        for phase in reader.AFTER_RANK:
            directory = self.root/"runs"/self.runs[phase]
            directory.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "precede purchases"):
                reader.check_order(self.root, self.runs)
            directory.rmdir()
        reader.check_order(self.root, self.runs)
        write(self.path, sheet.declaration(self.build()))
        with self.assertRaisesRegex(ValueError, "precede purchases"):
            reader.check_order(self.root, self.runs)

    def test_exact_binding_and_canonical_json(self):
        before = self.build()
        locked = sheet.declaration(before)
        write(self.path, locked)
        self.assertEqual(sheet.confirm(before, self.root), locked)
        self.assertEqual(locked["body"]["packet"], digest(before))
        self.assertEqual(locked["body"]["prefixes"], 4*13*3)
        for key in ("decision", "assignment", "layers", "gaps", "changes", "random", "scenes", "within"):
            altered = deepcopy(before)
            altered["blocks"][0][key] = None
            with self.assertRaisesRegex(ValueError, "different initial view"):
                sheet.confirm(altered, self.root)
        text = self.path.read_bytes()
        self.path.write_bytes(b'{"body":null,' + text[1:])
        with self.assertRaisesRegex(ValueError, "evidence"):
            sheet.confirm(before, self.root)

    def test_invalid_gate_or_mismatched_lottery(self):
        with self.assertRaisesRegex(ValueError, "every block"):
            sheet.sheet(self.root, count=3, offset=self.schedule.offset)
        with self.assertRaisesRegex(ValueError, "gate fields"):
            sheet.sheet(self.root, count=4)
        for change in ("decision", "members", "forbidden"):
            bad = deepcopy(self.docs["queues"])
            row = bad["body"]["blocks"][0]
            row[change] = None
            with self.assertRaisesRegex(ValueError, "gate signatures"):
                sheet.assemble(self.docs["seats"], bad, self.history, offset=self.schedule.offset)
            bad["sha256"] = digest(bad["body"])
            write(self.root/"config"/seal.filename("queues"), bad)
            with self.assertRaises(ValueError):
                self.build()

    def test_invalid_transport_is_never_accepted(self):
        inputs = deepcopy(self.docs)
        for field in ("RR", "label", "seed", "first_q", "path"):
            polluted = deepcopy(inputs["seats"])
            polluted["body"]["blocks"][0][field] = "hidden"
            polluted["sha256"] = digest(polluted["body"])
            next_doc = deepcopy(inputs["queues"])
            next_doc["body"]["previous"] = polluted["sha256"]
            next_doc["sha256"] = digest(next_doc["body"])
            with self.assertRaisesRegex(ValueError, "gate fields"):
                sheet.assemble(polluted, next_doc, self.history, offset=self.schedule.offset)

    def test_node_receipt_must_bind_all_blocks(self):
        actual = self.build()
        with patch.object(reader.subprocess, "run") as proc:
            proc.return_value.stdout = b'{"blocks":1}'
            with self.assertRaisesRegex(ValueError, "browser queue"):
                reader.node_verify(actual)
            self.assertEqual(proc.call_args.kwargs["input"], canonical(actual).encode("utf-8"))
            self.assertTrue(proc.call_args.kwargs["check"])

    def test_publication_rechecks_order_and_changed_inputs(self):
        fake = (dict(runs=self.runs), dict(chosen={}), self.schedule.registration, self.schedule.experiment)
        source = self.root/reader.ready.READY
        write(source, {})
        expected = sheet.declaration(self.build())
        with (patch.object(reader, "ROOT", self.root),
              patch.object(reader.ready, "registered", return_value=fake),
              patch.object(reader.seal.Schedule, "cohort", return_value=self.schedule),
              patch.object(reader, "node_verify") as node):
            node.side_effect = lambda packet: write(source, {"changed": True})
            with self.assertRaisesRegex(ValueError, "changed sheet input"):
                reader.run(create=True)
            self.assertFalse(self.path.exists())
            audit = self.root/"runs"/self.runs["audit"]
            node.side_effect = lambda packet: audit.mkdir()
            with self.assertRaisesRegex(ValueError, "precede purchases"):
                reader.run(create=True)
            self.assertFalse(self.path.exists())
            audit.rmdir()
            node.side_effect = None
            self.assertEqual(reader.run(create=True), expected)
            node.assert_called_with(self.build())
            self.assertEqual(read(self.path), expected)
            with self.assertRaisesRegex(ValueError, "precede purchases"):
                reader.run(create=True)
            node.reset_mock()
            self.assertEqual(reader.run(), expected)
            node.assert_not_called()


if __name__ == "__main__":
    unittest.main()
