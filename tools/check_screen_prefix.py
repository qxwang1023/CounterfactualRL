"""Reconstruct queue inputs using only an M stream cut at each decision time."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import astuple
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from tools import screen_prefix as prefix
from tools import screen_seal as seal
from tools.screen_capture import valid_hash
from tools.screen_dispatch import queue
from tools.screen_prefix import check
from tools.screen_protocol import registered, trained
from tools.write_runtime import batch

RESULT = "config/screen-prefix.json"
FILES = ("tools/check_screen_prefix.py", "tools/screen_prefix.py")
PRIMARY = 128
LAGS = (16, 64, PRIMARY, 256, 512)
PIVOTS = (1500, 3000, 4500)
BOARDS = ("short", "medium", "long")
FIELDS = {"block", "frames", "settings", "positions", "endpoints", "full_updates",
          "shadow_updates", "maximum_rows", "dense_states", "changed_policy", "reevaluated",
          "changed_suffixes", "resets", "current_sources", "last_ring_sources", "longest_source_age"}


def registration(train=False):
    p, d, sig = registered(train=train)
    sample = d["chosen"]
    entries, commitment = seal.published(sample, sig)
    files = {k: sha256((ROOT/k).read_bytes()).hexdigest() for k in FILES}
    meta = dict(schema="causal-prefix/1", registration=sig, seal=commitment, files=files)
    return meta, sample, entries, p["runs"]


def stream_block(seeds, extended, guard):
    windows = LAGS if extended else (PRIMARY,)
    frames = {h: [] for h in windows}
    for seed in seeds:
        for name in BOARDS:
            current = prefix.stream(prefix.graph(name), seed, PIVOTS, windows, guard)
            for clock in PIVOTS:
                for h in windows:
                    item = next(current)
                    check((item.clock, item.horizon) == (clock, h), "frame order")
                    frames[h].append(item)
            check(next(current, None) is None, "extra M record")
    return frames


def inputs(frames):
    check(len(frames) == 72, "incomplete prefix block")
    return [dict(map=i % 9//3, step=x.clock, gap=x.points[0]-x.points[1],
                 choices=[list(row) for row in x.menus]) for i, x in enumerate(frames)]


def counts(frames):
    """Only counts of work on the 128-step window. These are not wall times."""
    rows = frames[PRIMARY]
    return dict(positions=len(rows), endpoints=sum(map(len, frames.values())),
                full_updates=len(rows)*(2*PRIMARY+1), shadow_updates=sum(x.revisions for x in rows),
                maximum_rows=max(x.max_rows for x in rows), dense_states=sum(x.live_states for x in rows),
                changed_policy=sum(x.changed_policy for x in rows), reevaluated=sum(x.visited for x in rows),
                changed_suffixes=sum(x.changed_value for x in rows),
                resets=sum(x.resets for x in rows), current_sources=sum(x.source_age == 0 for x in rows),
                last_ring_sources=sum(x.source_age == 2047 for x in rows),
                longest_source_age=max(x.source_age for x in rows))


def cross_check(frames, entry):
    """Read only signed gaps and unequal menus before comparing queue checksums."""
    extended = "secondary" in entry
    check(tuple(frames) == (LAGS if extended else (PRIMARY,)), "windows")
    check(inputs(frames[PRIMARY]) == seal.restore(entry["inputs"], PRIMARY), "different M prefix")
    if extended:
        for h in LAGS:
            check(inputs(frames[h]) == seal.restore(entry["secondary"], h, extended=True),
                  "different diagnostic prefix")


def raw_check(number, seeds, frames, entry, runs, signature):
    """Optionally compare the two individual numerators and reset counts with local receipts."""
    from tools import screen_batch as receipts
    from tools.screen_capture import validate_capture

    def verify(phase, extra):
        job = receipts.job(phase, number, seeds)
        path = receipts.path_for(ROOT/"runs"/runs[phase], job)
        parents = {"visible": entry["receipts"]["visible"]} if extra else {}
        binding = receipts.bindings(job, signature, parents, None)
        data, key, _ = receipts.restore(read(path), binding)
        check(key == entry["receipts"][phase], "foreign M receipt")
        validate_capture(data, extended=extra)
        for i, row in enumerate(data["rows"]):
            h = data["horizons"][-1]
            values = [list(frames[t][i].points) for t in data["horizons"]]
            check(values == row["points"] and frames[h][i].resets == row["resets"]
                  and [list(x) for x in frames[h][i].menus] == row["choices"], "endpoint or reset")
    verify("visible", False)
    if "secondary" in entry:
        verify("secondary_visible", True)


def run(number, data, guard, *, local=False):
    meta, sample, entries, runs = data
    check(type(number) is int and number in range(len(entries)), "unknown training block")
    seeds = trained(sample, number)
    # Stop the factual generator before consulting any queue or local receipt.
    frames = stream_block(seeds, number in sample["secondary_blocks"], guard)
    entry = entries[number]
    cross_check(frames, entry)
    for tag, expected in entry["queues"].items():
        guard()
        reverse = tag == "reverse"
        observed = inputs(frames[PRIMARY if reverse else int(tag)])
        decision, _ = queue(number, observed, PRIMARY if reverse else int(tag), reverse=reverse)
        check(digest(decision) == expected, "queue, lottery, rank, tie or budget changed")
    if local:
        raw_check(number, seeds, frames, entry, runs, meta["registration"])
    proof = digest([[astuple(x) for x in rows] for rows in frames.values()])
    return dict(block=number, frames=proof, settings=len(entry["queues"]), **counts(frames))


def total(records, sample):
    check(len(records)*8 == len(sample["training"]), "partial coverage")
    acc = Counter()
    for i, row in enumerate(records):
        extra = i in sample["secondary_blocks"]
        check(type(row) is dict and set(row) == FIELDS and type(row["block"]) is int
              and row["block"] == i and valid_hash(row["frames"])
              and row["settings"] == (6 if extra else 1)
              and row["positions"] == 72 and row["endpoints"] == (360 if extra else 72)
              and row["full_updates"] == 72*257 and 72 <= row["shadow_updates"] <= row["full_updates"]
              and 0 <= row["changed_policy"] <= row["reevaluated"] <= row["dense_states"]
              and 0 <= row["changed_suffixes"] <= row["reevaluated"]
              and 0 <= row["longest_source_age"] < 2048 and 0 <= row["maximum_rows"] <= 257
              and row["resets"] <= 72*128 and row["last_ring_sources"]+row["current_sources"] <= 72,
              "invalid prefix receipt")
        for k, v in row.items():
            if k in ("block", "frames"):
                continue
            check(type(v) is int and v >= 0, "count type")
            if k in ("longest_source_age", "maximum_rows"):
                acc[k] = max(acc[k], v)
            else:
                acc[k] += v
    return dict(acc)


def packet(data, records):
    meta, sample, _, _ = data
    body = dict(**meta, blocks=records, totals=total(records, sample))
    return dict(body=body, sha256=digest(body))


def published(data):
    saved = read(ROOT/RESULT)
    check(canonical(saved) == canonical(packet(data, saved["body"]["blocks"])), "prefix ledger")
    return saved["body"]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    targets = cli.add_mutually_exclusive_group()
    targets.add_argument("--block", type=int, help="cold reconstruction of one zero-based block")
    targets.add_argument("--all", action="store_true", help="cold reconstruction of the complete study")
    cli.add_argument("--local", action="store_true", help="also compare individual MM and RM with local records")
    args = cli.parse_args()
    replay = args.all or args.block is not None
    if args.local and not replay:
        cli.error("--local requires --block or --all")
    with batch():
        data = registration(train=replay)
        saved = published(data)
    if replay:
        for n in range(len(saved["blocks"])) if args.all else [args.block]:
            with batch() as guard:
                result = run(n, data, guard, local=args.local)
                check(result == saved["blocks"][n], "irreproducible prefix block")
                print(canonical(result), flush=True)
    else:
        print(canonical(dict(seal=saved["seal"], counts=saved["totals"])))


if __name__ == "__main__":
    main()
