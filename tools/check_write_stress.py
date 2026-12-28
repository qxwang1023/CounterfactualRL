"""Stratified, outcome-independent replay of trial IDs in 016 with both C1 implementations."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.learn import Learning, Trainer
from lab.runner import remaining
from lab.storage import canonical, digest, read, write
from lab.world import boards
from lab.write_fork import C1
from lab.write_grid import job_for, job_name, jobs_for, prefix
from lab.write_records import hashes, locked_plan, record_path
from lab.write_replay import collect as online, diagnose
from tools.write_reference import Discrete, ORDER, replay, require, trajectory
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time
from tools.write_stress import FOLDER, SIZE, block_id, decode, load as parent, read_block

FOLDER_CHECK = FOLDER/"inspection"
SOURCES = ("docs/write-inspection.md", "tools/check_write_stress.py")


def sample(j, n, count):
    require(n == 128 and count in (1, 2) and j >= 0, "unexpected trial plan")
    return [1+(37*j+19+64*i) % n for i in range(count)]


def selected_trials(p, d, seed, name, t, count):
    i = d["training"].index(seed) if seed in d["training"] else p["timing"].index(seed)
    j = i*len(p["maps"]) + p["maps"].index(name)
    j = j*len(p["interventions"]) + p["interventions"].index(t)
    return sample(j, d["repeats"], count)


def from_block(seed, name, t, trial, signature):
    first = trial - (trial-1) % SIZE
    raw = read_block(FOLDER/"cells"/(block_id(seed,name,first)+".json"),signature,seed,name,first)
    entry, = (e for e in decode(raw["result"])["events"] if e["t"] == t)
    return {int(h): row[trial-first] for h,row in entry["rows"].items()}, entry["actions"][trial-first]


def compute(p, d, signature, job, count, guard, *, timing=False):
    seed, name = job["seed"], job["map"]
    trainer = Trainer(boards()[name],seed,Learning(**p["learning"]),C1)
    graph = Discrete(read(ROOT/"config/maps.json")[name])
    before, records, _ = trajectory(graph,seed,p["interventions"],guard)
    horizons = [0,*d["horizons"]]
    require(horizons == p["horizons"], "expected full-horizon census")
    maximum = 0.
    trials = []
    for t in p["interventions"]:
        point = prefix(trainer,t,guard)
        for trial in selected_trials(p,d,seed,name,t,count):
            matched = {}
            sides = []
            for reverse in (False, True):
                guard()
                source, left, right = online(point,name,seed,horizons,guard,trial=trial,reverse=reverse)
                out = diagnose(point,source,left,right,horizons,guard,backwards=True,fingerprints=True)
                independent = replay(graph,name,seed,t,before[t],records,horizons,guard,
                                     reverse=reverse,trial=trial,details=True)
                for key in ("source","first","decision","tapes","bills","end_q"):
                    require(out[key] == independent[key], f"stream reconstruction {key}")
                for h, y in zip(horizons,out["points"],strict=True):
                    require(y["h"] == h, "reconstructed horizon")
                    integer = [independent["numerator"][h][k] for k in ORDER]
                    maximum = max(maximum,*(abs(a/graph.denom-y[k]) for a,k in zip(integer,ORDER)))
                    if not reverse:
                        matched[h] = integer
                    else:
                        require(matched[h][::2] == integer[::2], "unpaired M column")
                        matched[h].extend(integer[1::2])
                sides.append(dict(action=out["first"]["action"], trajectory=digest(out)))
            if not timing:
                stored, onsets = from_block(seed,name,t,trial,signature)
                require(stored == {h:matched[h] for h in d["horizons"]}, "stored numerators")
                require(onsets == [r["action"] for r in sides], "onsets in compact record")
            trials.append(dict(t=t, i=trial, comparisons=sides))
    require(maximum <= p["tolerance"], "probability discrepancy")
    return dict(trials=trials, error=maximum, cells=2*4*len(d["horizons"])*len(trials),
                h0=2*4*len(trials), tapes=4*len(trials), end_q=8*len(trials))


def inputs():
    p, lock, d, signature = parent()
    return p, lock, d, dict(signature=signature, code=hashes(SOURCES))


def bench():
    p, _, d, meta = inputs()
    for seed in p["timing"]:
        for name in p["maps"]:
            with batch() as guard:
                dest = FOLDER_CHECK/"timing"/f"{seed}-{name}.json"
                if not dest.exists():
                    computed = compute(p,d,meta["signature"],job_for("main",seed,name),2,guard,timing=True)
                    guard(probe=True)
                    immutable(dest,dict(meta=meta,seconds=guard.elapsed(),peak=guard.peak,
                                        bytes=len(canonical(computed))+1024))
                result = read(dest)
                require(result["meta"] == meta and result["peak"] < 850 and
                        0 < result["seconds"] < 150, "timing spec")
            print(seed,name,result["seconds"],result["peak"],flush=True)


def select(available):
    p, _, d, meta = inputs()
    with batch() as guard:
        require(not (FOLDER_CHECK/"manifest.json").exists(), "inspection already chosen")
        require(0 < available <= p["limits"]["added_bytes"], "bytes")
        totals = []
        for seed in p["timing"]:
            group = [read(FOLDER_CHECK/"timing"/f"{seed}-{name}.json") for name in p["maps"]]
            require(all(g["meta"] == meta and g["peak"] < 850 and 0 < g["seconds"] < 150 for g in group),
                    "different setup")
            totals.append({k:sum(g[k] for g in group) for k in ("seconds","bytes")})
        limits = dict(seconds=.75*remaining(ROOT,600), bytes=.75*available)
        for count, multiplier in ((2,1.), (1,.8)):
            # Retain setup cost when checking one trial instead of two.
            forecast = {k:multiplier*len(d["training"])*max(g[k] for g in totals)+extra
                        for k,extra in (("seconds",240),("bytes",500_000))}
            if all(forecast[k] <= limits[k] for k in forecast):
                design = dict(schema="paid-write-inspection/1", frozen=utc_offset_time(),
                              meta=meta, limits=limits,forecast=forecast,count=count)
                guard()
                immutable(FOLDER_CHECK/"manifest.json",dict(design=design,signature=digest(design)))
                print(canonical(design))
                return
        raise ValueError("not enough reserve to verify the balanced grid")


def collect(*, progress=None):
    p, lock, d, meta = inputs()
    locked_plan(training=True)
    manifest = read(FOLDER_CHECK/"manifest.json")
    spec, signature = manifest["design"], manifest["signature"]
    require(digest(spec) == signature and spec["meta"] == meta,"inspection changed")
    jobs = list(jobs_for(p,lock["design"]["selection"],"main"))
    ids, trials = [], set()
    checked = overlap = 0
    hi = mem = peak = wall = 0.
    for number, job in enumerate(jobs,1):
        with batch() as guard:
            path = record_path(FOLDER_CHECK,job)
            if not path.exists():
                start = utc_offset_time()
                body = compute(p,d,meta["signature"],job,spec["count"],guard)
                guard(probe=True)
                runtime = dict(started=start,seconds=guard.elapsed(),peak_mib=guard.peak)
                write(path,dict(job=job,signature=signature,result=body,runtime=runtime,
                                checksum=digest([signature,job,body,runtime])))
            saved = read(path)
            body, runtime = saved["result"], saved["runtime"]
            require(saved["job"] == job and saved["signature"] == signature and
                    saved["checksum"] == digest([signature,job,body,runtime]), "inspection identity")
            require(len(body["trials"]) == spec["count"]*len(p["interventions"]), "trial count")
            ids.append(digest(body))
            hi = max(hi,body["error"])
            checked += body["cells"]
            trials.update(r["i"] for r in body["trials"])
            if job["seed"] in d["training"][::p["secondary"]["replicate_stride"]]:
                overlap += len(body["trials"])
            mem = max(mem,runtime["peak_mib"])
            peak = max(peak,runtime["seconds"])
            wall += runtime["seconds"]
        if progress:
            progress(job_name(job),number,len(jobs),saved)
        if number % 6 == 0 or number <= 2:
            print(number,len(jobs),job_name(job),round(runtime["seconds"],3),"s",flush=True)
    require(trials == set(range(1,d["repeats"]+1)), "trial-label coverage")
    positions = len(jobs)*len(p["interventions"])
    n = positions*spec["count"]
    out = dict(signature=signature, units=len(jobs), data=digest(ids), positions=positions,
               trials=n, overlapped_positions_trials=overlap, couplings=2, trial_ids=len(trials),
               exact_cells=checked, h0_checks=8*n, tapes=4*n, final_tables=8*n, max_error=hi)
    with batch():
        immutable(FOLDER_CHECK/"summary.json",dict(result=out,sha256=digest(out)))
    check_stop()
    print(canonical(dict(**out, cumulative=wall, peak=mem, longest=peak)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action",required=True)
    actions.add_parser("bench")
    freeze = actions.add_parser("select")
    freeze.add_argument("--available-bytes",required=True,type=int)
    actions.add_parser("collect")
    args = cli.parse_args()
    check_stop()
    if args.action == "bench":
        bench()
    elif args.action == "select":
        select(args.available_bytes)
    else:
        collect()
    check_stop()
