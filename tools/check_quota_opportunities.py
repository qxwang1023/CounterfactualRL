"""Verify the fixed-quota explanation with full cell permutations and separate billing."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
from itertools import permutations
import json
from math import factorial
from pathlib import Path
import sys

if __package__:
    from . import check_quota_bills as bills, check_quota_facts as f, check_quota_tickets as laws
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_bills as bills
    import check_quota_facts as f
    import check_quota_tickets as laws

GROUPS = ("unfunded", "full", "no_target", "all_targets", "one_score", "mixed_scores")
TYPES = ("history", "quota")
RAW = ("cells", "candidates", "seats", "targets", "ceiling", "precise", "swaps",
       "flag_hits", "p_hits", "gained", "lost", "wins", "losses", "ties")


@lru_cache(maxsize=2048)
def enumerate_cell(signature, k):
    """At most 8! ways, giving every physical candidate its own identity."""
    m = len(signature)
    f.check(0 < k < m <= 8, "invalid partial group")
    score = [v[0] for v in signature]
    is_target = [v[1] for v in signature]
    counts = Counter()
    total = factorial(m)
    lottery = exact = 0
    for ticket in permutations(range(m)):
        uniform = sum(is_target[i] for i in ticket[:k])
        top = sorted(ticket, key=score.__getitem__, reverse=True)
        hits = sum(is_target[i] for i in top[:k])
        lottery += uniform
        exact += hits
        counts[hits-uniform] += 1
    return F(lottery, total), F(exact, total), {j: F(v, total) for j, v in counts.items()}


def group(item, candidates, original, refined):
    chosen = set(candidates) & original
    ordered = set(candidates) & refined
    win = set(candidates) & item.goals
    m, k, good = len(candidates), len(chosen), len(win)
    p = {i: item.p[i] for i in candidates}
    f.check(len(ordered) == k and m <= 8 and min(p.values()) > 0, "changed group size")
    lottery = sorted(candidates, key=item.blind.index)
    f.check(chosen == set(lottery[:k]) and ordered ==
            set(sorted(lottery, key=p.get, reverse=True)[:k]), "fixed-seat decisions")
    row = Counter(cells=1, candidates=m, seats=k, targets=good, ceiling=min(k, good),
                  flag_hits=len(chosen & win), p_hits=len(ordered & win), swaps=len(chosen-ordered),
                  gained=len((ordered-chosen) & win), lost=len((chosen-ordered) & win))
    law = {0: F(1)}
    if k == 0 or k == m:
        tag = "full" if k else "unfunded"
    else:
        row["precise"] = m
        for x in win:
            for y in set(candidates)-win:
                row["ties" if p[x] == p[y] else ("wins" if p[x] > p[y] else "losses")] += 1
        if good == 0 or good == m:
            tag = "all_targets" if good else "no_target"
        else:
            ranks = {v: i for i, v in enumerate(sorted(set(p.values())))}
            tag = "one_score" if len(ranks) == 1 else "mixed_scores"
            pattern = tuple(sorted((ranks[p[i]], int(i in win)) for i in candidates))
            base, effort, law = enumerate_cell(pattern, k)
            row.update(expected_flag=base, expected_p=effort)
    if "expected_flag" not in row:
        row["expected_flag"] = row["expected_p"] = row["flag_hits"]
    f.check(row["p_hits"]-row["flag_hits"] in law, "unattainable cell contrast")
    return tag, row, law


def summary(row):
    pairs = row["wins"]+row["ties"]+row["losses"]
    result = {k: row[k] for k in RAW}
    frac = (F(row["ties"], 2)+row["wins"])/pairs if pairs else None
    return dict(**result, pairs=pairs, concordance=str(frac) if pairs else None,
                net=row["gained"]-row["lost"], expected_flag=str(row["expected_flag"]),
                expected_p=str(row["expected_p"]), expected_net=str(row["expected_p"]-row["expected_flag"]))


def count(items, scheme, guard):
    accum = {tag: Counter() for tag in GROUPS}
    n_seats = unused = 0
    distribution = []
    per_block = {}
    for item in items:
        guard()
        a, b = (set(item.picks(scheme+suffix)) for suffix in ("_flag", "_p"))
        n_seats += item.budget()
        unflagged = {i for i in a if item.p[i] == 0}
        f.check(unflagged == {i for i in b if item.p[i] == 0} and not unflagged & item.goals,
                "unflagged positions changed")
        unused += len(unflagged)
        per_block[item.number] = 0
        pmf = {0: F(1)}
        for s in range(9):
            cell = [i for i in range(s, 72, 9) if item.p[i]]
            if cell:
                key, data, probabilities = group(item, cell, a, b)
                accum[key].update(data)
                per_block[item.number] += data["precise"]
                pmf = laws.times(pmf, probabilities)
        distribution.append(pmf)
    net = Counter()
    for record in accum.values():
        net.update(record)
    total = summary(net)
    f.check(total["seats"]+unused == n_seats and sum(per_block.values()) == total["precise"],
            "fixed seat accounting")
    result = dict(blocks=len(items), seats=n_seats, unflagged_seats=unused,
                  partial_blocks=sum(map(bool, per_block.values())), total=total,
                  groups={k: summary(row) for k, row in accum.items()},
                  shared=laws.mass_summary(distribution, total["net"], guard))
    return result, per_block


def differences(more, less):
    v = sorted(y-x for x, y in zip(less, more, strict=True))
    mid = len(v)//2
    median = v[mid] if len(v) % 2 else ((v[mid-1]+v[mid])/2 if v else None)
    return dict(total=sum(more)-sum(less), median=median, positive=sum(x > 0 for x in v),
                negative=sum(x < 0 for x in v), zero=v.count(0))


def price(panel, baseline, exact, counts):
    columns = (*bills.COLUMNS["measured"], "hits", "common_ns", "paid_ns", "cached_ns", "total_ns")
    table = {}
    prices = ("cached_ns", "total_ns")
    for method in (baseline, exact):
        rule = method if method != "quota_lazy" else "quota_p"
        table[method] = {k: [] for k in columns}
        for obs, entry in panel:
            data = dict(zip(bills.COLUMNS["measured"], bills.measured(entry, method), strict=True))
            f.check(data["precise"] == (0 if method == baseline else counts[obs.number]),
                    "compared position count")
            data["hits"] = sum(i in obs.goals for i in obs.picks(rule))
            data["common_ns"] = sum(entry["visible"][:2])
            data["paid_ns"] = sum(entry["branch"][f.RULES.index(rule)][:3])
            data["cached_ns"] = data["paid_ns"]+data["wall_ns"]
            data["total_ns"] = data["cached_ns"]+data["common_ns"]
            for key in columns:
                table[method][key].append(data[key])
    totals = {name: {key: sum(values) for key, values in arr.items()} for name, arr in table.items()}
    per_second = {k: {name: str(F(v["hits"], v[k])*10**9) if v[k] else None
                      for name, v in totals.items()} for k in prices}
    extras = {k: differences(table[exact][k], table[baseline][k]) for k in ("wall_ns", "paid_ns", *prices)}
    return dict(blocks=len(panel), seats=sum(b.budget() for b, _ in panel), methods=totals,
                extra_ns=extras, hits_per_second=per_second)


def check_costs(panel, counted):
    out = {}
    for exact in ("history_p", "quota_p", "quota_lazy"):
        family = exact.split("_")[0]
        before, counts = family+"_flag", counted[family]
        out[exact] = {}
        for group, value in (("all", None), ("no_partial_cell", False), ("partial_cell", True)):
            selected = [row for row in panel if value is None or bool(counts[row[0].number]) == value]
            out[exact][group] = price(selected, before, exact, counts)
    return out


def verify(ds, document):
    plan = f.reg.load("quota-opportunity-plan")
    f.check(plan["schema"] == "quota-fixed-opportunities/1"
            and plan["registration"] == ds.roster.registration
            and plan["within"]["classes"] == list(GROUPS) and plan["budget_percent"] == 5,
            "supplemental specification")
    bills.validate(ds)
    subset = [(ds.items[ds.roster.numbers.index(n)], ds.row("costs", n)) for n in ds.roster.timed]
    full, timed, evidence = {}, {}, {}
    for family in TYPES:
        guard = f.Watch("permutation enumeration "+family)
        full[family], _ = count(ds.items, family, guard)
        timed[family], evidence[family] = count([b for b, _ in subset], family, guard)
        guard()
    costs = check_costs(subset, evidence)
    required = dict(schema="quota-opportunities/1", plan=f.key(plan), results=ds.docs["results"]["sha256"],
                    timing=ds.docs["timing"]["sha256"], full=full, timed=timed, cost=costs)
    f.same(document, dict(body=required, sha256=f.key(required)), "cell probabilities or billing")
    return dict(verified=document["sha256"], blocks=len(ds.items), timed=len(subset),
                partial={k: v["partial_blocks"] for k, v in full.items()})


if __name__ == "__main__":
    base = f.ROOT/"config"
    data = f.read(base, f.registered())
    answer = verify(data, f.public(base, "opportunities"))
    f.check(not any(k == "lab" or k.startswith("lab.") for k in sys.modules), "producer code imported")
    print(json.dumps(answer, sort_keys=True))
