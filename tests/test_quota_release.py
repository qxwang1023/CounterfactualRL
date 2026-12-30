"""Quota assets share the portable distribution and its offline dependency rules."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab import quota_view, screen_view
from lab.storage import canonical, digest
from tests.test_publication import OfflineMarkup
from tools import check_release, verify


def skeleton():
    before = {"blocks": [{"scene": 1}]}
    return quota_view.page({"before": before, "after": {"packet": digest(before)}})


class QuotaReleaseTests(unittest.TestCase):
    def test_named_links_and_packet_bodies(self):
        html = skeleton()
        check_release.check_quota_navigation(html)
        for before, after in (('href="screen.html"', 'href="../screen.html"'),
                              ('href="screen.html"', 'href="screen.html" target="_blank"'),
                              ('id="returnHome"', 'id="other"'),
                              ('id="changes" hidden', 'id="changes"'),
                              ('id="number"', 'id="percent"'), ('"scene":1', '"scene":2'),
                              ('"packet":', '"wrong":'), ("connect-src 'none'", "connect-src 'self'")):
            self.assertIn(before, html)
            with self.subTest(change=after), self.assertRaises(ValueError):
                check_release.check_quota_navigation(html.replace(before, after))
        self.assertIn(sha256(canonical({"blocks": [{"scene": 1}]}).encode()).hexdigest(), html)

    def test_index_adds_exactly_one_quota_link(self):
        def valid(body):
            parsed = OfflineMarkup()
            parsed.feed(body)
            parsed.close()
            return check_release.local_navigation(parsed, "index")
        earlier = '<a id="writeLink" href="write.html">Four cells</a>'+screen_view.entry_link()
        new = earlier+quota_view.entry_link()
        self.assertTrue(valid(new))
        self.assertTrue(valid(earlier))
        self.assertFalse(valid(new+quota_view.entry_link()))
        self.assertFalse(valid(new.replace("quota.html", "screen.html")))
        self.assertFalse(valid(new.replace('id="quotaStudy"', 'id="other"')))

    def test_every_asset_is_generated_before_publication(self):
        with TemporaryDirectory() as temp:
            target = Path(temp)
            with (patch.object(quota_view, "payload", return_value={}),
                  patch.object(quota_view, "materials", side_effect=ValueError("time table"))):
                with self.assertRaisesRegex(ValueError, "time table"):
                    quota_view.build(target=target)
                self.assertEqual(list(target.iterdir()), [])
            files = {key: "bytes "+key for key in ("quota.html", "quota.svg", "quota.en.svg",
                                                    "quota-cost.svg", "quota-cost.en.svg")}
            with (patch.object(quota_view, "payload", return_value={}),
                  patch.object(quota_view, "materials", return_value=files)):
                page = quota_view.build(target=target)
                self.assertEqual(page, target/"quota.html")
                self.assertEqual({p.name: p.read_text(encoding="utf-8") for p in target.iterdir()}, files)

    def test_standard_and_full_keep_the_frozen_primary(self):
        for full in (True, False):
            with patch.object(verify, "OFFLINE_PAGES", ("quota.html",)), patch.object(verify, "run") as run:
                verify.check_quota(full)
            commands = [call.args for call in run.call_args_list]
            arithmetic = ("python", "-I", "-S", "tools/check_quota_math.py")
            self.assertIn(arithmetic if full else (*arithmetic, "--quick"), commands)
            self.assertIn(("python", "-I", "-S", "tools/check_quota_supplements.py"), commands)
            self.assertEqual(("python", "tools/quota_extremes.py") in commands, full)
            for call in commands:
                self.assertNotIn("--raw", call)
                self.assertNotIn("--create", call)
                self.assertNotIn("node", call)
