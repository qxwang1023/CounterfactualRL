"""Exercise the reader at integer and exact-value boundaries without using any measured outcomes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab import quota_sheet as sheet
from lab.storage import canonical
from tests.quota_examples import fixture
from tools.write_runtime import batch


def run():
    with batch() as guard:
        sizes = tuple(range(73))
        schedule, docs, _ = fixture(sizes)
        packet = sheet.assemble(docs["seats"], docs["queues"], sheet.model(ROOT),
                                offset=schedule.offset, guard=guard)
        guard(probe=True)
        output = subprocess.run(["node", "--single-threaded", "tests/check_quota_displays.js"],
                                cwd=ROOT, input=canonical(packet).encode("utf-8"),
                                stdout=subprocess.PIPE, timeout=90, check=True,
                                env=dict(os.environ, UV_THREADPOOL_SIZE="1"))
        guard(probe=True)
        summary = json.loads(output.stdout)
        if (summary["blocks"] != len(sizes) or summary["empty"] != sum(n < 20 for n in sizes)
                or summary["fragments"] < 30000):
            raise ValueError("Incomplete checks of audit reader capacities.")
        return summary


if __name__ == "__main__":
    print(canonical(run()))
