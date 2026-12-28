"""Post hoc accounting of the error lost by averaging the two fixed-record contrasts.

With --integer, cross-check the entire portable audit against the separate 014
integer reconstruction. Without it, this diagnostic only needs the source archive.
"""
from __future__ import annotations

from collections import Counter
from math import fsum
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest
from lab.write_view import payload, require, event_key
from tools.write_runtime import Guard, check_stop


def one(d, fm, fr, unit):
    """All decisions use unrounded values. A, E, C satisfy A=|E|+C."""
    off_m, off_r = d-fm, d-fr
    signed_twice = off_m+off_r
    magnitude_twice = abs(off_m)+abs(off_r)
    c = min(abs(off_m), abs(off_r)) if off_m*off_r < 0 else 0
    require(abs(magnitude_twice-abs(signed_twice)-2*c) <= 1e-12*unit, "cancellation identity")
    material = lambda x: 100*abs(x) >= unit
    zero = lambda x: 10**12*abs(x) <= unit
    crossed = lambda a,b: material(a) and material(b) and a*b < 0
    return dict(abs_EM=abs(off_m)/unit, abs_ER=abs(off_r)/unit,
                average_single=magnitude_twice/(2*unit), abs_E=abs(signed_twice)/(2*unit),
                cancel=c/unit, D=d/unit, FM=fm/unit, FR=fr/unit,
                counts=dict(nonzero_cancellation=not zero(c), opposite_errors=crossed(off_m,off_r),
                            opposite_locks=crossed(fm,fr),
                            material_cancellation=material(c),
                            concealed=material(c) and 10**12*abs(signed_twice) <= 2*unit,
                            single_large=max(abs(off_m),abs(off_r))*20 >= unit,
                            both_large=min(abs(off_m),abs(off_r))*20 >= unit,
                            large=abs(signed_twice)*20 >= 2*unit,
                            mean_single_large=magnitude_twice*20 >= 2*unit,
                            missed_m=material(d) and not material(fm),
                            missed_r=material(d) and not material(fr),
                            missed_mean=material(d) and abs(fm+fr)*100 < 2*unit,
                            missed_both=material(d) and not material(fm) and not material(fr),
                            invisible=material(d) and zero(fm) and zero(fr),
                            large_invisible=abs(d)*20 >= unit and zero(fm) and zero(fr)))


def aggregate(samples, tol):
    first = next(iter(samples.values()))
    n = len(samples)
    mean = {k:fsum(r[k] for r in samples.values())/n for k in first if k != "counts"}
    counts = Counter()
    for row in samples.values():
        counts.update(row["counts"])
    require(abs(mean["average_single"]-mean["abs_E"]-mean["cancel"]) <= tol, "wrong pooled order")
    require(counts["opposite_errors"] == counts["material_cancellation"], "threshold mismatch")
    top = max(sorted(samples), key=lambda k: samples[k]["cancel"])
    examples = {k:{name:r[name] for name in ("D","FM","FR","abs_E","cancel")}
                for k,r in samples.items() if r["counts"]["material_cancellation"]}
    worst = dict(key=top, row=samples[top]) if samples[top]["cancel"] > tol else None
    return dict(n=n,mean=mean,counts=dict(counts),worst=worst,material_examples=examples)


def audit(data, guard, *, integer=False):
    plan = data["plan"]
    require((plan["material"],plan["tail"],plan["tolerance"]) == (.01,.05,1e-12),
            "different registered criteria")
    reference = {}
    if integer:
        from lab.write_records import locked_plan
        from tools.check_write_estimates import exact_cells
        p, lock = locked_plan()
        exact, unit = exact_cells(p,lock,"main",guard)
        for (seed,name,t,h),r in exact.items():
            reference[event_key(name,seed,t),h] = one(r["D"],r["FM"],r["FR"],unit)
    output = {}
    seen = checked = 0
    error = 0.
    for h in plan["horizons"]:
        samples = {}
        for key,e in data["events"].items():
            if seen % 64 == 0:
                guard()
            y, = [r for r in e["points"] if r["h"] == h]
            row = one(y["MM"]-y["RR"], y["MM"]-y["RM"], y["MR"]-y["RR"], 1)
            if integer:
                ref = reference[key,h]
                require(row["counts"] == ref["counts"], "floating classification differs "+key)
                error = max(error,*(abs(v-ref[k]) for k,v in row.items() if k != "counts"))
                checked += 1
            samples[key] = row
            seen += 1
        groups = {}
        for layout in ("all",*plan["maps"]):
            subset = {k:r for k,r in samples.items() if layout == "all" or k.startswith(layout+"/")}
            g = aggregate(subset,plan["tolerance"])
            stats = data["groups"][str(h)][layout]
            require(g["n"] == stats["events"] and g["counts"]["large"] == stats["counts"]["large"],
                    "unbalanced cancellation table")
            for field in ("abs_EM","abs_ER","abs_E","D","FM","FR"):
                require(abs(g["mean"][field]-stats["mean"][field]) <= plan["tolerance"],
                        "different primary means")
            groups[layout] = g
        output[str(h)] = groups
    require(error <= plan["tolerance"] and (not integer or checked == len(reference)),
            "integer coverage or accuracy")
    return dict(post_hoc=True, design=data["signature"], rows=seen, integer_rows=checked,
                max_difference=error if integer else None, sha256=digest(output), groups=output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--integer",action="store_true",help="also require original 012 and 014 records")
    cli.add_argument("--compact",action="store_true",help="print only the overall registered horizons")
    opt = cli.parse_args()
    guard = Guard()
    result = audit(payload(),guard,integer=opt.integer)
    if opt.compact:
        result["groups"] = {h:dict(mean=groups["all"]["mean"], counts=groups["all"]["counts"])
                            for h,groups in result["groups"].items()}
    guard(probe=True)
    print(canonical(result))
    check_stop()
