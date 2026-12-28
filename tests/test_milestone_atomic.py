"""Exercise source archive publication and recovery in a disposable project."""
from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from lab.storage import atomic, read
from tools import milestone as m


class Milestones(unittest.TestCase):
    def setUp(self):
        m.checkpoint()
        scratch = m.ROOT / ".local"
        self.assertEqual(scratch.resolve(), scratch)
        scratch.mkdir(exist_ok=True)
        work = TemporaryDirectory(prefix="milestone-test-", dir=scratch)
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.assertEqual(self.root.parent, scratch)
        self.enterContext(patch.object(m, "ROOT", self.root))
        self.enterContext(redirect_stdout(StringIO()))
        self.archive = self.root / "versions/001"
        self.restore = self.root / ".local/restore/001"
        self.source = self.root / "run.py"
        self.result = self.root / "runs/022/cells/one.json"
        atomic(self.source, 'print("示例")\n')
        atomic(self.root / "config/maps.json", '{"small": 1}\n')
        atomic(self.result, '{"completed": true}\n')
        atomic(self.root / "NIGHT.md", "Excluded from the source archive.\n")

    def test_round_trip_hashes_contents_and_existing_versions(self):
        m.create(self.archive, "First check")
        original = (self.archive / "source.zip").read_bytes()
        with ZipFile(self.archive / "source.zip") as z:
            self.assertEqual(sorted(z.namelist()), ["config/maps.json", "run.py"])
            self.assertEqual(z.read("run.py"), self.source.read_bytes())
        self.assertEqual(read(self.archive / "result-index.json"),
                         {"runs/022/cells/one.json": m.sha(self.result.read_bytes())})
        m.verify(self.archive, False)
        m.verify(self.archive, True)
        self.assertEqual((self.restore / "run.py").read_bytes(), self.source.read_bytes())
        self.assertFalse((self.restore / "runs").exists())
        with self.assertRaises(SystemExit):
            m.create(self.archive, "Wrong number")
        with self.assertRaises(SystemExit):
            m.verify(self.archive, True)
        self.assertEqual((self.archive / "source.zip").read_bytes(), original)
        newer = self.root / "versions/002"
        m.create(newer, "Unchanged source")
        self.assertEqual((newer / "source.zip").read_bytes(), original)

    def test_stop_after_indexing_does_not_consume_a_number(self):
        inspect = m.inspect

        def stop(staging):
            self.assertTrue((staging / "result-index.json").is_file())
            self.assertFalse(self.archive.exists())
            atomic(self.root / "STOP_REQUESTED", "test marker\n")
            return inspect(staging)

        with patch.object(m, "inspect", stop):
            with self.assertRaisesRegex(SystemExit, "STOP_REQUESTED"):
                m.create(self.archive, "Stopped")
        self.assertTrue((self.root / "STOP_REQUESTED").exists())
        self.assertFalse(self.archive.exists())
        self.assertEqual(list(self.archive.parent.iterdir()), [])

    def test_changed_source_blocks_publication(self):
        inspect = m.inspect

        def changed(staging):
            result = inspect(staging)
            atomic(self.source, "changed\n")
            return result

        with patch.object(m, "inspect", changed):
            with self.assertRaisesRegex(SystemExit, "source changed"):
                m.create(self.archive, "Source changed")
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.source.read_text(encoding="utf-8"), "changed\n")
        m.create(self.archive, "Retry")

    def test_unexpected_result_or_corrupt_config_prevents_partial_restore(self):
        m.create(self.archive, "Do not replace")
        original = self.result.read_bytes()
        atomic(self.result, "{}\n")
        with self.assertRaisesRegex(SystemExit, "one.json"):
            m.verify(self.archive, True)
        self.assertFalse(self.restore.exists())
        atomic(self.result, original)
        atomic(self.archive / "config/maps.json", "{}\n")
        with self.assertRaisesRegex(SystemExit, "maps.json"):
            m.verify(self.archive, True)
        self.assertFalse(self.restore.exists())

    def test_concurrent_destination_is_preserved(self):
        with self.assertRaises(SystemExit):
            with m.pending(self.archive) as stage:
                atomic(stage / "source.zip", b"temporary")
                atomic(self.archive / "keep.txt", "existing")
        self.assertEqual((self.archive / "keep.txt").read_bytes(), b"existing")
        self.assertFalse((self.archive / "source.zip").exists())


if __name__ == "__main__":
    unittest.main()
