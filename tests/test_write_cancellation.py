"""Small integer counterexamples for averaging fixed future records."""
import unittest
from tools.check_write_cancellation import aggregate, one


class LockErrors(unittest.TestCase):
    def test_opposite_versus_aligned_errors(self):
        # D=0, fixed results +10 and -10 pp. The average hides both errors.
        a = one(0,10,-10,100)
        self.assertEqual(a["abs_E"],0)
        self.assertEqual(a["cancel"],.1)
        self.assertTrue(a["counts"]["concealed"])
        self.assertTrue(a["counts"]["both_large"])
        self.assertFalse(a["counts"]["large"])
        b = one(-4,4,8,100)
        self.assertEqual(b["cancel"],0)
        self.assertEqual(b["abs_E"],.1)
        self.assertFalse(b["counts"]["opposite_errors"])
        self.assertFalse(b["counts"]["opposite_locks"])
        c = aggregate({"a":a, "b":b},1e-12)
        self.assertEqual(c["mean"]["average_single"],.1)
        self.assertEqual(c["mean"]["cancel"],.05)
        self.assertEqual(c["counts"]["concealed"],1)
        self.assertEqual(c["worst"]["key"],"a")

    def test_directions_of_errors_and_fixed_contrasts_are_different_questions(self):
        a = one(10,9,11,100)
        self.assertTrue(a["counts"]["opposite_errors"])
        self.assertFalse(a["counts"]["opposite_locks"])
        b = one(10,-5,5,100)
        self.assertFalse(b["counts"]["opposite_errors"])
        self.assertTrue(b["counts"]["opposite_locks"])
        self.assertTrue(b["counts"]["missed_mean"])
        self.assertFalse(b["counts"]["missed_both"])

    def test_no_lock_effect_can_still_mean_large_error(self):
        a = one(-5,0,0,100)
        self.assertTrue(a["counts"]["large_invisible"])
        self.assertTrue(a["counts"]["large"])
        self.assertEqual(a["cancel"],0)
        self.assertEqual(a["abs_E"],.05)
        self.assertTrue(a["counts"]["missed_both"])
        self.assertFalse(a["counts"]["concealed"])
