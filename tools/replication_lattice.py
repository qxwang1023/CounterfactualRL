"""Bound the ideal empirical bootstrap percentiles without drawing another sample.

Supplement to the 20,000 paired draws. Quantize whole-seed errors, square their
probability polynomial with downward integer rounding, and bound lost mass.
The public calculations use no model code or original run directories.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import checked, opening, pack, read_panel
from lab.storage import digest, write
from tools.write_reference import require
from tools.write_runtime import Guard, check_stop

GRID = 10_000                 # one tick = 0.01 percentage point
SCALE = 1 << 48
WIDTH = 13                    # 104 bits, exceeding the largest coefficient 2**96
CAP = 300                     # inspect sums through a mean of 3 percentage points
EPS = Fraction(1,100_000)
RADIUS = Fraction(7,64)
QUANTILES = (Fraction(1,40),Fraction(39,40))
LIMITS = {"short":16,"medium":20,"long":25}
PUBLIC = ROOT / "config/replication-lattice.json"


def square(values, missing, cap, guard):
    """Nonnegative truncated square. In every prefix the mass lost is at most missing/SCALE."""
    guard()
    require(values and min(values)>=0 and sum(values)<=SCALE and missing>=0,
            "polynomial mass or signs")
    size = min(2*len(values)-1,cap+1)
    raw = b"".join(x.to_bytes(WIDTH,"little") for x in values)
    number = int.from_bytes(raw,"little")
    # The sum of ALL product coefficients is at most SCALE**2. Thus none
    # can carry into a neighbouring base-2**104 digit of this product.
    packed = (number*number).to_bytes(WIDTH*(2*len(values)-1),"little")
    guard()
    result = [int.from_bytes(packed[k+6:k+WIDTH],"little") for k in range(0,size*WIDTH,WIDTH)]
    # Two inputs, each losing at most missing/SCALE. Each retained
    # coefficient is rounded down by less than one additional unit.
    error = 2*missing+size
    require(sum(result)<=SCALE and error<SCALE,"rounding allowance")
    return result,error


def accumulate(ticks, cap, guard):
    """Draw n training seeds independently with replacement, using a power-of-two n."""
    n = len(ticks)
    require(n>1 and n&(n-1)==0 and SCALE%n==0 and min(ticks)>=0 and max(ticks)<=cap,
            "unsupported sample or cutoff")
    weights = Counter(ticks)
    values = [weights[k]*(SCALE//n) for k in range(max(ticks)+1)]
    error = 0
    history = []
    size = 1
    while size < n:
        values,error = square(values,error,cap,guard)
        # Zero high coefficients can be dropped exactly from the rounded polynomial.
        # Their deficits are already included in error. Never trim the low end.
        while len(values)>1 and not values[-1]:
            values.pop()
        size *= 2
        history.append(dict(draws=size,degree=len(values)-1,retained=sum(values),missing_bound=error))
    return values,error,history


def inverse(values, error, q, maximum):
    """Lower and upper integer bounds for the left-continuous quantile function."""
    require(0 < q < 1 and maximum >= len(values)-1,"quantile input")
    left = None
    mass = 0
    target = q.numerator*SCALE
    for k,value in enumerate(values):
        mass += value
        if left is None and (mass+error)*q.denominator >= target:
            left = k
        if mass*q.denominator >= target:
            return left,k
    return (len(values) if left is None else left),maximum


def exact_seeds(data,seeds):
    """Every seed supplies all nine observations as a single exact rational."""
    output = []
    maximum = 600**25
    for s in seeds:
        total = 0
        for name,h in LIMITS.items():
            den = 600**h
            for t in (1500,3000,4500):
                row = data[f"{name}/{s}/{t}"]
                require(len(row)==4 and all(type(v) is int and 0<=v<=den for v in row),
                        "invalid integer observation")
                a,b,c,d = row
                total += abs((a-b)+(c-d))*(maximum//den)
        output.append(Fraction(total,18*maximum))
    return output


def envelope(xs, guard):
    n = len(xs)
    require(n==512 and min(xs)>=0 and max(xs)<=1, "whole training seeds")
    # For a residual in [0,1), the one-sided deviation bound is
    # exp(-2*n*r**2) < exp(-12) < (3/8)**12 < 1/100000.
    require(2*n*RADIUS**2>12 and Fraction(3,8)**12<EPS,"one-sided rounding tail")
    ticks = [int(x*GRID) for x in xs]
    residual = sum((x*GRID-y for x,y in zip(xs,ticks,strict=True)),Fraction())/n
    require(0<=residual<1,"floor residual")
    values,error,history = accumulate(ticks,CAP*n,guard)
    bounds = []
    for q in QUANTILES:
        pair = inverse(values,error,q,n*max(ticks))
        early = inverse(values,error,q-EPS,n*max(ticks))[0]
        late = inverse(values,error,q+EPS,n*max(ticks))[1]
        direct_lo,direct_hi = Fraction(pair[0],n),Fraction(pair[1],n)+1
        lo = max(direct_lo,Fraction(early,n)+residual-RADIUS)/GRID
        hi = min(direct_hi,Fraction(late,n)+residual+RADIUS)/GRID
        require(0<=lo<=hi,"empty quantile envelope")
        # Six decimal places in pp, using outward rounding on exact fractions.
        floor = (lo*10**8)//1
        ceiling = -((-hi*10**8)//1)
        bounds.append(dict(q=str(q),direct=list(pair),expanded=[early,late],
                           micro_pp=[floor,ceiling]))
    return dict(ticks_per_unit=GRID,scale=SCALE,residual=str(residual),epsilon=str(EPS),
                radius=str(RADIUS),cap=CAP*n,history=history,quantiles=bounds)


def compute(guard=None):
    check_stop()
    if guard is None:
        guard = Guard()
    _, _, selected, sig = opening()
    evidence = read_panel("reference")
    seeds = selected["training"]
    require(9*len(seeds)==len(evidence["events"]), "reference cohort")
    exact = exact_seeds(evidence["events"],seeds)
    result = envelope(exact,guard)
    guard()
    return dict(schema="paid-write-quantiles/1",signature=sig,panel=digest(evidence),seeds=len(seeds),
                mean=str(sum(exact)/len(exact)),result=result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--create",action="store_true",help="store initial diagnostic if missing")
    args = p.parse_args()
    guard = Guard()
    result = compute(guard)
    guard(probe=True)
    if args.create and not PUBLIC.exists():
        write(PUBLIC,pack(result))
    require(checked(PUBLIC)==result,"empirical quantile envelopes")
    for row in result["result"]["quantiles"]:
        a,b = row["micro_pp"]
        print(f"Quantile {row['q']} in [{a/1e6:.6f}, {b/1e6:.6f}] pp")
    print(f"Conditional on the 512 seeds. Fixed 20,000-draw decision unchanged. "
          f"{guard.elapsed():.2f}s, peak {guard.peak:.2f} MiB.")


if __name__ == "__main__":
    main()
