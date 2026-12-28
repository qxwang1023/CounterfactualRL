"""Planned descriptive statistics. Probabilities and contrasts use fractions, not percent."""
from __future__ import annotations

from collections import Counter, defaultdict
from math import floor, fsum, isclose
from operator import itemgetter
from random import Random
from statistics import stdev

from .write_fork import check
from .write_replay import CELLS

CONTRASTS = ("D", "FM", "FR", "F", "E", "EM", "ER")
MEASURES = CONTRASTS + tuple("abs_"+x for x in CONTRASTS)
SIGN_NAMES = ("positive", "negative", "small", "zero")


def average(values):
    check(len(values) > 0, "no observations")
    return fsum(values)/len(values)


def percentile(ordered, p):
    rank = p*(len(ordered)-1)
    i = floor(rank)
    return ordered[i] + (rank-i)*(ordered[min(i+1, len(ordered)-1)]-ordered[i])


def quantiles(values, ps):
    xs = sorted(values)
    return {str(q): percentile(xs, q) for q in ps}


def direction(x, p):
    if abs(x) <= p["tolerance"]:
        return "zero"
    if abs(x) < p["material"]:
        return "small"
    return "positive" if x > 0 else "negative"


def scores(point, now, p):
    """Evaluate |D-F| *before* aggregation within a seed."""
    mm, mr, rm, rr = (point[name] for name in CELLS)
    d, fm, fr = mm-rr, mm-rm, mr-rr
    f = (fm+fr)/2
    row = dict(D=d, FM=fm, FR=fr, F=f, E=d-f, EM=d-fm, ER=d-fr)
    check(isclose(row["E"], ((mm-mr)+(rm-rr))/2, rel_tol=0, abs_tol=p["tolerance"]),
          "contrast identity")
    row.update({"abs_"+k: abs(row[k]) for k in CONTRASTS})
    row["large"] = int(row["abs_E"] >= p["tail"])
    for suffix, other in (("", f), ("_M", fm), ("_R", fr), ("_now", now)):
        eligible = int(min(abs(d), abs(other)) >= p["material"])
        row["eligible"+suffix] = eligible
        row["opposite"+suffix] = int(bool(eligible) and d*other < 0)
    for key in CONTRASTS:
        row["zero_"+key] = int(abs(row[key]) <= p["tolerance"])
        row["exact_zero_"+key] = int(row[key] == 0)
    return row


def read_events(records, p, seeds):
    events = {}
    for record in records:
        job = record["job"]
        for event in record["result"]["events"]:
            k = job["seed"], job["map"], event["t"]
            check(k not in events, "duplicate event")
            events[k] = event
    ordered = [(s, m, t) for s in seeds for m in p["maps"] for t in p["interventions"]]
    check(set(events) == set(ordered), "incomplete event grid")
    return {k: events[k] for k in ordered}


def score_grid(events, p):
    scored = {}
    for event_id, event in events.items():
        first = event["points"][0]
        now = first["MM"] - first["RR"]
        for point in event["points"]:
            scored[(*event_id, point["h"])] = scores(point, now, p)
    return scored


class SeedResampler:
    """The draw plan is shared by all columns. Within-seed events never move separately."""
    def __init__(self, plan, seeds, guard):
        self.n = len(seeds)
        self.guard = guard
        self.bounds = plan["percentiles"]
        rng = Random(plan["seed"])
        self.draws = []
        self.cache = {}
        for i in range(plan["draws"]):
            if i % 1000 == 0:
                guard()
            self.draws.append(itemgetter(*(rng.randrange(self.n) for _ in seeds)))

    def interval(self, xs):
        check(len(xs) == self.n and self.n > 1, "seed count")
        xs = tuple(xs)
        if xs in self.cache:
            return self.cache[xs]
        if min(xs) == max(xs):
            return [xs[0], xs[0]]
        values = []
        for i, pick in enumerate(self.draws):
            if i % 2000 == 0:
                self.guard()
            values.append(fsum(pick(xs))/self.n)
        values.sort()
        result = [percentile(values, bound) for bound in self.bounds]
        self.cache[xs] = result
        return result


def summarize(rows, p, seeds, resample):
    """A group is one horizon for all layouts, or for one layout."""
    by_seed = {s: [] for s in seeds}
    for (s, _, _), row in rows.items():
        by_seed[s].append(row)
    n = len(seeds)
    width = len(rows)//n
    check(width > 0 and all(len(group) == width for group in by_seed.values()),
          "unbalanced seed weights")
    means, intervals, spread, counts = {}, {}, {}, {}
    per_seed = {s: {} for s in seeds}
    for k in next(iter(rows.values())):
        x = [average([r[k] for r in group]) for group in by_seed.values()]
        for s, value in zip(seeds, x, strict=True):
            per_seed[s][k] = value
        means[k] = average(x)
        intervals[k] = resample.interval(x)
        values = [row[k] for row in rows.values()]
        if k in MEASURES:
            spread[k] = dict(seed_sd=stdev(x), seed_q=quantiles(x, p["quantiles"]),
                             event_q=quantiles(values, p["quantiles"]))
        else:
            counts[k] = sum(values)
    directions = {}
    for key in CONTRASTS:
        counter = Counter(direction(row[key], p) for row in rows.values())
        directions[key] = {name: counter[name] for name in SIGN_NAMES}
    contributions = {s: record["abs_E"] for s, record in per_seed.items()}
    top = max(seeds, key=contributions.__getitem__)
    total = fsum(contributions.values())
    leave = {s: average([v for t, v in contributions.items() if t != s]) for s in seeds}
    influence = dict(seed=top, seed_mean=contributions[top],
                     mean_contribution=contributions[top]/n,
                     share=contributions[top]/total if total else None,
                     without=leave[top], range=[min(leave.values()), max(leave.values())],
                     nonzero_seeds=sum(x > p["tolerance"] for x in contributions.values()))
    return dict(n=n, events=len(rows), mean=means, ci95=intervals, counts=counts, signs=directions,
                spread=spread, largest=influence, by_seed=per_seed)


def analyze(events, p, selected, horizons, guard):
    seeds = selected["seeds"]
    scores_by_id = score_grid(events, p)
    resampler = SeedResampler(p["bootstrap"], seeds, guard)
    groups = {}
    for h in horizons:
        groups[str(h)] = {}
        for layout in ("all", *p["maps"]):
            guard()
            rows = {(s, m, t): row for (s, m, t, offset), row in scores_by_id.items()
                    if offset == h and (layout == "all" or layout == m)}
            check(len(rows) == len(seeds)*len(p["interventions"])*(
                len(p["maps"]) if layout == "all" else 1), "missing horizon")
            groups[str(h)][layout] = summarize(rows, p, seeds, resampler)
    primary = groups[str(p["primary"])]["all"]
    lo, hi = primary["ci95"]["abs_E"]
    ruling = ("below" if hi < p["attention"] else "above" if lo > p["attention"] else "uncertain")
    return dict(ruling=ruling, groups=groups), scores_by_id


def divergence(events, p, horizons):
    result = {}
    first_names = next(iter(events.values()))["first"].keys()
    for h in horizons:
        counts = {}
        for key in first_names:
            times = [e["first"][key] for e in events.values()]
            observed = [t for t in times if t is not None and t <= h]
            counts[key] = dict(observed=len(observed), censored=len(events)-len(observed),
                               conditional_q=quantiles(observed, p["quantiles"]) if observed else None)
        result[str(h)] = counts
    return result


def compare_couplings(events, reverse, p):
    """One M anchor and two legal ways of pairing the R arm."""
    differences, flips, changed, d_changes = [], 0, 0, []
    for key, e in events.items():
        alt = reverse[key]
        check(e["source"] == alt["source"] and e["points"][0] == alt["points"][0],
              "secondary coupling changed the paid transition")
        a, = (pt for pt in e["points"] if pt["h"] == p["primary"])
        b = alt["points"][-1]
        check(a["MM"] == b["MM"] and a["RM"] == b["RM"], "M data changed")
        x, y = scores(a, 0, p), scores(b, 0, p)
        differences.append(abs(x["E"]-y["E"]))
        d_changes.append(abs(x["D"]-y["D"]))
        changed += differences[-1] > p["tolerance"]
        flips += min(abs(x["D"]), abs(y["D"])) >= p["material"] and x["D"]*y["D"] < 0
    return dict(events=len(events), changed_E=changed, opposite_D=flips,
                mean_abs_delta_E=average(differences), max_abs_delta_E=max(differences),
                mean_abs_delta_D=average(d_changes))


def repeated_futures(records, events, p, selected, guard):
    """Condition on a specified first write. Future draws are not new training seeds."""
    from .storage import digest
    groups = defaultdict(dict)
    for record in records:
        job = record["job"]
        for event in record["result"]["events"]:
            key = job["seed"], job["map"], event["t"]
            e = events[key]
            check(event["origin"] == digest([e["source"], e["points"][0]]), "future source")
            for trial in event["trials"]:
                check(trial["i"] not in groups[key], "duplicate future")
                groups[key][trial["i"]] = trial
    seeds = selected["seeds"][::p["secondary"]["replicate_stride"]]
    expected = {(s, m, t) for s in seeds for m in p["maps"] for t in p["interventions"]}
    check(set(groups) == expected, "incomplete replication grid")
    rows = []
    n = selected["repeats"]
    for key, items in groups.items():
        guard()
        check(set(items) == set(range(1, n+1)), "incomplete future sample")
        counts = {k: Counter() for k in ("D", "F", "E")}
        actual = events[key]["points"][0]
        rowscores = []
        for item in items.values():
            point = dict(zip(CELLS, item["y"], strict=True))
            row = scores(point, actual["MM"]-actual["RR"], p)
            rowscores.append(row)
            for k in counts:
                counts[k][direction(row[k], p)] += 1
        m = {k: average([r[k] for r in rowscores]) for k in rowscores[0]}
        check(m["abs_E"] + p["tolerance"] >= abs(m["E"]), "absolute value order")
        rows.append(dict(seed=key[0], map=key[1], t=key[2], n=n,
                         means=m, abs_mean_E=abs(m["E"]),
                         signs={k: {d: v[d] for d in SIGN_NAMES} for k, v in counts.items()},
                         changed_action=sum(r["action"] is not None for r in items.values())))
    return dict(events=len(rows), repeats=n, seeds=seeds, trials=n*len(rows),
                path_mean_abs_E=average([r["means"]["abs_E"] for r in rows]),
                mean_abs_path_mean_E=average([r["abs_mean_E"] for r in rows]),
                opposite_path_D=sum(bool(r["signs"]["D"]["positive"] and
                                         r["signs"]["D"]["negative"]) for r in rows),
                rows=rows)
