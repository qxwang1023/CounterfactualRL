"""Fit and check the 024 allocator using only the three historical panels.

The locked queue workers never import this file. This analysis deliberately
has access to historical targets. It has no argument for a new cohort.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from tools import screen_development as early
from tools import screen_rank as old
from tools.screen_dispatch import ordered_ids
from tools.screen_seal import recover
from tools.write_reference import require
from tools.write_runtime import batch, immutable

PLAN = ROOT / "config/quota-development-plan.json"
FILE = ROOT / "config/quota-development.json"
N_SCENES = 9
DEN = old.DENOMINATORS


@dataclass(frozen=True)
class Candidate:
    slot: int
    p: Fraction
    target: int

    @property
    def scene(self):
        return self.slot % N_SCENES


@dataclass(frozen=True)
class Block:
    panel: str
    index: int
    pool: tuple[Candidate, ...]   # Original tie order for the historical audit
    flags: tuple[tuple[Candidate, ...], ...]

    @property
    def seats(self):
        return len(self.pool) // 20


@dataclass(frozen=True)
class Fit:
    counts: tuple[tuple[int, int, int], ...]
    pairs: tuple[int, ...]
    signed: tuple[int, ...]
    base: tuple[Fraction, ...]
    weighted_pairs: Fraction
    slope: Fraction

    def report(self):
        return dict(counts=[list(row) for row in self.counts], pairs=list(self.pairs),
                    signed=list(self.signed), D=sum(self.signed), V=str(self.weighted_pairs),
                    base=[str(w) for w in self.base], slope=str(self.slope),
                    refreshed=[str(Fraction(t, e)) for e, _, t in self.counts])


def block(panel, number, rows):
    cells = [[] for _ in range(N_SCENES)]
    pool = tuple(rows)
    require(len({c.slot for c in pool}) == len(pool), "duplicate historical slot")
    for item in pool:
        require(0 <= item.slot < 72 and 0 <= item.p <= 1 and item.target in (0, 1)
                and (item.p > 0 or not item.target), "historical row")
        if item.p:
            cells[item.scene].append(item)
    return Block(panel, number, pool, tuple(map(tuple, cells)))


def signed_pairs(cell):
    """An unordered pair contributes zero when p or the labels tie."""
    total = 0
    for x, y in combinations(cell, 2):
        total += (x.target - y.target) * ((x.p > y.p) - (x.p < y.p))
    return total


def fit(blocks):
    totals = [[0, 0, 0] for _ in range(N_SCENES)]
    pairs = [0] * N_SCENES
    signed = [0] * N_SCENES
    for group in blocks:
        for candidate in group.pool:
            t = totals[candidate.scene]
            t[0] += 1
            t[1] += int(candidate.p > 0)
            t[2] += candidate.target
        for s, cell in enumerate(group.flags):
            pairs[s] += len(cell) * (len(cell)-1) // 2
            signed[s] += signed_pairs(cell)
    require(all(n > 0 and 0 <= t <= m <= n for n, m, t in totals), "empty training scene")
    base = tuple(Fraction(t+1, m+16) for _, m, t in totals)
    weighted = sum((w * n for w, n in zip(base, pairs, strict=True)), Fraction())
    coefficient = 3*sum(signed) / (2*(weighted+16))
    slope = max(Fraction(), min(Fraction(1), coefficient))
    return Fit(tuple(map(tuple, totals)), tuple(pairs), tuple(signed), base, weighted, slope)


def priority(w, slope, m, j):
    require(0 < j <= m <= 8 and 0 <= slope <= 1 and w > 0, "marginal seat")
    return w * (1 + slope * Fraction(m+1-2*j, m+1))


def allocation(number, panel, sizes, budget, weights, slope):
    """Only counts and old coefficients enter the choice of seat numbers."""
    offers = []
    for s, n in enumerate(sizes):
        ticket = sha256(f"quota-dev-024|{panel}|{number}|{s}".encode("ascii")).digest()
        for j in range(1, n+1):
            offers.append((-priority(weights[s], slope, n, j), ticket, j, s))
    # All historical targets have a flag. Any unflagged fillers add zero.
    return Counter(entry[-1] for entry in sorted(offers)[:budget])


def expected_hits(cell, k):
    """Average the target count over an exact cutoff tie."""
    require(0 <= k <= len(cell), "seat count")
    if not k:
        return Fraction()
    cutoff = sorted((x.p for x in cell), reverse=True)[k-1]
    higher = [x.target for x in cell if x.p > cutoff]
    tied = [x.target for x in cell if x.p == cutoff]
    return sum(higher) + Fraction((k-len(higher)) * sum(tied), len(tied))


def evaluate(group, f, slope):
    seats = allocation(group.index, group.panel, list(map(len, group.flags)),
                       group.seats, f.base, slope)
    exact = Fraction()
    ordered = set()
    cheap = set()
    for s, cell in enumerate(group.flags):
        k = seats[s]
        exact += expected_hits(cell, k)
        # Python's stable sort preserves the 023 anonymous ticket in this cell.
        ordered.update(x.slot for x in sorted(cell, key=lambda x: -x.p)[:k] if x.target)
        cheap.update(x.slot for x in cell[:k] if x.target)
    return exact, seats, ordered, cheap


def historical_counts(group):
    roster = sorted(group.pool, key=lambda c: -(old.HISTORY[c.scene] * bool(c.p)))
    return {x.slot for x in roster[:group.seats] if x.target}


def compare(train, test, guard, *, ledger=None):
    model = fit(train)
    zero = Fraction()
    base = alternative = Fraction()
    changes = 0
    moves = 0
    for b in test:
        guard()
        a, flat, flat_rank, flat_flag = evaluate(b, model, zero)
        z, curved, ranked, flagged = evaluate(b, model, model.slope)
        base += a
        alternative += z
        moves += sum((curved - flat).values())
        changes += curved != flat
        if ledger is not None:
            baseline = historical_counts(b)
            ledger.append((b.seats, len(baseline), len(flat_rank), len(ranked),
                           len(flat_flag), len(flagged), sum(c.target for c in b.pool)))
    return dict(panel=test[0].panel, start=test[0].index, blocks=len(test),
                train_blocks=len(train), training=digest(model.report()), slope=str(model.slope),
                seats=sum(b.seats for b in test), different_allocations=changes,
                transferred=moves, base=str(base), alternative=str(alternative), difference=str(alternative-base))


def verified(path):
    value = read(ROOT / "config" / path)
    require(set(value) == {"body", "sha256"} and digest(value["body"]) == value["sha256"],
            "historical digest " + path)
    return value["body"], value["sha256"]


def panels(guard):
    previous = early.check()
    entries = {}
    for name in ("021", "022"):
        features = previous["features"]
        data = early.cases(name, features["choices"], features["gap"])
        entries[name] = []
        for i in range(0, len(data), 72):
            guard()
            points = [Candidate(j, row[1], row[2]) for j, row in enumerate(data[i:i+72]) if row]
            entries[name].append(block(name, i//72, points))
    seal, seal_id = verified("screen-queues.json")
    census, _ = verified("screen-outcomes.json")
    require(census["seal"] == seal_id and census["registration"] == seal["registration"]
            and len(census["blocks"]) == len(seal["blocks"]) == 512, "023 evidence pair")
    validation = dict(pool=0, targets=0, seats=0, history_flag=0, weighted=0)
    entries["023"] = []
    for n, (packet, label) in enumerate(zip(seal["blocks"], census["blocks"], strict=True)):
        guard()
        queue, rows = recover(n, packet)
        differences = dict(label["difference"])
        points = []
        for i in queue["permutation"]:
            row = rows[i]
            if 100 * abs(row["gap"]) >= DEN[row["map"]]:
                continue
            p = old.split(row["step"], row["choices"])
            y = int(20 * abs(differences.get(i, 0)) >= DEN[row["map"]])
            points.append(Candidate(i, p, y))
        item = block("023", n, points)
        targets = {c.slot for c in item.pool if c.target}
        hits = historical_counts(item)
        require(hits == targets.intersection(ordered_ids(queue, "history_flag", 5)),
                "023 baseline not recovered")
        validation["pool"] += len(points)
        validation["targets"] += len(targets)
        validation["seats"] += item.seats
        validation["history_flag"] += len(hits)
        validation["weighted"] += len(targets.intersection(ordered_ids(queue, "weighted", 5)))
        entries["023"].append(item)
    require(validation == dict(pool=36608, targets=406, seats=1536, history_flag=249, weighted=250),
            "023 at five percent")
    return entries, validation


def projections(ledger, use_slope):
    """Paired ratio planning with one complete historical block per observation.

    1.96 + 0.842 is the approximate normal threshold for 80% power against
    a positive alternative with a two-sided 95% interval. This plans scale
    only. The prospective decision uses paired block bootstrap quantiles.
    """
    k = sum(row[0] for row in ledger)
    target = sum(row[-1] for row in ledger)
    result = {}
    b = len(ledger)
    for key, col in (("base", 2), ("alternative", 3)):
        diffs = [row[col]-row[1] for row in ledger]
        ratio = Fraction(sum(diffs), k)
        residual = sum((d - ratio*row[0])**2 for d, row in zip(diffs, ledger, strict=True))
        variance = residual / (b - 1)
        factor = 100 * float(variance)**0.5 * b / k
        estimates = []
        for n in (1024, 2048, 3072, 4096, 5120, 6144, 7168, 8192, 12288, 16384):
            blocks = n // 8
            se = factor / blocks**0.5
            estimates.append(dict(seeds=n, blocks=blocks, projected_seats=k*blocks/b,
                                  projected_targets=target*blocks/b, se_per_100=round(se, 6),
                                  detectable_per_100=round(2.802*se, 6)))
        result[key] = dict(total_hits=sum(row[col] for row in ledger),
                           lottery_hits=sum(row[col+2] for row in ledger),
                           net=sum(diffs), residual_variance=str(variance),
                           counts=[[v, c] for v, c in sorted(Counter(diffs).items())], tiers=estimates)
    return dict(reference_hits=sum(row[1] for row in ledger), historical_blocks=b,
                comparison="alternative" if use_slope else "base", outcomes=digest(ledger), options=result)


def develop(guard):
    p = read(PLAN)
    require(p["schema"] == "quota-development-design/1"
            and p["cohorts"] == ["021", "022", "023"] and p["block"] == 8 and p["percent"] == 5
            and p["base"]["positive_pseudocount"] == 1 and p["base"]["total_pseudocount"] == 16
            and p["alternative"]["penalty"] == 16 and p["validation"]["folds"] == 8
            and p["validation"]["minimum_strict_fold_wins"] == 4, "development rule")
    data, validation = panels(guard)
    one, two, three = (data[k] for k in p["cohorts"])
    folds, ledger = [], []
    for start in range(0, 512, 64):
        train = one + two + three[:start] + three[start+64:]
        folds.append(compare(train, three[start:start+64], guard, ledger=ledger))
    net = sum(Fraction(row["difference"]) for row in folds)
    wins = sum(Fraction(row["difference"]) > 0 for row in folds)
    use_slope = net > 0 and wins >= 4
    final = fit(one+two+three)
    require(len(ledger) == 512 and sum(r[1] for r in ledger) == 249, "historical validation")
    sources = ["quota-development-plan", "screen-development", "screen-queues", "screen-outcomes",
               "write-display", "replication-reference"]
    return dict(schema="quota-development/1",
                inputs={k: sha256((ROOT / f"config/{k}.json").read_bytes()).hexdigest() for k in sources},
                reference=validation, folds=folds, wins=wins, net_expected=str(net),
                sensitivity=[compare(two+three, one, guard), compare(one+three, two, guard)],
                model=final.report(), use_slope=use_slope, planning=projections(ledger, use_slope))


def verify(*, export=False):
    with batch() as guard:
        body = develop(guard)
        result = dict(body=body, sha256=digest(body))
        if export:
            immutable(FILE, result)
        require(canonical(read(FILE)) == canonical(result), "stale development estimates")
        print(canonical(dict(signature=result["sha256"], historical=body["reference"],
                             increments=[v["difference"] for v in body["folds"]],
                             expected=body["net_expected"], wins=body["wins"],
                             use_slope=body["use_slope"], fit=body["model"])))
        return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--export", action="store_true", help="write the missing historical check once")
    verify(**vars(cli.parse_args()))
