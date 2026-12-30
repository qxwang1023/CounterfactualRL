"""Only the parent may see identifiers and reference hashes in a masked replay."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from lab import quota_sheet
from tests.quota_examples import fixture
from tools import check_quota_mask as masked, quota_rank, quota_mask_worker


def sheet():
    s, docs, _ = fixture((0, 19, 20, 72))
    return quota_sheet.assemble(docs["seats"], docs["queues"], quota_sheet.model(quota_sheet.ROOT),
                                offset=s.offset)


class MaskTests(unittest.TestCase):
    def test_reduced_menus_compare_with_integer_grid(self):
        checked = 0
        for w in range(2, 5):
            for m in range(1, 1 << w):
                for r in range(1, 1 << w):
                    for a in range(w):
                        for step in (1500, 3000, 4500):
                            event = [128, w, m, r, a]
                            self.assertEqual(masked.active(event), bool(quota_rank.old.split(step, [event])))
                            checked += 1
        self.assertEqual(checked, 3195)

    def test_wire_invariance_and_erased_side_information(self):
        packet = sheet()
        seen = []
        send = masked.send

        def tap(stage, packets):
            seen.append(stage)
            for case, source in zip(packets, packet["blocks"][::-1], strict=True):
                fields = {"stage", "rows", "scenes"} if stage == "assign" else {
                    "stage", "rows", "within", "random", "allocation"}
                self.assertEqual(set(case), fields)
                self.assertNotIn(source["decision"], str(case))
                self.assertNotIn(source["assignment"], str(case))
                old = dict(source["gaps"])
                for i, row in enumerate(case["rows"]):
                    self.assertEqual(set(row), {"choices", "gap", "step", "map"})
                    threshold = 600**((16, 20, 25)[row["map"]])//100
                    self.assertNotEqual(row["gap"], int(old.get(i, 0)))
                    self.assertIn(abs(row["gap"]), (threshold-1, threshold))
                    if stage == "assign":
                        self.assertIn(row["choices"], ([[1, 2, 1, 2, 0]], [[1, 2, 1, 2, 1]]))
                    else:
                        self.assertTrue(all(masked.active(menu) for menu in row["choices"]))
            return send(stage, packets)

        with patch.object(masked, "send", side_effect=tap):
            got = masked.verify(packet)
        self.assertEqual(seen, ["assign", "rank"])
        self.assertEqual(got["complete_orders"], 52)
        self.assertEqual(got["prefixes"], 156)
        self.assertEqual(got["changed_gaps"], 288)
        self.assertEqual(got["eligible"], 111)
        self.assertLess(got["retained"], got["menus"])

    def test_partial_or_changed_reference_is_rejected(self):
        packet = sheet()
        for key in ("assignment", "decision"):
            masked_input = deepcopy(packet)
            masked_input["blocks"][-1][key] = "0"*64
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "different"):
                masked.verify(masked_input)
        packet["blocks"].pop()
        with self.assertRaisesRegex(ValueError, "coverage"):
            masked.verify(packet)

    def test_worker_rejects_side_channels_and_full_information(self):
        block = sheet()["blocks"][-1]
        cheap, exact, _ = masked.reduced(block)
        with self.assertRaisesRegex(ValueError, "precise"):
            quota_mask_worker.forbidden()
        packet = dict(stage="assign", rows=cheap, scenes=list(map(int, block["scenes"])))
        for extra in (dict(stage="rank"), dict(rows=exact), dict(filename="target"), dict(number=3)):
            with self.assertRaisesRegex(ValueError, "rejected assign"):
                masked.send("assign", [dict(packet, **extra)])
        with self.assertRaisesRegex(ValueError, "worker request"):
            masked.send("assign", [packet]*(masked.GROUP+1))
        packet["rows"][0]["gap"] = 0
        with self.assertRaisesRegex(ValueError, "rejected assign"):
            masked.send("assign", [packet])


if __name__ == "__main__":
    unittest.main()
