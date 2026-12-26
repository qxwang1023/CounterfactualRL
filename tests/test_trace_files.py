import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from lab.oracle import Oracle
from lab.replay import branch, cases
from lab.storage import read, write
from lab.world import ROOT
from tools.check_traces import MAX_BYTES, verify


class TraceFilesTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(dir=ROOT, prefix=".test-")
        self.addCleanup(scratch.cleanup)
        directory = Path(scratch.name).resolve()
        self.assertEqual(directory.parent, ROOT)
        self.paths = [directory / f"{role}.json" for role in ("original", "suffix", "plan")]
        base = cases()[0]["trace"]
        tracks = [base, *branch(base, 2, "N", Oracle(base.last.board))]
        for path, trace in zip(self.paths, tracks, strict=True):
            write(path, trace.export(42))

    def test_short_trace_keeps_unfinished_conclusion(self):
        traces = verify(*self.paths, 2, "N")
        self.assertEqual([tr.outcome for tr in traces], ["jammed", "unfinished", "won"])
        self.assertEqual([len(tr.states) for tr in traces], [9, 9, 11])

    def test_duplicate_json_keys_including_escaped_spelling_are_rejected(self):
        plan = self.paths[2]
        raw = plan.read_text(encoding="utf-8")
        for key, extra in [('"left":11', '"left":99,'), ('"left":11', r'"l\u0065ft":11,'),
                           ('"seed":42', '"seed":7,'), ('"limit":16', '"limit":1,')]:
            with self.subTest(extra=extra):
                self.assertEqual(raw.count(key), 1)
                plan.write_text(raw.replace(key, extra + key), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "plan .*duplicate"):
                    verify(*self.paths, 2, "N")

    def test_step_numbers_must_be_json_integers_even_if_rounded_to_the_original(self):
        suffix = self.paths[1]
        raw = suffix.read_text(encoding="utf-8")
        for number in ("16.00000000000000001", "16.0", "16e0", "1.6e1", "NaN", "Infinity"):
            with self.subTest(number=number):
                suffix.write_text(raw.replace('"left":16', '"left":' + number), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "suffix .*integer"):
                    verify(*self.paths, 2, "N")
        suffix.write_bytes(b"\xef\xbb\xbf" + raw.replace('"left"', r'"l\u0065ft"').encode())
        self.assertEqual(verify(*self.paths, 2, "N")[1].outcome, "unfinished")

    def test_individually_valid_files_must_belong_to_this_intervention(self):
        original, suffix, plan = self.paths
        with self.assertRaisesRegex(ValueError, "suffix"):
            verify(original, plan, suffix, 2, "N")
        with self.assertRaisesRegex(ValueError, "does not match"):
            verify(*self.paths, 2, "S")
        write(plan, dict(read(plan), seed=43))
        with self.assertRaisesRegex(ValueError, "plan"):
            verify(*self.paths, 2, "N")

    def test_reject_bad_snapshot_types_corrupt_json_and_oversized_files(self):
        file = self.paths[1]
        data = read(file)
        data["states"][0]["door"] = 0
        write(file, data)
        with self.assertRaisesRegex(ValueError, "snapshot"):
            verify(*self.paths, 2, "N")
        for bad in (b"{", b"null", b"{}" + b" " * MAX_BYTES):
            file.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, "suffix"):
                verify(*self.paths, 2, "N")
