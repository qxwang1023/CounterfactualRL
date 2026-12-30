"""Exercise the reader at integer and exact-value boundaries without using any measured outcomes."""
from __future__ import annotations

import json
from math import inf, nextafter
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab import quota_plot as plot, quota_sheet as sheet
from lab.storage import canonical, digest
from tests.quota_examples import fixture
from tools.write_runtime import batch


def javascript(data, *args):
    return subprocess.run(["node", "--single-threaded", "tests/check_quota_displays.js", *args],
                          cwd=ROOT, input=canonical(data).encode("utf-8"),
                          stdout=subprocess.PIPE, timeout=90, check=True,
                          env=dict(os.environ, UV_THREADPOOL_SIZE="1")).stdout


def notation():
    """Check each tie and the two adjacent floats, plus all nets at 3,840 audit seats."""
    values = [(v, d) for d in range(4) for j in range(-500, 501)
              for x in [(2*j+1)/2**(d+1)] for v in (nextafter(x, -inf), x, nextafter(x, inf))]
    values.extend((100*i/3840, 2) for i in range(-3840, 3841))
    values.extend((i/1e9, 3) for i in (-1, 0, 1, 501000, 50000, 31999000))
    labels = [[plot.number(v, signed=sign, places=d) for sign in (False, True)] for v, d in values]
    if javascript(values, "--numbers").decode("ascii").strip() != digest(labels):
        raise ValueError("Static and interactive notation differ.")
    return len(values)


def run():
    with batch() as guard:
        sizes = tuple(range(73))
        schedule, docs, _ = fixture(sizes)
        packet = sheet.assemble(docs["seats"], docs["queues"], sheet.model(ROOT),
                                offset=schedule.offset, guard=guard)
        guard(probe=True)
        output = javascript(packet)
        guard(probe=True)
        summary = json.loads(output)
        if (summary["blocks"] != len(sizes) or summary["empty"] != sum(n < 20 for n in sizes)
                or summary["fragments"] < 30000):
            raise ValueError("Incomplete checks of audit reader capacities.")
        summary["notation"] = notation()
        return summary


if __name__ == "__main__":
    print(canonical(run()))
