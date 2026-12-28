"""Reproduce the new paid-write cohort in small single-writer batches."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter

for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read, write
from lab.write_grid import job_for
from lab.write_records import verify_result
from tools.replication_design import LOCK, label, loaded, schedule, task
from tools.replication_engine import METHODS, decode_path, generate
from tools.write_reference import require
from tools.write_runtime import Halt, batch, check_stop, immutable, utc_offset_time
from tools.write_stress import decode


def folder(root, spec, kind):
    directory = root / "runs" / spec["numbers"][kind]
    if directory.resolve() != directory:
        raise ValueError("Non-local result directory")
    return directory


def target(root, spec, job):
    path = folder(root, spec, job["kind"]) / "cells" / (label(job) + ".json")
    require(path.resolve() == path, "non-local cell")
    return path


def manifest(spec, selected, kind, signature):
    work = list(schedule(spec, selected, kind))
    return dict(schema="replication-batch/1", number=spec["numbers"][kind], kind=kind,
                signature=signature, design=LOCK, count=len(work), order=digest(work))


def inspect_grid(root, spec, selected, kind, signature, *, complete):
    directory = folder(root, spec, kind)
    expected = {label(j) + ".json" for j in schedule(spec, selected, kind)}
    seen = {f.name for f in (directory / "cells").glob("*.json")}
    if directory.exists():
        require(read(directory / "manifest.json") == manifest(spec, selected, kind, signature),
                "foreign result directory")
    require(not seen - expected, "unexpected result files")
    if complete:
        require(seen == expected, f"{kind} missing {len(expected - seen)} scheduled cells")
    return dict(files=len(seen), expected=len(expected), missing=len(expected - seen))


def validate(data, job, p, guard):
    kind = job["kind"]
    if kind == "main":
        verify_result(job_for("main", job["seed"], job["map"]), data, p)
        return
    positions = p["interventions"]
    horizons = p["horizons"]
    if kind == "future":
        decoded = decode(data)
        require(all(decoded[k] == job[k] for k in ("seed", "map", "first"))
                and decoded["count"] == 8, "future trial block")
        require([e["t"] for e in decoded["events"]] == positions, "future positions")
        for e in decoded["events"]:
            require(set(e["rows"]) == {str(p["primary"])} and len(e["actions"]) == 8,
                    "future coverage")
        return
    if kind == "anchor":
        require([e["t"] for e in data["events"]] == positions, "anchor coverage")
        for e in data["events"]:
            require(set(e["same"]) == {"M", "R"} and all(len(x) == 64 for x in e["same"].values()),
                    "missing equal-write controls")
            require([r["h"] for r in e["points"]] == horizons, "anchor horizons")
            require(all(0 <= r[k] <= 1 for r in e["points"] for k in ("MM", "MR", "RM", "RR")),
                    "anchor probability")
        return
    limit = read(ROOT / "config/maps.json")[job["map"]]["limit"]
    denom = 600**limit
    require(data["denominator"] == denom, "integer scale")
    if kind == "reference":
        require(0 <= data["max_error"] <= p["tolerance"], "reference tolerance")
        require([e["t"] for e in data["exact"]] == positions, "reference positions")
        for e in data["exact"]:
            require([row[0] for row in e["rows"]] == horizons, "reference grid")
            for row in e["rows"]:
                require(len(row) == 5 and all(type(n) is int and 0 <= n <= denom for n in row[1:]),
                        "reference probabilities")
        return
    require(kind == "dense" and [e["t"] for e in data["paths"]] == positions,
            "dense coverage")
    for e in data["paths"]:
        guard()
        length = horizons[-1] + 1
        rows = decode_path(e["whole"], denom, length)
        require(digest(rows) == e["sha256"], "dense integer identity")
        checks = 2 * length - 1 if job.get("exhaustive") else len(horizons)
        require(e["forward_cells"] == 4 * checks, "dense forward coverage")


def read_cell(root, spec, p, job, signature, guard):
    guard()
    saved = read(target(root, spec, job))
    require(saved["signature"] == signature and canonical(saved["task"]) == canonical(job),
            "wrong study or position")
    require(digest([signature, job, saved["data"]]) == saved["science"], "cell content changed")
    cost = saved["runtime"]
    require(digest([saved["science"], cost]) == saved["checksum"], "runtime record changed")
    require(0 < cost["seconds"] < 165 and 0 <= cost["peak_mib"] < 850, "cell limits")
    validate(saved["data"], job, p, guard)
    return saved


def related(root, spec, p, job, signature, guard, kind):
    other = task(kind, job["map"], job["seed"], spec)
    return read_cell(root, spec, p, other, signature, guard)["data"]


def link(data, root, spec, p, job, signature, guard):
    """Refuse to combine valid records that belong to different paid interventions."""
    kind = job["kind"]
    if kind == "main":
        return
    original = related(root, spec, p, job, signature, guard, "main")
    if kind == "reference":
        require(data["original"] == digest(original), "mismatched primary result")
        for expected, event in zip(data["exact"], original["events"], strict=True):
            for row, point in zip(expected["rows"], event["points"], strict=True):
                for count, key in zip(row[1:], ("MM", "MR", "RM", "RR"), strict=True):
                    require(abs(count/data["denominator"] - point[key]) <= p["tolerance"],
                            "probability mismatch")
    elif kind == "dense":
        reference = related(root, spec, p, job, signature, guard, "reference")
        require(data["reference"] == digest(reference) and reference["original"] == digest(original),
                "dense source")
        for event, path in zip(reference["exact"], data["paths"], strict=True):
            series = decode_path(path["whole"], data["denominator"])
            require(all(row[1:] == series[row[0]] for row in event["rows"]), "dense grid alignment")
    elif kind == "anchor":
        require(data["source"] == digest(original), "anchor source")
        for a, b in zip(data["events"], original["events"], strict=True):
            require(a["source"] == digest(b["source"]) and a["points"][0] == b["points"][0],
                    "anchor ticket")
    elif kind == "future":
        block = decode(data)
        require(block["anchor"] == original["anchor"], "future anchor")
        for a, b in zip(block["events"], original["events"], strict=True):
            require(a["source"] == digest(b["source"]), "future ticket")


def disk_bytes(root, spec):
    return sum(f.stat().st_size for k in METHODS
               for f in folder(root, spec, k).rglob("*.json"))


def compute(root, spec, p, job, signature, guard, used, *, worker=generate):
    """Validate before committing. A corrupt or foreign record is never replaced."""
    path = target(root, spec, job)
    if path.exists():
        saved = read_cell(root, spec, p, job, signature, guard)
        link(saved["data"], root, spec, p, job, signature, guard)
        return saved, 0
    if shutil.disk_usage(root).free < spec["resources"]["minimum_free_bytes"]:
        raise Halt("disk reserve")
    started = utc_offset_time()

    def load_primary():
        return related(root, spec, p, job, signature, guard, "main")

    data = worker(job, p, guard, load_primary)
    validate(data, job, p, guard)
    link(data, root, spec, p, job, signature, guard)
    guard(probe=True)
    science = digest([signature, job, data])
    cost = dict(started=started, seconds=guard.elapsed(), peak_mib=guard.peak)
    receipt = dict(task=job, signature=signature, data=data, science=science,
                   runtime=cost, checksum=digest([science, cost]))
    size = len(canonical(receipt).encode("utf-8")) + 1
    if used + size > spec["resources"]["raw_bytes"]:
        raise Halt("raw record allowance")
    guard()
    require(not path.exists(), "uncommitted cell path changed")
    write(path, receipt)
    require(path.stat().st_size == size, "short write")
    saved = read_cell(root, spec, p, job, signature, guard)
    return saved, size


def process(kind, *, root=ROOT, verify=False, seed=None, limit=None, progress=None,
            worker=generate, inputs=None):
    check_stop(root)
    spec, p, selected, signature = loaded(train=not verify) if inputs is None else inputs
    if limit is not None:
        require(limit > 0 and not verify, "only collection supports a positive limit")
    todo = [job for job in schedule(spec, selected, kind) if seed is None or job["seed"] == seed]
    require(todo, "training seed outside the fixed schedule")
    directory = folder(root, spec, kind)
    started = perf_counter()
    added = reused = peak = 0
    receipts = []
    with batch(root) as guard:
        if not verify and not directory.exists():
            immutable(directory / "manifest.json", manifest(spec, selected, kind, signature))
        inspect_grid(root, spec, selected, kind, signature, complete=verify and seed is None)
        used = disk_bytes(root, spec) if not verify else 0
    for position, job in enumerate(todo, 1):
        if limit is not None and added >= limit:
            break
        check_stop(root)
        if progress:
            progress("begin", job, position-1, len(todo), None)
        with batch(root) as guard:
            if verify:
                record = read_cell(root, spec, p, job, signature, guard)
                link(record["data"], root, spec, p, job, signature, guard)
                size = 0
            else:
                record, size = compute(root, spec, p, job, signature, guard, used, worker=worker)
            guard(probe=True)
            peak = max(peak, guard.peak)
        used += size
        added += int(size > 0)
        reused += int(not size)
        receipts.append(record["science"])
        if progress:
            progress("new" if size else "checked", job, position, len(todo), record)
        check_stop(root)
    return dict(kind=kind, selected=len(todo), new=added, checked=reused,
                accounted=len(receipts), science=digest(receipts),
                elapsed=perf_counter()-started, peak_mib=peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("status", "collect", "verify"))
    parser.add_argument("kind", nargs="?", choices=METHODS)
    parser.add_argument("--seed", type=int, help="one complete training seed within the schedule")
    parser.add_argument("--limit", type=int, help="at most this many new map units per invocation")
    args = parser.parse_args()
    if args.operation == "status" and (args.kind or args.seed is not None or args.limit is not None):
        parser.error("status takes no options")
    if args.operation != "status" and not args.kind:
        parser.error("specify the task type")
    print(f"Python {sys.version.split()[0]} | local records | one CPU thread", flush=True)
    try:
        check_stop()
        if args.operation == "status":
            spec, _, selected, signature = loaded()
            for kind in METHODS:
                print(kind, inspect_grid(ROOT, spec, selected, kind, signature, complete=False))
        else:
            def report(status, job, i, total, _):
                if status == "new" or i == total or status == "checked" and i % 100 == 0:
                    print(f"{i}/{total} {label(job)} {status}", flush=True)
            result = process(args.kind, seed=args.seed, limit=args.limit,
                             verify=args.operation == "verify", progress=report)
            print(canonical(result))
    except (ValueError, ArithmeticError, RuntimeError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
