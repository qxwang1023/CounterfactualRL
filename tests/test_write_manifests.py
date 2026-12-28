"""Portable provenance for the extra audits. Tests write only to a temporary fixture."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from lab.storage import read, write
from lab.world import ROOT
from tools.write_manifests import DESIGNS, install


class SupplementalManifest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=ROOT, prefix=".test-provenance-")
        self.addCleanup(tmp.cleanup)
        self.destination = Path(tmp.name)
        self.mock = {k:dict(label=k, n=i) for i,k in enumerate(DESIGNS)}

    def put(self, guard=lambda: None):
        install(self.destination, self.mock, guard)

    def test_idempotent_restore_creates_only_designs(self):
        self.put()
        entries = sorted(self.destination.rglob("*.json"))
        original = {p:p.stat().st_mtime_ns for p in entries}
        self.put()
        self.assertEqual(len(entries), len(DESIGNS))
        self.assertEqual(original, {p:p.stat().st_mtime_ns for p in entries})
        for k in DESIGNS:
            self.assertEqual(read(self.destination/k/"manifest.json"), self.mock[k])

    def test_preflight_refuses_unrelated_design_before_writing_anything(self):
        conflict = self.destination/DESIGNS[-1]/"manifest.json"
        write(conflict, {"other":True})
        with self.assertRaisesRegex(ValueError,"different existing"):
            self.put()
        self.assertEqual([conflict], list(self.destination.rglob("*.json")))
        self.assertEqual(read(conflict),{"other":True})

    def test_unidentified_records_are_not_adopted(self):
        file = self.destination/DESIGNS[0]/"cells"/"foreign.json"
        write(file, {"job":1})
        with self.assertRaisesRegex(ValueError,"nonempty"):
            self.put()
        self.assertFalse(list(self.destination.rglob("manifest.json")))

    def test_interrupted_restore_can_continue(self):
        count = 0

        def stop():
            nonlocal count
            count += 1
            if count == len(DESIGNS)+3:
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            self.put(stop)
        self.assertEqual(len(list(self.destination.rglob("manifest.json"))), 2)
        self.put()
        self.assertEqual(len(list(self.destination.rglob("manifest.json"))), len(DESIGNS))
