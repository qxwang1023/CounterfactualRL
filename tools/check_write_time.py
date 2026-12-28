"""Post hoc real-versus-model timing, with an independent forward audit of integer values."""
from __future__ import annotations

import argparse
from collections import Counter
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.runner import remaining
from lab.storage import canonical, digest, read, write
from lab.write_grid import job_for, jobs_for, job_name
from lab.write_records import hashes, locked_plan, record_path
from lab.write_view import DISPLAY, envelope, event_key
from tools.check_write_reference import AUDIT, audit_record, identity, read_original
from tools.write_reference import Discrete, ORDER, replay, require, trajectory
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time
from tools.write_time_engine import Sequence, parents

FOLDER = ROOT/"runs/017"
SOURCES = ("docs/write-time.md", "tools/write_time_engine.py", "tools/check_write_time.py",
           "tools/write_reference.py", "tools/check_write_reference.py", "config/maps.json")


def stamp(lock):
    return dict(files=hashes(SOURCES), parent=lock["signature"], reference=digest(identity(lock)))


def derive(g, p, job, guard, full, examples):
    pre, records, anchor = trajectory(g, job["seed"], p["interventions"], guard)
    incoming = parents(g)
    rows, fork_hashes, units = [], [], 0
    for t in p["interventions"]:
        example = event_key(job["map"], job["seed"], t) in examples
        tracker = Sequence(g, incoming, guard, p["horizons"], exhaustive=full, illustrate=example)
        detail = replay(g, job["map"], job["seed"], t, pre[t], records, p["horizons"], guard,
                        observe=tracker)
        rows.append(tracker.report(detail))
        units += tracker.forward_checks
        fork_hashes.append(detail)
    return dict(events=rows, denominator=g.denom, checks=units), anchor, fork_hashes


def checked(job, p, g, guard, lock, full, examples, signature):
    result, anchor, details = derive(g, p, job, guard, full, examples)
    source = read_original(job, lock)
    audit = audit_record(record_path(AUDIT, job), job, signature)["result"]
    require(audit["original"] == source["science"] and anchor == source["result"]["anchor"],
            "timing prefix changed")
    for detail, item, ref in zip(details, source["result"]["events"], audit["exact"], strict=True):
        for key in ("source", "first", "decision", "bills", "tapes", "end_q", "t"):
            require(detail[key] == item[key], f"timing {key}")
        require(ref["t"] == detail["t"] and
                ref["rows"] == [[h, *(values[k] for k in ORDER)]
                                for h, values in detail["numerator"].items()], "checkpoint integers")
    return dict(result, original=source["science"])


def bench():
    p, lock = locked_plan()
    meta = stamp(lock)
    layouts = read(ROOT/"config/maps.json")
    with batch():
        immutable(FOLDER/"timing/spec.json", meta)
    for seed in p["timing"]:
        for name in p["maps"]:
            checked_hash = None
            for full in (False, True):
                tag = f"{seed}-{name}-{int(full)}"
                dest = FOLDER/"timing"/(tag+".json")
                with batch() as guard:
                    if not dest.exists():
                        job = job_for("main", seed, name)
                        keys = [event_key(name,seed,t) for t in p["interventions"]]
                        result, _, _ = derive(Discrete(layouts[name]), p, job, guard, full, keys)
                        guard(probe=True)
                        info = dict(meta=digest(meta), series=digest(result["events"]), peak=guard.peak,
                                    bytes=len(canonical(result).encode())+1024, seconds=guard.elapsed())
                        immutable(dest, info)
                    saved = read(dest)
                    require(saved["meta"] == digest(meta) and 0 < saved["seconds"] < 150 and
                            saved["peak"] < 850, "unverified timings")
                    if checked_hash:
                        require(saved["series"] == checked_hash, "forward audit modified results")
                    checked_hash = saved["series"]
                print(tag, saved["seconds"], "s", saved["peak"], "MiB", flush=True)


def select(available):
    p, lock = locked_plan()
    meta = stamp(lock)
    seeds = lock["design"]["selection"]["seeds"]
    with batch() as guard:
        require(read(FOLDER/"timing/spec.json") == meta and 0 < available <= 250_000_000,
                "setup or remaining bytes")
        require(not (FOLDER/"manifest.json").exists(), "already selected")
        display = envelope(ROOT/"config"/DISPLAY)["body"]
        require(display["signature"] == lock["signature"], "example study changed")
        examples = sorted(set(display["examples"].values()))
        special = sorted({int(k.split("/")[1]) for k in examples})
        order = list(dict.fromkeys(special+seeds[::4]+seeds))
        require(set(order) == set(seeds), "example coverage")
        worst = {}
        for full in (0,1):
            cost = []
            for seed in p["timing"]:
                cells = [read(FOLDER/"timing"/f"{seed}-{name}-{full}.json") for name in p["maps"]]
                require(all(c["meta"] == digest(meta) and 0 < c["seconds"] < 150 and c["peak"] < 850
                            for c in cells), "invalid timing sample")
                cost.append({k:sum(c[k] for c in cells) for k in ("seconds", "bytes")})
            worst[full] = {k:max(c[k] for c in cost) for k in ("seconds","bytes")}
        limits = dict(seconds=int(remaining(ROOT,600)*.75),bytes=int(available*.75))
        for count in sorted({len(seeds),32,16,len(special),0}, reverse=True):
            if count > len(seeds):
                continue
            estimate = {k: worst[1][k]*count+worst[0][k]*(len(seeds)-count)+reserve
                        for k,reserve in (("seconds",300),("bytes",1_000_000))}
            if all(estimate[k] < limits[k] for k in estimate):
                guard()
                body = dict(schema="paid-write-time/1", exploratory=True, frozen=utc_offset_time(),
                            setup=meta, examples=examples, training=seeds, full=order[:count],
                            forecast=estimate, limits=limits, checkpoints=p["horizons"])
                immutable(FOLDER/"manifest.json",dict(design=body,signature=digest(body)))
                print(canonical(dict(full=count, total=len(seeds), forecast=estimate, limits=limits)))
                return
        raise ValueError("insufficient reserve for dense timing")


def load():
    p, lock = locked_plan()
    saved = read(FOLDER/"manifest.json")
    d = saved["design"]
    require(saved["signature"] == digest(d) and d["setup"] == stamp(lock) and
            d["training"] == lock["design"]["selection"]["seeds"], "time design")
    return p, lock, d, saved["signature"]


def load_cell(dest, job, signature):
    data = read(dest)
    require(data["job"] == job and data["signature"] == signature, "time cell identity")
    require(data["checksum"] == digest([signature, job, data["result"], data["runtime"]]),
            "time cell checksum")
    return data


def describe(rows):
    n = len(rows)
    primary = [r for r in rows if r["primary_spell"]]
    spans = [b-a+1 for a,b in (r["primary_spell"] for r in primary)]
    def by_stage(key):
        return dict(Counter(row[key]["stage"] if row[key] else "unseen" for row in rows))

    return dict(events=n, any_nonzero=sum(r["active_steps"] > 0 for r in rows),
                any_large=sum(r["large_steps"] > 0 for r in rows),
                changed_action=sum(r["action"] is not None for r in rows),
                first_gap=by_stage("first_any"), first_large=by_stage("first_large_any"),
                first_and_last_large_same=sum(r["large_steps"] == 1 for r in rows),
                multiple_spells=sum(r["large_spells"] >= 2 for r in rows),
                missed_between_checkpoints=sum(bool(r["large_steps"]) and not r["large_at"] for r in rows),
                temporary_only=sum(bool(r["temporary_large"]) and not r["large_steps"] for r in rows),
                still_large_at_512=sum(512 in r["large_at"] for r in rows),
                large_at_128=len(primary), primary_spell_lengths=sorted(spans),
                primary_large_both_neighbors=sum(all(r["neighborhood_large"]) for r in primary),
                sensitivity={str(h):dict(abs_E=fsum(abs(r["neighborhood"][i]) for r in rows)/n,
                                          large=sum(r["neighborhood_large"][i] for r in rows))
                             for i,h in enumerate((127,128,129))})


def collect(*, seed=None, fresh=False, progress=None):
    p, lock, d, signature = load()
    layouts = read(ROOT/"config/maps.json")
    jobs = [j for j in jobs_for(p, lock["design"]["selection"], "main")
            if seed is None or seed == j["seed"]]
    require(jobs, "no such seed")
    ids, rows, checks, total = [], [], 0, 0.
    peak = longest = 0.
    for i, job in enumerate(jobs,1):
        full = job["seed"] in d["full"]
        with batch() as guard:
            dest = record_path(FOLDER, job)
            if fresh or not dest.exists():
                started = utc_offset_time()
                g = Discrete(layouts[job["map"]])
                result = checked(job, p, g, guard, lock, full, d["examples"], d["setup"]["reference"])
                guard(probe=True)
                runtime = dict(seconds=guard.elapsed(), started=started, peak_mib=guard.peak)
                if not dest.exists():
                    write(dest,dict(job=job,signature=signature,result=result,runtime=runtime,
                        checksum=digest([signature,job,result,runtime])))
                saved = load_cell(dest, job, signature)
                require(result == saved["result"], "timing reconstruction changed")
            else:
                saved = load_cell(dest, job, signature)
                result = saved["result"]
                require(result["original"] == read_original(job, lock)["science"], "foreign source")
            ids.append(digest(result))
            require(result["checks"] == 4*len(p["interventions"])*(1025 if full else len(p["horizons"])),
                    "dense audit coverage")
            checks += result["checks"]
            rows.extend(dict(item, seed=job["seed"], map=job["map"]) for item in result["events"])
            seconds = saved["runtime"]["seconds"]
            total += seconds
            longest = max(longest, seconds)
            peak = max(peak, saved["runtime"]["peak_mib"])
        if progress:
            progress(job_name(job), i, len(jobs), saved)
        if i % 6 == 0 or i < 3:
            print(i, len(jobs), job_name(job), round(seconds,2), "s", flush=True)
    with batch():
        info=dict(signature=signature, units=len(ids), cells=digest(ids), forward_checks=checks,
                  evaluated=4*1025*len(rows), all=describe(rows),
                  maps={name:describe([r for r in rows if r["map"]==name]) for name in p["maps"]})
        if seed is None:
            immutable(FOLDER/"summary.json",dict(result=info,sha256=digest(info)))
    print(canonical(dict(summary=info["all"],series=digest(ids),covered=checks,computed=info["evaluated"],
                         seconds=total,longest=longest,peak=peak)))
    check_stop()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action",required=True)
    actions.add_parser("bench")
    freeze = actions.add_parser("select")
    freeze.add_argument("--available-bytes",required=True,type=int)
    run = actions.add_parser("collect")
    run.add_argument("--seed",type=int)
    run.add_argument("--fresh",action="store_true")
    args = cli.parse_args()
    check_stop()
    if args.action == "bench":
        bench()
    elif args.action == "select":
        select(args.available_bytes)
    else:
        collect(seed=args.seed, fresh=args.fresh)
    check_stop()
