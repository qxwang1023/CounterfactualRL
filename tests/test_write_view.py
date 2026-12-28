"""Offline comparison contracts independent of private raw research records."""
import copy
import json
from unittest.mock import patch
import unittest

from lab.storage import read
from lab import write_view as view
from tests.test_publication import OfflineMarkup
from tools.check_release import local_navigation


class PaidWriteDisplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = view.payload()
        cls.design = [read(view.ROOT/"config"/name)
                      for name in ("write-plan.json", "write-lock.json", "maps.json")]

    def test_view_is_read_only_and_does_not_load_runs(self):
        paths = []

        def read_only(path):
            paths.append(path.relative_to(view.ROOT).parts)
            return read(path)

        with patch.object(view, "read", read_only), patch.object(view, "atomic") as save:
            data = view.payload()
            html = view.page(data)
        self.assertTrue(paths and all(first == "config" for first, *_ in paths))
        save.assert_not_called()
        self.assertNotIn("@@", html)
        for token in ("fetch(", "import(", "localStorage", "WebSocket(", "new Worker(", "eval("):
            self.assertNotIn(token, html)
        markup = OfflineMarkup()
        markup.feed(html)
        markup.close()
        self.assertTrue(local_navigation(markup, "write"))
        self.assertFalse(set(markup.targets) - set(markup.ids))
        self.assertEqual(len(set(markup.ids)), len(markup.ids))
        self.assertEqual(markup.scripts, 2)
        for name in ("default-src", "connect-src", "base-uri", "form-action"):
            self.assertEqual(markup.policy[name], ["'none'"])

    def test_balance_onsets_and_row_errors_are_rejected(self):
        data = self.data
        key = data["examples"]["largest"]

        def damaged(change):
            event = copy.deepcopy(data["events"][key])
            change(event)
            with self.assertRaises(ValueError):
                view.check_display(dict(data, events={**data["events"], key: event}), *self.design)

        damaged(lambda e: e["bills"][1]["R"].update(updates=1))
        damaged(lambda e: e["first"].update(action=514))
        damaged(lambda e: e["source"]["M"].update(WAIT=9))
        damaged(lambda e: e["points"][2].update(MR=2))
        damaged(lambda e: e["points"][2].update(MM=.125))
        damaged(lambda e: e["points"][0].update(h=128))
        damaged(lambda e: e["points"][0].update(RM=.5))
        damaged(lambda e: e["bills"].pop())
        with self.assertRaises(ValueError):
            view.check_display(dict(data, events={}), *self.design)

    def test_external_references_are_still_rejected(self):
        for name, key, target in (("index", "writeLink", "write.html"), ("write", "home", "index.html")):
            good = f'<a id="{key}" href="{target}">other view</a>'
            for variant in (good, good.replace("<a ", "<img "), good+'<script src="example.js">',
                            good.replace(target, "../"+target), good.replace("href", 'ping="url" href'),
                            good.replace(target, "https://example.org/"+target)):
                markup = OfflineMarkup()
                markup.feed(variant)
                markup.close()
                self.assertEqual(local_navigation(markup, name), variant == good)
                self.assertFalse(local_navigation(markup, "manual"))

    def test_embedded_data_cannot_close_the_script(self):
        fixture = {"title": "</script><h1>&amp;</h1>"}
        html = view.page(fixture)
        embedded = html.split('id="records">', 1)[1].split("</script>", 1)[0]
        self.assertNotIn("<", embedded)
        self.assertNotIn("&", embedded)
        self.assertEqual(json.loads(embedded), fixture)

    def test_event_and_population_measures_use_different_absolute_value_order(self):
        samples = [dict(MM=x, MR=1-x, RM=x, RR=1-x) for x in (0, 1)]
        scores = [view.measure(y) for y in samples]
        self.assertEqual(sum(row["abs_E"] for row in scores)/2, 1)
        self.assertEqual(abs(sum(row["E"] for row in scores)/2), 0)

    def test_missing_joint_direction_and_wrong_single_stream_mean_fail(self):
        for field, key in (("counts","eligible_R"), ("mean","abs_EM")):
            groups = copy.deepcopy(self.data["groups"])
            groups["128"]["all"][field][key] += 1
            with self.assertRaises(ValueError):
                view.check_display(dict(self.data,groups=groups), *self.design)

    def test_cross_horizon_and_repetition_links(self):
        extra, evidence = self.data["repeats"], self.data["evidence"]
        if not evidence:
            self.skipTest("supplemental grid not yet archived")
        key = self.data["examples"]["largest"]
        for component in ("time", "planned", "conditional", "census"):
            sample = copy.deepcopy(evidence)
            if component == "time":
                sample[component]["positions"][key]["neighborhood"][1] += .1
            elif component == "planned":
                sample[component]["mean"]["abs_mean_E"] = -1
            elif component == "conditional":
                sample[component]["positions"][key]["counts"]["positive_D"] += 1
            else:
                sample[component]["128"]["reverse"]["mean"]["abs_E"] = -1
            with self.assertRaises(ValueError):
                view.check_supplements(self.data,extra,sample)
        for field in ("target","new","update_number"):
            sample = copy.deepcopy(evidence)
            sample["time"]["positions"][key]["nextWrites"][0]["updates"]["MM"][field] += 1
            with self.assertRaises(ValueError):
                view.check_supplements(self.data,extra,sample)

    def test_disjoint_draw_means_and_uncertainty_are_checked(self):
        if not self.data["evidence"]:
            self.skipTest("supplemental grid not yet archived")
        cases = self.data["evidence"]["conditional"]
        key = self.data["examples"]["largest"]
        prior = self.data["repeats"]
        for path in (("first","n"), ("added","covariance_means"), ("added","delta","se"),
                     ("all","reverse","mean"), ("all","primary","se")):
            example = copy.deepcopy(cases["positions"][key])
            node = example["paired_D"]
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] += 1
            with self.assertRaises(ValueError):
                view.check_paired_means(example, prior["positions"][key]["D"], prior["n"], cases["n"], 1e-12)


if __name__ == "__main__":
    unittest.main()
