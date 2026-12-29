"""Global prospective seal and immutable recovery. Synthetic training only."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from lab.storage import digest, read, write
from lab.world import ROOT
from tools import screen_capture as capture
from tools import screen_rank as rank
from tools import screen_seal as archive
from tools.screen_protocol import POST, PRE, plan_data
from tools.screen_study import Study
from tools.write_runtime import Halt


def columns(seeds, guard, *, extended=False):
    guard()
    horizons = list(rank.HORIZONS) if extended else [128]
    rows = []
    for i in range(rank.POSITIONS):
        den = rank.DENOMINATORS[(i % 9)//3]
        points = [[den//2 + (i % 4)*(den//200), den//2] for _ in horizons]
        choices = [[1, 2, 1, 2, 0]] if i % 7 == 0 else []
        if i % 3 == 1 and extended:
            choices += [[129, 3, 3, 6, 1]]
        rows.append(dict(points=points, choices=choices, resets=0, proof=digest(i)))
    return dict(rows=rows, anchors=[digest([s, j]) for s in seeds for j in range(3)],
                horizons=horizons), {"synthetic": 0.}


class SyntheticStudy(TestCase):
    def setUp(self):
        scratch = ROOT / ".local"
        scratch.mkdir(exist_ok=True)
        self.temp = TemporaryDirectory(dir=scratch, prefix="test-seal-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.plan = plan_data()
        self.select = dict(training=list(range(8)), secondary_blocks=[0])
        self.signature = digest(["test", self.select])
        self.study = Study(self.root, self.plan, self.select, self.signature)
        self.path = self.root / "queues.json"

    def pre(self):
        with patch.object(capture, "capture", columns):
            for phase in PRE:
                self.assertEqual(self.study.run(phase)["new"], 1)
        self.study.seal_all(self.path, create=True)

    def test_no_outcome_with_missing_stage_or_early_directory(self):
        for phase in POST:
            with self.assertRaisesRegex(ValueError, "seal"):
                self.study.run(phase)
            self.assertFalse(self.study.folder(phase).exists())
        with patch.object(capture, "capture", columns):
            for stage in PRE[:-1]:
                self.study.run(stage)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.study.seal_all(self.path, create=True)
        self.study.run(PRE[-1])
        self.study.folder("audit").mkdir()
        with self.assertRaisesRegex(ValueError, "before seal"):
            self.study.seal_all(self.path, create=True)
        self.assertFalse(self.path.exists())

    def test_portable_seal_reconstructs_every_queue_and_ignores_no_fields(self):
        self.pre()
        entry = self.study.entries[0]
        self.assertEqual(sorted(entry["queues"]), sorted(("reverse", *map(str, rank.HORIZONS))))
        for tag in entry["queues"]:
            out, rows = archive.recover(0, entry, tag)
            for row in rows:
                self.assertEqual(set(row), {"map", "step", "gap", "choices"})
                self.assertTrue(all(x[0] <= (128 if tag == "reverse" else int(tag)) for x in row["choices"]))
            self.assertEqual(entry["queues"][tag], digest(out))
        self.assertEqual(set(entry["inputs"]), {"gaps", "choices"})
        self.assertEqual(self.study.seal_all(self.path), self.study.seal)
        for tag in ("128", "512", "reverse"):
            altered = deepcopy(entry)
            altered["queues"][tag] = "0"*64
            with self.assertRaisesRegex(ValueError, "lottery"):
                archive.recover(0, altered, tag)
        altered = deepcopy(entry)
        altered["selected"]["weighted"].reverse()
        with self.assertRaisesRegex(ValueError, "published selections"):
            archive.recover(0, altered)
        for bad in (dict(seed=0), dict(gaps={}), dict(choices=[[6, []]]),
                    dict(choices=[[0, [[129, 2, 1, 2, 1]]]])):
            with self.assertRaises(ValueError):
                archive.restore({**entry["inputs"], **bad}, 128)

    def test_rebinding_hidden_columns_or_other_receipts_fails(self):
        self.pre()
        original = read(self.path)
        entry = original["body"]["blocks"][0]
        for mutate in ("private", "wrong_registration", "missing", "forged_number", "shifted_slot"):
            bad = deepcopy(original)
            block = bad["body"]["blocks"][0]
            if mutate == "private":
                block.update(first_action=None)
            elif mutate == "missing":
                bad["body"]["blocks"].clear()
            elif mutate == "wrong_registration":
                bad["body"]["registration"] = "0"*64
            elif mutate == "forged_number":
                block["inputs"]["gaps"]["128"][0][1] = False
            else:
                block["selected"]["absolute"][0] = True
            bad["sha256"] = digest(bad["body"])
            write(self.path, bad)
            study = Study(self.root, self.plan, self.select, self.signature)
            with self.assertRaises(ValueError):
                study.connect(self.path)
            self.assertIsNone(study.seal)
        write(self.path, original, pretty=True)
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            self.study.connect(self.path)
        entry["receipts"]["visible"] = "0"*64
        write(self.path, archive.manifest(self.signature, [entry]))
        study = Study(self.root, self.plan, self.select, self.signature)
        study.connect(self.path)
        with self.assertRaisesRegex(ValueError, "sealed input mismatch"):
            study.run("audit")
        self.assertEqual(study.inventory("audit")["present"], 0)

    def test_lock_recovery_and_inventory_do_not_overwrite(self):
        stage = "visible"
        with patch.object(capture, "capture", columns):
            self.assertEqual(self.study.run(stage, limit=1)["new"], 1)
        folder = self.study.folder(stage)
        path = next((folder / "cells").glob("*.json"))
        before = path.read_bytes(), path.stat().st_mtime_ns
        self.assertEqual(self.study.run(stage)["reused"], 1)
        self.assertEqual(self.study.run(stage, verify=True)["reused"], 1)
        self.assertEqual(before, (path.read_bytes(), path.stat().st_mtime_ns))
        with self.assertRaisesRegex(ValueError, "manifest"):
            Study(self.root, self.plan, self.select, "0"*64).run(stage)
        (folder / "cells" / "extra.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "unexpected"):
            self.study.inventory(stage)
        marker = self.root / "STOP_REQUESTED"
        marker.touch()
        with self.assertRaisesRegex(Halt, "STOP_REQUESTED"):
            self.study.run("order")
        self.assertTrue(marker.exists())
        self.assertFalse(self.study.folder("order").exists())

    def test_invalid_assignment_keys(self):
        for selection in (dict(training=list(range(7))), dict(training=[0]*8),
                          dict(secondary_blocks=[1]), dict(secondary_blocks=[0, 0])):
            with self.assertRaises(ValueError):
                Study(self.root, self.plan, {**self.select, **selection}, self.signature)
        for limit in (0, -1, True):
            with self.assertRaisesRegex(ValueError, "unit limit"):
                self.study.run("visible", limit=limit)
        with self.assertRaisesRegex(ValueError, "outside scope"):
            self.study.run("visible", number=1)
