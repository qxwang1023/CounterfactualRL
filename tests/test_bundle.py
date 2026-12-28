"""Local release archives contain only the reviewed Git tree and offline entry points."""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from lab.storage import canonical, digest, read
from lab.world import ROOT
from tools import bundle


class BundleTests(unittest.TestCase):
    def test_public_tree_rejects_extra_objects_missing_files_and_case_collisions(self):
        expected = {"README.md", "report/branch.html"}
        good = {name: "100644" for name in expected}
        bundle.validate_tree(good, expected)
        for extra in ("STATE.json", ".env", "versions/001/source.zip", "runs/011/parameters.json"):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                bundle.validate_tree({**good, extra: "100644"}, expected)
        with self.assertRaisesRegex(ValueError, "missing"):
            bundle.validate_tree({"README.md": "100644"}, expected)
        with self.assertRaisesRegex(ValueError, "regular"):
            bundle.validate_tree({**good, "README.md": "120000"}, expected)
        for bad in ("readme.md", "docs/../.local/note.md", "/tmp/x", r"web\app.js", "web/a:b.js"):
            with self.assertRaises(ValueError):
                bundle.validate_tree({**good, bad: "100644"}, expected | {bad})

    def test_content_guard_omits_the_matched_value_from_errors(self):
        for value in ("G:" + "/Users/" + "tester/data", "/home" + "/tester/temp", "ghp_" + "a"*36,
                      "-----BEGIN " + "PRIVATE KEY-----", "bad\x00data"):
            with self.assertRaisesRegex(ValueError, "sample.md") as err:
                bundle.check_content("sample.md", value.encode())
            self.assertNotIn(value, str(err.exception))
        bundle.check_content("example.md", "A relative [link](docs/protocol.md) · 测试".encode())

    def test_compressed_series_need_a_matching_integer_digest_and_a_clean_envelope(self):
        name = "config/replication-dense.json"
        key = "long/7310084/3000"
        event = read(ROOT / name)["body"]["events"][key]

        def sample(**extra):
            body = dict(events={key: event}, **extra)
            return (canonical(dict(body=body, sha256=digest(body)))+"\n").encode()

        # An actual, reproducible collision of a mixed-case pattern in zlib output.
        self.assertIsNotNone(bundle.PRIVATE.search(event["whole"].encode()))
        bundle.check_content(name, sample())
        with self.assertRaisesRegex(ValueError, "sample.md"):
            bundle.check_content("sample.md", sample())
        for value in ("AkIa"+"b"*16, "AKIA"+"A"*16, "ghp_"+"d"*35):
            with self.assertRaisesRegex(ValueError, "replication-dense"):
                bundle.check_content(name, sample(comment=value))
        old = event["sha256"]
        event["sha256"] = "0"*64
        with self.assertRaises(ValueError):
            bundle.check_content(name, sample())
        event["sha256"] = old
        event["whole"] += "AAAA"
        with self.assertRaises(ValueError):
            bundle.check_content(name, sample())
        event["whole"] = "abc"+"AKIA"+"T"*16+"test"
        with self.assertRaises(ValueError):
            bundle.check_content(name, sample())

    def test_archives_have_fixed_metadata_and_sorted_entries(self):
        inputs = {"doc/notes.md": "试验\n".encode(), "README.md": b"read\n"}
        payload = bundle.archive("lab-123", inputs)
        self.assertEqual(payload, bundle.archive("lab-123", dict(reversed(inputs.items()))))
        with ZipFile(io.BytesIO(payload)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.namelist(), ["lab-123/README.md", "lab-123/doc/notes.md"])
            for info in z.infolist():
                self.assertEqual(info.date_time, (2020, 1, 1, 0, 0, 0))
                self.assertEqual(z.read(info), inputs[info.filename.split("/", 1)[1]])

    def test_offline_zip_has_all_entry_points_and_no_raw_results(self):
        files = {"report/" + name: name.encode() for name in bundle.PAGES}
        files.update({"LICENSE": b"license", "runs/001/cell.json": b"omit", "run.py": b"omit"})
        sample = bundle.offline(files)
        self.assertEqual(set(sample), set(bundle.PAGES) | {"LICENSE", "README.txt"})
        for name in bundle.PAGES:
            self.assertEqual(sample[name], files["report/" + name])
            self.assertIn(name.encode(), sample["README.txt"])

    def test_downloading_twice_cannot_overwrite_an_existing_set(self):
        with TemporaryDirectory(dir=ROOT, prefix=".test-archive-") as directory:
            out = Path(directory) / "017"
            out.mkdir()
            (out / "keep").write_bytes(b"original")
            with self.assertRaises(FileExistsError):
                bundle.write_archives(out, {})
            self.assertEqual((out / "keep").read_bytes(), b"original")
