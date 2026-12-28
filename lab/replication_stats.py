"""Prespecified paid-write estimates. Inputs and outputs use probabilities, not points."""
from __future__ import annotations

from collections import Counter
from math import fsum, isfinite
from operator import itemgetter
from random import Random
from statistics import stdev

from .write_fork import check
from .write_stats import percentile

METRICS = ("D", "FM", "FR", "F", "E", "EM", "ER", "abs_EM", "abs_ER", "abs_E")
SCREENS = ("FM", "FR", "F")
CATEGORIES = ("same", "reversal", "miss", "false_alarm", "neither")


def contrast(y):
    """Order is always MM, MR, RM, RR. Absolute errors are per position."""
    mm, mr, rm, rr = y
    check(all(type(x) in (float, int) and 0 <= x <= 1 for x in y), "cell probability")
    d, fm, fr = mm - rr, mm - rm, mr - rr
    f = (fm + fr) / 2
    e = d - f
    check(abs(e - ((mm - mr) + (rm - rr)) / 2) <= 1e-12, "column contrast")
    return dict(D=d, FM=fm, FR=fr, F=f, E=e, EM=d-fm, ER=d-fr,
                abs_EM=abs(d-fm), abs_ER=abs(d-fr), abs_E=abs(e))


def category(online, fixed, cut):
    if abs(online) >= cut:
        if abs(fixed) < cut:
            return "miss"
        return "reversal" if online * fixed < 0 else "same"
    return "false_alarm" if abs(fixed) >= cut else "neither"


def intervals(columns, bootstrap, guard, *, ratios=None):
    """One training seed per index. Stream 20,000 draws without retaining the index matrix.

    A ratio names two count columns. If an entire draw has zero denominator, keep it
    out of the conditional interval and report how many draws were defined.
    """
    ratios = ratios or {}
    columns = {name: tuple(values) for name, values in columns.items()}
    n = len(next(iter(columns.values())))
    check(n > 1 and all(len(v) == n and all(isfinite(x) for x in v) for v in columns.values()),
          "unpaired resampling input")
    check(not columns.keys() & ratios.keys(), "ambiguous ratio name")
    rng = Random(bootstrap["seed"])
    samples = {k: [] for k in (*columns, *ratios)}
    for draw in range(bootstrap["draws"]):
        if draw % 100 == 0:
            guard()
        pick = itemgetter(*(rng.randrange(n) for _ in range(n)))
        totals = {k: fsum(pick(v)) for k, v in columns.items()}
        for k, total in totals.items():
            samples[k].append(total / n)
        for k, (a, b) in ratios.items():
            if totals[b]:
                samples[k].append(totals[a] / totals[b])
    result = {}
    for k, values in samples.items():
        values.sort()
        bounds = [percentile(values, q) for q in bootstrap["percentiles"]] if values else None
        result[k] = dict(ci=bounds, defined=len(values))
    return result


def screening(scores, name, p):
    counts = Counter(category(v["D"], v[name], p["material"]) for v in scores)
    cells = {k: counts[k] for k in CATEGORIES}
    paired = cells["same"] + cells["reversal"]
    online = paired + cells["miss"]
    big = [v for v in scores if abs(v["D"]) >= p["tail"]]
    return dict(**cells, total=len(scores), eligible=paired, online=online,
                fixed=paired + cells["false_alarm"], online_tail=len(big),
                missed_tail=sum(abs(v[name]) < p["material"] for v in big),
                zero_tail=sum(abs(v[name]) <= p["tolerance"] for v in big))


def summarize(scores, p):
    n = len(scores)
    check(n > 0, "empty group")
    values = sorted(s["abs_E"] for s in scores)
    big = [s for s in scores if abs(s["D"]) >= p["tail"]]
    return dict(n=n, mean={k: fsum(x[k] for x in scores) / n for k in METRICS},
                zero=sum(x <= p["tolerance"] for x in values),
                tail=sum(x >= p["tail"] for x in values),
                both_zero_tail=sum(max(abs(s["FM"]), abs(s["FR"])) <= p["tolerance"] for s in big),
                screening={k: screening(scores, k, p) for k in SCREENS},
                spread={str(q): percentile(values, q) for q in (0.5, 0.95, 0.99, 1)})


def seed_effects(scored, seeds, p):
    """Check the entire nine-position grid before taking a per-seed mean."""
    out = {}
    for seed in seeds:
        rows = [scored[seed, name, t] for name in p["maps"] for t in p["interventions"]]
        check(len(rows) == 9, "the original design has nine positions per seed")
        by_seed = {k: fsum(v[k] for v in rows) / 9 for k in METRICS}
        by_seed["tail_rate"] = sum(v["abs_E"] >= p["tail"] for v in rows) / 9
        for k in ("miss", "reversal"):
            by_seed[k + "_rate"] = sum(category(v["D"], v["F"], p["material"]) == k
                                        for v in rows) / 9
        out[seed] = by_seed
    return out


def influence(values):
    check(len(values) > 1, "need two independent seeds")
    n = len(values)
    top = min(values, key=lambda s: (-values[s], s))
    total = fsum(values.values())
    # Direct leave-one sums preserve the small residuals in a dominant-seed sample.
    omitted = {s: fsum(v for t, v in values.items() if t != s) / (n - 1) for s in values}
    return dict(seed=top, value=values[top], share=values[top] / total if total else None,
                without=omitted[top], limits=[min(omitted.values()), max(omitted.values())],
                nonzero=sum(x > 1e-12 for x in values.values()), seed_sd=stdev(values.values()))


def decision(bounds, line):
    lower, upper = bounds
    check(isfinite(lower) and isfinite(upper) and 0 <= lower <= upper <= 1, "invalid limits")
    return "below" if upper < line else "above" if lower > line else "uncertain"


def analyze(rows, seeds, p, guard, *, bootstrap=False):
    """Rows are (seed, layout, intervention, four probabilities) at one fixed horizon."""
    ordered = [(s, m, t) for s in seeds for m in p["maps"] for t in p["interventions"]]
    check(len(set(seeds)) == len(seeds) > 1, "training seed identities")
    check([(s, m, t) for s, m, t, _ in rows] == ordered, "missing, unordered or repeated positions")
    scored = {key: contrast(row[3]) for key, row in zip(ordered, rows, strict=True)}
    effects = seed_effects(scored, seeds, p)
    all_rows = summarize(list(scored.values()), p)
    for k in METRICS:
        estimate = fsum(v[k] for v in effects.values()) / len(seeds)
        check(abs(estimate - all_rows["mean"][k]) <= 1e-12, "seed weighting")
        all_rows["mean"][k] = estimate
    panels = {}
    for name in [None, *p["maps"]]:
        for t in [None, *p["interventions"]]:
            if name is None and t is None:
                continue
            part = [v for (_, layout, step), v in scored.items()
                    if (name is None or layout == name) and (t is None or step == t)]
            panels[f"{name or 'all'}/{t or 'all'}"] = summarize(part, p)
    top = max(ordered, key=lambda key: scored[key]["abs_E"])
    out = dict(seeds=len(seeds), overall=all_rows, panels=panels,
               influence=influence({k: v["abs_E"] for k, v in effects.items()}),
               largest=list(top), by_seed=effects)
    if bootstrap:
        cols = {k: [e[k] for e in effects.values()] for k in effects[seeds[0]]}
        out["intervals"] = intervals(cols, p["bootstrap"], guard)
        out["decision"] = decision(out["intervals"]["abs_E"]["ci"], p["attention"])
    return out


def spells(indices):
    """Maximal runs of consecutive complete steps, both endpoints included."""
    segments = []
    for h in indices:
        if segments and h == segments[-1][1] + 1:
            segments[-1][1] = h
        else:
            check(not segments or segments[-1][1] < h, "non-increasing times")
            segments.append([h, h])
    return segments


def timeline(rows, denominator, checkpoints=(0, 16, 128, 512)):
    """Integer contrasts avoid endpoint ambiguities and cancellation near zero."""
    check(len(rows) == checkpoints[-1]+1 and checkpoints[0] == 0 and denominator > 0,
          "incomplete timeline")
    scale = 2 * denominator
    series = [mm + rm - mr - rr for mm, mr, rm, rr in rows]
    check(series[0] == 0 and max(map(abs, series)) <= scale, "timeline range or origin")
    high = [h for h, v in enumerate(series) if 20 * abs(v) >= scale]
    active = [h for h, v in enumerate(series) if 10**12 * abs(v) > scale]
    bouts = spells(high)
    peak = max(range(len(series)), key=lambda i: abs(series[i]))
    coarse = max(checkpoints, key=lambda i: abs(series[i]))
    missed = abs(series[peak]) - abs(series[coarse])
    return dict(peak_h=peak, peak=series[peak]/scale, sparse_h=coarse, sparse=series[coarse]/scale,
                loss=missed/scale, active=len(active), first=active[0] if active else None,
                caught=abs(series[coarse])*20 >= scale, high=len(high), bouts=bouts,
                first_high=high[0] if high else None, censored=bool(high and high[-1] == len(rows)-1),
                first_below=bouts[0][1]+1 if bouts and bouts[0][1] < len(rows)-1 else None)
