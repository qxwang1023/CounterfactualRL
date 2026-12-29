"""Isolated, deterministic audit queue. Standard library only. JSON on stdin and stdout.

The rows have already been permuted by an independent lottery. They contain
no experiment identifiers. This module must not import the training engine.
"""
from __future__ import annotations

from fractions import Fraction
import json
from math import ceil
import sys

SIZE = 1 << 53
# For width 3, int((rank / SIZE) * 3) rounds to 2 at (2*SIZE)//3.
# For the other supported widths the bins have equal, integral sizes.
CUTS = ((), (0, SIZE), (0, SIZE//2, SIZE),
        (0, SIZE//3 + 1, (2*SIZE)//3, SIZE),
        (0, SIZE//4, SIZE//2, 3*SIZE//4, SIZE))
CLOCKS = (1500, 3000, 4500)
DENOMINATORS = tuple(600**n for n in (16, 20, 25))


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
