"""Run the original exhaustive forward checks in smaller batches on a busy host.

The scientific unit remains a seed and a map. Save each intervention's 1,025
frames separately, then reconstruct the entire map with the original four
checkpoints before admitting those paths. No new samples, horizons or rules.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from time import perf_counter
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from lab.write_records import hashes
from tools.replicate import disk_bytes, process, target
from tools.replication_design import label, loaded, schedule
from tools.replication_engine import compare, decode_path, generate, numeric_grid
from tools.write_reference import require
from tools.write_runtime import Halt, batch, check_stop, immutable, utc_offset_time

FILES = ("tools/replication_frames.py",)
FRAME_CELLS = 4 * (2*512+1)


def position(root, spec, job, t):
    require(job.get("exhaustive") is True and job["kind"] == "dense" and
            t in spec["interventions"], "out of scope forward check")
    path = root / "runs" / spec["numbers"]["dense"] / "frames" / f"{label(job)}-{t}.json"
    require(path.resolve() == path, "unexpected frame path")
    return path


def tagged(job, t, sig, code):
    return dict(schema="paid-write-frames/1", signature=sig, task=job, t=t, files=code)


def single(job, t, p, guard):
    """Select one snapshot. The original trajectory still consumes every one of its 6,000 steps."""
    den, anchor, checks, paths = numeric_grid(dict(p,interventions=[t]), job["map"], job["seed"],
                                              guard, dense=True, exhaustive=True)
    check, = checks
    path, = paths
    require(path["t"] == t == check["t"] and path["forward_cells"] == FRAME_CELLS,
            "individual exhaustive coverage")
    return dict(path=path, replay=digest([den,anchor,check]))


def validate(saved, info):
    body = saved["body"]
    require(saved["sha256"] == digest(body) and body["info"] == info, "changed forward check")
    path = body["value"]["path"]
    clock = body["runtime"]
    require(path["t"] == info["t"] and path["forward_cells"] == FRAME_CELLS,
            "forward count or intervention")
    require(0 < clock["seconds"] < 150 and 0 <= clock["peak_mib"] < 850, "forward check limit")
    return body


def prepare(job, inputs, code, *, root=ROOT, progress=None):
    spec, p, _, sig = inputs
    check_stop(root)
    used = disk_bytes(root,spec)
    for t in p["interventions"]:
        check_stop(root)
        path = position(root,spec,job,t)
        info = tagged(job,t,sig,code)
        with batch(root) as guard:
            fresh = not path.exists()
            if fresh:
                if shutil.disk_usage(root).free < spec["resources"]["minimum_free_bytes"]:
                    raise Halt("frame disk reserve")
                at = utc_offset_time()
                value = single(job,t,p,guard)
                guard(probe=True)
                stamp = dict(started=at,seconds=guard.elapsed(),peak_mib=guard.peak)
                body = dict(info=info,value=value,runtime=stamp)
                if used + len(canonical(body).encode("utf-8")) + 8192 > spec["resources"]["raw_bytes"]:
                    raise Halt("frame storage allowance")
                immutable(path,dict(body=body,sha256=digest(body)))
                used += path.stat().st_size
            body = validate(read(path),info)
        if progress:
            progress(job,t,fresh,body["runtime"])
        check_stop(root)


def reconcile(job, p, rebuilt, proofs):
    """Require every chronological field to match the whole-map computation."""
    require(job["kind"] == "dense" and job.get("exhaustive") is True, "unexpected frame task")
    den, anchor, checks, paths = rebuilt
    full = []
    for t, check, row, proof in zip(p["interventions"],checks,paths,proofs,strict=True):
        path = proof["path"]
        require(path["t"] == row["t"] == check["t"] == t, "mixed interventions")
        require(digest([den,anchor,check]) == proof["replay"], "prefix, counters or replay changed")
        require(row["forward_cells"] == 4*len(p["horizons"]) and
                path["forward_cells"] == FRAME_CELLS, "forward coverage changed")
        for key in ("state","sha256","half_and_whole"):
            require(path[key] == row[key], "mismatched path "+key)
        values = decode_path(path["whole"],den)
        require(digest(values) == path["sha256"] and values == decode_path(row["whole"],den),
                "different complete-step probabilities")
        full.append(path)
    return den,anchor,checks,full


def collect(*, seed=None, limit=None, root=ROOT, progress=None, frame_progress=None):
    check_stop(root)
    inputs = loaded(train=True)
    spec, _, _, sig = inputs
    code = hashes(FILES)
    initial = perf_counter()

    def begin(stage, job, i, n, record):
        if stage == "begin" and job.get("exhaustive") and not target(root,spec,job).exists():
            require(hashes(FILES) == code and loaded(train=True)[3] == sig, "input drift")
            prepare(job,inputs,code,root=root,progress=frame_progress)
        if progress:
            progress(stage,job,i,n,record)

    def worker(job, original, guard, load_primary):
        if not job.get("exhaustive"):
            return generate(job,original,guard,load_primary)
        # The scientific path comes directly from each full check. The complete
        # map recreates the prefix, transitions, digests and all explicit probabilities.
        rebuilt = numeric_grid(original,job["map"],job["seed"],guard,dense=True)
        pieces = [validate(read(position(root,spec,job,t)),tagged(job,t,sig,code))["value"]
                  for t in original["interventions"]]
        verified = reconcile(job,original,rebuilt,pieces)
        return compare(verified,load_primary(),original)

    result = process("dense",root=root,seed=seed,limit=limit,progress=begin,worker=worker)
    require(hashes(FILES) == code and loaded(train=True)[3] == sig, "forward identity")
    result["including_frames"] = perf_counter()-initial
    return result


def inventory(*, seed=None, root=ROOT):
    """Keep separate timings for forward batches and full map assembly."""
    spec,p,selected,sig = loaded()
    require(seed is None or seed in selected["dense"], "seed outside timing subset")
    code = hashes(FILES)
    actual = root/"runs"/spec["numbers"]["dense"]/"frames"
    expected = set()
    rows = []
    for job in schedule(spec,selected,"dense"):
        check_stop(root)
        if not job.get("exhaustive"):
            continue
        paths = [position(root,spec,job,t) for t in p["interventions"]]
        expected.update(paths)
        if (seed is not None and job["seed"] != seed) or not any(f.exists() for f in paths):
            continue
        with batch(root) as guard:
            receipt = read(target(root,spec,job))
            data = receipt["data"]
            require(receipt["task"] == job and receipt["signature"] == sig and
                    receipt["science"] == digest([sig,job,data]), "map identity")
            require(receipt["checksum"] == digest([receipt["science"],receipt["runtime"]]), "map time")
            for f,t,path in zip(paths,p["interventions"],data["paths"],strict=True):
                body = validate(read(f),tagged(job,t,sig,code))
                require(body["value"]["path"] == path, "different saved map")
                guard()
                rows.append(body["runtime"])
    require(not set(actual.glob("*.json"))-expected, "unexpected proof files")
    return dict(maps=len(rows)//3, forward_batches=len(rows), frames=len(rows)*1025,
                probability_checks=len(rows)*FRAME_CELLS,
                total_seconds=sum(v["seconds"] for v in rows),
                maximum_seconds=max((v["seconds"] for v in rows),default=0),
                peak_mib=max((v["peak_mib"] for v in rows),default=0),files=code)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,help="one preselected training seed")
    parser.add_argument("--limit",type=int,help="number of new complete maps")
    parser.add_argument("--verify",action="store_true",help="audit the timings and matching complete maps")
    args = parser.parse_args()
    if args.verify:
        if args.limit is not None:
            parser.error("no batch limit when checking receipts")
        result = inventory(seed=args.seed)
    else:
        def timing(job,t,fresh,runtime):
            print(label(job),t,"new" if fresh else "checked",round(runtime["seconds"],3),flush=True)

        def tick(stage,job,i,total,record):
            if stage == "new" or i == total:
                print(f"{i}/{total}",label(job),stage,flush=True)

        result = collect(seed=args.seed,limit=args.limit,progress=tick,frame_progress=timing)
    print(canonical(result))


if __name__ == "__main__":
    main()
