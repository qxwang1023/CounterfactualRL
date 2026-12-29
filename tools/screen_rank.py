"""Isolated, deterministic audit queue. Standard library only. JSON on stdin and stdout.

The rows have already been permuted by an independent lottery. They contain
no experiment identifiers. This module must not import the training engine.
"""
from __future__ import annotations

from fractions import Fraction
import json
from math import ceil
import sys
from time import perf_counter_ns

SIZE = 1 << 53
# For width 3, int((rank / SIZE) * 3) rounds to 2 at (2*SIZE)//3.
# For the other supported widths the bins have equal, integral sizes.
CUTS = ((), (0, SIZE), (0, SIZE//2, SIZE),
        (0, SIZE//3 + 1, (2*SIZE)//3, SIZE),
        (0, SIZE//4, SIZE//2, 3*SIZE//4, SIZE))
CLOCKS = (1500, 3000, 4500)
DENOMINATORS = tuple(600**n for n in (16, 20, 25))
# Frozen coefficients in order short, medium, long, then increasing step.
# See screen-development.json. No old or new outcomes are loaded at run time.
HISTORY = (Fraction(22, 557), 0, 0, 0, Fraction(7, 564), Fraction(18, 565), 0, 0, 0)
WEIGHTS = tuple(Fraction(a, b) for a, b in (
    (23, 155), (1, 29), (1, 17), (1, 142), (8, 129), (19, 123),
    (1, 130), (1, 124), (1, 112)))
RATES = (0, 2, 5, 10, 15, 20, 25, 50, 100)
RULES = ("weighted", "random", "history", "within", "possible", "absolute",
         "split", "weighted_flag", "history_flag", "within_possible")
LOTTERIES = ("random", "within", "within_possible")
HORIZONS = (16, 64, 128, 256, 512)
BLOCK = 8
POSITIONS = BLOCK * 9


def require(test, message):
    if not test:
        raise ValueError("queue: " + message)


def interval(bits, action, reverse=False):
    mark = 1 << action
    if not bits & mark:
        return 0, 0
    size = bits.bit_count()
    index = (bits & (mark-1)).bit_count()
    if reverse:
        index = size - 1 - index
    bins = CUTS[size]
    return bins[index], bins[index+1]


def count(n, width, left, right, a, reverse=False):
    """Joint and marginal counts of the logged action, in the 53-bit grid."""
    explore = ceil(SIZE * max(.04, .28 / (1 + (n-1) / 2000)))
    mass = explore * (CUTS[width][a+1] - CUTS[width][a])
    lo, hi = interval(left, a)
    u, v = interval(right, a, reverse and right != left)
    joint = mass + (SIZE - explore) * max(0, min(hi, v) - max(lo, u))
    marginal = mass + (SIZE - explore) * (hi - lo)
    require(0 < joint <= marginal <= SIZE**2, "choice count")
    return joint, marginal


def split(step, decisions, reverse=False):
    """Exact risk of the first action split. No behavior draws are reconstructed."""
    stay = Fraction(1)
    for h, width, m, r, a in decisions:
        both, total = count(step + h, width, m, r, a, reverse)
        if both < total:
            stay *= Fraction(both, total)
    return 1 - stay


def possible(decisions, reverse=False):
    """A cheap, short-circuiting test without probabilities or products."""
    for _, _, m, r, a in decisions:
        lo, hi = interval(m, a)
        if hi > lo:
            u, v = interval(r, a, reverse and r != m)
            if lo < u or hi > v:
                return True
    return False


def integers(values, length):
    return type(values) is list and len(values) == length and all(type(x) is int for x in values)


def validate_row(row, horizon):
    """Only ordered menus, a public condition and the signed M-column difference."""
    require(type(row) is dict and set(row) == {"map", "step", "gap", "choices"}, "row columns")
    layout, step, gap = row["map"], row["step"], row["gap"]
    require(type(layout) is int and 0 <= layout < 3 and type(step) is int and step in CLOCKS,
            "map or step")
    require(type(gap) is int and abs(gap) <= DENOMINATORS[layout], "gap")
    require(type(row["choices"]) is list and len(row["choices"]) <= horizon, "decisions")
    previous = 0
    for choice in row["choices"]:
        require(integers(choice, 5), "decision columns")
        h, width, m, r, a = choice
        require(previous < h <= horizon and 2 <= width <= 4 and 0 <= a < width,
                "observation boundary or action")
        require(0 < m < 1 << width and 0 < r < 1 << width and m != r, "greedy masks")
        previous = h


def validate(packet):
    require(type(packet) is dict and set(packet) == {"horizon", "reverse", "rows", "lotteries"},
            "packet columns")
    h = packet["horizon"]
    require(type(h) is int and h in HORIZONS and type(packet["reverse"]) is bool, "setting")
    rows = packet["rows"]
    require(type(rows) is list and len(rows) == POSITIONS, "block size")
    seen = [0]*9
    for row in rows:
        validate_row(row, h)
        seen[stratum(row)] += 1
    require(seen == [BLOCK]*9, "incomplete stratum")
    tickets = packet["lotteries"]
    require(type(tickets) is dict and set(tickets) == set(LOTTERIES), "lottery columns")
    for perm in tickets.values():
        require(integers(perm, POSITIONS) and sorted(perm) == list(range(POSITIONS)),
                "lottery permutation")


def stratum(row):
    return row["map"]*3 + CLOCKS.index(row["step"])


def compact(value):
    """Exact ratios even when the product rounds to 1 in floating point."""
    if value.denominator == 1:
        return value.numerator
    return f"{value.numerator:x}/{value.denominator:x}"


def tie_groups(order, values):
    """Half-open intervals in rank order. Unlisted ranks are singletons."""
    groups, i = [], 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        if j - i > 1:
            groups.append([i, j])
        i = j
    return groups


def allocation(primary, sequence, labels):
    """Draw without replacement within the stratum of each ordered primary slot."""
    buckets = {}
    for i in reversed(sequence):
        if i in labels:
            buckets.setdefault(labels[i], []).append(i)
    return [buckets[labels[i]].pop() for i in primary]


def decide(packet, timer=None):
    """Every method receives the same integer budgets and the same eligible rows."""
    validate(packet)
    rows = packet["rows"]
    reverse = packet["reverse"]
    pool = [i for i, row in enumerate(rows)
            if 100*abs(row["gap"]) < DENOMINATORS[row["map"]]]
    n = len(pool)
    group = {i: stratum(rows[i]) for i in pool}
    t0 = perf_counter_ns()
    flag = {i: int(possible(rows[i]["choices"], reverse)) for i in pool}
    t1 = perf_counter_ns()
    prob = {i: split(rows[i]["step"], rows[i]["choices"], reverse) for i in pool}
    t2 = perf_counter_ns()
    require(all(bool(prob[i]) == bool(flag[i]) for i in pool), "inconsistent support")
    values = {
        "history": {i: HISTORY[group[i]] for i in pool},
        "absolute": {i: Fraction(abs(rows[i]["gap"]), DENOMINATORS[rows[i]["map"]])
                     for i in pool},
        "possible": flag, "split": prob,
        "random": dict.fromkeys(pool, 0),
        "history_flag": {i: flag[i]*HISTORY[group[i]] for i in pool},
    }
    t3 = perf_counter_ns()
    scores = {i: prob[i]*WEIGHTS[group[i]] for i in pool}
    primary = sorted(pool, key=scores.get, reverse=True)
    t4 = perf_counter_ns()
    simple = {i: flag[i]*WEIGHTS[group[i]] for i in pool}
    cheap = sorted(pool, key=simple.get, reverse=True)
    t5 = perf_counter_ns()
    values.update(weighted=scores, weighted_flag=simple)
    lotteries = packet["lotteries"]
    order = dict(weighted=primary, weighted_flag=cheap,
                 random=[i for i in lotteries["random"] if i in group])
    for tag in ("within", "within_possible"):
        labels = {i: (group[i], flag[i]) for i in pool} if tag == "within_possible" else group
        order[tag] = allocation(primary, lotteries[tag], labels)
        # An assigned position in a randomized queue, not a fitted risk.
        values[tag] = {i: n - j for j, i in enumerate(order[tag])}
    for tag in RULES:
        if tag not in order:
            # Stable sorting uses only the independent, pre-shuffled row order to break ties.
            order[tag] = sorted(pool, key=values[tag].get, reverse=True)
        require(sorted(order[tag]) == pool, "pool mismatch")
    k = {str(rate): n*rate//100 for rate in RATES}
    if timer is not None:
        timer.update(support_ns=t1-t0, probability_ns=t2-t1, weighted_order_ns=t4-t3,
                     flagged_order_ns=t5-t4)
    return dict(pool=pool, k=k, scores={tag: [compact(values[tag][i]) for i in pool] for tag in RULES},
                orders=order, ties={tag: tie_groups(order[tag], values[tag]) for tag in RULES},
                selected={tag: {rate: order[tag][:size] for rate, size in k.items()} for tag in RULES})


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def deny_io(event, args):
    if event == "open" or event == "import" or event.startswith(("os.", "socket.", "subprocess.",
                                                                "ctypes.", "winreg.")):
        raise PermissionError("ranker only accepts the input pipe")


def main():
    require(len(sys.argv) == 1 and sys.flags.isolated and sys.flags.no_site,
            "invoke the isolated worker with -I -S")
    sys.addaudithook(deny_io)
    raw = sys.stdin.buffer.read(4_000_001)
    require(len(raw) <= 4_000_000, "packet too large")
    packet = json.loads(raw.decode("ascii"), object_pairs_hook=unique_object)
    timer = {}
    decisions = decide(packet, timer)
    # The science output is byte-identical on replay. Timings use the other pipe.
    print(json.dumps(decisions, sort_keys=True, separators=(",", ":")))
    print(json.dumps(timer, sort_keys=True, separators=(",", ":")), file=sys.stderr)


if __name__ == "__main__":
    main()
