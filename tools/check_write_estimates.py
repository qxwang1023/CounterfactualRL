"""Recompute contrasts, classifications and seed intervals from integer success counts."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import batch, check_stop, immutable
from tools.check_write_reference import AUDIT, audit_record, identity, read_original
from tools.write_reference import BASE, fingerprint, require
from lab.storage import canonical, read
from lab.write_grid import jobs_for
from lab.write_records import locked_plan, record_path, RUN

KEYS = ("D", "FM", "FR", "F", "E", "EM", "ER")


def linear(values, prob):
    """Exact type-7 quantile of integers. No floating-point interpolation."""
    xs = sorted(values)
    x = Fraction(str(prob))*(len(xs)-1)
    n, remainder = divmod(x.numerator, x.denominator)
    return Fraction(xs[n]) if not remainder else (
        xs[n]+Fraction(remainder, x.denominator)*(xs[n+1]-xs[n]))


def score(numbers, instant, denominator, general):
    # All action-weighted probabilities were scaled to a common denominator.
    # Twice that denominator also represents the mean of the two lock contrasts.
    mm, mr, rm, rr = numbers
    data = dict(D=2*(mm-rr), FM=2*(mm-rm), FR=2*(mr-rr),
                F=mm-rm+mr-rr, E=mm+rm-mr-rr, EM=2*(rm-rr), ER=2*(mm-mr))
    require(data["E"] == data["D"]-data["F"], "linear identity")
    scale = 2*denominator
    for key in KEYS:
        data["abs_"+key] = abs(data[key])
        data["math_zero_"+key] = int(data[key] == 0)
        data["zero_"+key] = int(abs(data[key])*10**12 <= scale)
    data["large"] = int(20*abs(data["E"]) >= scale)
    for suffix, y in (("", data["F"]), ("_M", data["FM"]), ("_R", data["FR"]),
                      ("_now", 2*(instant[0]-instant[-1]))):
        eligible = min(abs(y), abs(data["D"]))*100 >= scale
        data["eligible"+suffix] = int(eligible)
        data["opposite"+suffix] = int(eligible and data["D"]*y < 0)
    require(general["tolerance"] == 1e-12 and general["material"] == .01 and
            general["tail"] == .05, "unexpected classification thresholds")
    return data


def exact_cells(p, lock, role, guard):
    maps = read(ROOT/"config/maps.json")
    common = BASE**max(maps[m]["limit"] for m in p["maps"])
    signature = fingerprint(identity(lock))
    full = {}
    for job in jobs_for(p, lock["design"]["selection"], role):
        guard()
        saved = audit_record(record_path(AUDIT, job), job, signature)["result"]
        original = read_original(job, lock)
        require(saved["original"] == original["science"], "unpaired results")
        denom = saved["denominator"]
        require(denom == BASE**maps[job["map"]]["limit"] and not common % denom,
                "denominator is not a map power")
        for pos, e in zip(p["interventions"], saved["exact"], strict=True):
            require(pos == e["t"], "wrong position")
            instant = None
            for h, *nums in e["rows"]:
                idx = job["seed"], job["map"], pos, h
                require(idx not in full, "repeated event and horizon")
                integers = [n*(common//denom) for n in nums]
                if h == 0:
                    instant = integers
                full[idx] = score(integers, instant, common, p)
    return full, 2*common


def sample_indices(p, seeds, guard):
    rng = Random(p["bootstrap"]["seed"])
    n = len(seeds)
    draws = []
    for i in range(p["bootstrap"]["draws"]):
        if i % 500 == 0:
            guard()
        draws.append(bytes(rng.randint(0, n-1) for _ in range(n)))
    return draws


def bootstrap(values, draws, denominator, guard):
    """Integer sum for each cluster draw, followed by exact rational percentiles."""
    output = []
    for i, draw in enumerate(draws):
        if i % 1000 == 0:
            guard()
        output.append(sum(values[k] for k in draw))
    return [float(linear(output, p)/denominator) for p in ("0.025", "0.975")]


def verify(p, lock, role, guard):
    actual, scale = exact_cells(p, lock, role, guard)
    seeds = lock["design"]["selection"]["seeds"]
    draws = sample_indices(p, seeds, guard)
    saved = read(ROOT/"runs"/RUN[role]/"analysis"/(role+".json"))
    require(fingerprint(saved["result"]) == saved["sha256"], "summary signature")
    ref = saved["result"]["stats"]["groups"]
    horizons = p["horizons"] if role == "main" else [0, p["primary"]]
    checked = Counter()
    detail = {}
    max_error = 0.
    deltas = []

    def close(x, y, tag):
        nonlocal max_error
        error = abs(x-y)
        require(error <= 1e-12, f"{tag}: {x}, {y}")
        max_error = max(max_error, error)
        checked[tag] += 1

    for h in horizons:
        for which in ["all", *p["maps"]]:
            guard()
            maps = p["maps"] if which == "all" else [which]
            by_seed = [[actual[s, m, t, h] for m in maps for t in p["interventions"]]
                       for s in seeds]
            each = 3*len(maps)
            n = len(seeds)*each
            ref_group = ref[str(h)][which]
            require(n == ref_group["events"] and len(seeds) == ref_group["n"], "sample counts")
            all_rows = [row for group in by_seed for row in group]
            mean = {}
            quantities = (*KEYS, *("abs_"+k for k in KEYS))
            flags = [k for k in all_rows[0] if k not in quantities]
            sums = {}
            math_zeros = {}
            for k in quantities:
                sums[k] = [sum(row[k] for row in block) for block in by_seed]
                mean[k] = sum(sums[k])/(scale*n)
                close(mean[k], ref_group["mean"][k], "mean")
                for seed, subtotal in zip(seeds, sums[k], strict=True):
                    close(subtotal/(scale*each), ref_group["by_seed"][str(seed)][k], "seed")
                for level, values, denom in (("seed_q", sums[k], scale*each),
                                             ("event_q", [v[k] for v in all_rows], scale)):
                    for point in p["quantiles"]:
                        value = float(linear(values, point)/denom)
                        close(value, ref_group["spread"][k][level][str(point)], "quantile")
            for key in flags:
                count = sum(row[key] for row in all_rows)
                if key.startswith("math_zero_"):
                    k = key.removeprefix("math_zero_")
                    math_zeros[k] = count
                    direct = ref_group["counts"]["exact_zero_"+k]
                    if direct != count:
                        deltas.append(dict(h=h, layout=which, key=k, integer=count, binary=direct))
                    continue
                require(count == ref_group["counts"][key], f"integer classification {key}")
                close(count/n, ref_group["mean"][key], "rate")
            for k in KEYS:
                nums = [v[k] for v in all_rows]
                signs = dict(positive=sum(v*100 >= scale for v in nums),
                             negative=sum(v*100 <= -scale for v in nums),
                             zero=sum(abs(v)*10**12 <= scale for v in nums))
                signs["small"] = n-sum(signs.values())
                require(signs == ref_group["signs"][k], f"sign classification {k}")
                checked["directions"] += 1
            intervals = {}
            for key in (quantities if (which == "all" and h == p["primary"]) else ["abs_E"]):
                ci = bootstrap(sums[key], draws, scale*n, guard)
                for i in (0, 1):
                    close(ci[i], ref_group["ci95"][key][i], "cluster_interval_end")
                intervals[key] = ci
            top = max(range(len(seeds)), key=sums["abs_E"].__getitem__)
            total = sum(sums["abs_E"])
            maximum = ref_group["largest"]
            without = (total-sums["abs_E"][top])/(scale*each*(len(seeds)-1))
            close(without, maximum["without"], "leave_one_out")
            close(sums["abs_E"][top]/(scale*each), maximum["seed_mean"], "largest")
            detail[f"{which}-{h}"] = dict(mean=mean, intervals=intervals, math_zero=math_zeros,
                largest=seeds[top], without=without, numerator=total, denominator=scale*n,
                events=n, seeds=len(seeds))
    return dict(role=role, signature=lock["signature"], scale=scale, estimates=detail,
                max_abs_difference=max_error, comparison_counts=dict(checked),
                strict_zero_count_differences=deltas)


def run(role):
    with batch() as guard:
        p, lock = locked_plan()
        result = verify(p, lock, role, guard)
        guard(probe=True)
        immutable(AUDIT/"analysis"/(role+".json"), dict(result=result, sha256=fingerprint(result)))
    check_stop()
    primary = result["estimates"]["all-128"]
    print(canonical(dict(role=role, peak=guard.peak, seconds=guard.elapsed(), sha256=fingerprint(result),
                         max_error=result["max_abs_difference"], checked=result["comparison_counts"],
                         mean=primary["mean"]["abs_E"], ci=primary["intervals"]["abs_E"],
                         strict_zero_differences=len(result["strict_zero_count_differences"]))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("main", "reverse"))
    run(parser.parse_args().role)
