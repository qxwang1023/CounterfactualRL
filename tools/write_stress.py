"""Exploratory paired future census. No new training seeds or changes to the primary table."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time
from tools.write_reference import Discrete, ORDER, fingerprint, replay, require, trajectory
from tools.check_write_reference import AUDIT, audit_record, identity, read_original
from lab.runner import remaining
from lab.storage import canonical, read, write
from lab.write_grid import job_for
from lab.write_records import hashes, locked_plan, record_path

FOLDER = ROOT/"runs/016"
SOURCES = ("docs/write-stress.md", "tools/write_reference.py", "tools/write_coupling.py",
           "tools/write_stress.py", "tools/check_write_reference.py", "config/maps.json")
SIZE = 8
HORIZONS = ([16, 128, 512], [128])


def block_id(seed, name, first):
    return f"{seed}-{name}-{first:03d}"


def make_block(grid, p, seed, name, horizons, first, guard, *, overlap=None):
    """Compute the same trial for both couplings. Keep integer numerators through analysis."""
    pre, facts, anchor = trajectory(grid, seed, p["interventions"], guard)
    cases = []
    for t in p["interventions"]:
        rows = {h: [] for h in horizons}
        action = []
        hashes_of_sources = set()
        for i in range(first, first+SIZE):
            guard()
            a, b = (replay(grid, name, seed, t, pre[t], facts, horizons, guard,
                           trial=i, reverse=r, details=False) for r in (False, True))
            require(a["source"] == b["source"], "intervention changed across couplings")
            hashes_of_sources.add(fingerprint(a["source"]))
            for h in horizons:
                normal, other = a["numerator"][h], b["numerator"][h]
                require((normal["MM"], normal["RM"]) == (other["MM"], other["RM"]),
                        "factual column drift")
                rows[h].append([*[normal[k] for k in ORDER], other["MR"], other["RR"]])
            if overlap is not None:
                require(rows[128][-1][:4] == overlap[t][i], "prior repeated future changed")
            action.append([a["first"]["action"], b["first"]["action"]])
        require(len(hashes_of_sources) == 1, "paid source changed across trials")
        cases.append(dict(t=t, source=hashes_of_sources.pop(), actions=action,
                          rows={str(h): data for h, data in rows.items()}))
    return dict(seed=seed, map=name, first=first, count=SIZE, anchor=anchor, denominator=grid.denom,
                overlap=overlap is not None, events=cases)


def packed(block):
    """Six exact numerators per trial. Repeated cells compress especially well."""
    import base64
    import zlib
    width = (block["denominator"].bit_length()+7)//8
    small = {k: v for k, v in block.items() if k != "events"}
    small["events"] = []
    for event in block["events"]:
        rows = {}
        for h, values in event["rows"].items():
            binary = b"".join(n.to_bytes(width, "little") for row in values for n in row)
            rows[h] = base64.b64encode(zlib.compress(binary, 9)).decode("ascii")
        small["events"].append({**event, "rows": rows})
    return dict(integer_sha256=fingerprint(block), compact=small)


def unpack(encoded, count, denominator):
    import base64
    import zlib
    width = (denominator.bit_length()+7)//8
    size = width*6*count
    stream = zlib.decompressobj()
    raw = stream.decompress(base64.b64decode(encoded, validate=True), size+1)
    require(stream.eof and not stream.unused_data and len(raw) == size, "probability block")
    values = [int.from_bytes(raw[i:i+width], "little") for i in range(0, size, width)]
    rows = [values[j:j+6] for j in range(0, len(values), 6)]
    require(all(0 <= v <= denominator for v in values), "probability bounds")
    return rows


def decode(result):
    compact = result["compact"]
    events = []
    for e in compact["events"]:
        rows = {h: unpack(data, compact["count"], compact["denominator"])
                for h, data in e["rows"].items()}
        events.append({**e, "rows": rows})
    restored = {**compact, "events": events}
    require(fingerprint(restored) == result["integer_sha256"], "integer block checksum")
    return restored


def stamp(lock):
    return dict(source=hashes(SOURCES), parent=lock["signature"], block=SIZE, timing_only=True)


def bench():
    p, lock = locked_plan()
    spec = stamp(lock)
    with batch():
        immutable(FOLDER/"timing"/"spec.json", spec)
    for horizons in HORIZONS:
        for seed in p["timing"]:
            for name in p["maps"]:
                key = f"{max(horizons)}-{seed}-{name}"
                dest = FOLDER/"timing"/(key+".json")
                with batch() as guard:
                    if dest.exists():
                        require(read(dest)["spec"] == fingerprint(spec), "different timing build")
                        continue
                    graph = Discrete(read(ROOT/"config/maps.json")[name])
                    block = make_block(graph, p, seed, name, horizons, 1, guard)
                    compact = packed(block)
                    require(decode(compact) == block, "timing roundtrip")
                    guard(probe=True)
                    result = dict(spec=fingerprint(spec), seconds=guard.elapsed(),
                                  peak_mib=guard.peak, projected_bytes=len(canonical(compact))+1024)
                    immutable(dest, result)
                print(key, canonical(result), flush=True)


def select(available):
    p, lock = locked_plan()
    spec = stamp(lock)
    require(not (FOLDER/"manifest.json").exists(), "already selected")
    require(0 < available <= p["limits"]["added_bytes"], "invalid storage estimate")
    with batch() as guard:
        require(read(FOLDER/"timing"/"spec.json") == spec, "timing specification mismatch")
        bounds = dict(seconds=int(.75*remaining(ROOT, 600)), bytes=int(.75*available))
        for horizons in HORIZONS:
            worst = {"seconds": 0., "bytes": 0}
            for seed in p["timing"]:
                receipts = [read(FOLDER/"timing"/f"{max(horizons)}-{seed}-{name}.json")
                            for name in p["maps"]]
                require(all(c["spec"] == fingerprint(spec) and 0 < c["seconds"] < 150
                            and 0 < c["peak_mib"] < 850 for c in receipts), "timing integrity")
                worst["seconds"] = max(worst["seconds"], sum(c["seconds"] for c in receipts))
                worst["bytes"] = max(worst["bytes"], sum(c["projected_bytes"] for c in receipts))
            seeds = lock["design"]["selection"]["seeds"]
            for n in (128, 64, 32, 16):
                units = len(seeds)*n//SIZE
                cost = dict(seconds=worst["seconds"]*units+600, bytes=worst["bytes"]*units+8_000_000)
                if all(cost[k] <= bounds[k] for k in bounds):
                    guard()
                    body = dict(schema="paid-write-stress/1", exploratory=True,
                                frozen=utc_offset_time(), timing=spec, limits=bounds, forecast=cost,
                                horizons=horizons, repeats=n, training=seeds,
                                fields=["MM", "MR", "RM", "RR", "MR_reverse", "RR_reverse"],
                                units="base64(zlib(unsigned little-endian numerators)) ordered by trial then field; width=ceil(denominator.bit_length()/8)")
                    immutable(FOLDER/"manifest.json", dict(design=body, signature=fingerprint(body)))
                    print(canonical(body))
                    return
        raise ValueError("insufficient timing margin for the minimum grid")


def load():
    p, lock = locked_plan()
    meta = read(FOLDER/"manifest.json")
    d = meta["design"]
    require(fingerprint(d) == meta["signature"] and d["timing"] == stamp(lock)
            and d["training"] == lock["design"]["selection"]["seeds"], "stress configuration")
    return p, lock, d, meta["signature"]


def existing_future(seed, name, first, lock):
    job = job_for("future", seed, name, first=first, count=SIZE)
    data = audit_record(record_path(AUDIT, job), job, fingerprint(identity(lock)))["result"]
    require(data["original"] == read_original(job, lock)["science"], "future reference source")
    return {e["t"]: {i: y for i, *y in e["rows"]} for e in data["exact"]}


def read_block(path, signature, seed, name, first):
    data = read(path)
    block = data["result"]["compact"]
    require((seed, name, first, SIZE) == (block["seed"], block["map"], block["first"], block["count"]),
            "stress identity")
    require(data["signature"] == signature and
            data["checksum"] == fingerprint([signature, data["result"], data["runtime"]]),
            "stress checksum")
    return data


def schedule(p, design):
    for seed in design["training"]:
        for name in p["maps"]:
            for first in range(1, design["repeats"]+1, SIZE):
                yield seed, name, first


def collect(*, fresh_seed=None, limit=None, progress=None):
    p, lock, design, signature = load()
    sel = lock["design"]["selection"]
    layouts = read(ROOT/"config/maps.json")
    known = sel["seeds"][::p["secondary"]["replicate_stride"]]
    scheduled = [job for job in schedule(p, design) if fresh_seed is None or job[0] == fresh_seed]
    require(scheduled, "empty stress run")
    grids = {}
    done = new = 0
    for seed, name, first in scheduled:
        check_stop()
        if limit and new >= limit:
            break
        tag = block_id(seed, name, first)
        path = FOLDER/"cells"/(tag+".json")
        with batch() as guard:
            if not path.exists() or fresh_seed is not None:
                start = utc_offset_time()
                if name not in grids:
                    grids[name] = Discrete(layouts[name])
                old = existing_future(seed, name, first, lock) if seed in known else None
                block = make_block(grids[name], p, seed, name, design["horizons"], first, guard,
                                   overlap=old)
                main = read_original(job_for("main", seed, name), lock)["result"]
                require(block["anchor"] == main["anchor"], "wrong stress prefix")
                for e, m in zip(block["events"], main["events"], strict=True):
                    require(e["source"] == fingerprint(m["source"]), "changed initial state")
                result = packed(block)
                require(decode(result) == block, "stress roundtrip")
                guard(probe=True)
                runtime = dict(started=start, seconds=guard.elapsed(), peak_mib=guard.peak)
                if not path.exists():
                    write(path, dict(signature=signature, result=result, runtime=runtime,
                                     checksum=fingerprint([signature, result, runtime])))
                saved = read_block(path, signature, seed, name, first)
                require(saved["result"] == result, "stress changed")
                new += 1
            else:
                saved = read_block(path, signature, seed, name, first)
            done += 1
        if progress:
            progress(tag, done, len(scheduled), saved)
        if done <= 2 or done % 24 == 0 or done == len(scheduled):
            print(f"{done}/{len(scheduled)} checked, {new} computed, {tag}, "
                  f"{guard.elapsed():.2f}s, peak {guard.peak} MiB", flush=True)
    check_stop()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    actions = args.add_subparsers(dest="action", required=True)
    actions.add_parser("bench")
    freeze = actions.add_parser("select")
    freeze.add_argument("--available-bytes", required=True, type=int)
    run = actions.add_parser("collect")
    run.add_argument("--fresh-seed", type=int)
    run.add_argument("--limit", type=int)
    options = args.parse_args()
    check_stop()
    if options.action == "bench":
        bench()
    elif options.action == "select":
        select(options.available_bytes)
    else:
        collect(fresh_seed=options.fresh_seed, limit=options.limit)
    check_stop()
