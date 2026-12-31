"""Audit every available M receipt in run 044, without opening a later stage.

Run between collection jobs. This independently checks a contiguous initial
sequence against the registered schedule. It cannot seal seats or estimate yield.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

if __package__:
    from . import check_quota_raw as raw
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_raw as raw

f = raw.f
check = f.check


def vector(value, size):
    return type(value) is list and len(value) == size


def capture(data):
    """Check only the M window. Do not score menus or construct a candidate set."""
    check(type(data) is dict and set(data) == {"anchors", "rows", "horizons"}
          and vector(data["horizons"], 1) and type(data["horizons"][0]) is int
          and data["horizons"][0] == 128, "M window")
    check(vector(data["anchors"], 24) and all(f.queues.is_digest(v) for v in data["anchors"])
          and vector(data["rows"], 72), "M coverage")
    for i, row in enumerate(data["rows"]):
        check(type(row) is dict and set(row) == {"points", "choices", "proof", "resets"}
              and type(row["resets"]) is int and 0 <= row["resets"] <= 128
              and f.queues.is_digest(row["proof"]), "M row")
        points = row["points"]
        check(vector(points, 1) and vector(points[0], 2)
              and all(type(x) is int and 0 <= x <= f.denominator(i) for x in points[0]),
              "M endpoints")
        check(type(row["choices"]) is list, "M menus")
        last = 0
        for menu in row["choices"]:
            check(vector(menu, 5) and all(type(x) is int for x in menu), "M menu fields")
            step, width, a, b, chosen = menu
            check(last < step <= 128 and 2 <= width <= 4 and 0 <= chosen < width
                  and 0 < a < (1 << width) and 0 < b < (1 << width) and a != b, "M menu")
            last = step


def inventory(root, roster, jobs):
    guard = f.Watch("M inventory")
    folder = root/"runs"/"044"
    cells = folder/"cells"
    check(folder.resolve() == folder and cells.resolve() == cells and cells.is_dir()
          and {p.name for p in folder.iterdir()} == {"manifest.json", "cells"}, "M directory")
    manifest = folder/"manifest.json"
    f.same(f.canonical_file(manifest), dict(schema="quota-run/1", registration=roster.registration,
           experiment=roster.experiment, phase="visible", gate=None, order=f.key(jobs),
           count=len(jobs)), "M manifest")
    names = {p.name for p in cells.iterdir()}
    check(0 < len(names) <= len(jobs) and names == {raw.name(t) for t in jobs[:len(names)]},
          "expected all files from the first M block through the last, without gaps")
    stamps = []
    for path in [manifest, *(cells/raw.name(t) for t in jobs[:len(names)])]:
        guard()
        info = path.stat()
        check(path.is_file() and path.resolve() == path and info.st_nlink == 1
              and 0 < info.st_size <= raw.LIMIT, "M file")
        stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    check(sum(r[2] for r in stamps) <= roster.raw_limit, "M byte limit")
    guard()
    return stamps


def receipt(path, expected):
    doc = f.canonical_file(path)
    check(type(doc) is dict and set(doc) == {"body", "sha256"}, "M envelope")
    body = doc["body"]
    check(type(body) is dict and set(body) == {"binding", "payload", "runtime", "science"}
          and f.key(body) == doc["sha256"], "M checksum")
    f.same(body["binding"], expected, "M assignment to block")
    raw.runtime(body["runtime"])
    data = raw.decode(body["payload"])
    capture(data)
    check(body["science"] == f.key([expected, data]), "M scientific commitment")
    return body["science"]


def verify(root, roster, *, expect=None):
    """Return only coverage and the ordered commitment used by collect visible."""
    jobs = [roster.task(n, "visible") for n in roster.numbers]
    before = inventory(root, roster, jobs)
    count = len(before)-1
    signatures = []
    for i, task in enumerate(jobs[:count]):
        if i % 16 == 0:
            guard = f.Watch("M receipts")
        guard()
        expected = roster.binding(task["number"], "visible", 0, None, {})
        path = root/"runs"/"044"/"cells"/raw.name(task)
        signatures.append(receipt(path, expected))
        guard()
    check(before == inventory(root, roster, jobs), "M collection changed during the check")
    scientific = f.key(signatures)
    check(expect is None or expect == scientific, "M collection digest mismatch")
    return dict(schema="quota-visible-coverage/1", registration=roster.registration,
                experiment=roster.experiment, phase="visible", blocks=count, total_blocks=len(jobs),
                missing_blocks=len(jobs)-count, seeds=count*8, total_seeds=len(roster.training),
                positions=count*72, scientific=scientific)


def location(scratch):
    if scratch is None:
        return f.ROOT
    base = f.ROOT/".local"
    root = (f.ROOT/scratch).absolute()
    check(root != base and root.is_relative_to(base) and root.is_dir()
          and root.resolve() == root, "use a local replay directory under .local")
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, help="independent replay directory under .local")
    parser.add_argument("--expect", help="match the scientific digest for this exact coverage")
    args = parser.parse_args()
    try:
        guard = f.Watch("M registration")
        root = location(args.scratch)
        roster = f.registered()
        guard()
        summary = verify(root, roster, expect=args.expect)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"M coverage unavailable: {exc}\n")
    print(f.reg.encode(summary).decode("utf-8"))


if __name__ == "__main__":
    main()
