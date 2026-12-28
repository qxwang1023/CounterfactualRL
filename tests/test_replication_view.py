"""The reader is constructed from a fixed grid and validated complete-step paths."""
from __future__ import annotations

from copy import deepcopy
import unittest

from lab import replication_view as reader
from lab.replication_data import MARKS, opening
from lab.storage import digest
from tests.test_publication import OfflineMarkup
from tools.check_release import local_navigation
from tools.replication_engine import encode_path


class ReplicationReader(unittest.TestCase):
    def test_only_the_two_exact_sibling_links(self):
        for name, targets in (("replication", [("home","index.html"), ("archive","write.html")]),
                              ("index", [("writeLink","write.html"), ("replicationStudy","replication.html")]),
                              ("write", [("home","index.html"), ("replicationLink","replication.html")])):
            good = "".join(f'<a id="{k}" href="{url}">Reader</a>' for k, url in targets)
            invalid = [good.replace("<a ", "<img ", 1),
                       good.replace('href="', 'href="../', 1),
                       good.replace("href=", 'target="_blank" href='),
                       good.replace("href=", 'ping="other" href='),
                       good+'<script src="extra.js"></script>',
                       good.replace(targets[1][1], "unexpected.html")]
            for variant in [good, *invalid]:
                markup = OfflineMarkup()
                markup.feed(variant)
                markup.close()
                self.assertEqual(local_navigation(markup, name), variant == good)
                self.assertFalse(local_navigation(markup, "drift"))

    def test_real_index_panel_keeps_the_earlier_reader_link(self):
        markup = OfflineMarkup()
        markup.feed('<a id="writeLink" href="write.html">021</a>'+reader.entry_link())
        markup.close()
        self.assertTrue(local_navigation(markup, "index"))
        self.assertEqual(markup.external, ["write.html","replication.html"])

    def test_no_dependency_or_early_end_of_json_script(self):
        page = reader.page({"data": "</script><script>bad()</script>&"})
        self.assertIn(r"\u003c/script\u003e", page)
        self.assertNotIn("</script><script>bad()", page)
        markup = OfflineMarkup()
        markup.feed(page)
        markup.close()
        self.assertEqual(markup.scripts, 2)
        self.assertTrue(local_navigation(markup, "replication"))
        self.assertEqual(len(markup.ids), len(set(markup.ids)))
        self.assertLessEqual(set(markup.targets), set(markup.ids))
        self.assertTrue(all(markup.names))
        for rule in ("default-src", "connect-src", "base-uri", "form-action"):
            self.assertEqual(markup.policy[rule], ["'none'"])

    def test_transition_encoding_keeps_a_one_step_excursion(self):
        rows = [[2,2,5,5], [2,2,5,5], [2,0,5,5], [2,2,5,5]]
        pool = {}
        steps = reader.change_points(rows,10,pool)
        self.assertEqual(list(pool), [.2, 0., .5])
        self.assertEqual(steps, [[0,0],[0,0,2,1,3,0],[0,2],2])
        # Repeated time series use an earlier channel. A prefix in common does not suffice.
        repeated = reader.change_points([[0,0,0,0],[1,1,1,1]],10,pool)
        self.assertEqual(repeated, [[0,1,1,3],0,0,0])

    def test_sparse_compatibility_and_case_only_scope(self):
        p = opening()[0]
        rows = [[0]*4 for _ in range(513)]
        rows[25] = [10, 0, 0, 0]
        event = dict(y=[[0.]*4 for _ in range(4)], first=[None]*len(MARKS))
        event["first"][MARKS.index("action")] = 25
        blob = dict(whole=encode_path(rows,100), sha256=digest(rows), state=dict(split=25,rejoin=26))
        value = reader.compact(event, blob, "illustration", 100, {}, p)
        self.assertEqual(value["scope"], "illustration")
        self.assertEqual(value["bouts"], [[25,25]])
        self.assertEqual(value["peak"], 25)
        self.assertEqual(value["sparse"], 0)
        for state in (dict(split=None,rejoin=26),dict(split=25,rejoin=24)):
            with self.assertRaisesRegex(ValueError,"recovery"):
                reader.compact(event,dict(blob,state=state),"planned",100,{},p)
        wrong = deepcopy(event)
        wrong["y"][1][0] = .1
        with self.assertRaisesRegex(ValueError, "alignment"):
            reader.compact(wrong,blob,"archive",100,{},p)
        with self.assertRaisesRegex(ValueError, "integrity"):
            reader.compact(event,dict(blob,sha256="0"*64),"planned",100,{},p)
        event["first"][MARKS.index("action")] = 26
        with self.assertRaisesRegex(ValueError, "before behavior"):
            reader.compact(event,blob,"planned",100,{},p)


if __name__ == "__main__":
    unittest.main()
