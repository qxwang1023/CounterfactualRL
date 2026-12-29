"""Compare every exact Python decision with the offline JavaScript queue. Reads no outcomes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.screen_wire import pack
from lab.storage import canonical, digest
from tools import screen_rank as rank
from tools import screen_seal as archive
from tools.screen_dispatch import prepare, public_row
from tools.screen_protocol import registered
from tools.write_reference import require
from tools.write_runtime import batch


def challenge():
    """Arbitrary anonymous rows only. No training identifiers or fitted outcomes."""
    for h in rank.HORIZONS:
        for reverse in (False, True):
            for count in (0, 1, 9, 10, 71, 72):
                rows = []
                for i in range(72):
                    unit = rank.DENOMINATORS[i % 9//3]//100
                    gap = (-1)**i*(unit-int(i < count)) if count != 72 else 0
                    width = 2+i % 3
                    left = 1+i % ((1 << width)-1)
                    right = 1+left % ((1 << width)-1)
                    events = [[t, width, left, right, (i+t) % width] for t in (1, h//2, h)]
                    rows.append(public_row(i, gap, events if i % 6 else [], h))
                blind, data = prepare(1_000_000+count, rows, h, reverse=reverse)
                yield dict(visible=pack(rows, blind, data["lotteries"], h, reverse=reverse),
                           digest=digest(rank.decide(data)))


def samples(entries, guard):
    for n, entry in entries.items():
        guard()
        for tag in entry["queues"]:
            d, rows = archive.recover(n, entry, tag)
            h = 128 if tag == "reverse" else int(tag)
            yield dict(visible=pack(rows, d["permutation"], d["lotteries"], h, reverse=tag == "reverse"),
                       digest=digest(d["decision"]))


def compare(items, guard):
    executable = shutil.which("node")
    require(executable is not None, "Node.js required for independent browser arithmetic")
    packet = canonical(items).encode("ascii")
    guard()
    args = [executable, "--v8-pool-size=1", "--max-old-space-size=192",
            "tests/check_screen_queue.js", "--wire"]
    call = subprocess.run(args, input=packet, cwd=ROOT, stdout=subprocess.PIPE, check=True, timeout=90,
                          env={**os.environ, "UV_THREADPOOL_SIZE": "1"})
    expected = dict(settings=len(items), rules=10*len(items), budgets=90*len(items))
    require(json.loads(call.stdout) == expected, "incomplete browser comparison")
    return expected


def verify(*, fixtures=False):
    with batch() as guard:
        checks = compare(list(challenge()), guard)
    if fixtures:
        return dict(synthetic=checks)
    with batch():
        _, d, signature = registered()
        entries, stamp = archive.published(d["chosen"], signature)
    total = dict(settings=0, rules=0, budgets=0)
    for start in range(0, len(entries), 64):
        with batch() as guard:
            subset = dict(enumerate(entries[start:start+64], start))
            measured = compare(list(samples(subset, guard)), guard)
            for key, value in measured.items():
                total[key] += value
    require(total["settings"] == 832, "incomplete public browser sample")
    return dict(synthetic=checks, sealed=total, sha256=stamp)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fixtures", action="store_true", help="synthetic test, usable before collection")
    print(canonical(verify(fixtures=cli.parse_args().fixtures)))
