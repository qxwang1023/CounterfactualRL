"""Exercise the live isolation hook and the wire format at the actual ranking boundary."""
from __future__ import annotations

from copy import deepcopy
import json
import subprocess
import sys
from unittest import TestCase

from lab.storage import canonical
from tools.screen_dispatch import WORKER, prepare, public_row, run_worker
from tools.screen_rank import decide

# Use only the worker's own source for the attempted read. This verifies the
# Python I/O guard in its real position, including execution under -I and -S.
READ_CHECK = """
import runpy
m = runpy.run_path("screen_rank.py")["main"]
def probe(*args):
    with open("screen_rank.py", "rb") as handle:
        handle.read(1)
    raise AssertionError("file was read")
m.__globals__["decide"] = probe
m()
"""


def example():
    rows = [public_row(i, i-40, [[h, 3, 7, 6, i % 3] for h in (1, 2, 128)], 128)
            for i in range(72)]
    return prepare(8675309, rows, 128)[1]


class WireChecks(TestCase):
    def rejected(self, wire, cause, *, reader=False):
        args = ["-c", READ_CHECK] if reader else [WORKER.name]
        result = subprocess.run([sys.executable, "-B", "-I", "-S", "-X", "utf8", *args],
                                cwd=WORKER.parent, input=wire, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")
        self.assertIn(cause, result.stderr.decode("utf-8", "replace").splitlines()[-1])

    def test_file_access_during_decision_fails(self):
        self.rejected(canonical(example()).encode("ascii"),
                      "PermissionError: ranker only accepts the input pipe", reader=True)

    def test_repeated_keys_even_if_accepted_value_comes_last(self):
        wire = canonical(example()).encode("ascii")
        for key, value in ((b'"horizon":', b'512'), (b'"choices":', b'[]'), (b'"gap":', b'1')):
            self.assertIn(key, wire)
            with self.subTest(column=key):
                self.rejected(wire.replace(key, key+value+b","+key, 1), "duplicate JSON field")

    def test_boundary_inclusive_horizon_and_no_extra_per_step_fields(self):
        packet = example()
        result, _ = run_worker(packet)
        self.assertEqual(result, decide(packet))
        for lag in (0, 129):
            changed = deepcopy(packet)
            changed["rows"][5]["choices"][-1][0] = lag
            self.rejected(json.dumps(changed).encode("ascii"), "observation boundary")
        packet["rows"][0]["choices"][0].append(1)
        self.rejected(json.dumps(packet).encode("ascii"), "decision columns")
