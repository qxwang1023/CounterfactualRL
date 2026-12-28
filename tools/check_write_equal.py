"""Expand M/M and R/R pathwise controls. Check a third coupling anchored on R's random stream."""
from __future__ import annotations

import argparse
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.learn import Learning, Trainer
from lab.runner import remaining
from lab.storage import canonical, digest, read, write
from lab.world import boards
from lab.write_fork import Arm, C1, check_trainer
from lab.write_grid import job_for, job_name, jobs_for, prefix
from lab.write_records import hashes, locked_plan, record_path, verify_record
from lab.write_replay import collect as online, diagnose, run_event
from lab.write_stats import SeedResampler, scores
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time

FOLDER = ROOT/"runs/019"
SOURCES = ("docs/write-controls.md", "tools/check_write_equal.py")


def swapped(pending, name, seed, horizons, guard):
    """The R path consumes its native words. Restore physical row and column labels."""
    source, r, m = online(pending,name,seed,horizons,guard,writes=("R","M"))
    restored = {**source, "M":source["R"], "R":source["M"]}
    # bootstrap always labels the proposed and original samples, independent of arm order.
    return diagnose(pending,restored,m,r,horizons,guard,backwards=True,fingerprints=True)


def control(pending, name, seed, horizons, guard, *, original=None):
    archived = Arm.copy_of(pending)
    if original is None:
        original = run_event(pending,name,seed,horizons,guard,backwards=True)
    check_trainer(pending,archived)
    other = swapped(pending,name,seed,horizons,guard)
    check_trainer(pending,archived)
    require(all(other[k] == original[k] for k in ("t","source","bills","checks")) and
            other["points"][0] == original["points"][0], "relabeling changed the paid intervention")
    if original["first"]["source"] is None:
        require(other == original, "pairing changed despite identical source samples")
    controls = {}
    for side, reference in (("M",original),("R",other)):
        same = run_event(pending,name,seed,horizons,guard,writes=(side,side),backwards=True)
        check_trainer(pending,archived)
        require(all(x is None for x in same["first"].values()), "same-write onset")
        require(same["tapes"]["M"] == same["tapes"]["R"] == reference["tapes"][side],
                "native tape mismatch")
        require(set(same["end_q"].values()) == {reference["end_q"][side+side]},
                "native final table mismatch")
        for point, y in zip(same["points"],reference["points"],strict=True):
            require(point["h"] == y["h"] and all(point[k] == y[side+side]
                    for k in ("MM","MR","RM","RR")), "native probability mismatch")
        controls[side] = digest(same)
    return dict(t=pending.real, terminal=pending.pending.sample.after.ended, same=controls,
                source=digest(original["source"]), alternate=digest(other),
                same_tapes=other["tapes"] == original["tapes"],
                first=other["first"], points=other["points"])


def source_record(job, p, lock):
    record = read(record_path(ROOT/"runs/012",job))
    return verify_record(record,lock["signature"],job,p)


def compute(job, p, guard, *, record=None):
    seed, name = job["seed"],job["map"]
    trainer = Trainer(boards()[name],seed,Learning(**p["learning"]),C1)
    originals = record["result"]["events"] if record else [None]*len(p["interventions"])
    results = []
    for t, ref in zip(p["interventions"],originals,strict=True):
        guard()
        initial = prefix(trainer,t,guard)
        results.append(control(initial,name,seed,p["horizons"],guard,original=ref))
    return dict(events=results,source=record["science"] if record else None)


def stamp(lock):
    return dict(parent=lock["signature"],files=hashes(SOURCES))


def bench():
    p, lock = locked_plan(training=True)
    setup = stamp(lock)
    for seed in p["timing"]:
        for name in p["maps"]:
            dest = FOLDER/"timing"/f"{seed}-{name}.json"
            with batch() as guard:
                if not dest.exists():
                    result = compute(job_for("main",seed,name),p,guard)
                    guard(probe=True)
                    immutable(dest,dict(setup=setup,seconds=guard.elapsed(),peak=guard.peak,
                                        bytes=len(canonical(result))+1024))
                saved = read(dest)
                require(saved["setup"] == setup and saved["peak"] < 850 and saved["seconds"] < 150,
                        "cost inputs")
            print(seed,name,saved["seconds"],saved["peak"],flush=True)


def select(available):
    p, lock = locked_plan(training=True)
    setup = stamp(lock)
    totals = []
    with batch() as guard:
        require(0 < available <= p["limits"]["added_bytes"] and not (FOLDER/"manifest.json").exists(),
                "storage or existing check plan")
        for seed in p["timing"]:
            costs = [read(FOLDER/"timing"/f"{seed}-{name}.json") for name in p["maps"]]
            require(all(c["setup"] == setup and 0 < c["seconds"] < 150 and c["peak"] < 850
                        for c in costs), "timing integrity")
            totals.append({k:sum(c[k] for c in costs) for k in ("seconds","bytes")})
        limits = dict(seconds=.75*remaining(ROOT,600),bytes=.75*available)
        for n in (64,32,16,8,4):
            seeds = lock["design"]["selection"]["seeds"][:n]
            if len(seeds) != n:
                continue
            forecast = {k:n*max(cost[k] for cost in totals)+extra
                        for k,extra in (("seconds",120),("bytes",500_000))}
            if all(forecast[k] < limits[k] for k in forecast):
                info = dict(schema="paid-write-same/1",frozen=utc_offset_time(),setup=setup,
                            training=seeds,forecast=forecast,limits=limits,exploratory=True)
                guard()
                immutable(FOLDER/"manifest.json",dict(design=info,signature=digest(info)))
                print(canonical(dict(n=n,forecast=forecast,limits=limits)))
                return
    raise ValueError("insufficient reserve for additional controls")


def load():
    p, lock = locked_plan()
    saved = read(FOLDER/"manifest.json")
    d = saved["design"]
    require(digest(d) == saved["signature"] and d["setup"] == stamp(lock) and
            d["training"] == lock["design"]["selection"]["seeds"][:len(d["training"])],
            "same-write audit manifest")
    return p,lock,d,saved["signature"]


def jobs(p, d):
    return list(jobs_for(p,{"seeds":d["training"]},"main"))


def load_cell(path, job, signature, source):
    saved = read(path)
    require(saved["job"] == job and saved["signature"] == signature and
            saved["result"]["source"] == source["science"] and
            saved["checksum"] == digest([signature,job,saved["result"],saved["runtime"]]),
            "same-write record")
    return saved


def summarize(p, rows, seeds, guard):
    output = {}
    sampler = SeedResampler(p["bootstrap"],seeds,guard)
    for i,h in enumerate(p["horizons"]):
        grouped = {s: [] for s in seeds}
        for seed, primary, alt in rows:
            pt, other = primary["points"][i], alt["points"][i]
            now = primary["points"][0]
            values = [scores(v,now["MM"]-now["RR"],p) for v in (pt,other)]
            a,b = values
            x,y = a["D"],b["D"]
            delta = b["E"]-a["E"]
            grouped[seed].append(dict(primary=a["abs_E"], swapped=b["abs_E"],
                change=b["abs_E"]-a["abs_E"], abs_change=abs(delta),
                changed=int(abs(delta)>p["tolerance"]),
                reversed=int(x*y < 0 and min(abs(x),abs(y)) >= p["material"]),
                D=y, F=b["F"], large=b["large"]))
        require(all(len(v) == 9 for v in grouped.values()), "missing same-write positions")
        report = {}
        for field in grouped[seeds[0]][0]:
            values = [fsum(x[field] for x in group)/len(group) for group in grouped.values()]
            report[field] = dict(mean=fsum(values)/len(values),ci95=sampler.interval(values))
            if field in ("changed","reversed","large"):
                report[field]["count"] = sum(x[field] for group in grouped.values() for x in group)
        output[str(h)] = report
    return output


def collect(*, progress=None, verify_only=False):
    check_stop()
    p, lock, d, signature = load()
    if not verify_only:
        locked_plan(training=True)
    grid = jobs(p,d)
    rows, ids = [], []
    peak = longest = wall = 0.
    for i, job in enumerate(grid,1):
        with batch() as guard:
            source = source_record(job,p,lock)
            path = record_path(FOLDER,job)
            if not verify_only and not path.exists():
                start = utc_offset_time()
                result = compute(job,p,guard,record=source)
                guard(probe=True)
                cost = dict(started=start,seconds=guard.elapsed(),peak_mib=guard.peak)
                write(path,dict(job=job,signature=signature,result=result,runtime=cost,
                                checksum=digest([signature,job,result,cost])))
            saved = load_cell(path,job,signature,source)
            for original, test in zip(source["result"]["events"],saved["result"]["events"],strict=True):
                require(original["t"] == test["t"] and test["source"] == digest(original["source"]) and
                        set(test["same"]) == {"M","R"} and test["points"][0] == original["points"][0],
                        "incomplete control")
                rows.append((job["seed"],original,test))
            ids.append(digest(saved["result"]))
            wall += saved["runtime"]["seconds"]
            longest = max(longest,saved["runtime"]["seconds"])
            peak = max(peak,saved["runtime"]["peak_mib"])
        if progress:
            progress(job_name(job),i,len(grid),saved)
        if i % 6 == 0 or i <= 2:
            print(i,len(grid),job_name(job),saved["runtime"]["seconds"],flush=True)
    with batch() as guard:
        out = dict(signature=signature,units=len(grid),seeds=len(d["training"]),events=len(rows),
                   same_controls=2*len(rows),same_tick_checks=2*len(rows)*(1+max(p["horizons"])),
                   cells=digest(ids),terminal_positions=sum(test["terminal"] for _,_,test in rows),
                   changed_tapes=sum(not test["same_tapes"] for _,_,test in rows),
                   coupling=summarize(p,rows,d["training"],guard))
        path = FOLDER/"summary.json"
        expected = dict(result=out,sha256=digest(out))
        if verify_only:
            require(read(path) == expected,"same-write summary mismatch")
        else:
            immutable(path,expected)
    check_stop()
    print(canonical(dict(events=len(rows),controls=2*len(rows),coupling=out["coupling"]["128"],
                         terminals=out["terminal_positions"],tapes=out["changed_tapes"],
                         peak=peak,longest=longest,cumulative=wall)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action",required=True)
    actions.add_parser("bench")
    choose = actions.add_parser("select")
    choose.add_argument("--available-bytes",type=int,required=True)
    actions.add_parser("collect")
    actions.add_parser("verify")
    args = cli.parse_args()
    check_stop()
    if args.action == "bench":
        bench()
    elif args.action == "select":
        select(args.available_bytes)
    else:
        collect(verify_only=args.action == "verify")
    check_stop()
