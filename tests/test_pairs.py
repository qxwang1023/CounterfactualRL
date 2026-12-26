"""Known win counts for CSV integration, both plots and downloaded comparisons."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from lab.figures import seeds
from lab.storage import canonical, write
from lab.world import ROOT
from tools.check_pairs import references, verify_download


class PairTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=ROOT, prefix=".test-pairs-")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        levels = ["short", "medium", "long"]
        study = dict(run="008", signature="fixture", views={}, config=dict(
            seeds=[1, 2, 3], maps=levels, episodes=4, budget=8, intervals=2))
        metrics = ["axis,method,raw_method,seed,map,real,sim,replay,updates"]
        curves = ["axis,method,raw_method,seed,map,budget,wins,episodes"]
        observations = []
        for axis in ("real", "total"):
            real = axis == "real"
            pair = dict(n=3, positive=int(real), negative=1 if real else 3, mean=0 if real else -.125,
                        low=-.125, high=.125 if real else -.125)
            study["views"][axis] = {m: dict(pairs={"C1-B1": pair}) for m in ["all", *levels]}
            for layout in levels:
                for seed in (1, 2, 3):
                    for method in ("B1", "C1"):
                        model = method == "C1"
                        raw = method if real or model else "B1T"
                        name = f"{axis},{method},{raw},{seed},{layout}"
                        n, extra = 8 if real or not model else 4, 8 if real else 4
                        metrics.append(f"{name},{n},{extra if model else 0},{0 if model else extra},{n+extra}")
                        mid = (4-seed if real else 1) if model else 2
                        for tick, wins in enumerate([0, mid, 2]):
                            curves.append(f"{name},{tick*4},{wins},4")
                        observations.append(dict(axis=axis, method=method, seed=seed,
                                                 map=layout, auc=(2*mid+2)/16))
        write(self.folder / "summary.json", study)
        self.curves = self.folder / "curves.csv"
        self.curves.write_text("\n".join(curves)+"\n", encoding="utf8")
        (self.folder / "metrics.csv").write_text("\n".join(metrics)+"\n", encoding="utf8")
        self.study = dict(study, observations=observations)

    def test_adjacent_wins_and_leave_one_out(self):
        result = references(self.folder)["all/C1-B1"]
        self.assertEqual([p["real"]["gap"] for p in result["points"]], [.125, 0, -.125])
        self.assertEqual(result["summary"]["real"]["tied"], 1)
        self.assertEqual(result["summary"]["real"]["leaveOneOut"], [-.0625, .0625])
        self.assertEqual(result["summary"]["total"]["leaveOneOut"], [-.125, -.125])
        self.assertEqual(result["costs"]["total"]["B1"]["raw"], "B1T")

    def test_incomplete_curve_and_invalid_counts(self):
        data = self.curves.read_text(encoding="utf8")
        for bad in ["\n".join(data.splitlines()[:-1]), data.replace(",4,2,4", ",4,5,4", 1),
                    data.replace(",4,2,4", ",8,2,4", 1), data+data.splitlines()[-1]]:
            with self.subTest(last=bad[-20:]), self.assertRaises(ValueError):
                self.curves.write_text(bad, encoding="utf8")
                references(self.folder)

    def test_download_binds_seed_order_raw_method_and_individual_maps(self):
        expected = references(self.folder)
        original = expected["all/C1-B1"]
        file = self.folder / "download.json"
        write(file, original)
        self.assertEqual(verify_download(file, expected), "all/C1-B1")
        for replace in (lambda v: v["points"].reverse(),
                        lambda v: v["costs"]["total"]["B1"].update(raw="B1"),
                        lambda v: v["points"][0]["real"]["byMap"][0].update(left=0),
                        lambda v: v["points"][0].update(seed=True),
                        lambda v: v["summary"]["real"].update(gap=.0001),
                        lambda v: v.update(extra="unexpected")):
            changed = deepcopy(original)
            replace(changed)
            write(file, changed)
            with self.assertRaises(ValueError):
                verify_download(file, expected)
        file.write_text('{"run":"008",'+canonical(original)[1:], encoding="utf8")
        with self.assertRaises(ValueError):
            verify_download(file, expected)

    def test_plot_positions_match_both_budgets_in_both_languages(self):
        for zh in (True, False):
            doc = ET.fromstring(seeds(self.study, zh))
            groups = doc.findall(".//{*}g[@data-seed]")
            self.assertEqual([g.get("data-seed") for g in groups], ["1", "2", "3"])
            for group, gap in zip(groups, [.125, 0, -.125], strict=True):
                line = group.find("{*}line")
                self.assertAlmostEqual(float(line.get("y1")), 220-gap*220/.3, places=2)
                self.assertAlmostEqual(float(line.get("y2")), 220+.125*220/.3, places=2)
                self.assertEqual(group.find("{*}circle").get("cy"), line.get("y1"))
        self.study["observations"].pop()
        with self.assertRaises(ValueError):
            seeds(self.study, True)
