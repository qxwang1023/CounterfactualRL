"""Run, resume, or independently reproduce the post-reveal one-pair examples."""
from __future__ import annotations

from argparse import ArgumentParser
from math import fsum
from pathlib import Path
from shutil import disk_usage
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read, write
from tools import check_screen_witness as check
from tools import screen_batch, screen_evidence, screen_witness
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time


def task(ids, key, part):
    return dict(schema="one-pair-part/1", inputs=ids, case=key, part=part)


def filename(job):
    block, slot = map(int, job["case"].split("/"))
    return f"{block:03d}-{slot:02d}-{job['part']}.json"


def compute(job, trace, guard):
    start, at = perf_counter(), utc_offset_time()
    data = screen_witness.experiment(trace, job["part"], guard)
    check.inspect_piece(trace, data, job["part"])
    active = perf_counter()-start
    guard(probe=True)
    runtime = dict(start=at, end=utc_offset_time(), seconds=guard.elapsed(), peak_mib=guard.peak,
                   components=dict(experiment=active))
    return screen_batch.receipt(job, data, runtime)


def run(*, verify=False, export=False, limit=None, progress=None):
    require(limit is None or type(limit) is int and limit>0 and not (export or verify), "collect limit")
    verify = verify or export
    folder = ROOT/"runs"/"042"
    with batch():
        ids, roster = check.setup(train=not verify)
        schedule = [task(ids, key, part) for key in sorted(roster) for part in screen_witness.PARTS]
        manifest = dict(schema="single-pair-study/1", inputs=ids, schedule=digest(schedule))
        head = folder/"manifest.json"
        cells = folder/"cells"
        require(all(p.resolve() == p for p in (folder, cells, head)), "unexpected witness path")
        if not verify:
            require(head.exists() or not folder.exists() or not any(folder.iterdir()), "unregistered witness data")
            immutable(head, manifest)
        require(digest(read(head)) == digest(manifest), "witness manifest")
        expected = {cells/filename(job) for job in schedule}
        require(set(folder.iterdir()) <= {head, cells} and
                (not cells.exists() or set(cells.iterdir()) <= expected), "unknown witness files")
        previous = sum(f.stat().st_size for n in range(30,42)
                       for f in (ROOT/"runs"/f"{n:03d}").rglob("*") if f.is_file())
        used = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
        left = min(2_000_000, 58_000_000-previous)-used
        require(left >= 0, "witness allowance")
    groups = {key: [] for key in roster}
    measurements = []
    added = 0
    for job in schedule:
        check_stop()
        if limit is not None and added >= limit:
            break
        key = job["case"]
        trace = roster[key]["trace"]
        with batch() as guard:
            record = cells/filename(job)
            require(record.resolve() == record, "nonlocal witness record")
            fresh = not record.exists()
            if fresh:
                require(not verify and disk_usage(folder).free >= 250_000_000, "missing part or disk reserve")
                doc = compute(job, trace, guard)
                size = len((canonical(doc)+"\n").encode("utf-8"))
                require(size <= left and not record.exists(), "witness storage reserve or changed cell")
                guard()
                write(record, doc)
                require(record.stat().st_size == size, "wrong receipt length")
                left -= size
                used += size
                added += 1
            row, proof, runtime = screen_batch.restore(screen_evidence.packet(record), job)
            check.inspect_piece(trace, row, job["part"])
            require(len(groups[key]) == job["part"], "witness order")
            groups[key].append(row)
            measurements.append(runtime)
        if progress:
            progress(dict(task=job, runtime=runtime, fresh=fresh, bytes=record.stat().st_size, scientific=proof,
                          seen=len(measurements), new=added, expected=len(schedule), raw_left=left,
                          elapsed=guard.elapsed(), peak_mib=guard.peak))
    complete = len(measurements) == len(schedule)
    output = dict(complete=complete, units=len(measurements), added=added, cases=len(groups))
    if verify:
        with batch():
            require(complete, "missing single-pair checks")
            items = {k: dict(parts=v, summary=check.case(roster[k]["trace"], v)) for k, v in groups.items()}
            n = sum(a["summary"]["representatives"]+1 for a in items.values())
            costs = dict(batches=len(measurements), reference_R=n, original_R=n, steps_per_R=128,
                         seconds=fsum(v["seconds"] for v in measurements),
                         longest=max(v["seconds"] for v in measurements),
                         peak_mib=max(v["peak_mib"] for v in measurements), raw_bytes=used)
            doc = screen_evidence.envelope(dict(schema=check.FORMAT, inputs=ids, cases=items, costs=costs))
            path = ROOT/check.FILE
            require(path.resolve() == path, "changed witness destination")
            if export and not path.exists():
                write(path,doc)
            require(screen_evidence.packet(path)["sha256"] == doc["sha256"], "witness results changed")
            output["summary"] = doc["sha256"]
        check.verify()
    return output


def replay(key, part):
    with batch() as guard:
        _, roster = check.setup(train=True)
        require(key in roster and part in screen_witness.PARTS, "unknown case or lag group")
        result = screen_witness.experiment(roster[key]["trace"], part, guard)
        check.inspect_piece(roster[key]["trace"], result, part)
        saved = screen_evidence.packet(ROOT/check.FILE)["body"]["cases"][key]["parts"][part]
        require(digest(result) == digest(saved), "different witness from cold replay")
        return dict(case=key, part=part, sha256=digest(result), steps=len(result["rows"]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    for command in ("collect","export","verify"):
        actions.add_argument("--"+command, action="store_true")
    actions.add_argument("--replay", metavar="BLOCK/SLOT")
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.part and not args.replay:
        parser.error("--part requires --replay")
    if args.limit is not None and not args.collect:
        parser.error("--limit requires --collect")
    check_stop()
    if args.replay:
        summary = replay(args.replay,args.part)
    else:
        summary = run(verify=args.verify, export=args.export, limit=args.limit)
    print(canonical(summary))
