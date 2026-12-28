"""Conditional precision checks for four post hoc illustrations, without new prefixes."""
from __future__ import annotations

import argparse
from math import sqrt
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.runner import remaining
from lab.storage import canonical, digest, read, write
from lab.write_records import hashes
from lab.write_view import DISPLAY, envelope
from tools.write_coupling import compare
from tools.write_reference import BASE, Discrete, ORDER, replay, require, trajectory
from tools.write_repeat_analysis import analyze_paths, squared_parts
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time
from tools.write_stress import (FOLDER as PARENT, SIZE, block_id, decode, load as load_parent,
                                packed, read_block)

FOLDER = ROOT/"runs/018"
PER_UNIT = 128
COUNTS = (16384, 8192, 4096, 2048, 1024)
SOURCES = ("docs/write-inspection.md", "tools/write_case_paths.py", "tools/write_reference.py",
           "tools/write_stress.py", "tools/write_repeat_analysis.py", "tools/write_coupling.py")
LABELS = ("largest","opposite","positive","zero")


def inputs():
    p, lock, d, signature = load_parent()
    require(d["repeats"] == PER_UNIT and p["primary"] in d["horizons"], "overlap range")
    display = envelope(ROOT/"config"/DISPLAY)
    data = display["body"]
    require(data["signature"] == lock["signature"] and len(set(data["examples"].values())) == 4,
            "expected four distinct illustrations")
    cases = {}
    for label in LABELS:
        key = data["examples"][label]
        name, seed, t = key.split("/")
        cases[label] = dict(key=key, map=name, seed=int(seed), t=int(t),
                            source=digest(data["events"][key]["source"]))
    spec = dict(study=lock["signature"], parent=signature, view=display["sha256"],
                files=hashes(SOURCES), size=PER_UNIT)
    return p, cases, spec


def generate(graph, case, first, guard):
    name, seed, t = case["map"], case["seed"], case["t"]
    before, facts, _ = trajectory(graph,seed,[t],guard)
    actions, rows = [], []
    origins = set()
    for trial in range(first,first+PER_UNIT):
        guard()
        x, y = (replay(graph,name,seed,t,before[t],facts,[128],guard,trial=trial,
                       reverse=alt,details=False) for alt in (False,True))
        require(x["source"] == y["source"], "changed starting write")
        origins.add(digest(x["source"]))
        a, b = x["numerator"][128], y["numerator"][128]
        require(a["MM"] == b["MM"] and a["RM"] == b["RM"], "M column changed")
        rows.append([*(a[k] for k in ORDER), b["MR"], b["RR"]])
        actions.append([x["first"]["action"],y["first"]["action"]])
    require(len(origins) == 1 and ("source" not in case or origins == {case["source"]}),
            "inconsistent paid write across trial IDs")
    entry = dict(t=t,source=origins.pop(),actions=actions,rows={"128":rows})
    content = dict(seed=seed,map=name,first=first,count=PER_UNIT,denominator=graph.denom,events=[entry])
    result = packed(content)
    require(decode(result) == content, "conditional block round trip")
    return result


def bench():
    p, _, spec = inputs()
    maps = read(ROOT/"config/maps.json")
    for seed in p["timing"]:
        for name in p["maps"]:
            dest = FOLDER/"timing"/f"{seed}-{name}.json"
            with batch() as guard:
                if not dest.exists():
                    case = dict(map=name,seed=seed,t=3000)
                    block = generate(Discrete(maps[name]),case,PER_UNIT+1,guard)
                    guard(probe=True)
                    trial = dict(spec=spec,seconds=guard.elapsed(),peak=guard.peak,
                                 bytes=len(canonical(block))+1024)
                    immutable(dest,trial)
                saved = read(dest)
                require(saved["spec"] == spec and saved["seconds"] < 150 and saved["peak"] < 850,
                        "timing record settings")
            print(seed,name,saved["seconds"],"s",saved["peak"],"MiB",flush=True)


def select(available):
    p, cases, spec = inputs()
    with batch() as guard:
        require(not (FOLDER/"manifest.json").exists() and 0 < available <= p["limits"]["added_bytes"],
                "already selected or bad capacity")
        cost = {}
        for name in p["maps"]:
            timings = [read(FOLDER/"timing"/f"{seed}-{name}.json") for seed in p["timing"]]
            require(all(unit["spec"] == spec and 0 < unit["seconds"] < 150 and
                        0 < unit["peak"] < 850 for unit in timings),"timing provenance")
            cost[name] = {k:max(unit[k] for unit in timings) for k in ("bytes","seconds")}
        limits = dict(seconds=.75*remaining(ROOT,600), bytes=.75*available)
        for n in COUNTS:
            count = n//PER_UNIT-1
            forecast = {k:count*sum(cost[c["map"]][k] for c in cases.values())+reserve
                        for k,reserve in (("seconds",240), ("bytes",2_000_000))}
            if all(forecast[k] <= limits[k] for k in forecast):
                meta = dict(schema="paid-write-examples/1",exploratory=True,frozen=utc_offset_time(),
                            spec=spec, cases=cases, repeats=n,h=128, inherited=PER_UNIT,
                            forecast=forecast,limits=limits)
                guard()
                immutable(FOLDER/"manifest.json",dict(design=meta, signature=digest(meta)))
                print(canonical(dict(n=n,positions=list(cases),limits=limits,forecast=forecast)))
                return
        raise ValueError("insufficient reserve, retain the prior 128 pairs")


def load():
    _, cases, spec = inputs()
    saved = read(FOLDER/"manifest.json")
    d = saved["design"]
    require(saved["signature"] == digest(d) and d["spec"] == spec and d["cases"] == cases and
            d["repeats"] in COUNTS and d["inherited"] == PER_UNIT, "example design mismatch")
    return d, saved["signature"]


def schedule(d):
    for first in range(PER_UNIT+1, d["repeats"]+1, PER_UNIT):
        for key in LABELS:
            yield key, first


def tag(label, first):
    return f"{label}-{first:05d}"


def load_case(path, signature, case, first):
    stored = read(path)
    result, costs = stored["result"], stored["runtime"]
    require(stored["signature"] == signature and stored["checksum"] == digest([signature,result,costs]),
            "invalid example checksum")
    compact = result["compact"]
    require(compact["count"] == PER_UNIT and compact["first"] == first and
            (compact["map"],compact["seed"]) == (case["map"],case["seed"]) and
            compact["events"][0]["source"] == case["source"] and compact["events"][0]["t"] == case["t"],
            "invalid trial or origin")
    return stored


def collect(*, progress=None):
    d, signature = load()
    jobs = list(schedule(d))
    layouts = read(ROOT/"config/maps.json")
    for i, (label,first) in enumerate(jobs,1):
        case = d["cases"][label]
        name = tag(label,first)
        file = FOLDER/"cells"/(name+".json")
        with batch() as guard:
            if not file.exists():
                stamp = utc_offset_time()
                result = generate(Discrete(layouts[case["map"]]),case,first,guard)
                guard(probe=True)
                cost = dict(started=stamp,seconds=guard.elapsed(),peak_mib=guard.peak)
                write(file,dict(signature=signature,result=result,runtime=cost,
                                checksum=digest([signature,result,cost])))
            saved = load_case(file,signature,case,first)
        if progress:
            progress(name,i,len(jobs),saved)
        if i <= 2 or i % 12 == 0 or i == len(jobs):
            print(i,len(jobs),name,saved["runtime"]["seconds"],"s",flush=True)
    check_stop()


def read_samples(d, signature, label, guard):
    case = d["cases"][label]
    seed, name, t = case["seed"],case["map"],case["t"]
    denom = BASE**read(ROOT/"config/maps.json")[name]["limit"]
    rows, actions, ids = [], [], []
    for size, begin, end in [(SIZE,1,PER_UNIT), (PER_UNIT,PER_UNIT+1,d["repeats"])]:
        for first in range(begin,end+1,size):
            guard()
            if size == SIZE:
                path = PARENT/"cells"/(block_id(seed,name,first)+".json")
                raw = read_block(path,d["spec"]["parent"],seed,name,first)
            else:
                file = FOLDER/"cells"/(tag(label,first)+".json")
                raw = load_case(file,signature,case,first)
            ids.append(raw["result"]["integer_sha256"])
            body = decode(raw["result"])
            entry, = (r for r in body["events"] if r["t"] == t)
            require(body["denominator"] == denom and entry["source"] == case["source"] and
                    len(rows)+1 == first and len(entry["rows"]["128"]) == size == len(entry["actions"]),
                    "wrong prefix or missing trial")
            rows.extend(entry["rows"]["128"])
            actions.extend([[a if a is not None and a<=128 else None for a in pair] for pair in entry["actions"]])
    require(len(rows) == len(actions) == d["repeats"], "incomplete conditional sample")
    return rows, actions, denom, digest(ids)


def conditional(rows, actions, denominator):
    stats = analyze_paths(rows,actions,denominator,128)
    n = len(rows)
    d, f, e = [], [], []
    for mm,mr,rm,rr in rows:
        d.append(2*(mm-rr))
        f.append(mm+mr-rm-rr)
        e.append(mm+rm-mr-rr)
    estimates = {"D":d,"F":f,"E":e,"abs_E":list(map(abs,e))}
    stderr = {k:sqrt(squared_parts(v,2*denominator)["within_variance"]/n)
              for k,v in estimates.items()}
    counts = {k:round(n*stats[k]) for k in ("positive_D","negative_D","zero_D","large","opposite","action")}
    counts["small_D"] = n-sum(counts[k] for k in ("positive_D","negative_D","zero_D"))
    require(abs(stderr["E"]-stats["conditional_se"]) < 1e-12 and counts["small_D"] >= 0,
            "Monte Carlo SE or count")
    return dict(means=stats,monte_carlo_se=stderr,counts=counts)


def summarize():
    d, signature = load()
    expected = {tag(label,first)+".json" for label,first in schedule(d)}
    require({p.name for p in (FOLDER/"cells").glob("*.json")} == expected, "different set of trials")
    results = {}
    previous = read(PARENT/"analysis/h128.json")
    require(digest(previous["result"]) == previous["sha256"] and
            previous["result"]["signature"] == d["spec"]["parent"], "different baseline")
    for label, case in d["cases"].items():
        with batch() as guard:
            rows, actions, denominator, sha = read_samples(d,signature,label,guard)
            a = [r[:4] for r in rows]
            b = [[r[i] for i in (0,4,2,5)] for r in rows]
            prior = previous["result"]["positions"][case["key"]]
            record = dict(key=case["key"],data=sha,difference=compare(a,b,denominator))
            for arm, values, times in zip(("primary","reverse"), (a,b), zip(*actions),strict=True):
                require(analyze_paths(values[:PER_UNIT],times[:PER_UNIT],denominator,128) == prior[arm],
                        "first 128 paths do not reproduce the exploratory census")
                guard()
                record[arm] = conditional(values,times,denominator)
            results[label] = record
            chosen = record["primary"]
        print(canonical(dict(case=case["key"],n=d["repeats"],counts=chosen["counts"],
                             se=chosen["monte_carlo_se"],means={k:chosen["means"][k]
                             for k in ("D","F","E","abs_E","abs_mean_E")})),flush=True)
    summary = dict(signature=signature,exploratory=True, prior=previous["sha256"],
                   n=d["repeats"],inherited=PER_UNIT,positions=results)
    with batch():
        immutable(FOLDER/"summary.json",dict(result=summary,sha256=digest(summary)))


def verify_examples():
    """Independently check the first, middle and last appended trial of each illustration."""
    from lab.learn import Learning, Trainer
    from lab.world import boards
    from lab.write_fork import C1
    from lab.write_grid import prefix
    from lab.write_records import locked_plan
    from lab.write_replay import run_event
    p, _ = locked_plan(training=True)
    d, signature = load()
    stored = read(FOLDER/"summary.json")
    require(digest(stored["result"]) == stored["sha256"] and
            stored["result"]["signature"] == signature, "check example summary identity")
    ids = [PER_UNIT+1, (d["repeats"]+PER_UNIT)//2, d["repeats"]]
    largest = 0.
    count = 0
    for label, case in d["cases"].items():
        with batch() as guard:
            rows, actions, denom, sha = read_samples(d,signature,label,guard)
            require(stored["result"]["positions"][label]["data"] == sha, "path list changed")
            trainer = Trainer(boards()[case["map"]], case["seed"], Learning(**p["learning"]), C1)
            start = prefix(trainer,case["t"],guard)
            for i in ids:
                for alt, columns in enumerate(((0,1,2,3),(0,4,2,5))):
                    item = run_event(start,case["map"],case["seed"],[0,128],guard,trial=i,
                                     reverse=bool(alt),backwards=True)
                    require(digest(item["source"]) == case["source"] and
                            item["first"]["action"] == actions[i-1][alt], "primary case alignment")
                    for key, column in zip(ORDER,columns,strict=True):
                        diff = abs(item["points"][-1][key]-rows[i-1][column]/denom)
                        largest = max(largest,diff)
                        count += 1
            require(largest <= p["tolerance"], "case probability mismatch")
        print(label, ids, largest, flush=True)
    with batch():
        receipt = dict(signature=signature,summary=stored["sha256"],ids=ids,
                       probability_checks=count,max_error=largest)
        immutable(FOLDER/"reference.json",dict(result=receipt,sha256=digest(receipt)))
    print(canonical(receipt))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action",required=True)
    actions.add_parser("bench")
    choose = actions.add_parser("select")
    choose.add_argument("--available-bytes",required=True,type=int)
    actions.add_parser("collect")
    actions.add_parser("summary")
    actions.add_parser("verify")
    args = cli.parse_args()
    check_stop()
    if args.action == "select":
        select(args.available_bytes)
    else:
        {"bench":bench,"collect":collect,"summary":summarize,"verify":verify_examples}[args.action]()
    check_stop()
