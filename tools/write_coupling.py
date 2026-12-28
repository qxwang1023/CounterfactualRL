"""Finite-sample paired-path diagnostics for repeated futures, using integer win counts."""
from __future__ import annotations

from bisect import bisect_left
from itertools import accumulate
from math import fsum, sqrt

from tools.write_reference import require


def all_pairs(a, b):
    """Sum |x-y| over the Cartesian product without constructing n squared pairs."""
    ys = sorted(b)
    cumulative = list(accumulate(ys, initial=0))
    total = 0
    for x in a:
        i = bisect_left(ys, x)
        total += x*i-cumulative[i] + cumulative[-1]-cumulative[i]-x*(len(ys)-i)
    return total


def reordering(left, right):
    """Artificial re-pairings, for interpretation only. The estimand is E=A-B."""
    n = len(left)
    require(n == len(right) and n >= 2, "pair count")
    a, b = sorted(left), sorted(right)
    minimum = sum(abs(x-y) for x, y in zip(a, b))
    maximum = sum(abs(x-y) for x, y in zip(a, reversed(b)))
    paired = sum(abs(x-y) for x, y in zip(left, right))
    signed = sum(left)-sum(right)
    independent = all_pairs(left, right)
    require(abs(signed) <= minimum <= paired <= maximum, "rearrangement bounds")
    require(minimum*n <= independent <= maximum*n, "Cartesian bound")
    require(signed == sum(x-y for x, y in zip(a, reversed(b))), "signed sum changed")
    return signed, paired, minimum, maximum, independent


def paired_summary(rows, denom):
    """Each row is MM, MR, RM, RR in exact units of 1/denom."""
    n = len(rows)
    scale = 2*denom
    a, b, d, f = [], [], [], []
    for mm, mr, rm, rr in rows:
        require(max(mm, mr, rm, rr) <= denom and min(mm, mr, rm, rr) >= 0, "win count")
        a.append(mm+rm)
        b.append(mr+rr)
        d.append(2*(mm-rr))
        f.append(mm+mr-rm-rr)
        require(a[-1]-b[-1] == d[-1]-f[-1], "contrast identity")
    signed, paired, low, high, independent = reordering(a, b)
    e = [x-y for x, y in zip(a, b)]
    result = dict(D=sum(d)/(scale*n), F=sum(f)/(scale*n), E=signed/(scale*n),
                  abs_E=paired/(scale*n), abs_mean_E=abs(signed)/(scale*n),
                  lower=low/(scale*n), upper=high/(scale*n), independent=independent/(scale*n*n),
                  large=sum(20*abs(v) >= scale for v in e)/n,
                  opposite=sum(min(abs(x), abs(y))*100 >= scale and x*y < 0 for x, y in zip(d, f))/n,
                  conditional_se=sqrt((n*sum(v*v for v in e)-signed*signed)/(scale**2*n*n*(n-1))))
    for k, xs in (("D", d), ("F", f), ("E", e)):
        result["positive_"+k] = sum(100*v >= scale for v in xs)/n
        result["negative_"+k] = sum(100*v <= -scale for v in xs)/n
        result["zero_"+k] = sum(abs(v)*10**12 <= scale for v in xs)/n
    for label, values in (("odd", e[::2]), ("even", e[1::2])):
        result[label+"_abs_E"] = sum(abs(x) for x in values)/(len(values)*scale)
        result[label+"_abs_mean_E"] = abs(sum(values))/(len(values)*scale)
    return result


def compare(rows, alt, denom):
    """Compare actual couplings at matched trial IDs. Do not permute columns here."""
    changes = delta = flips = 0
    for (mm, mr, rm, rr), (x, y, u, v) in zip(rows, alt, strict=True):
        require((mm, rm) == (x, u), "factual column changed across couplings")
        gap = abs(mr+rr-y-v)
        changes += int(gap*10**12 > 2*denom)
        delta += gap
        d, new_d = mm-rr, x-v
        flips += int(min(abs(d), abs(new_d))*100 >= denom and d*new_d < 0)
    return dict(changed_E=changes/len(rows), opposite_D=flips/len(rows),
                mean_abs_delta_E=delta/(2*denom*len(rows)))


def summarize(items):
    """Average matched events. The caller checks a complete, equal-weight grid."""
    n = len(items)
    require(n and all(item.keys() == items[0].keys() for item in items), "nonuniform fields")
    return {key: fsum(item[key] for item in items)/n for key in items[0]}
