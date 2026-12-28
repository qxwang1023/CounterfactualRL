"""The R/R control must agree with a single learner on native random proposals."""
from unittest import TestCase
from lab.storage import read
from lab.world import ROOT, boards
from lab.learn import Learning, Trainer
from lab.write_fork import C1
from lab.write_grid import prefix
from lab.write_replay import run_event
from tools.check_write_identical import native_r, audit_pair
from tools.write_reference import Discrete, trajectory
from tools.write_runtime import Guard, plan


class SameWrite(TestCase):
    def test_native_r_and_corrupt_account(self):
        guard = Guard()
        name,seed,t = "short",23,3000
        p = dict(plan(),horizons=[0,16])
        grid = Discrete(read(ROOT/"config/maps.json")[name])
        pre,records,_ = trajectory(grid,seed,[t],guard)
        target = native_r(grid,seed,t,pre[t],records,p["horizons"],guard)
        anchor = Trainer(boards()[name],seed,Learning(**p["learning"]),C1)
        start = prefix(anchor,t,guard)
        ctrl = run_event(start,name,seed,p["horizons"],guard,writes=("R","R"),backwards=True)
        self.assertLess(audit_pair(ctrl,"R",p,target,grid.denom),p["tolerance"])
        ctrl["bills"][1]["R"]["updates"]+=1
        with self.assertRaises(ValueError):
            audit_pair(ctrl,"R",p,target,grid.denom)
