"""Post-study operation counts for two existing binary rules.

The sparse, sealed lists contain every unequal pair of greedy menus. At a
missing step the menus were equal. A streaming flag can stop comparing them
once a split is possible, although both TD replays still have to finish.
This program neither runs R nor reads online outcomes.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import check_screen_math as check
from tools import screen_rank as rank

WINDOW = 128
COEFFICIENT = {"weighted_flag": check.WEIGHT, "history_flag": check.HIST}


def first_possible(changes, coefficient):
    """Return score and inspections, including equal pairs before a decision.

    Call only with validated, lag-ordered descriptors. An unseen action
    difference on the actual online branch is never an input.
    """
    if not coefficient:
        return 0, 0, 0
    inspected = 0
    for change in changes:
        inspected += 1
        if rank.possible((change,)):
            return coefficient, change[0], inspected
    return 0, WINDOW, inspected


def stable_order(pool, score):
    """The pool already follows the registered, common tie lottery."""
    return sorted(pool, key=score.__getitem__, reverse=True)


def block(number, item):
    q = check.reconstruct(number, item["inputs"])
    check.ensure(q.commitment == item["queues"]["128"], "different sealed order")
    changes = check.expand(item["inputs"]["choices"])
    counts = Counter()
    scores = {method: {} for method in COEFFICIENT}
    for i in range(72):
        row = changes.get(i, [])
        rank.validate_row(dict(map=i % 9 // 3, step=check.CLOCK[i], gap=q.difference[i],
                               choices=row), WINDOW)
        flag = q.support[i] if i in q.support else int(check.probability(check.CLOCK[i], row, False) > 0)
        counts.update(rows=1, comparisons=WINDOW, unequal=len(row), eligible=int(i in q.support))
        for method, coefficients in COEFFICIENT.items():
            coef = coefficients[i % 9]
            value, steps, seen = first_possible(row, coef)
            check.ensure(value == flag*coef, "truncated inspection changed a score")
            scores[method][i] = value
            counts[method+"_skipped"] += steps == 0
            counts[method+"_stopped"] += 0 < steps < WINDOW
            counts[method+"_comparisons"] += steps
            counts[method+"_unequal"] += seen
    for method, values in scores.items():
        order = stable_order(q.eligible, values)
        check.ensure(order == q.orders[method] and order[:len(order)//10] == item["selected"][method],
                     "truncated inspection changed an order")
    return counts


def verify():
    _, registration = check.read("screen-lock.json")
    packet, seal = check.read("screen-queues.json")
    check.ensure(packet["registration"] == registration and len(packet["blocks"]) == 512,
                 "unexpected cohort")
    counts = Counter()
    for n, item in enumerate(packet["blocks"]):
        start = monotonic()
        check.poll()
        counts.update(block(n, item))
        check.check_time(start)
    return dict(seal=seal, workload=dict(counts))


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
