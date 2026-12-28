"""Score each signed gap using directions learned from other future IDs. No new training."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import digest, read, canonical
from lab.write_records import hashes
from lab.write_view import envelope, DISPLAY, event_key
from tools.check_write_conditioning import read_unit, summary, ARMS
from tools.check_write_estimates import bootstrap, sample_indices
from tools.write_reference import require
from tools.write_runtime import check_stop, batch, immutable
from tools.write_stress import FOLDER, SIZE, load
from tools import write_case_paths as cases

SOURCES = ("docs/write-split.md", "tools/check_write_split.py", "tools/check_write_conditioning.py",
           "tools/check_write_estimates.py", "tools/write_case_paths.py")
TARGET = ROOT / ".local/write-split/summary.json"
METRICS = ("abs_E", "abs_mean_E", "odd_even", "leave_one")


def sign(x):
    return int(x > 0) - int(x < 0)


def scores(values):
    n = len(values)
    require(n > 1 and n % 2 == 0 and all(type(x) is int for x in values), "even integer sample")
    a, b = sum(values[::2]), sum(values[1::2])
    total = a + b
    path = sum(map(abs, values))
    joint = abs(total)
    split = sign(a)*b + sign(b)*a
    leave = sum(sign(total-x)*x for x in values)
    # Confirm using the loss vs a sign estimated on all IDs, including the held-out ID.
    loss = sum(abs(x)*(2 if total*(total-x) < 0 else 1) for x in values
               if total*(total-x) <= 0)
    require(leave == joint-loss, "leave-one decomposition")
    require(split == (joint if a*b > 0 else -abs(a)-abs(b) if a*b < 0 else 0), "half identity")
    require(-path <= min(split, leave) <= max(split, leave) <= joint <= path, "score bounds")
    return dict(abs_E=path, abs_mean_E=joint, odd_even=split, leave_one=leave)


def errors(rows, side, den):
    require(side in ARMS and den > 0, "invalid pair")
    out = []
    for mm,m1,rm,r1,m2,r2 in rows:
        mr,rr = (m1,r1) if side == "primary" else (m2,r2)
        require(0 <= min(mm,mr,rm,rr) <= max(mm,mr,rm,rr) <= den, "invalid probability")
        out.append((mm-mr)+(rm-rr))
    return out


def compare(values, den, expected, tol):
    result = scores(values)
    scale = len(values)*2*den
    for key in ("abs_E", "abs_mean_E"):
        require(abs(result[key]/scale-expected[key]) <= tol, "position score differs")
    require(abs(sum(values)/scale-expected["E"]) <= tol, "position E differs")
    return result


def estimate(seeds, totals, scale, original, draws, guard, tol):
    require(len(totals) == len(seeds) and all(totals[s]["n"] == 9 for s in seeds), "seed balance")
    row = {}
    for key in METRICS:
        data = [totals[s][key] for s in seeds]
        mean, ci = sum(data)/scale, bootstrap(data,draws,scale,guard)
        if key in ("abs_E","abs_mean_E"):
            require(abs(mean-original["mean"][key]) <= tol and all(abs(x-y) <= tol for x,y in
                    zip(ci,original["ci95"][key],strict=True)), "different previous interval")
        row[key] = dict(mean=mean, ci95=ci)
    return row


def run(verify):
    check_stop()
    with batch() as guard:
        p,lock,spec,sig = load()
        seeds,hs,n = spec["training"], spec["horizons"], spec["repeats"]
        view = envelope(ROOT/"config"/DISPLAY)["body"]
        design,case_id = cases.load()
        larger = summary(cases.FOLDER/"summary.json")
        earlier = {h:summary(FOLDER/"analysis"/f"h{h}.json") for h in hs}
        require(view["signature"] == lock["signature"] and hs == [16,128,512] and
                n == 128 and len(seeds) == 64 and larger["n"] == 8192 and
                all(s["signature"] == sig for s in earlier.values()) and
                larger["signature"] == case_id and larger["inherited"] == n and
                larger["prior"] == digest(earlier[128]), "scope changed")
        sources = hashes(SOURCES)
        units = {name:600**view["maps"][name]["limit"] for name in p["maps"]}
        big = max(units.values())
        tol = p["tolerance"]
        sums = {(h,side):defaultdict(Counter) for h in hs for side in ARMS}
        ids, examples = [], {}
    for seed in seeds:
        for name,den in units.items():
            with batch() as guard:
                rows = defaultdict(list)
                for first in range(1,n+1,SIZE):
                    guard()
                    entries,sha = read_unit(seed,name,first,sig,den,p,view["events"])
                    ids.append(sha)
                    for entry in entries:
                        key = event_key(name,seed,entry["t"])
                        for h in hs:
                            group = rows[h,key]
                            require(len(group) == first-1, "missing or duplicate ID")
                            group.extend(entry["rows"][str(h)])
                require(len(rows) == 9, "missing position or horizon")
                for (h,key),data in rows.items():
                    guard()
                    require(len(data) == n and big % den == 0, "position size")
                    if h == 128 and key in view["examples"].values():
                        examples[key] = digest(data)
                    for side in ARMS:
                        ref = earlier[h]["positions"][key][side]
                        result = compare(errors(data,side,den),den,ref,tol)
                        row = sums[h,side][seed]
                        row["n"] += 1
                        for k,x in result.items():
                            row[k] += x*(big//den)
    with batch() as guard:
        require(all(digest(ids) == x["cells"] for x in earlier.values()), "grid mismatch")
        draws = sample_indices(p,seeds,guard)
    grids = {}
    for h in hs:
        grids[str(h)] = {}
        for side in ARMS:
            with batch() as guard:
                grid = earlier[h]["estimates"][side]
                grids[str(h)][side] = estimate(seeds, sums[h,side], len(seeds)*9*n*2*big,
                                               grid,draws,guard,tol)
    illustrated = {}
    for label,case in design["cases"].items():
        with batch() as guard:
            key = case["key"]
            rows,_,den,sha = cases.read_samples(design,case_id,label,guard)
            ref = larger["positions"][label]
            require(len(rows) == larger["n"] and digest(rows[:n]) == examples[key] and
                    sha == ref["data"] and key == ref["key"], "different illustrative path IDs")
            illustrated[key] = {}
            for side in ARMS:
                guard()
                values = errors(rows,side,den)
                before = compare(values[:n],den,earlier[128]["positions"][key][side],tol)
                full = compare(values,den,ref[side]["means"],tol)
                held = sign(sum(values[:n]))*sum(values[n:])/(2*den*(len(values)-n))
                illustrated[key][side] = dict(first={k:v/(2*den*n) for k,v in before.items()},
                    all={k:v/(2*den*len(values)) for k,v in full.items()}, first_sign_on_added=held)
    with batch() as guard:
        require(set(illustrated) == set(examples) and hashes(SOURCES) == sources, "incomplete audit")
        result = dict(post_hoc=True, study=lock["signature"], sources=sources, census=sig,
                      units=len(ids), cells=digest(ids), training=len(seeds), n=n, groups=grids,
                      example_n=larger["n"], cases=digest(larger), illustrations=illustrated)
        receipt = dict(result=result,sha256=digest(result))
        if not verify:
            immutable(TARGET,receipt)
        require(read(TARGET) == receipt, "different split audit")
    check_stop()
    print(canonical(dict(sha256=receipt["sha256"], groups=grids, examples={
        k:v["primary"]["first_sign_on_added"] for k,v in illustrated.items()})))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify",action="store_true")
    run(cli.parse_args().verify)
