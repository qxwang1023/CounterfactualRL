"""Independent checks for the post hoc paired-future ledger."""
from base64 import b64encode
from random import Random
from unittest import TestCase
import zlib

from tools.check_write_conditioning import (CHECK, distribution, estimates, influence,
                                             position, unpack)
from tools.write_repeat_analysis import analyze_paths


class ConditionalCensus(TestCase):
    def test_every_integer_width_and_no_trailing_bytes(self):
        for den in (1, 255, 256, 600**16, 600**20, 600**25):
            values = [[0,1,0,den,den,den-1],[den,den,den,0,0,1]]
            width = (den.bit_length()+7)//8
            raw = b"".join(k.to_bytes(width,"little") for r in values for k in r)
            blob = zlib.compress(raw)
            self.assertEqual(unpack(b64encode(blob),den,2),values)
            for bad in (blob+b"x",blob[:-1],zlib.compress(raw+b"x")):
                with self.assertRaises(ValueError):
                    unpack(b64encode(bad),den,2)

    def test_off_diagonal_columns_and_absolute_order(self):
        # DD contributions cancel between trials, even though all single-tape contrasts vanish.
        values = [(100,0,100,0),(0,100,0,100)]
        totals,errors,big = position(values,[True,True],200)
        self.assertEqual((errors,big),([200,200],[True,True]))
        self.assertEqual(totals["abs_mean_E"],0)
        self.assertEqual(totals["hidden_large"],2)
        self.assertEqual(totals["cancel"],0)
        self.assertEqual(estimates(totals,2,200)["abs_E"],1.)

    def test_summary_agrees_with_separate_estimator(self):
        g = Random(23)
        for scale in (100, 600**25):
            values = [[g.randrange(scale+1) for _ in range(4)] for _ in range(128)]
            totals,_,_ = position(values,[True]*128,2*scale)
            a = estimates(totals,128,2*scale)
            b = analyze_paths(values,[1]*128,scale,128)
            for key in CHECK:
                self.assertAlmostEqual(a[key], b[key],places=13)
            self.assertAlmostEqual(a["cancel"],(a["abs_EM"]+a["abs_ER"])/2-a["abs_E"],places=13)

    def test_tied_and_all_zero_seed_totals(self):
        a = influence({12:5,11:5,13:0},10,12)
        self.assertEqual(a["focal"]["rank"],1)
        self.assertEqual(a["largest"]["seed"],11)
        self.assertEqual(a["focal"]["share"],.5)
        self.assertEqual(a["leave_one_range"],[.25,.5])
        b = influence({1:0,2:0},1,2)
        self.assertIsNone(b["largest"]["share"])
        self.assertEqual(distribution([0,1,2,3])["50"],1.5)
