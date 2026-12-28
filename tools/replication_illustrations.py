"""Restore earlier timelines and a few case-only paths, without enlarging the dense sample."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import (address, checked, history, identify, pack, positions,
                                  read_panel, small_event)
from lab.storage import canonical, digest, read, write
from lab.write_records import hashes
from tools.replication_design import loaded
from tools.replication_engine import numeric_grid
from tools.write_reference import ORDER, require
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time

FOLDER = ROOT / "runs/028"
PUBLIC = ROOT / "config/replication-illustrations.json"


def inputs():
    check_stop()
    _, p, selected, signature = loaded()
    summary = checked(ROOT / "config/replication-summary.json")
    fresh = read_panel("main")
    require(summary["signature"] == signature and digest(fresh) == summary["panels"]["main"],
            "grid or analysis mismatch")
    prior, old = history()
    old_time = checked(ROOT / "config/write-evidence.json")["time"]["positions"]
    scheduled = set(positions(p, selected["dense"]))
    extra = {k for k in summary["current"]["examples"].values() if k} - scheduled
    require(set(old_time) == set(old) and extra <= fresh["events"].keys(), "example scope")
    info = dict(schema="paid-write-illustrations/1", signature=signature, historical=prior,
                case_only=sorted(extra), predecessors=digest(old_time), panel=digest(fresh),
                files=hashes(["tools/replication_illustrations.py", "tools/replication_engine.py",
                              "tools/write_reference.py", "tools/write_time_engine.py"]))
    return info, p, old, old_time, fresh["events"]


def derive(seed, name, p, old, old_time, fresh, extras, guard):
    den, _, details, paths = numeric_grid(p, name, seed, guard, dense=True)
    records = {}
    for detail, path in zip(details, paths, strict=True):
        key = address(name, seed, detail["t"])
        require(path["t"] == detail["t"], "timeline ordering")
        if key in old:
            original = old[key]
            require(path["half_and_whole"] == old_time[key]["series_sha256"],
                    "historical sequence differs from the original 1,025 frames")
        elif key in extras:
            original = fresh[key]
        else:
            continue
        detail["points"] = []
        for h, values in zip(p["horizons"], original["y"], strict=True):
            require(all(abs(detail["numerator"][h][k]/den-v) <= 1e-12
                        for k, v in zip(ORDER, values, strict=True)), "sparse trajectory mismatch")
            detail["points"].append(dict(h=h, **dict(zip(ORDER, values, strict=True))))
        require(small_event(detail) == original, "first write mismatch")
        records[key] = {k: path[k] for k in ("whole", "sha256", "state", "half_and_whole")}
    require(records, "empty case-only task")
    return records


def collect(*, create=False, progress=None):
    info, p, old, old_time, fresh = inputs()
    extra = set(info["case_only"])
    jobs = sorted({identify(k)[:2] for k in (set(old) | extra)})
    require(len(jobs) >= 192 and len(old) == 576, "historical coverage")
    sig = digest(info)
    with batch():
        if not FOLDER.exists():
            immutable(FOLDER / "manifest.json", dict(design=info, signature=sig))
        require(read(FOLDER / "manifest.json") == dict(design=info, signature=sig), "unrelated directory")
        names = {f"{s}-{m}.json" for s, m in jobs}
        require({p.name for p in (FOLDER / "cells").glob("*.json")} <= names, "unplanned timelines")
    events = {}
    for i, (s, m) in enumerate(jobs, 1):
        with batch() as guard:
            dest = FOLDER / "cells" / f"{s}-{m}.json"
            if not dest.exists():
                at = utc_offset_time()
                data = derive(s, m, p, old, old_time, fresh, extra, guard)
                guard(probe=True)
                cost = dict(at=at, seconds=guard.elapsed(), peak_mib=guard.peak)
                write(dest, dict(data=data, runtime=cost, checksum=digest([sig, data, cost])))
            record = read(dest)
            result = record["data"]
            require(digest([sig, result, record["runtime"]]) == record["checksum"], "timeline digest")
            require(all(identify(k)[:2] == (s, m) for k in result), "wrong trajectory")
            require(not result.keys() & events.keys(), "repeated illustration")
            events.update(result)
        if progress:
            progress(i, len(jobs), dest.name, record["runtime"])
    require(set(events) == set(old) | extra, "missing illustration")
    body = dict(info=info, events=events)
    with batch():
        if create and not PUBLIC.exists():
            write(PUBLIC, pack(body))
        saved = checked(PUBLIC)
        require(saved["info"] == info and set(saved["events"]) == set(events), "published plan")
        for key, e in events.items():
            require(all(e[k] == saved["events"][key][k] for k in ("sha256", "state", "half_and_whole")),
                    "published timeline")
    return dict(earlier=len(old), extra=len(extra), planned_additions=0, cases=sorted(extra),
                signature=sig, sha256=digest(saved))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true", help="write the compact panel if missing")
    args = parser.parse_args()
    print(canonical(collect(create=args.create)))


if __name__ == "__main__":
    main()
