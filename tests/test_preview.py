"""Check the GitHub preview against the selected run, including endpoints."""
import unittest
import xml.etree.ElementTree as ET

from lab.oracle import Oracle
from lab.preview import preview
from lab.replay import branch, restore
from lab.storage import read
from lab.world import ROOT


class PreviewTests(unittest.TestCase):
    def setUp(self):
        path = ROOT / "report" / "intervention.json"
        if path.is_file():
            self.example = read(path)["case"]
        else:
            from lab.publication import make_manual
            self.example = make_manual()["cases"][1]

    def test_each_preview_path_comes_from_the_correct_trace(self):
        tr = restore(self.example["trace"])
        t = self.example["t"]
        tracks = (tr, *branch(tr, t, self.example["alt"], Oracle(tr.last.board)))
        for zh in (False, True):
            root = ET.fromstring(preview(self.example, zh))
            self.assertTrue(root.findtext("{*}title"))
            self.assertTrue(root.findtext("{*}desc"))
            background = root.find("{*}rect")
            for key in ("width", "height"):
                self.assertEqual(root.get(key), background.get(key))
            self.assertNotIn("href", ET.tostring(root, encoding="unicode"))
            panels = root.findall(".//{*}g[@data-track]")
            self.assertEqual([p.get("data-track") for p in panels], ["original", "suffix", "plan"])
            for p, track in zip(panels, tracks, strict=True):
                self.assertEqual(p.get("data-outcome"), track.outcome)
                self.assertEqual(int(p.get("data-step")), len(track.actions))
                cells = [(s.pose.x, s.pose.y) for s in track.states[t-1:]]
                moves = [(a, b) for a, b in zip(cells, cells[1:]) if a != b]
                lines = p.findall(".//{*}line[@data-move]")
                self.assertEqual([l.get("data-move") for l in lines],
                                 [f"{x},{y} {u},{v}" for (x, y), (u, v) in moves])
                self.assertIn(str(len(track.actions)), "".join(p.itertext()))

    def test_step_and_key_labels_follow_input(self):
        from lab.publication import make_manual
        case = make_manual()["cases"][0]
        self.assertNotEqual(case["t"], self.example["t"])
        for item in (case, self.example):
            actual = "".join(ET.fromstring(preview(item, False)).itertext())
            self.assertIn(f"Step {item['t']}", actual)
            self.assertIn("Key " + item["trace"]["board"]["target"], actual)
