"""Registered secondary outcomes from the same prefixes. No ranking occurs here."""
from __future__ import annotations

from collections import Counter
from time import perf_counter

from lab.storage import digest
from tools.screen_capture import identities
from tools.screen_rank import CLOCKS, HORIZONS, split
from tools.write_reference import ORDER, replay, require, trajectory

TRIAL = 12001


def margins(event, h):
    row = event["numerator"][h]
    return [row[k] for k in ORDER]


def compare_separation(points, first, choices, t, h, reverse):
    probability = split(t, [v for v in choices if v[0] <= h], reverse)
    if not probability:
        require(first is None or first > h, "action split outside compatible support")
    if first is None or first > h:
        require(points[0] == points[1] and points[2] == points[3], "unsplit score columns")


def outcomes(seeds, guard):
    """Independent-R pairs original MM with RR from a fresh paired trajectory.

    A similarly paired alternative MM supplies the same-write noise check.
    Both use the same initial paid proposal as the original two learners.
    """
    rows, anchors, cost = [], [], Counter()
    for base, seed, name, g in identities(seeds):
        guard()
        start = perf_counter()
        before, facts, anchor = trajectory(g, seed, CLOCKS, guard)
        cost["recreate_facts"] += perf_counter()-start
        anchors.append(digest(anchor))
        for step in CLOCKS:
            a = perf_counter()
            native = replay(g, name, seed, step, before[step], facts, HORIZONS, guard, details=False)
            b = perf_counter()
            reverse = replay(g, name, seed, step, before[step], facts, (128,), guard,
                             reverse=True, details=False)
            c = perf_counter()
            fresh = replay(g, name, seed, step, before[step], facts, (128,), guard,
                           trial=TRIAL, details=False)
            cost.update(native=b-a, reverse=c-b, fresh=perf_counter()-c)
            require(native["source"] == reverse["source"] == fresh["source"], "changed initial query")
            primary = native["numerator"][128]
            mm, _, rm, _ = margins(reverse, 128)
            require(mm == primary["MM"] and rm == primary["RM"], "reverse changed factual tape")
            rows.append(dict(native=[margins(native, h) for h in HORIZONS],
                             reverse=margins(reverse, 128), fresh=margins(fresh, 128),
                             split=[x["first"]["action"] for x in (native, reverse, fresh)],
                             query=digest(native["source"])))
        require(len(rows) == base + 3, "secondary order")
        del before, facts
    return dict(anchors=anchors, rows=rows), dict(cost)


def reconcile(data, extended, census):
    require(data["anchors"] == extended["anchors"] == census["anchors"], "secondary facts")
    packed = []
    for i, (row, stored, primary) in enumerate(zip(data["rows"], extended["rows"],
                                                  census["rows"], strict=True)):
        t = CLOCKS[i % 3]
        choices = stored["choices"]
        native, reverse, fresh = row["native"], row["reverse"], row["fresh"]
        first, alt, other = row["split"]
        for h, values, seen in zip(HORIZONS, native, stored["points"], strict=True):
            require([values[0], values[2]] == seen, "long M column differs")
            compare_separation(values, first, choices, t, h, False)
        central = native[HORIZONS.index(128)]
        require(central == primary["values"] and
                (first if first is not None and first <= 128 else None) == primary["first"],
                "long-window primary mismatch")
        compare_separation(reverse, alt, choices, t, 128, True)
        if other is None:
            require(fresh[0] == fresh[1] and fresh[2] == fresh[3], "unsplit fresh trajectory")
        mm = central[0]
        packed.append(dict(gaps=[v[0]-v[3] for v in native], reverse=mm-reverse[3],
                           independent=mm-fresh[3], placebo=mm-fresh[0],
                           fresh=fresh[0]-fresh[3], split=row["split"]))
    return dict(rows=packed, rebuilt=digest(data))
