"""Supplemental uncertainty for the four conditional screening rates at 128 steps.

The original absolute-error decision is unchanged. No new trajectories are drawn.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import checked, opening, pack, positions, read_panel
from lab.replication_stats import intervals
from lab.storage import canonical, digest, read, write
from tools.write_reference import require
from tools.write_runtime import Guard, batch

PUBLIC = ROOT / "config/replication-screening.json"
RATES = {"miss": ("missed", "online"), "large_miss": ("large_missed", "large"),
         "both_zero": ("blind", "large"), "reversal": ("opposite", "both")}


def evaluate(cells, den):
    mm, mr, rm, rr = cells
    d, f = 2*(mm-rr), mm+mr-rm-rr
    unit = 2*den
    online, fixed = abs(d)*100 >= unit, abs(f)*100 >= unit
    high = 20*abs(d) >= unit
    zero = 10**12 * max(abs(mm-rm), abs(mr-rr)) <= den
    return dict(online=online, large=high, both=online and fixed, missed=online and not fixed,
                large_missed=high and not fixed, blind=high and zero, opposite=online and fixed and d*f < 0,
                tail=20*abs(d-f) >= unit)


def ratio_bounds(hist, total):
    """Extreme inverse CDFs if every uncounted positive-denominator ratio is zero or one."""
    remaining = total - sum(hist.values())
    require(total > 0 and remaining >= 0, "invalid probability mass")
    ordered = sorted(hist.items())

    def left(q, accumulated):
        if accumulated*40 >= q*total:
            return Fraction(0)
        for value, mass in ordered:
            accumulated += mass
            if accumulated*40 >= q*total:
                return value
        return Fraction(1)

    return [(left(q, remaining), left(q, 0)) for q in (1, 39)]


def empirical(pairs, guard, *, limit=256):
    """Certify conditional quantiles by counting ordered samples of entire training seeds."""
    require(pairs and all(type(a) is type(b) is int and 0 <= a <= b <= 9 for a,b in pairs),
            "screening pair")
    n = len(pairs)
    freq = Counter(pairs)
    empty = freq.pop((0, 0), 0)
    require(empty > 0, "the recurrence needs a seed with no eligible position")
    total = n**n - empty**n
    if not total:
        return None
    table = [[empty**n]]
    mass = Counter()
    end = min(limit, n*max(b for _, b in freq))
    for b in range(1, end+1):
        guard()
        numerator = [0]*(b+1)
        # F(x,y) counts single-seed pairs by hits x and eligible positions y.
        # H = F**n. Equate coefficients in F * y H_y = n H * y F_y.
        for (i,j), f in freq.items():
            if b >= j:
                weight = ((n+1)*j-b)*f
                for a, previous in enumerate(table[b-j]):
                    numerator[a+i] += weight*previous
        column = []
        for a,x in enumerate(numerator):
            count, remainder = divmod(x, b*empty)
            require(remainder == 0 and count >= 0, "invalid ordered-sample count")
            column.append(count)
            if count:
                mass[Fraction(a,b)] += count
        table.append(column)
        if b % 32 and b != end:
            continue
        bounds = ratio_bounds(mass, total)
        if all(left == right for left,right in bounds):
            return dict(quantiles=[str(left) for left,_ in bounds], through=b,
                        remaining=(total-sum(mass.values()))/total, empty_probability=empty**n/n**n)
    raise ValueError("truncation leaves the conditional quantiles undetermined")


def coverage(pairs, guard):
    hits = sum(a for a,_ in pairs)
    population = sum(b for _,b in pairs)
    leave = [(hits-a)/(population-b) for a,b in pairs if population>b]
    return dict(numerator=hits, denominator=population, rate=hits/population if population else None,
                contributing_seeds=sum(b > 0 for _,b in pairs), largest_cluster=max(b for _,b in pairs),
                leave_one=[min(leave),max(leave)] if leave else None, leave_defined=len(leave),
                histogram=[[i,j,k] for (i,j),k in sorted(Counter(pairs).items())],
                ideal=empirical(pairs,guard))


def results(*, quick=False):
    guard = Guard()
    plan, _, choice, signature = opening()
    require((plan["primary"],plan["material"],plan["tail"],plan["tolerance"]) == (128,.01,.05,1e-12),
            "screening thresholds")
    panel = read_panel("reference")
    source = checked(ROOT / "config/replication-summary.json")
    require(source["signature"] == signature and digest(panel) == source["panels"]["reference"],
            "different cohorts")
    head = source["current"]["tables"]["128"]
    den = {m:600**v["limit"] for m,v in read(ROOT/"config/maps.json").items()}
    per_seed = []
    for seed in choice["training"]:
        guard()
        counts = Counter()
        for key in positions(plan, [seed]):
            counts.update(evaluate(panel["events"][key], den[key.split("/")[0]]))
        per_seed.append(counts)
    columns = {k:[s[k] for s in per_seed] for k in per_seed[0]}
    overall = head["overall"]
    row = overall["screening"]["F"]
    expected = dict(online=row["online"], missed=row["miss"], large=row["online_tail"],
                    large_missed=row["missed_tail"], blind=overall["both_zero_tail"], both=row["eligible"],
                    opposite=row["reversal"], tail=overall["tail"])
    require({k:sum(v) for k,v in columns.items()} == expected, "screening totals")
    report = {}
    for name,(num,denom) in RATES.items():
        pairs = list(zip(columns[num], columns[denom], strict=True))
        report[name] = coverage(pairs, Guard())
    body = dict(schema="paid-write-screening/1", signature=signature, reference=digest(panel),
                seeds=len(per_seed), h=128, counts=expected, rates=report)
    if not quick:
        # Same draw index vector as the registered analysis, before any division.
        bounds = intervals(columns, plan["bootstrap"], Guard(), ratios=RATES)
        for count, rate in (("tail","tail_rate"), ("missed","miss_rate"), ("opposite","reversal_rate")):
            original = head["intervals"][rate]
            require(original["defined"] == bounds[count]["defined"] and
                    all(abs(x-y/9) < 1e-14 for x,y in zip(original["ci"], bounds[count]["ci"], strict=True)),
                    "unconditional rates do not match")
        body["resampled"] = {k:bounds[k] for k in RATES}
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--create",action="store_true",help="store the initial supplemental result")
    group.add_argument("--quick",action="store_true",help="verify ideal quantiles without the 20,000 draws")
    parser.add_argument("--json",action="store_true")
    args = parser.parse_args()
    data = results(quick=args.quick)
    if args.create and not PUBLIC.exists():
        with batch():
            if not PUBLIC.exists():
                write(PUBLIC,pack(data))
    existing = checked(PUBLIC)
    if args.quick:
        existing.pop("resampled")
    require(existing == data, "screening summary")
    if args.json:
        print(canonical(data))
        return
    for name, row in data["rates"].items():
        print(name, f"{row['numerator']}/{row['denominator']}", "ideal", row["ideal"]["quantiles"],
              "resamples", data.get("resampled",{}).get(name,"skipped"))


if __name__ == "__main__":
    main()
