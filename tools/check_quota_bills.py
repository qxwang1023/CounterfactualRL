"""Reconcile real branch clocks and independent cumulative equal-time prefixes."""
from __future__ import annotations

from bisect import bisect_right
from fractions import Fraction as F
from itertools import accumulate
from pathlib import Path
import sys

if __package__:
    from . import check_quota_facts as f, check_quota_intervals as direct
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_facts as f
    import check_quota_intervals as direct

TIMED = ("history_flag", "history_p", "quota_flag", "quota_p", "updated_flag", "smooth_flag",
         "weighted", "quota_lazy")
CONTROLS = ("history_flag", "quota_flag", "updated_flag", "smooth_flag")
OFFSETS = (0, 1, 7, 2, 6, 3, 5, 4)
COLUMNS = dict(unit="ns",
    visible=("factual", "project", "replay", "verify", "through_anchor", "mm_updates", "rm_updates",
             "menus", "mm_frozen", "rm_frozen"),
    shared=("prefix", "classify", "assignment_process", "exact", "sort", "compose", "ranking_process",
            "audit_recreation", "census_recreation", "four_cells", "census_process", "flat"),
    allocation=f.RULES[:5], branch=("restore", "continuation", "frozen", "fingerprint"),
    rules=f.RULES, timed=TIMED, measured=("wall_ns", "process_ns", "replay_ns", "assign_ns", "exact_ns",
        "finish_ns", "menu_pairs", "precise", "second_passes"),
    setup=("screen_recreation", "price_recreation"),
    prices="physical slot order, zero outside the candidate pool")


def nonnegative(seq, n):
    f.check(type(seq) is list and len(seq) == n and all(type(v) is int and v >= 0 for v in seq),
            "bad integer clocks")


def exact_work(item, rule):
    if rule == "weighted":
        return len(item.pool)
    if rule not in ("quota_p", "quota_lazy", "history_p"):
        return 0
    chosen = set(item.picks("history_flag" if rule == "history_p" else "quota_flag"))
    work = 0
    for s in range(9):
        members = {i for i in item.pool if i % 9 == s and item.p[i]}
        if chosen & members and members-chosen:
            work += len(members)
    return work


def validate(ds):
    f.same(ds.body("costs")["metadata"]["columns"], COLUMNS, "physical timing columns")
    s = ds.roster
    for item, row in zip(ds.items, ds.body("costs")["blocks"], strict=True):
        n = item.number
        f.check(row["number"] == n and type(row["number"]) is int, "timing position")
        for k in ("visible", "shared", "allocation"):
            nonnegative(row[k], len(COLUMNS[k]))
        nonnegative(row["original"], 8 if n in s.original else 0)
        v, a = row["visible"], row["shared"]
        f.check(abs(v[4]-sum(v[:4])) <= 3 and sum(v[5:]) <= v[2]+5 and min(v[:5]) > 0
                and a[2] >= a[1]+sum(row["allocation"]) and a[6] >= sum(a[3:6])
                and a[10]+2 >= a[8]+a[9] and min(a[j] for j in (0, 2, 6, 9, 10, 11)) > 0
                and all(row["original"]), "inconsistent clock totals")
        f.check(len(row["branch"]) == 13, "R rule coverage")
        for seq in row["branch"]:
            nonnegative(seq, 4)
            f.check(seq[1] > 0 if item.budget() else not any(seq), "R clock versus K")
        f.check(("diagnostic" in row) == (n in s.timed), "timing membership")
        if n not in s.timed:
            continue
        meter = row["diagnostic"]
        period = s.timed.index(n)
        f.same(meter["order"], [TIMED[(j+period) % 8] for j in OFFSETS], "timing order")
        nonnegative(meter["setup"], 2)
        nonnegative(meter["prices"], 72)
        f.check({i for i, v in enumerate(meter["prices"]) if v} == item.pool, "price support")
        for name, vector in zip(TIMED, meter["measured"], strict=True):
            nonnegative(vector, 9)
            expected = exact_work(item, name)
            wall, _, replay, order, precise, finish, comparisons, scored, extra = vector
            f.check(wall == replay+order+precise+finish > 0 and scored == expected
                    and extra == (scored if name == "quota_lazy" else 0)
                    and extra*128 <= comparisons <= 128*(72+extra), "deployed workload")
            if name in ("quota_p", "history_p", "weighted"):
                f.check(comparisons == 72*128, "incomplete menus")


def columns(tag, rows):
    result = {k: 0 for k in COLUMNS[tag]}
    for vector in rows:
        for k, value in zip(COLUMNS[tag], vector, strict=True):
            result[k] += value
    return result


def totals(rows):
    diagnostics = [row["diagnostic"] for row in rows if "diagnostic" in row]
    prices = [v for m in diagnostics for v in m["prices"] if v]
    result = {name: columns(name, (row[name] for row in rows)) for name in ("shared", "visible", "allocation")}
    result["branch"] = {rule: columns("branch", (row["branch"][j] for row in rows))
                        for j, rule in enumerate(f.RULES)}
    result["original"] = sum(v for r in rows for v in r["original"])
    result["pricing"] = dict(positions=len(prices), total=sum(prices))
    result["setup"] = columns("setup", (row["setup"] for row in diagnostics))
    return result


def description(changes):
    ordered = sorted(changes)
    n = len(ordered)
    median = ordered[n//2] if n % 2 else (ordered[n//2-1]+ordered[n//2])/2
    return dict(total=sum(ordered), median=median, p10=float(direct.quantile(ordered, F(1, 10))),
                p90=float(direct.quantile(ordered, F(9, 10))),
                above_zero=sum(v > 0 for v in ordered), below_zero=sum(v < 0 for v in ordered),
                equal=ordered.count(0))


def measured(row, method):
    return row["diagnostic"]["measured"][TIMED.index(method)]


def actual(panel):
    shared = sum(r["visible"][0]+r["visible"][1] for b, r in panel)
    k = sum(b.budget() for b, _ in panel)
    results, screens, full = {}, {}, {}
    for name in TIMED:
        rule = f.NEW if name == "quota_lazy" else name
        hits = sum(len(set(b.picks(rule)) & b.goals) for b, _ in panel)
        vectors = [measured(row, name) for _, row in panel]
        work = columns("measured", vectors)
        screens[name] = [row[0] for row in vectors]
        paid = [sum(row["branch"][f.RULES.index(rule)][:-1]) for _, row in panel]
        full[name] = [x+y for x, y in zip(screens[name], paid, strict=True)]
        ns = shared+sum(full[name])
        results[name] = dict(hits=hits, wall=work["wall_ns"], paid=sum(paid), end_to_end=ns,
                             per_100=f.percent(hits, k), seconds_per_hit=f.digits(F(ns, hits*10**9))
                             if hits else None, work=work)
    changes = {}
    for name in TIMED:
        if name != f.NEW:
            changes[name] = {title: description([a-b for a, b in zip(v[f.NEW], v[name], strict=True)])
                             for title, v in (("screen", screens), ("end_to_end", full))}
    return dict(blocks=len(panel), seats=k, common=shared, results=results,
                primary_minus_comparator=changes)


def curve(b, row, method, factor, stress):
    """Cumulative exact nanosecond prices at all prefixes, including zero."""
    k = b.budget()
    fees = row["diagnostic"]["prices"]
    overhead = sum(row["visible"][:2])+measured(row, method)[0]
    extension = sum(measured(row, "weighted")[4:6]) if method == f.NEW and stress else 0
    curve = list(accumulate((factor*fees[i] for i in b.orders[method]), initial=F(overhead)))
    return [v+(extension if j > k else 0) for j, v in enumerate(curve)]


def affordable(b, row, name, cumulative, cap, factor):
    """Invert a monotone spending curve, retaining the unspent part of the next seat."""
    ordered = b.orders[name]
    last = bisect_right(cumulative, cap)-1
    f.check(b.budget() <= last <= len(ordered), "unable to buy original prefix")
    hits = len(b.goals.intersection(ordered[:last]))
    partial = partial_hit = F(0)
    if last < len(ordered):
        j = ordered[last]
        price = factor*row["diagnostic"]["prices"][j]
        # Subtract the admission fee for crossing K before interpolating R.
        partial = max(F(0), 1-(cumulative[last+1]-cap)/price)
        partial_hit = partial*(j in b.goals)
    scaled = int(cumulative[last]*factor.denominator)
    f.check(scaled == cumulative[last]*factor.denominator and 0 <= partial < 1, "fractional billing")
    return [last, hits, scaled, int(cap*factor.denominator)-scaled, str(last+partial), str(hits+partial_hit)]


def parity(panel, control, factor, stress=False):
    methods = (f.NEW, control)
    records = []
    capacity = F(0)
    for b, row in panel:
        series = [curve(b, row, k, factor, stress) for k in methods]
        ceiling = max(values[b.budget()] for values in series)
        capacity += ceiling
        sides = [affordable(b, row, k, values, ceiling, factor)
                 for k, values in zip(methods, series, strict=True)]
        records.append([b.number, int(ceiling*factor.denominator), *sides])
    summary, credited = {}, {}
    budgets = [b.budget() for b, _ in panel]
    for j, name in enumerate(methods, 2):
        seats, hits, payments, reserve, count, values = zip(*(r[j] for r in records), strict=True)
        actual_ns = F(sum(payments), factor.denominator)
        f.check(capacity-actual_ns == F(sum(reserve), factor.denominator), "equal-time reconciliation")
        credited[name] = sum(map(F, values))
        summary[name] = dict(seats=sum(seats), hits=sum(hits), extra_seats=sum(seats)-sum(budgets),
            more_blocks=sum(a > b for a, b in zip(seats, budgets, strict=True)),
            spent_ns=str(actual_ns), leftover_ns=str(capacity-actual_ns),
            fractional_seats=f.digits(sum(map(F, count))), fractional_hits=f.digits(credited[name]))
    return dict(cap_ns=str(capacity), rules=summary, net=summary[f.NEW]["hits"]-summary[control]["hits"],
                fractional_net=f.digits(credited[f.NEW]-credited[control]), pairs=f.key(records))


def verify(ds):
    guard = f.Watch("independent costs")
    validate(ds)
    table = ds.body("timing")["accounting"]
    f.same(table["phases"], totals(ds.body("costs")["blocks"]), "phase summaries")
    indexed = {b.number: b for b in ds.items}
    panel = [(indexed[n], ds.row("costs", n)) for n in ds.roster.timed]
    f.same(table["matched"], actual(panel), "actual paid time")
    guard()
    for control in CONTROLS:
        for factor in (F(1, 2), F(1), F(2)):
            f.same(table["equal_time"][control][str(factor)], parity(panel, control, factor),
                   "offline equal-time prefixes")
            guard()
        f.same(table["extension_charge"][control], parity(panel, control, F(1), stress=True),
               "extension stress price")
    guard()
    return f.key(table)
