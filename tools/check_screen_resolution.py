"""Recount the exploratory diagnostics from sparse columns. Standard library only.

Use a binary search for the action intervals and for each positive's position
among sorted negatives. Derive ceilings by counting the unused opportunities
to exchange a miss for an audited negative under each quota constraint.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.check_screen_math import CLOCK, DEN, WEIGHT, ensure, expand, lottery, poll, probability, read


def observed():
    q, seal = read("screen-queues.json")
    y, proof = read("screen-outcomes.json")
    s, _ = read("screen-results.json")
    ensure(y["seal"] == seal == s["inputs"]["seal"] and proof == s["inputs"]["outcomes"],
           "different verification samples")
    ensure(len(q["blocks"]) == 512, "block count")
    for b, (data, outcome) in enumerate(zip(q["blocks"], y["blocks"], strict=True)):
        poll()
        visible = data["inputs"]
        menus = expand(visible["choices"])
        gaps = expand(visible["gaps"]["128"])
        candidates = [i for i in lottery(b, "blind") if 100*abs(gaps.get(i, 0)) < DEN[i]]
        scored = {i: probability(CLOCK[i], menus.get(i, ()), False) for i in candidates}
        order = sorted(candidates, key=lambda i: WEIGHT[i % 9]*scored[i], reverse=True)
        chosen = order[:len(order)//10]
        ensure(data["selected"]["weighted"] == chosen, "changed selection")
        splits = {v[0] for v in outcome["separated"]}
        gaps = expand(outcome["difference"])
        for i in candidates:
            target = 20*abs(gaps.get(i, 0)) >= DEN[i]
            ensure((not target or i in splits) and (i not in splits or scored[i] > 0), "unsupported split")
            yield b, i % 9, scored[i], i in chosen, i in splits, target


def recoverable(rows, level):
    missed = defaultdict(int)
    waste = defaultdict(int)
    for b, scene, p, chosen, _, target in rows:
        key = (b, scene, p > 0)[:level]
        if target and not chosen:
            missed[key] += 1
        if chosen and not target:
            waste[key] += 1
    return sum(min(m, waste[key]) for key, m in missed.items())


def pair_counts(rows):
    """All rows of one cell, with the same score used for either endpoint."""
    negatives = sorted(p for p, y in rows if not y)
    positives = [p for p, y in rows if y]
    high = sum(bisect_left(negatives, p) for p in positives)
    low = sum(len(negatives)-bisect_right(negatives, p) for p in positives)
    n = len(positives)*len(negatives)
    return n, high, n-high-low, low, len(positives)


def rate(value):
    return "—" if value is None else f"{float(value*100):.2f}%"


def metrics(rows, label):
    grouped = defaultdict(list)
    for b, scene, p, _, split, target in rows:
        if (label == 2 and split) or (label != 2 and p):
            grouped[b, scene].append((p, split if label == 0 else target))
    # Store net wins to use an independent expression for the mean.
    weights = []
    credit, mass = [0]*512, [0]*512
    seen = n_pos = available = wins = ties = losses = 0
    for (b, _), group in grouped.items():
        n, w, t, l, positives = pair_counts(group)
        seen += len(group)
        n_pos += positives
        if n:
            available += positives
            credit[b] += w-l
            mass[b] += n
            wins += w
            ties += t
            losses += l
            weights.append(Fraction(n+w-l, 2*n))
    count = sum(mass)
    score = sum(credit)
    values = [Fraction(count-n+score-v, 2*(count-n)) for n, v in zip(mass, credit, strict=True) if n < count]
    return list(map(str, [seen, n_pos, available, sum(n > 0 for n in mass), len(weights),
                          count, wins, ties, losses,
                          rate(Fraction(count+score, 2*count) if count else None),
                          rate(sum(weights)/len(weights) if weights else None),
                          rate(min(values, default=None)), rate(max(values, default=None)), len(values)]))


def tables(doc):
    result = []
    table = None
    for line in doc.splitlines():
        if line.startswith("|---|"):
            table = []
            result.append(table)
        elif not line.startswith("|"):
            table = None
        elif table is not None:
            ensure(line.endswith("|"), "incomplete table row")
            table.append(line[1:-1].split("|"))
    ensure([len(v) for v in result] == [5, 9, 10, 10, 10], "expected five complete tables")
    return result


def verify():
    rows = list(observed())
    doc = (ROOT/"docs"/"screen-resolution.md").read_text(encoding="utf-8")
    all_quotas, by_scene, *comparisons = tables(doc)
    targets = sum(z[-1] for z in rows)
    hits = sum(z[-1] and z[3] for z in rows)
    ceiling = [targets, *(hits+recoverable(rows, i) for i in (1, 2, 3)), hits]
    for j, n in enumerate(ceiling):
        ensure(all_quotas[j][1:] == [str(n), str(ceiling[j-1]-n) if j else "—"], "wrong quota")
    for j in range(10):
        poll()
        data = rows if j == 9 else [z for z in rows if z[1] == j]
        name = "合计 Total" if j == 9 else ("short", "medium", "long")[j//3]+" "+str(CLOCK[j])
        if j != 9:
            actual = sum(z[-1] and z[3] for z in data)
            limits = [sum(z[-1] for z in data), sum(z[3] for z in data),
                      actual+recoverable(data, 2), actual+recoverable(data, 3), actual]
            ensure(by_scene[j] == [name, *map(str, limits)], "wrong scene totals")
        for label in range(3):
            expected = [name, *metrics(data, label)]
            ensure(comparisons[label][j] == expected, f"wrong comparison for {name} at table {label}")
            if j == 9:
                print("All scenes", label, expected[1:])
    print("Matched 44 rows in five tables.", len(rows), "observations. Ceilings", ceiling)


if __name__ == "__main__":
    verify()
