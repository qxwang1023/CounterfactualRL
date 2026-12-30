"""No partially verified input may publish a formal decision."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.storage import canonical, digest, write
from tests.quota_projection import toy
from tools import quota_analyze as q


def install(root, proof):
    base = root/"config"
    base.mkdir()
    for key, doc in proof.chain.seals.items():
        write(base/q.evidence.seal.filename(key), doc)
    for key, f in q.evidence.FILES.items():
        write(base/f, getattr(proof, key))


class TestFullAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = q.evidence.validate(*toy())
        cls.result = q.calculate(cls.data)

    def test_toy_reversal_with_mixed_empty_budgets(self):
        report = q.summarize(self.result)
        self.assertEqual((report["seats"], report["cohort"]["targets"]), (4, 33))
        self.assertEqual(report["primary"]["net"], -2)
        self.assertEqual(report["primary"]["exact"], "-50")
        self.assertEqual(report["primary"]["direction"], "negative")
        body = self.result["results"]["body"]
        self.assertEqual(body["audits"]["purchases"], 13*4)
        self.assertEqual(body["audits"]["original_positions"], 72)
        self.assertEqual(body["statistics"]["bootstrap"]["zero_seat_draws"]
                         + report["primary"]["ci95"]["valid"], 20_000)
        self.assertEqual(tuple(body["redraws"]), ("ticket", "regroup"))
        self.assertTrue(all(len(v["rows"]) == 512 for v in body["redraws"].values()))

    def test_all_zero_budget_has_no_direction(self):
        proof = q.evidence.validate(*toy((0, 19)))
        out = q.calculate(proof)
        report = q.summarize(out)
        self.assertEqual(report["seats"], 0)
        self.assertIsNone(report["primary"]["per_100"])
        self.assertEqual(report["primary"]["direction"], "undefined")
        self.assertEqual(out["results"]["body"]["statistics"]["bootstrap"]["zero_seat_draws"], 20000)
        self.assertEqual(out["results"]["body"]["audits"]["purchases"], 0)

    def test_diagnostics_cannot_change_primary(self):
        data = self.data
        c = deepcopy(data.costs)
        c["body"]["blocks"][0]["diagnostic"]["prices"][0] *= 3
        c["sha256"] = digest(c["body"])
        changed = q.evidence.validate(data.chain, data.outcomes, c)
        redone = q.calculate(changed)
        self.assertEqual(redone["results"], self.result["results"])
        self.assertNotEqual(redone["timing"]["sha256"], self.result["timing"]["sha256"])

    def test_compute_install_verify_and_detect_stale_sources(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            install(root, self.data)
            args = dict(root=root, schedule=self.data.schedule)
            with self.assertRaisesRegex(ValueError, "quick"):
                q.run(**args, create=True, quick=True)
            with self.assertRaisesRegex(ValueError, "missing"):
                q.run(**args, quick=True)
            seen = []
            current = q.run(**args, create=True, progress=seen.append)
            self.assertEqual(current, self.result)
            self.assertEqual([v["seen"] for v in seen if v["phase"] == "regroup"],
                             list(range(64, 513, 64)))
            receipt = root/"config"/"quota-results.json"
            previous = receipt.stat().st_mtime_ns
            self.assertEqual(q.run(**args, quick=True), self.result)
            self.assertEqual(receipt.stat().st_mtime_ns, previous)
            target = root/"config"/"quota-timing.json"
            bad = deepcopy(self.result["timing"])
            bad["body"]["costs"] = digest("other time")
            bad["sha256"] = digest(bad["body"])
            write(target, bad)
            with self.assertRaisesRegex(ValueError, "stale analysis"):
                q.run(**args)
            with self.assertRaisesRegex(ValueError, "different"):
                q.run(**args, create=True)
            self.assertEqual(target.read_text(encoding="utf-8"), canonical(bad)+"\n")

    def test_quick_rows_still_require_conservation_and_digest(self):
        draws = deepcopy(self.result["results"]["body"]["redraws"])
        draws["ticket"]["rows"][0][3] = 9999
        with self.assertRaisesRegex(ValueError, "redraw row"):
            q.redraws(self.data.blocks, replay=draws)
        draws = deepcopy(self.result["results"]["body"]["redraws"])
        draws["regroup"]["sha256"] = digest("summary tampering")
        with self.assertRaisesRegex(ValueError, "summary"):
            q.redraws(self.data.blocks, replay=draws)

    def test_cross_check_inconsistent_summary_and_conditional_support(self):
        current = self.result["results"]["body"]
        costs = self.result["timing"]["body"]["accounting"]
        bad = deepcopy(current["ties"])
        bad["2"]["rules"]["quota_p"]["observed"] += 1
        with self.assertRaisesRegex(ValueError, "conflicting"):
            q.reconcile(current["statistics"], current["mechanism"], bad, current["audits"],
                        costs, current["redraws"])
        bad = deepcopy(current["ties"])
        bad["5"]["shared_primary"]["support"] = [1, 1]
        with self.assertRaisesRegex(ValueError, "conditional"):
            q.reconcile(current["statistics"], current["mechanism"], bad, current["audits"],
                        costs, current["redraws"])


if __name__ == "__main__":
    unittest.main()
