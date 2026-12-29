from unittest import TestCase

from lab.storage import digest
from tools.check_screen_continuity import check_attempts


class RestartTests(TestCase):
    def setUp(self):
        self.keys = [digest(i) for i in range(12)]
        prefix = ["0"*64]
        for x in self.keys:
            prefix.append(digest([prefix[-1], x]))
        self.history = [dict(finished=n, new=n-old, prefix=prefix[n],
                             start=f"2026-01-02T05:{2*i:02d}:00+08:00",
                             end=f"2026-01-02T05:{2*i+1:02d}:00+08:00", seconds=60.,
                             status="complete" if n == len(self.keys) else "time limit")
                        for i, (old, n) in enumerate(((0, 2), (2, 9), (9, 12)))]

    def test_resume_once_per_missing_pair(self):
        self.assertEqual(check_attempts(self.history, self.keys), {0, 2})
        self.assertEqual(check_attempts([dict(self.history[-1], new=12)], self.keys), set())

    def test_rejects_double_charge_partial_reorder_and_missing_finish(self):
        for bad in ("duplicate", "prefix", "missing", "wrong time", "wrong reason", "overlap"):
            rows = [dict(r) for r in self.history]
            if bad == "duplicate":
                rows[-1]["new"] += 1
            elif bad == "prefix":
                rows[1]["prefix"] = rows[0]["prefix"]
            elif bad == "missing":
                rows.pop()
            elif bad == "wrong time":
                rows[-1]["seconds"] = 64
            elif bad == "wrong reason":
                rows[0]["status"] = "complete"
            else:
                rows[1].update(start=rows[0]["start"], end=rows[0]["end"])
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_attempts(rows, self.keys)
