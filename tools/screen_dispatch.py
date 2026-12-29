"""Prepare anonymous packets and collect decisions from a fresh isolated process."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter

from lab.storage import canonical, digest
from tools import screen_rank as rank

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "tools/screen_rank.py"
MAPS = ("short", "medium", "long")
STREAM = "audit-lottery-023-v1"


def shuffled(number, tag):
    """Independent of all training, intervention, development and bootstrap streams."""
    if type(number) is not int or number < 0 or tag not in ("blind", *rank.LOTTERIES):
        raise ValueError("invalid audit lottery")
    key = sha256(f"{STREAM}|{number}|{tag}".encode("ascii")).digest()
    order = list(range(rank.POSITIONS))
    Random(int.from_bytes(key, "big")).shuffle(order)
    return order


def public_row(position, gap, choices, horizon):
    """A new dictionary. No seed, context object, result record or arbitrary extra fields."""
    layout, clock = divmod(position % 9, 3)
    row = dict(map=layout, step=rank.CLOCKS[clock], gap=gap, choices=choices)
    rank.validate_row(row, horizon)
    return row


def prepare(number, rows, horizon, *, reverse=False):
    if len(rows) != rank.POSITIONS:
        raise ValueError("incomplete block")
    for i, row in enumerate(rows):
        rank.validate_row(row, horizon)
        if rank.stratum(row) != i % 9:
            raise ValueError("reordered block")
    permutation = shuffled(number, "blind")
    packet = dict(horizon=horizon, reverse=reverse, rows=[rows[i] for i in permutation],
                  lotteries={tag: shuffled(number, tag) for tag in rank.LOTTERIES})
    rank.validate(packet)
    return permutation, packet


def run_worker(packet, *, worker=WORKER, limit=30):
    """No experiment paths or flags in argv. The worker cannot open other files."""
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "LANG", "LC_ALL"}}
    start = perf_counter()
    call = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", str(worker)],
                          cwd=worker.parent, env=env, input=canonical(packet).encode("ascii"),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=limit)
    elapsed = perf_counter() - start
    if call.returncode:
        detail = call.stderr.decode("utf-8", "replace").splitlines()[-1:]
        raise ValueError(f"isolated ranker rejected packet: {detail}")
    out = json.loads(call.stdout)
    if call.stdout.rstrip() != canonical(out).encode("ascii"):
        raise ValueError("noncanonical worker output")
    costs = json.loads(call.stderr)
    if set(costs) != {"support_ns", "probability_ns", "weighted_order_ns", "flagged_order_ns"} or not all(
            type(t) is int and t >= 0 for t in costs.values()):
        raise ValueError("invalid timing record")
    costs["worker_seconds"] = elapsed
    return out, costs


def queue(number, rows, horizon, *, reverse=False):
    permutation, packet = prepare(number, rows, horizon, reverse=reverse)
    out, cost = run_worker(packet)
    # Store the key and all lotteries before outcomes are generated. Only this
    # controller can match a returned index to the external experiment order.
    return dict(packet=digest(packet), permutation=permutation, lotteries=packet["lotteries"],
                decision=out), cost


def ordered_ids(result, rule="weighted", rate=10):
    return [result["permutation"][i]
            for i in result["decision"]["selected"][rule][str(rate)]]
