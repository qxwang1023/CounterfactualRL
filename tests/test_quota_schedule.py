"""Sizing does not know hits. All gates and diagnostic subsets are explicit."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.storage import digest, read, write
from lab.world import ROOT
from tools import quota_batch as unit
from tools import quota_protocol as design
from tools.quota_pilot import tasks
from tools.write_runtime import Halt, batch


def measurements():
    result = []
    for i in range(4):
        data = {}
        for p in unit.PHASES:
            n = len(unit.parts(p))
            data[p] = dict(units=n, seconds=n*(i+1)/4, longest=(i+1)/4, bytes=1000*n,
                           peak_mib=40, meters=digest([i, p]))
        result.append(dict(index=i, phases=data))
    return result


class ScheduleTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.plan, cls.sizing = design.inputs()

    def test_all_timing_units_precede_study_identities(self):
        items = list(tasks(self.sizing))
        self.assertEqual(len(items), 68)
        self.assertEqual(len(set(map(unit.filename, items))), 68)
        self.assertEqual(set(i for job in items for i in job["seeds"]), set(range(9629901, 9629933)))
        self.assertGreaterEqual(min(job["number"] for job in items), self.sizing["largest"]//8)
        self.assertEqual([job["period"] for job in items if job["phase"] == "screen"], [0, 1, 2, 3])

    def test_independent_stream_domains(self):
        report = design.check_ids(self.plan, self.sizing)
        self.assertEqual(report["earlier"], 4736)
        self.assertEqual(report["named_training"], 297024)
        self.assertEqual(report["lotteries"], 9344)
        overlap = dict(self.sizing, first=8424095)
        with self.assertRaisesRegex(ValueError, "overlap"):
            design.check_ids(self.plan, overlap)

    def test_sizing_does_not_accept_outcomes_as_metrics(self):
        samples = measurements()
        costs = design.measured(samples)
        self.assertEqual(costs["original"]["seconds"], 8)
        self.assertEqual(costs["prefix"]["seconds"], 1)
        for change in (dict(hits=2), dict(seconds=float("inf")), dict(longest=151),
                       dict(bytes=False), dict(peak_mib=850)):
            mutated = deepcopy(samples)
            mutated[1]["phases"]["visible"].update(change)
            with self.assertRaisesRegex(ValueError, "meter"):
                design.measured(mutated)
        with self.assertRaisesRegex(ValueError, "coverage"):
            design.measured(samples[:-1])

    def test_largest_fit_complete_blocks_and_reserves(self):
        costs = design.measured(measurements())
        outcome = design.allocation(self.sizing, costs, 245_000_000, 32400)
        self.assertEqual(len(outcome["training"]), self.sizing["largest"])
        for s in design.tiers(self.sizing):
            timed, cold = design.diagnostics(s//8)
            self.assertEqual(len(timed) % 8, 0)
            self.assertTrue(set(cold) <= set(timed) <= set(range(s//8)))
            self.assertEqual(len(timed), min(128, s//64))
            self.assertEqual(len(cold), min(64, s//128))
        down = design.allocation(self.sizing, costs, 190_000_000, 32400)
        self.assertLess(len(down["training"]), len(outcome["training"]))
        self.assertEqual(len(down["training"]) % self.sizing["step"], 0)
        self.assertEqual(down["training"], outcome["training"][:len(down["training"])])
        self.assertTrue(all(t["available_raw"] < t["raw_bytes"] for t in down["tiers_checked"][:-1]))
        slow = design.allocation(self.sizing, costs, 245_000_000, 7200)
        self.assertLess(len(slow["training"]), len(outcome["training"]))
        with self.assertRaisesRegex(ValueError, "no complete"):
            design.allocation(self.sizing, costs, 1_000_000, 32400)
        with self.assertRaisesRegex(ValueError, "no complete"):
            design.allocation(self.sizing, costs, 245_000_000, 100)

    def test_phase_identifiers(self):
        seeds = list(range(8))
        tag = digest("prototype")
        self.assertEqual([unit.GATE[k] for k in unit.PHASES],
                         [None, None, None, "seats", "queues"] + ["paid"]*5)
        for phase in unit.PHASES:
            task = unit.job(phase, 0, seeds)
            parents = {p: tag for p in unit.PARENTS[phase]}
            bound = unit.binding(task, tag, parents, tag if unit.GATE[phase] else None)
            self.assertEqual(bound["task"], task)
            with self.assertRaisesRegex(ValueError, "gate"):
                unit.binding(task, tag, parents, None if unit.GATE[phase] else tag)
            with self.assertRaisesRegex(ValueError, "digests"):
                unit.binding(task, tag, dict(parents, foreign=tag), bound["gate"])
        for part in (-1, True, 8):
            with self.assertRaises(ValueError):
                unit.job("original", 3, seeds, part)
        with self.assertRaises(ValueError):
            unit.job("visible", 3, [1]*8)

    def test_readback_rejects_a_changed_clock_signature_or_task(self):
        scratch = ROOT / ".local"
        scratch.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=scratch, prefix="quota-unit-") as tmp:
            root = Path(tmp).resolve()
            seeds = list(range(8))
            task = unit.job("original", 0, seeds, part=2)
            path = unit.path_for(root, task)
            bound = unit.binding(task, digest("plan"), dict(visible=digest("v"), census=digest("c")),
                                 digest("paid"))
            output = dict(maps=3, positions=9, rebuilt=digest("toy"), max_error=0.)
            worker = lambda *_: (output, {"original": .001})
            with batch(root) as guard:
                with self.assertRaises(Halt):
                    unit.unit(path, bound, {}, guard, worker=worker, available=12)
                self.assertFalse(path.exists())
                stored = unit.unit(path, bound, {}, guard, worker=worker, available=100_000)
                self.assertTrue(stored[-1])
                prior = path.read_bytes()
                readback = unit.unit(path, bound, {}, guard, worker=None)
                self.assertEqual(stored[:3], readback[:3])
                self.assertFalse(readback[-1])
                bad = dict(bound, task=dict(task, part=3))
                with self.assertRaises(ValueError):
                    unit.unit(path, bad, {}, guard)
                self.assertEqual(prior, path.read_bytes())
                corrupt = read(path)
                corrupt["body"]["runtime"]["seconds"] += .01
                write(path, corrupt)
                with self.assertRaisesRegex(ValueError, "checksum"):
                    unit.unit(path, bound, {}, guard)


if __name__ == "__main__":
    unittest.main()
