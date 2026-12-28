"""Descriptive tables downstream of the locked estimands.

All gaps are probability differences. Counts in a row have the same unit until
a field explicitly says steps, spells, or seeds.
"""
from __future__ import annotations

from collections import Counter
from math import fsum
from statistics import fmean

from .replication_data import MARKS, at_horizon, identify, positions
from .replication_stats import (analyze, category, contrast, intervals, timeline)
from .storage import digest
from .write_fork import check
from .write_stats import percentile


def distribution(items):
    xs = sorted(items)
    if not xs:
        return {"n": 0}
    return dict(n=len(xs), mean=fmean(xs), median=percentile(xs, .5),
                p90=percentile(xs, .9), p95=percentile(xs, .95),
                minimum=xs[0], maximum=xs[-1])


def mean_rows(rows):
    check(rows and all(r.keys() == rows[0].keys() for r in rows), "missing paired row")
    return {k: fmean(r[k] for r in rows) for k in rows[0]}


def onset(events, h):
    def occurred(t):
        return t is not None and t <= h

    result = {}
    for i, key in enumerate(MARKS):
        ticks = [v["first"][i] for v in events.values() if occurred(v["first"][i])]
        result[key] = distribution(ticks)
    return result


def choose(events, p, seeds):
    """Post hoc illustrations only. Ties use the registered grid order."""
    keys = list(positions(p, seeds))
    index = p["horizons"].index(p["primary"])
    scores = {k: contrast(events[k]["y"][index]) for k in keys}

    def worst(rule, metric="abs_E"):
        group = [k for k in keys if rule(k, scores[k])]
        return max(group, key=lambda k: scores[k][metric]) if group else None

    def kind(s):
        return category(s["D"], s["F"], p["material"])

    zero = next((k for k in keys if all(len(set(row)) == 1 for row in events[k]["y"])
                 and events[k]["first"][MARKS.index("greedy")] is None), None)
    return dict(largest=worst(lambda k, s: True),
                miss=worst(lambda k, s: kind(s) == "miss" and abs(s["D"]) >= p["tail"]),
                blind=worst(lambda k, s: abs(s["D"]) >= p["tail"] and
                            max(abs(s["FM"]), abs(s["FR"])) <= p["tolerance"]),
                reversal=worst(lambda k, s: kind(s) == "reversal"), zero=zero)


def main_table(events, p, seeds, guard):
    """Reproduce every primary term including the complete ordered seed vector."""
    tables = {}
    seed_rows = {}
    for h in p["horizons"]:
        guard()
        rows = at_horizon(events, p, seeds, h)
        result = analyze(rows, seeds, p, guard, bootstrap=h == p["primary"])
        seed_rows[str(h)] = [[s, r] for s, r in result.pop("by_seed").items()]
        result["seed_digest"] = digest(seed_rows[str(h)])
        result["onsets"] = onset(events, h)
        count = Counter(identify(key)[0] for key, observation in events.items()
                        if contrast(observation["y"][p["horizons"].index(h)])["abs_E"] >= p["tail"])
        result["tail_seeds"] = len(count)
        result["max_tail_per_seed"] = max(count.values(), default=0)
        tables[str(h)] = result
    return dict(examples=choose(events, p, seeds), tables=tables), seed_rows


def horizon_check(entries, p):
    """Each row describes one position over the whole window, not a new observation per h."""
    n = len(entries)
    tail = [x for x in entries if x["high"]]
    caught = [x for x in tail if x["caught"]]
    missed = [x for x in tail if not x["caught"]]
    spells = [(a, b) for x in tail for a, b in x["bouts"]]
    end = p["horizons"][-1]
    window_lengths = [b-a+1 for a, b in spells]
    censored = sum(b == end for _, b in spells)
    cross = sum(any(a <= h <= b for h in p["horizons"]) for a, b in spells)
    length_bounds = {}
    for duration in (2, *p["horizons"][1:]):
        observed = sum(length >= duration for length in window_lengths)
        unresolved = sum(b == end and b-a+1 < duration for a,b in spells)
        length_bounds[str(duration)] = dict(known=observed, possible=observed+unresolved, n=len(spells))
    check(sum(window_lengths) == sum(x["high"] for x in entries), "duration accounting")
    check(censored == sum(x["censored"] for x in entries), "end of window")
    return dict(n=n, ever=len(tail), caught=len(caught), missed=len(missed),
                capture=len(caught)/len(tail) if tail else None,
                multi=sum(len(x["bouts"]) > 1 for x in tail), censored=censored,
                duration_bounds=length_bounds,
                first_high=distribution(x["first_high"] for x in tail),
                active_steps=distribution(x["high"] for x in tail),
                missed_steps=distribution(x["high"] for x in missed),
                steps_above=sum(window_lengths), duration=distribution(window_lengths),
                completed=distribution(b-a+1 for a, b in spells if b < end),
                spells_caught=cross, spells_missed=len(spells)-cross,
                zero_error_steps=sum(end+1-x["active"] for x in entries),
                peak=distribution(abs(x["peak"]) for x in tail),
                loss=distribution(x["loss"] for x in entries),
                loss_given_tail=distribution(x["loss"] for x in tail),
                loss_given_miss=distribution(x["loss"] for x in missed),
                missed_peak=distribution(abs(x["peak"]) for x in missed))


def recoveries(entries):
    """Do not confuse rejoining the same physical state with the end of a large error."""
    split = [x for x in entries if x["state"]["split"] is not None]
    returned = [x["state"] for x in split if x["state"]["rejoin"] is not None]
    actions = [x for x in entries if x["action"] is not None]
    gaps = [x for x in entries if x["first"] is not None]
    big = [x for x in entries if x["first_high"] is not None]
    for v in (*gaps, *split):
        check(v["action"] is not None, "divergence without action")
    return dict(n=len(entries), action=len(actions), split=len(split), rejoined=len(returned),
                state_duration=distribution(x["rejoin"] - x["split"] for x in returned),
                never_rejoined=len(split)-len(returned),
                multiple_departures=sum(x["state"]["departures"] > 1 for x in split),
                any_gap=len(gaps), action_to_gap=distribution(x["first"]-x["action"] for x in gaps),
                action_to_large=distribution(x["first_high"]-x["action"] for x in big),
                first_large_ended=sum(x["first_below"] is not None for x in big),
                first_still_large=sum(x["first_below"] is None for x in big),
                first_large_after_rejoin=sum(x["state"]["rejoin"] is not None and
                                             x["first_high"] >= x["state"]["rejoin"] for x in big))


def dense_table(paths, original, p, seeds, guard, decoder, denominators):
    """Use only the preselected training seeds. Never add case-only reconstructions."""
    ordered = list(positions(p, sorted(seeds)))
    check(set(ordered) == set(paths), "mismatched dense cohort")
    details = {}
    curves = [dict(high=0, starts=0, ends=0, occupied=0) for _ in range(max(p["horizons"])+1)]
    for key in ordered:
        guard()
        _, layout, _ = identify(key)
        den = denominators[layout]
        event = paths[key]
        rows = decoder(event["whole"], den)
        check(digest(rows) == event["sha256"], "integer sequence digest")
        info = timeline(rows, den, p["horizons"])
        coarse = original[key]
        for h, row in zip(p["horizons"], coarse["y"], strict=True):
            check(all(abs(a/den - b) <= p["tolerance"] for a, b in zip(rows[h], row, strict=True)),
                  "wrong dense cohort or order")
        state = event["state"]
        visit = coarse["first"][MARKS.index("visit")]
        split = state["split"]
        check((split+1 if split is not None and split < 512 else None) == visit, "state onset")
        action = coarse["first"][MARKS.index("action")]
        check(info["first"] is None or action is not None and action <= info["first"],
              "error before action")
        check(not info["caught"] or info["high"] > 0, "impossible catch")
        check(state["rejoin"] is None or split is not None and split < state["rejoin"] <= 512,
              "state rejoin")
        for a, b in info["bouts"]:
            curves[a]["starts"] += 1
            if b < 512:
                curves[b+1]["ends"] += 1
        for h, (mm, mr, rm, rr) in enumerate(rows):
            diff = abs(mm+rm-mr-rr)
            curves[h]["high"] += 20*diff >= 2*den
            curves[h]["occupied"] += diff*10**12 > 2*den
        details[key] = dict(info, state=state, action=action)
    for h, row in enumerate(curves):
        check(row["high"] == (curves[h-1]["high"] if h else 0) + row["starts"] - row["ends"],
              "entries and exits do not balance")
    panels = {}
    for group in [*p["maps"], *p["interventions"]]:
        entries = [d for k, d in details.items() if group in identify(k)[1:]]
        panels[str(group)] = horizon_check(entries, p)
    columns = dict(caught=[], ever=[], missed=[], loss=[])
    for s in sorted(seeds):
        entries = [details[key] for key in positions(p, [s])]
        ever = sum(bool(d["high"]) for d in entries)
        caught = sum(d["caught"] for d in entries)
        columns["ever"].append(ever/9)
        columns["caught"].append(caught/9)
        columns["missed"].append((ever-caught)/9)
        columns["loss"].append(fmean(d["loss"] for d in entries))
    bounds = intervals(columns, p["bootstrap"], guard, ratios={"capture": ("caught", "ever")})
    missed = [k for k in ordered if details[k]["high"] and not details[k]["caught"]]
    peak_loss = max(ordered, key=lambda k: details[k]["loss"])
    hidden = max(missed, key=lambda k: abs(details[k]["peak"])) if missed else None
    entries = list(details.values())
    table = dict(seeds=len(seeds), overall=horizon_check(entries, p), panels=panels,
                 intervals=bounds, recovery=recoveries(entries), steps=curves,
                 examples=dict(hidden=hidden, most_loss=peak_loss),
                 peak_h={k: details[k]["peak_h"] for k in (hidden, peak_loss) if k is not None})
    return table, details


def anchor_table(events, original, p, seeds, guard):
    """R as sampling anchor. The experiment and its controls retain their physical labels."""
    keys = list(positions(p, sorted(seeds)))
    check(set(events) == set(keys), "anchor sample")
    tables = {}
    for i, h in enumerate(p["horizons"]):
        paired = []
        for k in keys:
            a, b = (contrast(grid[k]["y"][i]) for grid in (original, events))
            check(original[k]["y"][0] == events[k]["y"][0], "changed first write")
            paired.append(dict(primary=a["abs_E"], switched=b["abs_E"], delta=b["abs_E"]-a["abs_E"],
                               signed_delta=b["E"]-a["E"], path_shift=abs(a["E"]-b["E"]),
                               changed=abs(a["E"]-b["E"]) > p["tolerance"],
                               online_flip=category(a["D"], b["D"], p["material"]) == "reversal",
                               gained=a["abs_E"] < p["tail"] <= b["abs_E"],
                               lost=b["abs_E"] < p["tail"] <= a["abs_E"]))
        counts = ("changed", "online_flip", "gained", "lost")
        table = {k: sum(r[k] for r in paired) for k in counts}
        table.update({k: fmean(r[k] for r in paired) for k in paired[0] if k not in counts})
        if h == p["primary"]:
            cols = {k: [fmean(r[k] for r in paired[j:j+9]) for j in range(0, len(paired), 9)]
                    for k in ("primary", "switched", "delta", "path_shift")}
            table["intervals"] = intervals(cols, p["bootstrap"], guard)
        tables[str(h)] = table
    return dict(n=len(keys), seeds=len(seeds), changed_tapes=sum(not e["same_tapes"] for e in events.values()),
                tables=tables)


def matching_size(edges):
    """Largest number of acceptable pairs, allowing each column once."""
    owner = {}

    def assign(i, visited):
        for j in edges[i]:
            if j in visited:
                continue
            visited.add(j)
            if j not in owner or assign(owner[j], visited):
                owner[j] = i
                return True
        return False

    for i in range(len(edges)):
        assign(i, set())
    return len(owner)


def finite_pairings(left, right, scale):
    """Sharp limits under permutations of two finite sets of observed streams.

    Sorted assignments bound absolute costs. Binary threshold counts instead
    require separate maximum matchings for a hit and for a non-hit.
    """
    n = len(left)
    check(n == len(right) and n > 0 and scale > 0 and
          all(type(v) is int and 0 <= v <= scale for side in (left,right) for v in side),
          "column totals or denominator")
    a, b = sorted(left), sorted(right)
    low = sum(abs(x-y) for x,y in zip(a,b,strict=True))
    high = sum(abs(x-y) for x,y in zip(a,reversed(b),strict=True))
    original = [abs(x-y) for x,y in zip(left,right,strict=True)]
    check(abs(sum(a)-sum(b)) <= low <= sum(original) <= high, "permutation costs")

    def largest(hit):
        edges = [[j for j,y in enumerate(b) if (20*abs(x-y) >= scale) == hit] for x in a]
        return matching_size(edges)

    min_tail = n-largest(False)
    max_tail = largest(True)
    check(min_tail <= sum(20*x >= scale for x in original) <= max_tail, "permutation hits")
    return dict(min_abs=low/(scale*n), max_abs=high/(scale*n),
                min_tail=min_tail/n, max_tail=max_tail/n,
                variable_abs=int(low < high), variable_tail=int(min_tail < max_tail))


def re_pair(rows, den):
    """Permute *only* subsequent streams within the same paid intervention.

    The n(n-1) off-diagonal pairs are a diagnostic for independent pairing.
    They share rows, columns and prefix. They never enter the training seed count.
    """
    n = len(rows)
    check(n > 1 and all(len(row) == 4 and all(type(x) is int and 0 <= x <= den for x in row)
                        for row in rows), "trial probabilities")
    scale = 2*den
    a = [mm+rm for mm, _, rm, _ in rows]
    b = [mr+rr for _, mr, _, rr in rows]
    same = [x-y for x, y in zip(a, b, strict=True)]
    other = [x-y for i, x in enumerate(a) for j, y in enumerate(b) if i != j]
    check(sum(other) == (n-1)*sum(same), "signed contrast changed under re-pairing")
    covariance = n*sum(x*y for x, y in zip(a, b, strict=True)) - sum(a)*sum(b)
    check(sum(x*x for x in other) - (n-1)*sum(x*x for x in same) == 2*covariance,
          "second-moment decomposition")
    return dict(E=sum(same)/(scale*n), abs_mean_E=abs(sum(same))/(scale*n),
                abs_E=sum(map(abs, same))/(scale*n),
                unpaired=sum(map(abs, other))/(scale*n*(n-1)),
                covariance=covariance/(scale**2*n*(n-1)),
                large=sum(abs(e)*20 >= scale for e in same)/n,
                large_unpaired=sum(abs(e)*20 >= scale for e in other)/(n*(n-1)))


def paired_trials(event, den, n, first):
    check(event["first"] == first and len(event["rows"]) == len(event["actions"]) == n,
          "future IDs")
    standard, reverse, shifts = [], [], []
    for row, action in zip(event["rows"], event["actions"], strict=True):
        mm, mr, rm, rr, other_mr, other_rr = row
        standard.append([mm, mr, rm, rr])
        reverse.append([mm, other_mr, rm, other_rr])
        x, y = mm+rm-mr-rr, mm+rm-other_mr-other_rr
        for draw, h in zip((x, y), action, strict=True):
            check((h is None and draw == 0) or (type(h) is int and 1 <= h <= 128),
                  "gap without action split")
        shifts.append(dict(change=abs(x-y)*10**12 > 2*den, shift=abs(x-y)/(2*den),
                           both=min(abs(x), abs(y))*10 >= den,
                           one=min(abs(x), abs(y))*10 < den <= max(abs(x), abs(y))*10,
                           flipped=(mm-rr)*(mm-other_rr) < 0 and
                           min(abs(mm-rr), abs(mm-other_rr))*100 >= den))
    primary = re_pair(standard, den)
    other = re_pair(reverse, den)
    sensitivity = finite_pairings([a+c for a,_,c,_ in standard], [b+d for _,b,_,d in standard], 2*den)
    return dict(**primary, reverse=other["abs_E"], reverse_signed=other["E"],
                reverse_large=other["large"], delta=other["abs_E"]-primary["abs_E"],
                independent_delta=primary["unpaired"]-primary["abs_E"],
                **sensitivity, **mean_rows(shifts))


def future_table(events, original, p, seeds, guard, denominators, n, first):
    """Average within event, then seed. Pair training prefixes in every interval."""
    check(set(events) == set(positions(p, seeds)), "future subset")
    by_seed, entries = [], {}
    h = p["horizons"].index(p["primary"])
    for s in sorted(seeds):
        guard()
        rows = []
        for key in positions(p, [s]):
            den = denominators[identify(key)[1]]
            values = paired_trials(events[key], den, n, first)
            values["original"] = contrast(original[key]["y"][h])["abs_E"]
            entries[key] = values
            rows.append(values)
        by_seed.append(mean_rows(rows))
    estimates = mean_rows(by_seed)
    cols = {k: [row[k] for row in by_seed] for k in
            ("abs_E", "abs_mean_E", "reverse", "delta", "unpaired", "independent_delta")}
    total = len(entries) * n
    counts = {key: round(total * estimates[key]) for key in
              ("change", "both", "one", "flipped", "large", "reverse_large")}
    check(counts["large"] + counts["reverse_large"] == 2*counts["both"] + counts["one"],
          "paired tails")
    limits = {k: round(total * estimates[k]) for k in ("min_tail","max_tail")}
    limits.update({k: round(len(entries)*estimates[k]) for k in ("variable_abs","variable_tail")})
    return dict(seeds=len(seeds), n=len(entries), matched=total, draws=n, pairing=limits,
                means=estimates, counts=counts,
                intervals=intervals(cols, p["bootstrap"], guard)), entries
