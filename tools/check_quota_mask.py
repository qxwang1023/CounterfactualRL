"""Recheck 024 decisions after erasing identifiers and irrelevant features.

Run after the anonymous sheet is committed, even before R exists. Workers
see no expected hash, block label, model metadata, or outcome. Recompute
both gates in reverse block order. Compare hashes only in the parent.
"""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_sheet as sheet
from lab.screen_wire import ALPHABET
from lab.storage import canonical, digest
from lab.world import ROOT
from tools.write_runtime import batch

WORKER = ROOT/"tools/quota_mask_worker.py"
GROUP = 64


def check(ok, message):
    if not ok:
        raise ValueError("masked queues: "+message)


def active(menu):
    """Test containment of two greedy action intervals by integer comparisons."""
    _, width, m, r, action = menu
    left = [i for i in range(width) if m & 1 << i]
    right = [i for i in range(width) if r & 1 << i]
    if action not in left:
        return False
    if action not in right:
        return True
    a, b = left.index(action), right.index(action)
    n, d = len(left), len(right)
    return a*d < b*n or (a+1)*d > (b+1)*n


def reduced(block):
    """Only the pool, scene and a flag survive in the first row set.

    Exact ranking later uses each retained menu's original lag. Where the
    realized M action implies no disagreement, a menu contributes factor 1.
    """
    cheap, exact = [], []
    gaps, changes = dict(block["gaps"]), dict(block["changes"])
    counts = Counter()
    for i, symbol in enumerate(block["layers"]):
        layout, j = divmod(int(symbol), 3)
        step = (1500, 3000, 4500)[j]
        boundary = 600**((16, 20, 25)[layout])//100
        original = int(gaps.get(i, 0))
        eligible = abs(original) < boundary
        magnitude = boundary-int(eligible)
        replacement = magnitude if original <= 0 else -magnitude
        check(replacement != original and (abs(replacement) < boundary) == eligible, "changed eligibility")
        events = changes.get(i, [])
        keep = [menu[:] for menu in events if active(menu)] if eligible else []
        # One synthetic action carries the Boolean answer. A shared exploratory
        # choice of the second action cannot split if M only prefers the first.
        stub = [[1, 2, 1, 2, 0 if keep else 1]]
        cheap.append(dict(map=layout, step=step, gap=replacement, choices=stub))
        exact.append(dict(map=layout, step=step, gap=replacement, choices=keep))
        counts.update(changed_gaps=1, eligible=int(eligible), flagged=int(bool(keep)),
                      menus=len(events), retained=len(keep))
    check(len(cheap) == 72, "incomplete scene panel")
    return cheap, exact, counts


def send(stage, cases, timeout=60):
    """Use a fixed child command line, a clean environment and an anonymous pipe."""
    check(stage in ("assign", "rank") and 0 < len(cases) <= GROUP, "worker request")
    env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE"}}
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[key] = "1"
    args = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(WORKER), stage]
    raw = canonical(cases).encode("ascii")
    result = subprocess.run(args, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            cwd=ROOT, env=env, timeout=timeout, check=False)
    check(result.returncode == 0 and not result.stderr, "rejected "+stage+" replay")
    response = json.loads(result.stdout)
    check(len(response) == len(cases), "missing "+stage+" reply")
    return response


def group(blocks, guard):
    rows, pending, counts = [], [], Counter()
    for b in blocks:
        guard()
        cheap, exact, detail = reduced(b)
        pending.append(dict(stage="assign", rows=cheap, scenes=list(map(int, b["scenes"]))))
        rows.append(exact)
        counts.update(detail)
    allocations = send("assign", pending)
    guard()
    ranking = []
    for b, exact, value in zip(blocks, rows, allocations, strict=True):
        check(digest(value) == b["assignment"], "different allocation")
        ranking.append(dict(stage="rank", allocation=value, rows=exact,
                            within=[ALPHABET.index(x) for x in b["within"]],
                            random=[ALPHABET.index(x) for x in b["random"]]))
    decisions = send("rank", ranking)
    guard()
    check(decisions == [b["decision"] for b in blocks], "different scores, orders or selections")
    counts.update(blocks=len(blocks), complete_orders=13*len(blocks), prefixes=39*len(blocks))
    return counts


def verify(packet, guard=lambda: None):
    blocks = packet["blocks"][::-1]
    counts = Counter()
    for i in range(0, len(blocks), GROUP):
        counts.update(group(blocks[i:i+GROUP], guard))
    check(len(blocks) == counts["blocks"] > 0 and counts["changed_gaps"] == packet["totals"]["positions"]
          and all(counts[k] == packet["totals"][k] for k in ("eligible", "flagged")), "coverage")
    return dict(counts)


def run():
    with batch(ROOT) as guard:
        packet = sheet.sheet(ROOT, guard=guard)
        receipt = sheet.confirm(packet)
        summary = verify(packet, guard)
        return dict(summary, commitment=receipt["sha256"])


if __name__ == "__main__":
    print(canonical(run()))
