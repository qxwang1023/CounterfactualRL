"""Use common future IDs to measure Monte Carlo uncertainty in the four illustrative cases."""
from __future__ import annotations

import argparse
from math import sqrt
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.storage import canonical, digest, read
from lab.write_records import hashes
from tools.write_case_paths import FOLDER, LABELS, PER_UNIT, load, read_samples
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable

FILES = ("docs/write-case-pairs.md", "tools/check_write_case_pairs.py", "tools/write_case_paths.py")
OUT = ROOT/".local/write-case-pairs/summary.json"
FIELDS = ("D","F","E","abs_E")


def paired(x,y,scale):
    """Means, Monte Carlo errors and covariance. Keep all centered sums in integer units."""
    n = len(x)
    require(n == len(y) and n >= 2 and scale > 0, "paired observations")
    change = [b-a for a,b in zip(x,y)]
    def centered(a,b):
        return n*sum(u*v for u,v in zip(a,b))-sum(a)*sum(b)
    vx,vy,vxy,vz = centered(x,x),centered(y,y),centered(x,y),centered(change,change)
    require(vz == vx+vy-2*vxy and min(vx,vy,vz)>=0 and vxy**2<=vx*vy, "paired variance")
    den = n*n*(n-1)*scale**2
    def report(numbers,amount):
        return dict(mean=sum(numbers)/(scale*n), se=sqrt(amount/den))
    return dict(primary=report(x,vx), reverse=report(y,vy), delta=report(change,vz),
                covariance_means=vxy/den, equal=sum(a==b for a,b in zip(x,y)))


def differences(rows,den,guard):
    """Rows are MM, MR1, RM, RR1, MR2, RR2. Recompute both contrasts."""
    pairs = {k:([],[]) for k in FIELDS}
    for i,(mm,mr,rm,rr,mrx,rrx) in enumerate(rows):
        if i%512==0:
            guard()
        require(0<=min(rows[i])<=max(rows[i])<=den,"probability")
        for col,(u,v) in enumerate(((mr,rr),(mrx,rrx))):
            d = 2*(mm-v)
            e = mm+rm-u-v
            f = mm-rm+u-v
            require(d-f==e, "contrast")
            for key,value in zip(FIELDS,(d,f,e,abs(e)),strict=True):
                pairs[key][col].append(value)
        require(pairs["D"][1][-1]-pairs["D"][0][-1]==2*(rr-rrx), "shared M column")
    return pairs


def reversal(x,y,scale):
    a,b = sum(x),sum(y)
    return a*b<0 and min(abs(a),abs(b))*100>=scale*len(x)


def report(pairs,unit,split,guard):
    size = len(pairs["D"][0])
    require(size>split>1 and size%split==0 and
            all(len(x)==len(y)==size for x,y in pairs.values()), "incomplete case batches")
    groups = {}
    for k,slice_ in (("first",slice(0,split)),("added",slice(split,None)),("all",slice(None))):
        sub = {}
        for name,(a,b) in pairs.items():
            guard()
            sub[name] = paired(a[slice_],b[slice_],unit)
        x,y = (v[slice_] for v in pairs["D"])
        sub.update(n=len(x),opposite_D_means=reversal(x,y,unit))
        groups[k] = sub
    x,y = pairs["D"]
    flips = [i+1 for i in range(split,size,split) if reversal(x[i:i+split],y[i:i+split],unit)]
    groups["blocks"] = dict(size=split,n=size//split-1,opposite=len(flips),starts=flips)
    return groups


def run(verify):
    check_stop()
    with batch() as guard:
        design,sig = load()
        previous = read(ROOT/"runs/016/analysis/h128.json")
        full = read(FOLDER/"summary.json")
        for record in (previous,full):
            require(record["sha256"]==digest(record["result"]),"case record checksum")
        data = full["result"]
        require(data["signature"]==sig and data["prior"]==previous["sha256"] and
                data["inherited"]==PER_UNIT==128 and data["n"]==design["repeats"] and
                set(data["positions"])==set(LABELS),"case study identity")
        code = hashes(FILES)
    results = {}
    maximum = 0.
    for label in LABELS:
        with batch() as guard:
            raw,_,den,signature = read_samples(design,sig,label,guard)
            saved = data["positions"][label]
            key = saved["key"]
            require(key==design["cases"][label]["key"] and signature==saved["data"],"case identity")
            prev = previous["result"]["positions"][key]
            pairs = differences(raw,den,guard)
            out = report(pairs,2*den,PER_UNIT,guard)
            for k in FIELDS:
                for side in ("primary","reverse"):
                    old = out["first"][k][side]
                    new = out["all"][k][side]
                    maximum = max(maximum,abs(old["mean"]-prev[side][k]),
                                  abs(new["mean"]-saved[side]["means"][k]),
                                  abs(new["se"]-saved[side]["monte_carlo_se"][k]))
            require(maximum<=1e-12,"stored means or uncertainty differ")
            results[key] = out
    with batch() as guard:
        require(hashes(FILES)==code,"changed analysis")
        record = dict(source=full["sha256"],files=code,post_hoc=True,cases=results,
                      joint_checks=len(results)*len(FIELDS)*2*3,max_abs=maximum)
        output = dict(result=record,sha256=digest(record))
        if not verify:
            immutable(OUT,output)
        require(read(OUT)==output,"different case comparison")
        guard(probe=True)
    check_stop()
    print(canonical(dict(sha256=output["sha256"],error=maximum,
        results={k:dict(n=r["all"]["n"],D=r["all"]["D"],additional=r["added"]["D"]["delta"],
                        blocks=r["blocks"]["n"],opposite=r["blocks"]["opposite"])
                 for k,r in results.items()})))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify",action="store_true")
    run(cli.parse_args().verify)
