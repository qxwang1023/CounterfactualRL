"""A compact, decimal-safe transport for a single prospective block."""
from __future__ import annotations

ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_~.=+!*()"
DENOMINATORS = tuple(600**limit for limit in (16, 20, 25))


def encode(order):
    if (len(order) != 72 or not all(type(x) is int for x in order) or
            sorted(order) != list(range(72))):
        raise ValueError("expected a permutation of 72 positions")
    return "".join(ALPHABET[x] for x in order)


def pack(rows, shuffled, lotteries, horizon=128, *, reverse=False):
    """Serialize only the four visible features. The map and clock follow from position."""
    if (len(rows) != 72 or set(lotteries) != {"random", "within", "within_possible"}
            or type(reverse) is not bool or type(horizon) is not int or horizon not in (16, 64, 128, 256, 512)):
        raise ValueError("wrong prospective block")
    gaps, menus = [], []
    for i, row in enumerate(rows):
        if (type(row) is not dict or set(row) != {"map", "step", "gap", "choices"}
                or not all(type(row[k]) is int for k in ("map", "step", "gap"))
                or row["map"] != i % 9//3 or row["step"] != (1500, 3000, 4500)[i % 3]
                or abs(row["gap"]) > DENOMINATORS[row["map"]] or type(row["choices"]) is not list):
            raise ValueError("unexpected display columns or order")
        previous = 0
        for action in row["choices"]:
            if type(action) is not list or len(action) != 5 or not all(type(x) is int for x in action):
                raise ValueError("unexpected display event")
            h, width, m, r, a = action
            if not (previous < h <= horizon and 2 <= width <= 4 and 0 < m < 1 << width
                    and 0 < r < 1 << width and m != r and 0 <= a < width):
                raise ValueError("invalid action or window")
            previous = h
        if row["gap"]:
            gaps.append([i, str(row["gap"])])
        if row["choices"]:
            menus.append([i, [a[:] for a in row["choices"]]])
    letters = [encode(shuffled)] + [encode(lotteries[k]) for k in ("random", "within", "within_possible")]
    return dict(horizon=horizon, reverse=reverse, gaps=gaps, choices=menus, lotteries=letters)
