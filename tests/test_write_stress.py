"""Check the compact diagnostic record independently of any experimental file."""
from base64 import b64encode
from unittest import TestCase
from zlib import compress

from tools.write_stress import decode, packed, unpack


class StressRecords(TestCase):
    def test_lossless_compact_probabilities_and_independent_integer_identity(self):
        scale = 600**25
        vals = [[0, scale, scale//2, scale//3, scale//5, 1],
                [scale-1, 0, scale//3, scale//2, 0, scale]]
        notes = dict(denominator=scale, count=2, events=[dict(t=1500, rows={"128": vals})])
        data = packed(notes)
        text = data["compact"]["events"][0]["rows"]["128"]
        self.assertEqual(unpack(text, 2, scale), vals)
        self.assertEqual(decode(data), notes)
        vals[1][0] += 1
        self.assertNotEqual(packed(notes)["compact"], data["compact"])
        self.assertNotEqual(packed(notes)["integer_sha256"], data["integer_sha256"])

    def test_reject_wrong_count_and_out_of_range(self):
        corrupted = b64encode(compress(bytes([101]*6)))
        with self.assertRaisesRegex(ValueError, "probability block"):
            unpack(corrupted, 2, 100)
        with self.assertRaisesRegex(ValueError, "probability bounds"):
            unpack(corrupted, 1, 100)
