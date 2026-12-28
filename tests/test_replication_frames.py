"""The small-batch path admits only complete, matched, exhaustive trajectories."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab.storage import digest, read
from tools import replication_frames as frames
from tools.replication_engine import encode_path
from tools.replication_design import task
from tools.write_runtime import Halt


def synthetic():
    p = dict(interventions=[1500,3000,4500],horizons=[0,16,128,512])
    anchor = dict(q="q checksum",real=6000)
    checks = []
    paths = []
    proofs = []
    for step in p["interventions"]:
        rows = [[0,0,0,0] for _ in range(513)]
        rows[step//10][1] = 7
        check = dict(t=step,extra=0,numerator={0:[0]*4})
        row = dict(t=step,whole=encode_path(rows,10),sha256=digest(rows),
                   state=dict(split=1,rejoin=None),half_and_whole=digest([step,rows]),
                   forward_cells=16)
        checks.append(check)
        paths.append(row)
        proofs.append(dict(path=dict(row,forward_cells=4100),replay=digest([10,anchor,check])))
    return p,(10,anchor,checks,paths),proofs


class PerInterventionFrames(unittest.TestCase):
    def test_all_1025_frames_and_full_map_must_match(self):
        p,rebuilt,proofs = synthetic()
        job = task("exhaustive","long",7310057,p)
        verified = frames.reconcile(job,p,rebuilt,proofs)
        self.assertEqual(verified[:3],rebuilt[:3])
        self.assertEqual(verified[3],[row["path"] for row in proofs])
        self.assertEqual(sum(r["forward_cells"] for r in verified[3]),12300)
        self.assertEqual(sum(r["forward_cells"] for r in rebuilt[3]),48)

    def test_reject_mixed_or_reused_interventions(self):
        p,rebuilt,proofs = synthetic()
        job = task("exhaustive","long",7310057,p)
        for group in (proofs[:2],proofs[::-1],proofs+[proofs[0]],[proofs[0]]*3):
            with self.assertRaises(ValueError):
                frames.reconcile(job,p,rebuilt,group)
        for key,value in [("state",{}),("sha256","bad"),("forward_cells",4099),("half_and_whole","bad"),
                          ("whole",proofs[1]["path"]["whole"])]:
            damaged = deepcopy(proofs)
            damaged[0]["path"][key] = value
            with self.assertRaises(ValueError):
                frames.reconcile(job,p,rebuilt,damaged)
        rebuilt[2][1]["extra"] += 1
        with self.assertRaisesRegex(ValueError,"replay"):
            frames.reconcile(job,p,rebuilt,proofs)

    def test_resume_checks_finished_part_without_replacing_it(self):
        p,_,pieces = synthetic()
        job = task("exhaustive","short",7310057,p)
        spec = dict(p,numbers={"dense":"024"},resources=dict(minimum_free_bytes=1,raw_bytes=100000))
        inputs = spec,p,{},'example'
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            first = frames.position(root,spec,job,1500)
            second = frames.position(root,spec,job,3000)
            with patch.object(frames,"disk_bytes",return_value=0), \
                 patch.object(frames,"single",side_effect=[pieces[0],Halt("stop")]):
                with self.assertRaisesRegex(Halt,"stop"):
                    frames.prepare(job,inputs,{},root=root)
            self.assertTrue(first.is_file())
            self.assertFalse(second.exists())
            initial = first.stat().st_mtime_ns,first.read_bytes()
            with patch.object(frames,"disk_bytes",return_value=0), \
                 patch.object(frames,"single",side_effect=pieces[1:]) as compute:
                frames.prepare(job,inputs,{},root=root)
                self.assertEqual(compute.call_count,2)
                with self.assertRaisesRegex(ValueError,"changed forward"):
                    frames.prepare(job,inputs,{"different":"code"},root=root)
            self.assertEqual(initial,(first.stat().st_mtime_ns,first.read_bytes()))
            self.assertEqual(read(second)["body"]["value"],pieces[1])

    def test_wrong_task_is_rejected(self):
        p,_,_ = synthetic()
        job = task("dense","short",7310057,p)
        with self.assertRaisesRegex(ValueError,"scope"):
            frames.position(Path.cwd(),p,job,1500)


if __name__ == "__main__":
    unittest.main()
