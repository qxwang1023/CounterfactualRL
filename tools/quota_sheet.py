"""Reconstruct the initial 024 browser view without loading any paid or census outcome."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_sheet as sheet
from lab.storage import canonical
from lab.world import ROOT
from tools import quota_ready as ready, quota_seal as seal
from tools.quota_store import commit, fingerprint
from tools.write_reference import require
from tools.write_runtime import batch

LATER = ("paid", "outcomes", "costs", "results", "timing", "extremes", "diagnostics", "opportunities")
AFTER_RANK = ("audit", "census", "flat", "original", "screen", "price")


def check_order(root, runs):
    paths = [root / sheet.COMMITMENT, *(root / "config" / ("quota-"+k+".json") for k in LATER)]
    paths.extend(root / "runs" / runs[k] for k in AFTER_RANK)
    require(not any(p.exists() or p.is_symlink() for p in paths), "reader lock must precede purchases")


def node_verify(packet):
    """Start a single JS process on only the canonical anonymous packet, via stdin."""
    env = dict(os.environ, UV_THREADPOOL_SIZE="1")
    proc = subprocess.run(["node", "--single-threaded", "tests/check_quota_queue.js", "--stdin",
                           str(len(packet["blocks"]))], input=canonical(packet).encode("utf-8"),
                          stdout=subprocess.PIPE, cwd=ROOT, env=env, timeout=100, check=True)
    report = json.loads(proc.stdout)
    body = sheet.declaration(packet)["body"]
    expected = {k: body[k] for k in ("packet", "blocks", "totals", "complete_orders", "prefixes")}
    require(canonical(report) == canonical(dict(expected, menus=3195)), "browser queue reconstruction")
    return report


def reconstruct(root, schedule, history, guard):
    gates = seal.Chain(schedule).load(root/"config", "queues", guard)
    return sheet.assemble(gates.seals["seats"], gates.seals["queues"], history,
                          offset=schedule.offset, guard=guard)


def run(*, create=False, node=False):
    with batch(ROOT) as guard:
        plan, design, registration, experiment = ready.registered(train=create)
        schedule = seal.Schedule.cohort(registration, experiment, design["chosen"])
        paths = [ROOT/"config"/seal.filename(k) for k in ("seats", "queues")]
        paths.extend(ROOT/p for p in (ready.READY, "config/quota-development.json"))
        stamp = {file: fingerprint(file) for file in paths}
        if create:
            check_order(ROOT, plan["runs"])
        packet = reconstruct(ROOT, schedule, sheet.model(ROOT), guard)
        guard(probe=True)
        if create or node:
            node_verify(packet)
        doc = sheet.declaration(packet)
        require(all(fingerprint(p) == v for p, v in stamp.items()), "changed sheet input")
        if create:
            check_order(ROOT, plan["runs"])
        guard(probe=True)
        commit(ROOT/sheet.COMMITMENT, doc, create=create)
        return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true",
                     help="issue the commitment once, after queuing and before audits (requires Node)")
    cli.add_argument("--node", action="store_true", help="also recompute the browser decisions")
    print(canonical(run(**vars(cli.parse_args()))))
