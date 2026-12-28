"""Read-only, integer cross-check of 014/016 repeated-future intervals and finite-pair bounds."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest
from lab.write_view import payload
from tools.check_write_conditioning import read_unit, summary
from tools.write_reference import require
from tools.write_runtime import batch, check_stop
from tools.write_stress import FOLDER, SIZE, load

DELTA = ("D", "F", "E", "abs_E", "abs_mean_E", "large", "opposite", "action")


def cut_sums(left, right):
    """Integrate the number of pairs crossing each cut. Return sums over n, n, n² pairs."""
    n = len(left)
    require(n == len(right) and n, "need balanced columns")
    first, second = Counter(left), Counter(right)
    cuts = sorted(first.keys() | second.keys())
    lo = hi = product = a = b = 0
    start = cuts[0]
    for point in cuts:
        width = point-start
        lo += width*abs(a-b)
        hi += width*min(a+b, 2*n-a-b)
        product += width*(a*(n-b)+b*(n-a))
        a += first[point]
        b += second[point]
        start = point
    return lo, hi, product


def pair_moments(values):
    """Numerators for variance and distinct products, over denominator n(n-1)."""
    squares = total = products = distances = 0
    for i, x in enumerate(values):
        products += x*total
        distances += i*x*x + squares - 2*x*total
        squares += x*x
        total += x
    require(distances >= 0 and distances+2*products == squares*(len(values)-1), "moments")
    return distances, 2*products


def divisors(n, scale):
    # scale is twice the common denominator of the success probabilities.
    units = dict.fromkeys(("D", "F", "E", "abs_E", "abs_mean_E", "lower", "upper"), scale*n)
    units.update(independent=scale*n*n, large=n, opposite=n, zero_E=n, split_D=1, action=n)
    units.update(within_variance=scale**2*n*(n-1), distinct_product=scale**2*n*(n-1))
    delta = {"delta_"+k: units[k] for k in DELTA}
    delta.update(changed_E=n, opposite_D=n, mean_abs_delta_E=scale*n,
                 conditional_D_flip=1, changed_large_rate=1)
    return {"primary": units, "reverse": units, "difference": delta}


def opposed(x, y, scale):
    return x*y < 0 and min(abs(x), abs(y))*100 >= scale


def column(left, right, onsets, scale, h):
    """left has (MM,RM). right has (MR,RR). All arrays are in trial order."""
    a = [sum(c) for c in left]
    b = [sum(c) for c in right]
    d = [2*(u[0]-v[1]) for u, v in zip(left, right, strict=True)]
    e = [x-y for x, y in zip(a, b, strict=True)]
    f = [x-y for x, y in zip(d, e, strict=True)]
    low, high, independent = cut_sums(a, b)
    variance, distinct = pair_moments(e)
    require(abs(sum(e)) <= low <= sum(map(abs, e)) <= high, "path bounds")
    observed = [t is not None and t <= h for t in onsets]
    require(all(seen or (u[0] == v[0] and u[1] == v[1])
                for u, v, seen in zip(left, right, observed, strict=True)), "different data before split")
    result = dict(D=sum(d), F=sum(f), E=sum(e), abs_E=sum(map(abs, e)), abs_mean_E=abs(sum(e)),
                  large=sum(20*abs(x) >= scale for x in e),
                  opposite=sum(opposed(x, y, scale) for x, y in zip(d, f)),
                  zero_E=sum(10**12*abs(x) <= scale for x in e),
                  split_D=int(max(d)*100 >= scale and min(d)*100 <= -scale),
                  action=sum(observed), lower=low, upper=high, independent=independent,
                  within_variance=variance, distinct_product=distinct)
    return result, d, e


def evaluate(rows, onsets, scale, h):
    require(len(rows) == len(onsets) and len(rows) >= 2 and
            all(len(row) == 6 and 0 <= min(row) <= max(row) <= scale//2 for row in rows), "grid")
    left = [(r[0], r[2]) for r in rows]
    a, ad, ae = column(left, [(r[1], r[3]) for r in rows], [x for x, _ in onsets], scale, h)
    b, bd, be = column(left, [(r[4], r[5]) for r in rows], [y for _, y in onsets], scale, h)
    delta = {"delta_"+k: b[k]-a[k] for k in DELTA}
    gaps = [abs(x-y) for x, y in zip(ae, be)]
    delta.update(changed_E=sum(x*10**12 > scale for x in gaps),
                 opposite_D=sum(opposed(x, y, scale) for x, y in zip(ad, bd)),
                 mean_abs_delta_E=sum(gaps),
                 conditional_D_flip=int(opposed(a["D"], b["D"], scale*len(rows))),
                 changed_large_rate=int(a["large"] != b["large"]))
    return dict(primary=a, reverse=b, difference=delta)


def resamples(plan, n, guard):
    """Explicit high-bit rejection, including the extra bit for powers of two."""
    require(1 < n <= 256 and plan["percentiles"] == [.025, .975], "resampling design")
    g = Random(plan["seed"])
    shift = 32-n.bit_length()
    draws = []
    for i in range(plan["draws"]):
        if i % 500 == 0:
            guard()
        picked = bytearray()
        while len(picked) < n:
            index = g.getrandbits(32) >> shift
            if index < n:
                picked.append(index)
        draws.append(bytes(picked))
    return draws


def endpoints(values, draws, divisor, guard):
    totals = []
    pick = values.__getitem__
    for i, draw in enumerate(draws):
        if i % 500 == 0:
            guard()
        totals.append(sum(map(pick, draw)))
    totals.sort()
    def value(numerator):
        left, rem = divmod(numerator*(len(draws)-1), 40)
        return ((40-rem)*totals[left]+rem*totals[min(left+1, len(draws)-1)])/(40*divisor)
    return [value(1), value(39)]


def compare(rows, expected, denom, seeds, p, draws, guard):
    """Recompute every reported interval in one group from position-level integer sums."""
    require(len(rows) == expected["events"] == len(seeds)*9 and len(seeds) == expected["seeds"],
            "wrong sample size")
    require(set(denom) == set(expected["ci95"]), "interval fields")
    errors = []
    def check(x, y, location):
        errors.append(abs(x-y))
        require(errors[-1] <= p["tolerance"], "interval check "+location)
    for field, unit in denom.items():
        guard()
        totals = []
        maps = Counter()
        for s in seeds:
            block = 0
            for m in p["maps"]:
                amount = sum(rows[m, s, t][field] for t in p["interventions"])
                block += amount
                maps[m] += amount
            totals.append(block)
        for m in p["maps"]:
            check(maps[m]/(unit*len(seeds)*3), expected["maps"][m][field], m+"/"+field)
        divisor = unit*len(rows)
        check(sum(totals)/divisor, expected["mean"][field], "mean/"+field)
        limits = endpoints(totals, draws, divisor, guard)
        for actual, target in zip(limits, expected["ci95"][field], strict=True):
            check(actual, target, "ci95/"+field)
    return dict(intervals=len(denom), checks=len(errors), max_abs=max(errors))


def run():
    check_stop()
    with batch() as guard:
        p, _, spec, signature = load()
        view = payload()
        seeds, hs, n = spec["training"], spec["horizons"], spec["repeats"]
        planned = seeds[::p["secondary"]["replicate_stride"]]
        require(len(seeds) == 64 and len(planned) == 16 and n == 128 and hs == [16, 128, 512],
                "unexpected grid")
        previous = summary(ROOT/"runs/014/analysis/future.json")
        reports = {h: summary(FOLDER/"analysis"/f"h{h}.json") for h in hs}
        require(all(doc["signature"] == signature for doc in reports.values()), "study changed")
        weights = {m: 600**view["maps"][m]["limit"] for m in p["maps"]}
        common = max(weights.values())
        scale = 2*common
        units = divisors(n, scale)
        groups = defaultdict(dict)
        checks, largest = 0, 0.
        identities = []
    for seed in seeds:
        for name in p["maps"]:
            with batch() as guard:
                factor = common//weights[name]
                data, onsets = defaultdict(list), defaultdict(list)
                for first in range(1, n+1, SIZE):
                    guard()
                    items, code = read_unit(seed, name, first, signature, weights[name], p, view["events"])
                    identities.append(code)
                    for item in items:
                        t = item["t"]
                        require(len(onsets[t]) == first-1, "path order")
                        onsets[t].extend(item["actions"])
                        for h in hs:
                            data[t,h].extend([[x*factor for x in r] for r in item["rows"][str(h)]])
                for (t,h), array in data.items():
                    guard()
                    key = f"{name}/{seed}/{t}"
                    require(len(array) == n, "path count")
                    actual = evaluate(array, onsets[t], scale, h)
                    for side, metrics in actual.items():
                        groups[h,side][name,seed,t] = metrics
                        recorded = reports[h]["positions"][key][side]
                        if seed in planned and side == "primary" and h == p["primary"]:
                            require(recorded == previous["positions"][key], "planned overlap")
                        for k, value in metrics.items():
                            largest = max(largest, abs(value/units[side][k]-recorded[k]))
                            checks += 1
                            require(largest <= p["tolerance"], "position "+key+"/"+side+"/"+k)
    require(all(doc["cells"] == digest(identities) for doc in reports.values()), "different units")
    with batch() as guard:
        draws = resamples(p["bootstrap"], len(seeds), guard)
        small = resamples(p["bootstrap"], len(planned), guard)
    audit = {}
    for (h, side), rows in groups.items():
        with batch() as guard:
            expected = reports[h]["estimates"][side]
            audit[f"{h}/{side}"] = compare(rows, expected, units[side], seeds, p, draws, guard)
    with batch() as guard:
        subset = {k: r for k,r in groups[p["primary"],"primary"].items() if k[1] in planned}
        audit["planned"] = compare(subset, previous["estimates"], units["primary"], planned,
                                    p, small, guard)
        receipt = dict(signature=signature, cells=digest(identities), draws=len(draws),
                       positions_checked=checks, groups=audit,
                       intervals=sum(x["intervals"] for x in audit.values()),
                       max_abs=max(largest, max(x["max_abs"] for x in audit.values())))
        guard(probe=True)
    check_stop()
    print(canonical(receipt))


if __name__ == "__main__":
    run()
