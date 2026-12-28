"""Finite-repeat diagnostics for a fixed paid write. A position stays within its seed."""
from __future__ import annotations

from collections import defaultdict
from math import fsum
from itertools import product

from lab.write_stats import SeedResampler, quantiles
from tools.write_coupling import paired_summary, summarize
from tools.write_reference import require

INTERVALS = ("D", "F", "E", "abs_E", "abs_mean_E", "large", "opposite", "zero_E",
             "within_variance", "distinct_product", "split_D", "action", "lower", "upper",
             "independent")


def squared_parts(errors, scale):
    """Two unbiased estimators. A negative estimate of squared signal is retained."""
    n = len(errors)
    require(n > 1 and scale > 0, "moment sample too small")
    total = sum(errors)
    squares = sum(e*e for e in errors)
    distinct = total**2-squares
    within = n*squares-total**2
    den = n*(n-1)*scale**2
    require(within >= 0 and distinct+within == (n-1)*squares, "conditional variance identity")
    return dict(distinct_product=distinct/den, within_variance=within/den,
                second_moment=squares/(n*scale**2))


def analyze_paths(rows, actions, denom, h):
    """Rows ordered by consecutive, one-based paired future IDs."""
    require(len(actions) == len(rows) and h > 0 and
            all(x is None or type(x) is int and x >= 1 for x in actions), "future action IDs")
    result = paired_summary(rows, denom)
    errors = []
    for (mm, mr, rm, rr), first in zip(rows, actions, strict=True):
        if first is None or first > h:
            require(mm == mr and rm == rr, "different columns before action split")
        errors.append(mm+rm-mr-rr)
    moments = squared_parts(errors, 2*denom)
    require(abs(result["conditional_se"]**2*len(rows)-moments["within_variance"]) < 1e-12,
            "standard error identity")
    result.update(moments, action=sum(x is not None and x <= h for x in actions)/len(rows))
    for key in ("D", "F", "E"):
        result["split_"+key] = int(result["positive_"+key] > 0 and result["negative_"+key] > 0)
    return result


def paired_difference(base, other, comparison):
    result = dict(comparison)
    for metric in ("D", "F", "E", "abs_E", "abs_mean_E", "large", "opposite", "action"):
        result["delta_"+metric] = other[metric]-base[metric]
    result["conditional_D_flip"] = int(min(abs(base["D"]), abs(other["D"])) >= .01 and
                                       base["D"]*other["D"] < 0)
    result["changed_large_rate"] = int(base["large"] != other["large"])
    return result


def summarize_positions(rows, p, seeds, guard, *, fields=INTERVALS):
    """All intervals resample complete paired training seeds, never future IDs."""
    require(set(rows) == set(product(seeds, p["maps"], p["interventions"])), "unbalanced positions")
    blocks = defaultdict(list)
    by_map = defaultdict(list)
    for (seed, name, _), values in rows.items():
        blocks[seed].append(values)
        by_map[name].append(values)
    means = [summarize(blocks[s]) for s in seeds]
    overall = summarize(means)
    sampler = SeedResampler(p["bootstrap"], seeds, guard)
    intervals = {}
    for key in fields:
        guard()
        intervals[key] = sampler.interval([m[key] for m in means])
    out = dict(seeds=len(seeds), events=len(rows), mean=overall, ci95=intervals,
               maps={name: summarize(group) for name, group in by_map.items()})
    if "distinct_product" in overall:
        require(abs(overall["distinct_product"]+overall["within_variance"] -
                    overall["second_moment"]) < p["tolerance"], "population variance identity")
        require(overall["abs_E"]+p["tolerance"] >= overall["abs_mean_E"] >=
                abs(overall["E"])-p["tolerance"], "absolute order")
        out["positions"] = {field: sum(row[field] for row in rows.values())
                            for field in ("split_D", "split_F", "split_E")}
        out["quantiles"] = {field: quantiles([x[field] for x in rows.values()], p["quantiles"])
                            for field in ("abs_E", "abs_mean_E", "action", "large", "conditional_se")}
        out["mean_abs_even_odd_difference"] = {
            field: fsum(abs(item["odd_"+field]-item["even_"+field]) for item in rows.values())/len(rows)
            for field in ("abs_E", "abs_mean_E")}
    return out


def as_key(key):
    seed, name, t = key
    return f"{name}/{seed}/{t}"


def compact(out):
    """A small console receipt. Full groups and position estimates remain in JSON."""
    fields = ("D", "F", "E", "abs_E", "abs_mean_E", "large", "opposite", "action",
              "distinct_product", "within_variance", "lower", "upper", "independent")
    return dict(n=out["seeds"], events=out["events"], **{k:out["mean"][k] for k in fields},
                ci95_abs_E=out["ci95"]["abs_E"], ci95_abs_mean_E=out["ci95"]["abs_mean_E"],
                directions=out["positions"])
