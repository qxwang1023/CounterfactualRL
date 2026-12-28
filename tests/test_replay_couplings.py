"""Independent coupling checker on hand-coded choices and a non-study seed."""
from __future__ import annotations

from random import Random
import unittest

from lab.learn import Learning, Trainer
from lab.storage import digest, read
from lab.world import ROOT, boards
from lab.write_fork import C1
from lab.write_grid import prefix
from lab.write_replay import run_event
from tools.check_write_equal import control
from lab.write_fork import paired_ranks
from tools import replay_couplings as audit
from tools.write_reference import Discrete, ORDER, replay, trajectory
from tools.write_runtime import check_stop


class Draws:
    def __init__(self,*values):
        self.words = list(values)

    def getrandbits(self,k):
        if k != 32 or not self.words:
            raise AssertionError("unexpected word request")
        return self.words.pop(0)


class CouplingAudit(unittest.TestCase):
    def test_early_accept_and_overflow_stay_in_the_same_step(self):
        # High bits 10, 11, 00. The larger menu accepts 10 immediately.
        base = Draws(2<<30,3<<30,0,1)
        extra = Draws()
        self.assertEqual(audit.ranks(2,3,base,extra),(0,2))
        self.assertEqual(base.words,[1])
        # Now the native side stops first. Only the second side may consume spill words.
        base = Draws(2<<30,0)
        extra = Draws(3<<30,1<<30,0)
        self.assertEqual(audit.ranks(3,2,base,extra),(2,1))
        self.assertEqual(base.words,[0])
        self.assertEqual(extra.words,[0])

    def test_all_menu_lengths_preserve_the_exact_stream_boundaries(self):
        a,b,c = (Random(s) for s in (17,17,81))
        frozen,spill = Random(17),Random(81)
        for n in range(1,4):
            for m in range(1,4):
                for _ in range(40):
                    self.assertEqual(audit.ranks(n,m,frozen,spill),paired_ranks(a,b,c,n,m))
                self.assertEqual(frozen.getstate(),a.getstate())
                self.assertEqual(a.getstate(),b.getstate())
                self.assertEqual(spill.getstate(),c.getstate())

    def test_swapped_and_equal_arms_match_complete_collector_digests(self):
        # An unselected development prefix, before the ring first fills.
        name,seed,t = "short",7309905,1500
        points = [0,16,128]
        p = read(ROOT/"config/write-plan.json")
        training = Trainer(boards()[name],seed,Learning(**p["learning"]),C1)
        branch = prefix(training,t,check_stop)
        main = run_event(branch,name,seed,points,check_stop,backwards=True)
        actual = control(branch,name,seed,points,check_stop,original=main)
        graph = Discrete(read(ROOT/"config/maps.json")[name])
        before,facts,_ = trajectory(graph,seed,[t],check_stop)
        job = dict(kind="anchor",seed=seed,map=name)
        alt,counts = audit.run(graph,before[t],facts,job,t,points,check_stop)
        self.assertEqual(alt["source"],main["source"])
        for row in actual["points"]:
            for key,n in zip(ORDER,counts[row["h"]],strict=True):
                self.assertAlmostEqual(row[key],n/graph.denom,delta=1e-12)
        alt["points"] = actual["points"]
        self.assertEqual(digest(alt),actual["alternate"])
        for side,event in (("M",main),("R",alt)):
            self.assertEqual(digest(audit.duplicate(event,side)),actual["same"][side])

    def test_physical_ring_and_alternate_order_from_a_real_prefix(self):
        name,seed,t = "short",7309904,4500
        graph = Discrete(read(ROOT/"config/maps.json")[name])
        before,facts,_ = trajectory(graph,seed,[t],check_stop)
        a,b = audit.histories(facts,t)
        self.assertEqual(a,b)
        self.assertIsNot(a,b)
        self.assertEqual(sorted(n for n,_ in a),list(range(t-2048+1,t+1)))
        for j,(n,edge) in enumerate(a):
            self.assertEqual(j,(n-1)%2048)
            self.assertEqual(edge,facts[n].real)
        job = dict(kind="future",seed=seed,map=name)
        for rev in (False,True):
            old = replay(graph,name,seed,t,before[t],facts,[128],check_stop,
                         trial=9001,reverse=rev,details=False)
            new,values = audit.run(graph,before[t],facts,job,t,[128],check_stop,trial=9001,reverse=rev)
            self.assertEqual(old["source"],new["source"])
            self.assertEqual(old["first"]["action"],new["first"]["action"])
            self.assertEqual([old["numerator"][128][k] for k in ORDER],values[128])
        native = audit.streams(seed,name,t,0,facts)
        self.assertEqual((native[0].random(),native[0].random()),facts[t+1].draws)
        self.assertEqual(native[1].randrange(2048),facts[t+1].slot)
        self.assertEqual(native[2].getrandbits(32),facts[t+1].words[0])


if __name__ == "__main__":
    unittest.main()
