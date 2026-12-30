"""Decision and reveal boundaries. Every numerical example is artificial."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re
import shutil
import subprocess
import unittest

from lab import quota_sheet as sheet, quota_view as view
from lab.storage import canonical, digest, read
from tests.quota_examples import fixture
from tests.test_publication import OfflineMarkup
from tools.quota_blind import lottery
from tools.screen_rank import DENOMINATORS


def simulated_documents(schedule, docs, data, before):
    """Only enough signed fields to exercise page assembly, never a research report."""
    reports = {"paid": deepcopy(docs["paid"])}
    totals = deepcopy(before["totals"])
    cohort = {k: totals[k] for k in ("eligible", "positions", "flagged")}
    cohort.update(blocks=len(schedule.numbers), seeds=len(schedule.training), targets=0)
    audits = dict(unique=0, split_actions=0, purchases=0)
    identity = dict(experiment=before["experiment"], registration=before["registration"])

    def put(key, **fields):
        body = dict(schema="quota-"+key+"/1", **fields)
        reports[key] = dict(body=body, sha256=digest(body))
        return reports[key]["sha256"]

    outcomes = []
    for i, n in enumerate(schedule.numbers):
        delta, splits = [], []
        for slot, row in enumerate(data[n]["visible"][0]["rows"]):
            d = DENOMINATORS[slot % 9//3]
            mm, rm = row["points"][0]
            split = (n+slot) % 4 == 1
            online = d//20 if split else mm-rm
            if online:
                delta.append([slot, online])
            if split:
                splits.append([slot, 1])
                audits["split_actions"] += 1
                cohort["targets"] += int(100*abs(mm-rm) < d)
        outcomes.append(dict(number=n, difference=delta, splits=splits))
        receipt = reports["paid"]["body"]["blocks"][i]
        audits["purchases"] += receipt["purchases"]
        audits["unique"] += len(receipt["observations"])
    opened = put("outcomes", **identity, previous=reports["paid"]["sha256"], blocks=outcomes)
    price = put("costs", **identity, previous=opened, blocks=[{"number": n} for n in schedule.numbers])
    cases = dict.fromkeys(view.CASES)
    panels = {r: {"seats": count} for r, count in totals["budgets"].items()}
    value = put("results", **identity, outcomes=opened, statistics=dict(cohort=cohort, panels=panels),
                audits=audits, mechanism=dict(cases=cases), ties={}, redraws={})
    time = put("timing", costs=price, results=value, accounting={})
    put("extremes", results=value, cells=["MM", "MR", "RM", "RR"], cases=cases, seeds=[])
    put("diagnostics", results=value)
    put("opportunities", results=value, timing=time)
    return reports


class DisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sizes = (0, 1, 9, 10, 19, 20, 21, 39, 40, 49, 50, 59, 60, 61, 71, 72)
        s, docs, data = fixture(cls.sizes)
        cls.schedule = s
        cls.packet = sheet.assemble(docs["seats"], docs["queues"], sheet.model(sheet.ROOT), offset=s.offset)
        cls.signed = sheet.declaration(cls.packet)
        cls.docs = simulated_documents(s, docs, data, cls.packet)
        cls.boards = read(sheet.ROOT/"config/maps.json")

    def assemble(self, docs=None):
        return view.assemble(self.packet, self.signed, self.docs if docs is None else docs,
                             self.boards, offset=self.schedule.offset)

    def test_checksums_sanitization_and_static_controls(self):
        parts = self.assemble()
        parts["after"]["challenge"] = "</script><b>injected</b>&@@INPUT@@"
        html = view.page(parts)
        dom = OfflineMarkup()
        dom.feed(html)
        dom.close()
        self.assertEqual(dom.scripts, 3)
        self.assertEqual(len(dom.ids), len(set(dom.ids)))
        self.assertLessEqual(set(dom.targets), set(dom.ids))
        self.assertEqual(dom.policy.get("connect-src"), ["'none'"])
        self.assertEqual(dom.policy.get("default-src"), ["'none'"])
        self.assertNotIn("<b>injected</b>", html)
        self.assertIn("hidden", dom.elements["overview"][1])
        self.assertIn("hidden", dom.elements["decisions"][1])
        self.assertIn("hidden", dom.elements["findings"][1])
        self.assertIn("hidden", dom.elements["changes"][1])
        for key, tag in (("before", "input"), ("after", "outcome")):
            packet = re.search(r'<script id="quota-'+tag+r'" type="application/json">([^<]*)</script>', html)[1]
            self.assertEqual(json.loads(packet), parts[key])
            self.assertFalse(set("<>&").intersection(packet))
            self.assertIn(f'data-{tag}-sha="{sha256(packet.encode()).hexdigest()}"', html)
        self.assertEqual(parts["after"]["packet"], self.signed["body"]["packet"])
        self.assertEqual(dom.elements["previous"][1]["href"], "screen.html")
        self.assertEqual(dom.elements["home"][1]["href"], "index.html")

    def test_ticket_remapping_and_outcomes(self):
        parts = self.assemble()
        after = parts["after"]
        self.assertEqual(parts["before"], self.packet)
        self.assertEqual(set(after["examples"]["cards"]), set(view.CASES))
        self.assertFalse(any(after["examples"]["cards"].values()))
        for i, n in enumerate(self.schedule.numbers):
            hidden = after["blocks"][i]
            original = self.docs["outcomes"]["body"]["blocks"][i]
            by_id = dict(enumerate(lottery(n, "blind")))
            self.assertEqual({by_id[j]: int(x) for j, x in hidden["online"]}, dict(original["difference"]))
            self.assertEqual({by_id[j]: h for j, h in hidden["split"]}, dict(original["splits"]))
            paid = self.docs["paid"]["body"]["blocks"][i]["observations"]
            self.assertEqual({by_id[j] for j in hidden["audited"]}, {row[0] for row in paid})
            self.assertEqual(set(hidden), {"online", "split", "audited"})
        for text in (canonical(parts["before"]), canonical(after["blocks"])):
            self.assertIsNone(re.search(r'"(?:seed|training|filename|slot|first_action|name|path)"\s*:', text))

    def test_mismatched_commitment_or_reveal_fails_closed(self):
        other = deepcopy(self.packet)
        other["blocks"][1]["layers"] = "0"*72
        with self.assertRaisesRegex(ValueError, "commitment"):
            view.validate(other, self.signed, self.docs)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.assemble({k: v for k, v in self.docs.items() if k != "timing"})
        for key in view.DOCS:
            with self.subTest(key=key):
                altered = deepcopy(self.docs)
                altered[key]["body"]["changed"] = True
                with self.assertRaisesRegex(ValueError, "changed "+key):
                    self.assemble(altered)
        for key, field, message in (("opportunities", "timing", "detached"),
                                    ("diagnostics", "results", "detached"),
                                    ("paid", "experiment", "unlinked"),
                                    ("costs", "previous", "unlinked")):
            with self.subTest(key=key):
                altered = deepcopy(self.docs)
                altered[key]["body"][field] = digest("detached")
                altered[key]["sha256"] = digest(altered[key]["body"])
                with self.assertRaisesRegex(ValueError, message):
                    self.assemble(altered)
        parts = self.assemble()
        parts["before"] = other
        with self.assertRaisesRegex(ValueError, "pre-audit bytes"):
            view.page(parts)

    def test_paid_vs_census_and_tallies(self):
        def records():
            return {k: deepcopy(v["body"]) for k, v in self.docs.items()}
        source = records()
        source["paid"]["blocks"][-1]["observations"][0][2] += 1
        with self.assertRaisesRegex(ValueError, "actual R"):
            view.observations(self.packet, source, self.schedule.offset)
        source = records()
        source["outcomes"]["blocks"][-1]["splits"][0][1] = 129
        with self.assertRaisesRegex(ValueError, "online table"):
            view.observations(self.packet, source, self.schedule.offset)
        source = records()
        source["results"]["statistics"]["cohort"]["targets"] += 1
        with self.assertRaisesRegex(ValueError, "reveal totals"):
            view.observations(self.packet, source, self.schedule.offset)
        source = records()
        source["extremes"]["cases"]["quota"] = {"missed": 7}
        with self.assertRaisesRegex(ValueError, "missing case"):
            view.examples(source, [], [], self.schedule.offset)

    @unittest.skipUnless(shutil.which("node"), "Node is used by release verification")
    def test_all_stages_at_integer_thresholds(self):
        command = ["node", "--single-threaded", "tests/check_quota_displays.js"]
        result = subprocess.run(command, input=canonical(self.packet), encoding="utf-8", cwd=sheet.ROOT,
                                capture_output=True, timeout=75)
        self.assertEqual(result.returncode, 0, result.stderr[:700])
        answer = json.loads(result.stdout)
        self.assertEqual(answer["blocks"], len(self.sizes))
        self.assertEqual(answer["empty"], sum(n < 20 for n in self.sizes))
        self.assertGreater(answer["fragments"], 7000)
