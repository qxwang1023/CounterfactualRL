from unittest import TestCase
from lab.write_fork import Arm, check_trainer
from lab.write_replay import run_event
from tests.test_write_fork import trainer
from tests.test_write_replay import guard, snapshot
from tools.check_write_equal import control, swapped


class AlternativeAnchors(TestCase):
    def test_coupling_keeps_first_write_and_counter_units(self):
        initial = snapshot(trainer("short",11), 53)
        saved = Arm.copy_of(initial)
        horizons = [0,1,16]
        original = run_event(initial, "short",11,horizons,guard,backwards=True)
        alternate = swapped(initial, "short",11,horizons,guard)
        self.assertEqual(alternate["source"], original["source"])
        self.assertEqual(alternate["points"][0], original["points"][0])
        for bill in alternate["bills"]:
            self.assertEqual(bill["M"]["updates"], 2*(53+bill["h"]))
            self.assertEqual(bill["R"]["discarded"],1)
            self.assertEqual(bill["M"]["used"],53+bill["h"])
        result = control(initial,"short",11,horizons,guard,original=original)
        self.assertEqual(result["points"], alternate["points"])
        self.assertEqual(set(result["same"]), {"M","R"})
        check_trainer(initial,saved)

    def test_equal_write_gate_rejects_wrong_factual_tape(self):
        point = snapshot(trainer("medium",23), 8)
        base = run_event(point,"medium",23,[0,2],guard,backwards=True)
        base["tapes"]["M"] = "0"*64
        with self.assertRaises(ValueError):
            control(point,"medium",23,[0,2],guard,original=base)
