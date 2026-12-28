import unittest
from lab.storage import read
from lab.world import ROOT
from tools.check_write_words import Observer, rank
from tools.write_reference import Discrete, trajectory, replay
from tools.write_runtime import Guard


class Consumption(unittest.TestCase):
    def test_rank_acceptance_and_spill(self):
        W = 1 << 30
        self.assertEqual(rank(3,(3*W,2*W,0)),(2,2))
        self.assertEqual(rank(2,(3*W,2*W,0)),(0,3))
        self.assertEqual(rank(2,(3*W,2*W)),(None,2))
        self.assertEqual(rank(1,(3*W,2*W,2*W-1)),(0,3))
        self.assertEqual(rank(3,()),(None,0))
        with self.assertRaises(ValueError):
            rank(4,(0,))

    def test_dev_reconstruction_of_real_proposals(self):
        g = Discrete(read(ROOT/"config/maps.json")["short"])
        guard = Guard()
        pre, facts, _ = trajectory(g,11,[1500],guard)
        observer = Observer(g,11,"short",1500,[0,16,128,512])
        result = replay(g,"short",11,1500,pre[1500],facts,[0,16,128,512],guard,observe=observer)
        self.assertEqual(observer.metrics["ticks"],512)
        self.assertEqual(observer.metrics["extra"],result["extra"])
        self.assertEqual(observer.frames["128"]["totals"]["ticks"],128)
        self.assertEqual(observer.frames["0"]["totals"],{})
        self.assertTrue(all(t is None for t in observer.frames["0"]["first"].values()))
