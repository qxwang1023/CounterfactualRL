"""Tiny models and arithmetic checks for the supplemental forward reader."""
from __future__ import annotations

import unittest

from lab.world import Board, ROOT
from lab.storage import read
from tools.check_replication_forward import PILOTS, select
from tools.replication_forward import (Shadow, Transport, coefficients, intermediate, mask, terms)
from tools.write_reference import Discrete, Table


class ForwardTerminalProbabilities(unittest.TestCase):
    def test_uniform_and_greedy_probability_by_hand(self):
        board = Board(("S.G",),"A",2)
        graph = Discrete(board.data())
        table = Table(graph)
        flow = Transport(board,graph)
        all_tied = Shadow(flow,table)
        self.assertEqual(all_tied.measure(),(60000,0,300000))  # 1/2 × 1/3
        self.assertEqual(all_tied.measure(),(60000,0,300000))
        self.assertEqual(flow.evaluate.cache_info().hits,1)
        # There is no way to reach G in one step from S. The policy still changes.
        late_start = graph.rows[0]["WAIT"].dst
        table.values[late_start] = [0.,1.]
        self.assertEqual(Shadow(flow,table).measure(),(60000,0,300000))
        self.assertEqual(flow.evaluate.cache_info().misses,2)
        table.values[0] = [1.,0.]
        mid = graph.rows[0]["E"].dst
        table.values[mid] = [1.,0.,0.]
        shadow = Shadow(flow,table)
        self.assertEqual(shadow.measure(),(594*592,0,600**2-594*592))
        self.assertEqual(shadow.measure()[0],graph.success(table))
        edge = graph.rows[mid]["E"]
        shadow.apply(edge)
        table.update(edge)
        shadow.validate(table,1,[mid])
        self.assertEqual(shadow.values[flow.idx[mid]][0],1+.45*(.99-1))
        with self.assertRaisesRegex(ValueError,"clock"):
            shadow.validate(table,2,[mid])

    def test_all_reachable_transitions_and_terminal_types(self):
        for name, config in read(ROOT/"config/maps.json").items():
            with self.subTest(map=name):
                graph = Discrete(config)
                flow = Transport(Board.from_dict(config),graph)
                table = Table(graph)
                win, jam, timeout = Shadow(flow,table).measure()
                self.assertEqual(win,graph.success(table))
                self.assertEqual(win+jam+timeout,600**config["limit"])
                self.assertGreater(min(win,jam,timeout),0)
                with self.assertRaisesRegex(ValueError,"incomplete policy"):
                    flow.forward(bytes(1))
                with self.assertRaisesRegex(ValueError,"invalid frozen mask"):
                    flow.forward(bytes(len(flow.routes)))

    def test_masks_keep_all_ties(self):
        self.assertEqual(mask([.25,.5,.5]),6)
        self.assertEqual(coefficients(3,6),(4,298,298))
        self.assertEqual(coefficients(4,15),(150,150,150,150))
        for value in (0,8):
            with self.assertRaises(ValueError):
                coefficients(3,value)

    def test_half_step_spike_and_right_edge_do_not_mix(self):
        series = [[0,0,0,0] for _ in range(1025)]
        series[1] = [50,0,0,0]
        series[8] = [10,0,0,0]
        series[9] = [10,0,0,0]
        series[1023] = [10,0,0,0]
        series[1024] = [10,0,0,0]
        self.assertEqual(intermediate(series,100),
                         dict(temporary=1,first=1,inside=3,complete=2,extra_peak=40))
        with self.assertRaises(ValueError):
            intermediate(series[1:],100)

    def test_two_error_components_can_offset(self):
        v = terms([50,0,50,0],[30,0,30,0],100)
        self.assertEqual((v["error"],v["jam_term"],v["timeout_term"]),(100,-60,160))
        self.assertTrue(v["high"] and v["miss"])
        v = terms([0,50,0,50],[0,30,0,30],100)
        self.assertEqual((v["error"],v["jam_term"],v["timeout_term"]),(-100,-60,160))
        v = terms([10,10,10,10],[0,50,0,50],100)
        self.assertTrue(v["hidden"])
        self.assertEqual((v["jam_term"],v["timeout_term"]),(0,0))
        with self.assertRaises(ValueError):
            terms([100]*4,[1]*4,100)

    def test_predefined_prefix_depends_only_on_timing(self):
        maps = ["short","medium","long"]
        p = dict(maps=maps)
        selected = dict(training=list(range(512)),dense=list(reversed(range(256))))
        rows = [dict(job=dict(seed=s,name=m,full=f),seconds=(3 if f else 1),peak_mib=40.)
                for f in (False,True) for s in PILOTS for m in maps]
        self.assertEqual(select(p,selected,rows,3072)["complete"],selected["dense"][:128])
        self.assertEqual(select(p,selected,rows,3071)["complete"],selected["dense"][:64])
        self.assertFalse(select(p,selected,rows,2048)["complete"])
        with self.assertRaisesRegex(ValueError,"insufficient time"):
            select(p,selected,rows,2047)
        with self.assertRaisesRegex(ValueError,"coverage"):
            select(p,selected,rows[:-1],3072)


if __name__ == "__main__":
    unittest.main()
