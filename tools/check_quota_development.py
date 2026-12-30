"""Independent, standard-library reconstruction of training priorities for 024.

Run with python -I -S tools/check_quota_development.py. No queue worker, learner,
fitted-model code, or prospective outcomes are imported or opened.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as Q
from functools import lru_cache
from hashlib import sha256
from itertools import groupby
import json
from math import comb, prod
from pathlib import Path
from random import Random
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
RANKS = 2**53
DEN = tuple(600**n for n in (16, 20, 25))
T = (1500, 3000, 4500)
HIST = (Q(22, 557), 0, 0, 0, Q(7, 564), Q(18, 565), 0, 0, 0)


def check(condition, what):
    if not condition:
        raise ValueError(f"historical allocation check: {what}")


def identity(data):
    text = json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return sha256(text.encode()).hexdigest()


def content(name):
    doc = json.loads((ROOT / "config" / (name+".json")).read_bytes())
    check(set(doc) == {"body", "sha256"} and doc["sha256"] == identity(doc["body"]), name)
    return doc["body"]


@lru_cache(maxsize=None)
def cut(length, index):
    """First 53-bit integer whose binary64 sampler returns at least index."""
    lo, hi = 0, RANKS
    while lo < hi:
        mid = (lo+hi)//2
        if int((mid/RANKS)*length) < index:
            lo = mid+1
        else:
            hi = mid
    return lo


def compatible(menu, action):
    if action not in menu:
        return 0, 0
    i = menu.index(action)
    return cut(len(menu), i), cut(len(menu), i+1)


def probability(clock, rows):
    fractions = []
    for lag, n, a, b, choice in rows:
        full = tuple(range(n))
        on = lambda bits: tuple(i for i in full if bits & 2**i)
        x, y = compatible(full, choice)
        m, p = compatible(on(a), choice)
        q, r = compatible(on(b), choice)
        rate = max(.04, .28/(1+(clock+lag-1)/2000))
        num, den = rate.as_integer_ratio()
        exploratory = (num*RANKS + den-1)//den
        common = exploratory * (y-x)
        both = (RANKS-exploratory) * max(0, min(p, r)-max(m, q))
        observed = (RANKS-exploratory) * (p-m)
        fractions.append(Q(common+both, common+observed))
    return 1-prod(fractions, start=Q(1))


def history():
    """Return unordered candidate facts and the separate historical tie key."""
    early = content("screen-development")["features"]
    old = content("write-display")["events"]
    second = content("replication-reference")["events"]
    orders = content("screen-queues")["blocks"]
    truth = content("screen-outcomes")["blocks"]
    records = {}
    for name, size, first in (("021", 8, 610001), ("022", 64, 7310001), ("023", 512, 8420001)):
        for block in range(size):
            check(not (ROOT / "STOP_REQUESTED").exists(), "stop")
            key = name, block
            row = records[key] = {}
            order = list(range(72))
            if name == "023":
                start = int.from_bytes(sha256(f"audit-lottery-023-v1|{block}|blind".encode()).digest(), "big")
                Random(start).shuffle(order)
                inputs = orders[block]["inputs"]
                gaps = dict(inputs["gaps"]["128"])
                menus = dict(inputs["choices"])
                changes = dict(truth[block]["difference"])
            for ticket, slot in enumerate(order):
                map_id, clock = divmod(slot % 9, 3)
                when, denom = T[clock], DEN[map_id]
                if name == "023":
                    gap = gaps.get(slot, 0)
                    choices = menus.get(slot, [])
                    positive = abs(changes.get(slot, 0))*20 >= denom
                else:
                    layout = ("short", "medium", "long")[map_id]
                    label = f"{layout}/{first+8*block+slot//9}/{when}"
                    gap = early["gap"].get(label, 0)
                    choices = early["choices"].get(label, [])
                    if name == "021":
                        numbers = old[label]["points"][2]
                        diff = abs(Q(str(numbers["MM"])) - Q(str(numbers["RR"])))
                        check(abs(diff-Q(1, 20)) > Q(1, 10**11), "ambiguous decimal classification")
                        positive = diff >= Q(1, 20)
                    else:
                        mm, _, rm, rr = second[label]
                        check(gap == mm-rm, "022 M gap")
                        positive = abs(mm-rr)*20 >= denom
                if abs(gap) < Q(denom, 100):
                    prob = probability(when, choices)
                    check(not positive or prob, "positive target without support")
                    row[slot] = (ticket, prob, int(positive))
    return records


def statistics(data, keys):
    """Within each scene sum the signed rank of targets, without pairing rows."""
    rows = [[0, 0, 0] for _ in HIST]
    wins = [0]*9
    cnt = [0]*9
    for key in keys:
        cells = [[] for _ in HIST]
        for slot, (_, p, label) in data[key].items():
            s = slot % 9
            rows[s][0] += 1
            if p:
                rows[s][1] += 1
                rows[s][2] += label
                cells[s].append((p, label))
        for s, cell in enumerate(cells):
            cnt[s] += comb(len(cell), 2)
            lower = 0
            for p, group in groupby(sorted(cell), key=lambda x: x[0]):
                values = list(group)
                higher = len(cell) - lower - len(values)
                wins[s] += (lower-higher) * sum(y for _, y in values)
                lower += len(values)
    smooth = [Q(t+1, n+16) for _, n, t in rows]
    volume = sum(n*rate for n, rate in zip(cnt, smooth, strict=True))
    slope = min(Q(1), max(Q(0), Q(3*sum(wins), 2)/(16+volume)))
    return dict(counts=rows, signed=wins, pairs=cnt, D=sum(wins), V=str(volume),
                base=list(map(str, smooth)), slope=str(slope), refreshed=[str(Q(t, n)) for n, _, t in rows])


def marginal(row, case, model, slope):
    """Seat-by-seat recurrence, ranking only after buying the last seat."""
    n = Counter(i % 9 for i, (_, p, _) in row.items() if p)
    quota = Counter()
    scores = list(map(Q, model["base"]))
    panel, block = case
    lots = [sha256(f"quota-dev-024|{panel}|{block}|{s}".encode()).digest() for s in range(9)]
    for _ in range(min(sum(n.values()), len(row)//20)):
        def key(s):
            value = scores[s] * (1 + slope - (2*slope*(quota[s]+1))/(n[s]+1))
            return -value, lots[s]
        quota[min((s for s in n if quota[s] < n[s]), key=key)] += 1
    fixed, ordered, lottery = Q(), 0, 0
    for s, k in quota.items():
        cell = [record for i, record in row.items() if i % 9 == s and record[1]]
        ordered += sum(y for _, _, y in sorted(cell, key=lambda x: (-x[1], x[0]))[:k])
        lottery += sum(y for _, _, y in sorted(cell)[:k])
        for _, p, y in cell:
            if y:
                above = sum(v > p for _, v, _ in cell)
                equal = sum(v == p for _, v, _ in cell)
                fixed += min(Q(1), max(Q(0), Q(k-above, equal)))
    return fixed, ordered, lottery, quota


def verify():
    start = monotonic()
    report = content("quota-development")
    expected = {"quota-development-plan", "screen-development", "screen-queues",
                "screen-outcomes", "write-display", "replication-reference"}
    check(set(report["inputs"]) == expected, "source set")
    for name, h in report["inputs"].items():
        check(sha256((ROOT / f"config/{name}.json").read_bytes()).hexdigest() == h, "source digest")
    data = history()
    model = statistics(data, data)
    check(identity(model) == identity(report["model"]), "frozen weights")
    ledger, differences = [], []
    for n in range(10):
        panel = "023" if n < 8 else ("021" if n == 8 else "022")
        keys = {k for k in data if k[0] == panel and (n >= 8 or k[1]//64 == n)}
        other = data.keys() - keys
        fitted = statistics(data, other)
        line = (report["folds"] + report["sensitivity"])[n]
        check(line["training"] == identity(fitted) and line["slope"] == fitted["slope"], "fold fit")
        a = b = Q()
        changed = moved = budget = 0
        for key in sorted(keys):
            if (ROOT / "STOP_REQUESTED").exists():
                raise SystemExit("STOP_REQUESTED")
            row = data[key]
            fixed, x, y, sa = marginal(row, key, fitted, Q(0))
            adjusted, j, k, sb = marginal(row, key, fitted, Q(fitted["slope"]))
            a += fixed
            b += adjusted
            changed += sa != sb
            moved += sum((sa-sb).values())
            seats = len(row)//20
            budget += seats
            if n < 8:
                baseline = sorted(row, key=lambda i: (-HIST[i%9]*bool(row[i][1]), row[i][0]))
                hits = sum(row[i][2] for i in baseline[:seats])
                ledger.append([seats, hits, x, j, y, k, sum(r[2] for r in row.values())])
        check(line == dict(panel=panel, start=min(keys)[1], blocks=len(keys), train_blocks=len(other),
                           training=identity(fitted), slope=fitted["slope"], seats=budget,
                           different_allocations=changed, transferred=moved, base=str(a),
                           alternative=str(b), difference=str(b-a)), "held-out fold")
        if n < 8:
            differences.append(b-a)
    wins = sum(v > 0 for v in differences)
    check(wins == report["wins"] and str(sum(differences)) == report["net_expected"], "fold sums")
    check(report["use_slope"] is (sum(differences) > 0 and wins >= 4), "selection rule")
    plan = report["planning"]
    check(identity(ledger) == plan["outcomes"] and len(ledger) == 512, "planning data")
    for label, index in (("base", 2), ("alternative", 3)):
        delta = [r[index]-r[1] for r in ledger]
        x = plan["options"][label]
        check(all(r[0] == 3 for r in ledger), "historical seats")
        variance = (sum(d*d for d in delta) - Q(sum(delta)**2, len(delta))) / (len(delta)-1)
        check(variance == Q(x["residual_variance"]) and sum(delta) == x["net"], "block variance")
        for item in x["tiers"]:
            b = item["seeds"] // 8
            scale = float(variance / b)**.5 * 100/3
            check(item["blocks"] == b and item["projected_seats"] == 3*b
                  and item["projected_targets"] == 406*b/512
                  and abs(item["se_per_100"] - scale) <= 5.0001e-7
                  and abs(item["detectable_per_100"] - 2.802*scale) <= 5.0001e-7, "planning precision")
    print(f"{len(data)} historical blocks, {wins} fold wins, net {sum(differences)}, "
          f"training and paired planning arithmetic OK in {monotonic()-start:.2f}s")


if __name__ == "__main__":
    verify()
