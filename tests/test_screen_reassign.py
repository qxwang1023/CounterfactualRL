"""The exploratory example ledger must be independently resumable and bounded."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from lab.storage import digest
from lab.world import ROOT
from tools import screen_reassign as conditional
from tools.write_runtime import Guard, Halt


class Receipt(TestCase):
    def setUp(self):
        base = ROOT / ".local"
        base.mkdir(exist_ok=True)
        temp = TemporaryDirectory(dir=base, prefix="test-conditional-")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.case = {"trace": {"denominator": 100, "p": "1/2", "compatible": [
            dict(lag=4, common=3, compatible=6)], "explanation": {"direct": {"numerator": 0}}}}
        self.result = dict(denominator=100, p="1/2", gap=0, outcomes=[[4, 5], [None, 0]]*256)
        self.task = conditional.job("0/0", 0, {"synthetic": digest("test")})
        self.guard = Guard()

    def test_roundtrip_and_reject_other_trial(self):
        with patch.object(conditional, "simulate", return_value=self.result):
            first = conditional.one(self.folder, self.task, self.case, self.guard, 50000, False)
        again = conditional.one(self.folder, self.task, self.case, self.guard, 0, True)
        self.assertTrue(first[3])
        self.assertFalse(again[3])
        self.assertEqual(first[:3], again[:3])
        self.assertEqual(first[1], digest([self.task, self.result]))
        with self.assertRaisesRegex(ValueError, "identity"):
            conditional.one(self.folder, dict(self.task, inputs=None), self.case, self.guard, 0, True)
        with self.assertRaisesRegex(ValueError, "batch index"):
            conditional.job("0/0", 512*8, {})

    def test_impossible_first_split_and_exhausted_space(self):
        with patch.object(conditional, "simulate", return_value=self.result):
            with self.assertRaisesRegex(Halt, "bytes"):
                conditional.one(self.folder, self.task, self.case, self.guard, 1, False)
            self.result["outcomes"][0] = [8, 5]
            with self.assertRaisesRegex(ValueError, "support"):
                conditional.one(self.folder, self.task, self.case, self.guard, 50000, False)
        self.assertEqual(list(self.folder.iterdir()), [])
