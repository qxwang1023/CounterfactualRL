"""Verify the pre-study development choice using only the two historical cohorts."""
from __future__ import annotations

import argparse
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import digest, read
from tools import screen_rank as rank
from tools.screen_dispatch import MAPS, public_row
from tools.screen_visible import observe, risk
from tools.write_reference import Discrete, require, trajectory
from tools.write_runtime import batch

FILE = ROOT / "config/screen-development.json"
PANELS = {"021": range(610001, 610065), "022": range(7310001, 7310513)}


def names(panel):
    return [f"{m}/{s}/{t}" for s, m, t in product(PANELS[panel], MAPS, rank.CLOCKS)]


def historical(panel):
    """Only evaluation and development code reads labels. Use unrounded old cells."""
    source = "write-display" if panel == "021" else "replication-reference"
    obj = read(ROOT / f"config/{source}.json")
    require(digest(obj["body"]) == obj["sha256"], "history digest")
    cells = obj["body"]["events"]
    require(set(cells) == set(names(panel)), "development positions")
    if panel == "022":
        return cells
    return {k: [row["points"][2][f] for f in ("MM", "MR", "RM", "RR")]
            for k, row in cells.items()}


def verify_column(panel, original, mm, rm, denominator):
    if panel == "021":
        require(abs(mm/denominator - original[0]) <= 1e-12 and
                abs(rm/denominator - original[2]) <= 1e-12, "historical M column")
    else:
        require(mm == original[0] and rm == original[2], "integer historical M column")


def cases(panel, decisions, gaps):
    cells = historical(panel)
    records = []
    for i, key in enumerate(names(panel)):
        j = i % 9
        den = rank.DENOMINATORS[j//3]
        gap = gaps.get(key, 0)
        row = public_row(i, gap, decisions.get(key, []), 128)
        mm, _, rm, rr = cells[key]
        if panel == "022":
            require(mm-rm == gap, "old gap numerator")
            target = 20*abs(mm-rr) >= den
        else:
            require(abs(mm-rm-gap/den) <= 2e-12, "prior gap")
            require(abs(abs(mm-rr)-.05) > 1e-11, "ambiguous prior target")
            target = abs(mm-rr) >= .05
        if abs(gap)*100 >= den:
            records.append(None)
            continue
        p = rank.split(row["step"], row["choices"])
        require(p == risk(row["step"], row["choices"]), "historical choice count")
        require(not target or p > 0, "positive support")
        records.append((j, p, int(target), Fraction(abs(gap), den)))
    return records


def fit(rows):
    totals = [[0, 0, 0] for j in range(9)]
    for entry in rows:
        if entry is None:
            continue
        j, p, truth, _ = entry
        totals[j][0] += 1
        totals[j][1] += int(p > 0)
        totals[j][2] += truth
    raw = tuple(Fraction(hits, count) for count, _, hits in totals)
    smoothed = tuple(Fraction(hits+1, possible+16) for _, possible, hits in totals)
    return totals, raw, smoothed


def expected(scores, y, k):
    """Resolve each old cutoff tie by its exact random expectation."""
    if not k:
        return Fraction()
    cutoff = sorted(scores, reverse=True)[k-1]
    above = [i for i, q in enumerate(scores) if q > cutoff]
    tied = [i for i, q in enumerate(scores) if q == cutoff]
    return (sum(y[i] for i in above) +
            Fraction((k - len(above))*sum(y[i] for i in tied), len(tied)))


def transfer(train, test):
    _, history, weight = fit(train)
    orders = ("random", "history", "split", "weighted", "possible",
              "weighted_flag", "history_flag", "absolute")
    hits = dict.fromkeys(orders, Fraction())
    pool = audits = targets = 0
    for start in range(0, len(test), rank.POSITIONS):
        rows = [v for v in test[start:start + rank.POSITIONS] if v is not None]
        k = len(rows)//10
        pool += len(rows)
        audits += k
        y = [r[2] for r in rows]
        targets += sum(y)
        values = [(0, history[j], p, p*weight[j], int(p > 0),
                   int(p > 0)*weight[j], int(p > 0)*history[j], gap)
                  for j, p, _, gap in rows]
        for tag, scores in zip(orders, zip(*values), strict=True):
            hits[tag] += expected(scores, y, k)
    return dict(pool=pool, audits=audits, targets=targets, expected={k: str(v) for k, v in hits.items()})


def reconstruct(features):
    differences, gaps = features["choices"], features["gap"]
    allowed = set(names("021") + names("022"))
    require(set(features) == {"choices", "gap"} and set(differences) <= allowed and
            set(gaps) <= allowed and all(differences.values()) and all(gaps.values()),
            "development feature inventory")
    a, b = (cases(k, differences, gaps) for k in PANELS)
    combined, context, weight = fit(a+b)
    require(context == rank.HISTORY and weight == rank.WEIGHTS, "frozen coefficients")
    return dict(strata="map-major, step-minor", columns=["eligible", "possible", "target"],
                counts={"021": fit(a)[0], "022": fit(b)[0], "combined": combined},
                history=list(map(str, context)), weights=list(map(str, weight)),
                transfer={"021_to_022": transfer(a, b), "022_to_021": transfer(b, a)})


def check():
    stored = read(FILE)
    require(set(stored) == {"body", "sha256"} and digest(stored["body"]) == stored["sha256"],
            "development evidence")
    body = stored["body"]
    require(body["schema"] == "audit-development/1" and
            reconstruct(body["features"]) == body["comparison"], "historical comparison")
    return body


def replay(panel, features, one=None):
    """Cold reconstruction from original C1. Always stay within the old seeds."""
    selected = PANELS[panel]
    if one is not None:
        require(one in selected, "development seed outside panel")
        selected = [one]
    graphs = {k: Discrete(v) for k, v in read(ROOT / "config/maps.json").items()}
    cells = historical(panel)
    clocks = (*rank.CLOCKS, *(t+128 for t in rank.CLOCKS))
    for i, seed in enumerate(selected, 1):
        with batch() as guard:
            for name, grid in graphs.items():
                snapshots, records, _ = trajectory(grid, seed, clocks, guard)
                for step in rank.CLOCKS:
                    key = f"{name}/{seed}/{step}"
                    points, choices, *_ = observe(grid, snapshots, records, step, [128], guard)
                    mm, rm = points[128]
                    verify_column(panel, cells[key], mm, rm, grid.denom)
                    require(choices == features["choices"].get(key, []) and
                            mm-rm == features["gap"].get(key, 0), "cold history projection")
        if i % 32 == 0 or i == len(selected):
            print(f"{panel}: replayed {i}/{len(selected)} historical seeds", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--replay", choices=tuple(PANELS))
    cli.add_argument("--seed", type=int)
    args = cli.parse_args()
    if args.seed is not None and args.replay is None:
        cli.error("--seed needs --replay")
    with batch():
        study = check()
    if args.replay:
        replay(args.replay, study["features"], args.seed)
    print(study["comparison"]["transfer"])
