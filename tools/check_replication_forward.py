"""Additional forward mass checks and terminal error accounting for a paid write.

By default use the compact outcomes published in config. --case recomputes
one map. --all reconstructs the selected coverage, one map at a time.
"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import (address, checked, identify, pack, positions, read_panel)
from lab.storage import canonical, digest, read, write
from lab.write_records import hashes
from tools.replication_design import loaded
from tools.replication_engine import decode_path
from tools.replication_forward import calculate, compact, terms
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time

FOLDER = ROOT / "runs/029"
PUBLIC = ROOT / "config/replication-forward.json"
PILOTS = (7309904, 7309905)
TIERS = (256, 128, 64, 32, 16, 8, 4, 0)
FILES = ("tools/replication_forward.py", "tools/check_replication_forward.py",
         "tools/write_reference.py", "lab/world.py", "docs/replication-forward.md")


def pilot():
    _, p, selection, signature = loaded()
    require(set(PILOTS).isdisjoint(selection["training"]), "development IDs")
    fingerprint = hashes(FILES)
    receipts = []
    for full, seed, name in product((False, True), PILOTS, p["maps"]):
        job = dict(seed=seed, name=name, full=full)
        identity = digest([job, signature, fingerprint])
        target = FOLDER / "pilot" / f"{seed}-{name}-{int(full)}.json"
        with batch() as guard:
            if not target.exists():
                at = utc_offset_time()
                den, result, work = calculate(p, name, seed, full, guard)
                values = compact(result, den, p["primary"])
                guard(probe=True)
                record = dict(job=job, identity=identity, at=at, seconds=guard.elapsed(),
                              peak_mib=guard.peak, work=work, sha256=digest(values))
                immutable(target, pack(record))
            record = checked(target)
            require(record["identity"] == identity and record["job"] == job, "pilot identity")
            receipts.append({k:record[k] for k in ("job","seconds","peak_mib")})
            print(name,seed,"all" if full else "four",round(record["seconds"],3),
                  round(record["peak_mib"],2),flush=True)
    return receipts


def select(p, selection, receipts, seconds):
    expected = [dict(seed=s, name=m, full=f) for f,s,m in product((False,True), PILOTS,p["maps"])]
    require([row["job"] for row in receipts] == expected and type(seconds) is int and seconds > 0,
            "timing coverage")
    cost = Counter()
    for row in receipts:
        require(0 < row["seconds"] < 150 and 0 <= row["peak_mib"] < 850, "pilot budget")
        job = row["job"]
        cost[job["full"],job["seed"]] += row["seconds"]
    sparse, dense = [max(cost[mode,s] for s in PILOTS) for mode in (False,True)]
    n = len(selection["training"])
    for k in TIERS:
        upper = (n-k)*sparse + k*dense
        if k <= len(selection["dense"]) and upper <= .75*seconds:
            return dict(seconds=seconds, forecast=upper, sparse_cost=sparse, full_cost=dense,
                        n=n, complete=selection["dense"][:k])
    raise ValueError("insufficient time for the additional check")


def inputs():
    _, p, selected, signature = loaded()
    check_stop()
    main, exact, dense = [read_panel(k) for k in ("main","reference","dense")]
    base = dict(schema="paid-write-terminal/1", signature=signature, files=hashes(FILES),
                primary_data=digest(main), reference_data=digest(exact), dense_data=digest(dense))
    return p, selected, base, main["events"], exact["events"], dense["events"]


def register(seconds):
    check_stop()
    dest = FOLDER / "manifest.json"
    require(not dest.exists() and not PUBLIC.exists(), "a coverage selection already exists")
    receipts = pilot()
    p, selected, base, *_ = inputs()
    study = dict(base, receipts=receipts, coverage=select(p, selected, receipts, seconds))
    with batch():
        immutable(dest, pack(study))
    print("Additional forward audit:", digest(study), len(study["coverage"]["complete"]))


def verify_plan(study, base, selected, p):
    coverage = study["coverage"]
    require(study == dict(base, receipts=study["receipts"], coverage=coverage), "audit identity")
    require(coverage == select(p, selected, study["receipts"], coverage["seconds"]),
            "post hoc change of audit coverage")


def check_map(p, name, seed, full, main, exact, dense, guard):
    den, result, work = calculate(p, name, seed, full, guard)
    stored = compact(result, den, p["primary"])
    events = {}
    for t, (values, frames) in result.items():
        key = address(name, seed, t)
        for h, row in zip(p["horizons"], main[key]["y"], strict=True):
            require(all(abs(x/den-y) <= p["tolerance"]
                        for x, y in zip(values[h]["win"], row, strict=True)), "reported probability")
        require(values[p["primary"]]["win"] == exact[key], "independent integer check")
        if full:
            require(stored[t]["half_and_whole"] == dense[key]["half_and_whole"] and
                    frames[::2] == decode_path(dense[key]["whole"], den), "dense trajectory check")
        events[key] = stored[t]
    return dict(events=events,work=work)


def summarize(study, events, exact, dense, selected, p, work):
    scales = {name:600**v["limit"] for name,v in read(ROOT/"config/maps.json").items()}
    common = max(scales.values())
    totals = Counter()
    groups = {}
    transient = Counter()
    high_inside_only = []
    complete = set(study["coverage"]["complete"])
    require(set(events) == set(positions(p, selected["training"])), "coverage of terminal results")
    for key in positions(p,selected["training"]):
        seed, name, t = identify(key)
        den = scales[name]
        row = events[key]
        a = terms(exact[key], row["jam"], den)
        totals["hidden"] += a["hidden"]
        for label, include in (("all",True), ("high",a["high"]), ("missed",a["miss"]),
                               (name,True), (str(t),True)):
            if include:
                group = groups.setdefault(label,Counter())
                group["n"] += 1
                for k in ("jam_term","timeout_term"):
                    group[k] += a[k]*(common//den)
                for k in ("error","jam","timeout"):
                    group["abs_"+k] += abs(a[k])*(common//den)
                group["jam_larger"] += abs(a["jam"]) > abs(a["timeout"])
                group["timeout_larger"] += abs(a["timeout"]) > abs(a["jam"])
                group["opposing"] += a["jam_term"]*a["timeout_term"] < 0
        if seed not in complete:
            require(set(row)=={"jam"}, "supplement outside prefix")
            continue
        require(row["half_and_whole"] == dense[key]["half_and_whole"], "dense checksum")
        d = row["intermediate"]
        require(0 <= d["temporary"] <= d["inside"] <= 512 and 0 <= d["complete"] <= 513,
                "impossible frame count")
        require((not d["temporary"]) == (d["first"] is None) and
                (d["first"] is None or 1 <= d["first"] <= 512), "first transient")
        require(0 <= d["extra_peak"] <= 2*den, "intermediate peak")
        if d["inside"] and not d["complete"]:
            high_inside_only.append(key)
        transient["n"] += 1
        transient["ever_full"] += bool(d["complete"])
        transient["ever_inside"] += bool(d["inside"])
        transient["transient_positions"] += bool(d["temporary"])
        transient["transient_frames"] += d["temporary"]
        transient["extra_peak"] += d["extra_peak"]*(common//den)
    for row in groups.values():
        require(row["abs_error"] == row["jam_term"]+row["timeout_term"], "total decomposition")
        for key in ("abs_error","abs_jam","abs_timeout","jam_term","timeout_term"):
            row[key] /= 2*common*row["n"]
    if complete:
        require(transient["n"] == 9*len(complete), "wrong prefix size")
        transient["extra_peak"] /= 2*common*transient["n"]
        transient["only_inside"] = len(high_inside_only)
    else:
        transient.update(n=0)
    coverage = study["coverage"]
    expected = 36*(len(complete)*1025+(coverage["n"]-len(complete))*4)
    require(work["recomputed"]+work["reused"] == expected, "frame coverage")
    return dict(groups={k:dict(v) for k,v in groups.items()}, transient=dict(transient),
                extra_examples=high_inside_only[:3], hidden=totals["hidden"], work=dict(work))

def collect(create=False, *, progress=None):
    p, selected, base, main, exact, dense = inputs()
    manifest = FOLDER / "manifest.json"
    if not manifest.is_file():
        study = checked(PUBLIC)["study"]
        verify_plan(study,base,selected,p)
        with batch():
            immutable(manifest,pack(study))
    study = checked(manifest)
    verify_plan(study,base,selected,p)
    sig = digest(study)
    jobs = list(product(selected["training"],p["maps"]))
    expected = {f"{s}-{m}.json" for s,m in jobs}
    require({f.name for f in (FOLDER/"cells").glob("*.json")} <= expected, "extra audit cells")
    events = {}
    work = Counter()
    units = []
    for i, (seed, name) in enumerate(jobs,1):
        dest = FOLDER / "cells" / f"{seed}-{name}.json"
        full = seed in study["coverage"]["complete"]
        with batch() as guard:
            if not dest.exists():
                started = utc_offset_time()
                values = check_map(p,name,seed,full,main,exact,dense,guard)
                guard(probe=True)
                cost = dict(at=started,seconds=guard.elapsed(),peak_mib=guard.peak)
                write(dest, pack(dict(signature=sig,values=values,runtime=cost)))
            record = checked(dest)
            values = record["values"]
            require(sig == record["signature"] and
                    set(values["events"]) == {address(name,seed,t) for t in p["interventions"]},
                    "wrong audit unit")
            events.update(values["events"])
            units.append(digest(values))
            work.update({k:values["work"][k] for k in ("reused","recomputed")})
        if progress:
            progress(i,len(jobs),dest.name,record["runtime"])
    with batch():
        results = summarize(study,events,exact,dense,selected,p,work)
        body = dict(study=study,events=events,units=digest(units),summary=results)
        if create and not PUBLIC.exists():
            write(PUBLIC,pack(body))
        require(checked(PUBLIC) == body,"forward reproduction mismatch")
    return results


def review(case=None):
    p, selected, base, main, exact, dense = inputs()
    with batch() as guard:
        saved = checked(PUBLIC)
        study = saved["study"]
        verify_plan(study,base,selected,p)
        results = summarize(study,saved["events"],exact,dense,selected,p,saved["summary"]["work"])
        require(results == saved["summary"], "terminal accounting")
        if case:
            seed, name, _ = identify(case)
            require(case in main, "unknown position")
            full = seed in study["coverage"]["complete"]
            actual = check_map(p,name,seed,full,main,exact,dense,guard)
            for key, event in actual["events"].items():
                require(event == saved["events"][key], "map reproduction")
            den = 600**read(ROOT/"config/maps.json")[name]["limit"]
            details = terms(exact[case],saved["events"][case]["jam"],den)
            return dict(key=case,unit=2*den,components=details,full=full)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pilot",action="store_true",help="time the two additional development seeds")
    mode.add_argument("--plan",type=int,metavar="SECONDS",help="lock a new optional audit before analysis")
    mode.add_argument("--all",action="store_true",help="rebuild all audited outcomes")
    mode.add_argument("--case",help="recompute a single map, giving map/seed/t")
    parser.add_argument("--create",action="store_true",help="write the optional result if missing")
    args = parser.parse_args()
    if args.create and not args.all:
        parser.error("--create requires --all")
    if args.pilot:
        pilot()
    elif args.plan is not None:
        register(args.plan)
    elif args.all:
        print(canonical(collect(args.create)))
    else:
        print(canonical(review(args.case)))


if __name__ == "__main__":
    main()
