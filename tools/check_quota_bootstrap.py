"""Cross-check the offline 024 bootstrap against Python on synthetic blocks only."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_stats
from lab.storage import canonical
from lab.world import ROOT
from tools.write_runtime import batch


def examples(full=False):
    blank, none = [0, 0, 0, 0, 0, 0], [3, 0, 0, 0, 0, 0]
    positive = [2, 2, 1, 1, 0, 2]
    negative = [2, 2, 2, 1, 1, 0]
    cases = [
        [blank], [none], [positive], [negative], [blank, negative],
        [positive, [1, 1, 1, 0, 1, 0], [1, 1, 1, 1, 1, 1], blank, blank, none, positive],
        [positive, negative, none, blank]*2,
        [[3, 2, 2, 0, 0, 2], [3, 2, 0, 2, 2, 0], blank]*3,
    ]
    if full:
        # Changing denominators, empty blocks, ties and both signs of the interaction.
        cases.append([[0, 1, 0, 0, 0, 0], [1, 1, 0, 1, 0, 1], positive, [3, 1, 1, 1, 0, 0],
                      none, [3, 2, 1, 1, 0, 1], [3, 2, 1, 0, 1, 0], [3, 1, 1, 0, 0, 0], none, none]*128)
    return cases


def vectors():
    values = []
    for seed in (0, 1, 60502431, 2**31, 2**32-1):
        source = Random(seed)
        words = [source.getrandbits(32) for _ in range(1901)]
        sizes = (1, 2, 3, 16, 17, 511, 512, 1023, 1024, 1025, 1280)
        indices = []
        for n in sizes:
            source = Random(seed)
            indices.append([n, [source.randrange(n) for _ in range(729)]])
        values.append(dict(seed=seed, words=words, indices=indices))
    return values


def wide_vectors():
    """Word arrays include a zero inside the key and boundaries around the MT state size."""
    for values in ([0], [0, 1], [2**32-1, 0, 103], list(range(8)), [1]*8,
                   [i ** 3 % 2**32 for i in range(623)], list(range(624))):
        source = Random(sum(word << (32*i) for i, word in enumerate(values)))
        yield dict(keys=values, words=[source.getrandbits(32) for _ in range(1901)])


def run(full=False):
    with batch(ROOT) as guard:
        panel = examples(full)
        data = dict(vectors=vectors(), wide=list(wide_vectors()),
                    cases=[dict(rows=rows, registered=quota_stats.bootstrap(rows, guard=guard)) for rows in panel])
        guard(probe=True)
        proc = subprocess.run(["node", "--single-threaded", "tests/check_quota_bootstrap.js"],
                              input=canonical(data).encode("utf8"), stdout=subprocess.PIPE, check=True,
                              timeout=70, cwd=ROOT, env=dict(os.environ, UV_THREADPOOL_SIZE="1"))
        guard(probe=True)
        summary = json.loads(proc.stdout)
        expected = [v["registered"]["resampling"] for v in data["cases"]]
        if summary["wide"] != sum(len(v["words"]) for v in data["wide"]):
            raise ValueError("incomplete stream key check")
        if summary["checked"] != expected or summary["intervals"] != len(expected)*11:
            raise ValueError("incomplete independent bootstrap check")
        return dict(words=summary["words"], wide=summary["wide"], indices=summary["indices"], cases=len(panel),
                    largest=len(panel[-1]), draws=len(panel)*20000, intervals=summary["intervals"],
                    last=expected[-1], failures_rejected=summary["rejected"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--full", action="store_true", help="also exercise a 1,280-block mixed-budget panel")
    print(canonical(run(**vars(cli.parse_args()))))
