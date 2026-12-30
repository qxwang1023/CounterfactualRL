"""Direct paired resampling and independent bit-set accounting for 024."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from random import Random
import sys
from pathlib import Path

if __package__:
    from .check_quota_facts import FOUR, RULES, NEW, OLD, Watch, check, digits, key, percent, same
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from check_quota_facts import FOUR, RULES, NEW, OLD, Watch, check, digits, key, percent, same

# Fixed names are checked directly against the historical design in the driver.
PAIRS = {
    "primary": (NEW, OLD),
    "allocation_at_lottery": ("quota_flag", OLD),
    "ordering_at_old": ("history_p", OLD),
    "allocation_at_p": (NEW, "history_p"),
    "ordering_at_new": (NEW, "quota_flag"),
    "refreshed_history": ("updated_flag", OLD),
    "smoothing": ("smooth_flag", "updated_flag"),
    "slope_at_lottery": ("quota_flag", "smooth_flag"),
    "slope_at_p": (NEW, "smooth_p"),
    "new_over_updated": (NEW, "updated_flag"),
    "new_over_smooth": (NEW, "smooth_flag"),
    "new_over_weighted": (NEW, "weighted"),
    "historical_zero": ("history_scene_p", "history_p"),
}
DRAWS = 20_000
SEED = 60_502_431


def net(a, b, c, d):
    return dict(primary=d-a, ordering_at_old=b-a, ordering_at_new=d-c,
                allocation_at_lottery=c-a, allocation_at_p=d-b, interaction=(a+d)-(b+c))


def mask(indices):
    return sum(1 << i for i in indices)


def cohort(items):
    per_seed = Counter()
    for b in items:
        targets = mask(b.goals)
        for first in range(0, 72, 9):
            per_seed[((targets >> first) & 511).bit_count()] += 1
    return dict(blocks=len(items), seeds=sum(per_seed.values()), positions=len(items)*72,
                eligible=sum(len(b.pool) for b in items), flagged=sum(sum(x > 0 for x in b.p) for b in items),
                targets=sum(n*f for n, f in per_seed.items()),
                target_seeds=sum(per_seed.values())-per_seed[0],
                targets_per_seed={str(j): per_seed[j] for j in range(10)},
                zero_target_blocks=sum(len(b.goals) == 0 for b in items),
                zero_gap_targets=sum(sum(not b.gap[i] for i in b.goals) for b in items))


def panels(items, pct):
    """Count both sides over the same physical bitset, including swaps that cancel."""
    spent = Counter()
    comparisons = {pair: [0]*9 for pair in PAIRS}
    found = Counter()
    n_goals = sum(len(b.goals) for b in items)
    observations = []
    for b in items:
        k = b.budget(pct)
        spent[k] += 1
        goals = mask(b.goals)
        chosen = {tag: mask(b.picks(tag, pct)) for tag in RULES}
        hits = {tag: choices & goals for tag, choices in chosen.items()}
        for tag in RULES:
            check(chosen[tag].bit_count() == k, "unequal charging")
            found[tag] += hits[tag].bit_count()
        if pct == 5:
            observations.append((k, goals.bit_count(), *(hits[k].bit_count() for k in FOUR)))
        for pair, (p, q) in PAIRS.items():
            x, y = hits[p], hits[q]
            a, c = x.bit_count(), y.bit_count()
            swap = (chosen[p] ^ chosen[q]).bit_count()//2
            row = comparisons[pair]
            row[0] += (x & ~y).bit_count()
            row[1] += (y & ~x).bit_count()
            row[2] += (x & y).bit_count()
            row[3] += goals.bit_count()-(x | y).bit_count()
            row[4] += swap
            row[5] += int(swap != 0)
            row[7+(a < c)-(a > c)] += 1
    population = sum(len(b.pool) for b in items)
    total = sum(k*c for k, c in spent.items())
    stats = {tag: dict(hits=x, missed=n_goals-x, per_100=percent(x, total),
                       recall_pct=percent(x, n_goals)) for tag, x in found.items()}
    results = {}
    for name, row in comparisons.items():
        p, q = PAIRS[name]
        delta = found[p]-found[q]
        results[name] = dict(left=p, right=q, net=delta, per_100=percent(delta, total),
                             gained=row[0], lost=row[1], common=row[2], both_missed=row[3],
                             swapped_each_way=row[4], changed_blocks=row[5],
                             wins=row[6], draws=row[7], losses=row[8])
    return dict(nominal_pct=pct, seats=total, actual_pct=percent(total, population),
                zero_budget_blocks=spent[0], by_seats={str(j): n for j, n in spent.items()},
                rules=stats, comparisons=results), observations


def quantile(sorted_values, probability):
    """Direct linear interpolation of the sorted sample, with repetitions."""
    count = len(sorted_values)
    check(count and 0 <= probability <= 1, "quantile arguments")
    j, weight = divmod((count-1)*probability.numerator, probability.denominator)
    if not weight:
        return F(sorted_values[j])
    a, b = sorted_values[j:j+2]
    return F((probability.denominator-weight)*a+weight*b, probability.denominator)


def interval(sorted_values, tail):
    if not sorted_values:
        return dict(valid=0, exact=None, limits=None)
    pair = [quantile(sorted_values, x) for x in (tail, 1-tail)]
    return dict(valid=len(sorted_values), exact=list(map(str, pair)), limits=list(map(digits, pair)))


def direction(value, seats, targets):
    if min(value["valid"], seats, targets) == 0:
        return "undefined"
    endpoints = [F(x) for x in value["exact"]]
    if all(x > 0 for x in endpoints):
        return "positive"
    if all(x < 0 for x in endpoints):
        return "negative"
    return "inconclusive"


def sample(rows, count, seed, guard):
    """Draw Python indices in order. Sum six ordinary columns, never pack counts."""
    length = len(rows)
    choose = Random(seed).randrange
    for rep in range(count):
        if not rep % 32:
            guard()
        selected = [rows[choose(length)] for _ in range(length)]
        yield tuple(map(sum, zip(*selected, strict=True)))


def bootstrap(rows, *, count=DRAWS, seed=SEED, guard=None):
    guard = guard or Watch("unpacked resampling")
    totals = list(map(sum, zip(*rows, strict=True)))
    k, goals, a, b, c, d = totals
    estimate = net(a, b, c, d)
    observed = Counter()
    ordered = {name: [] for name in estimate}
    skipped = 0
    for observation in sample(rows, count, seed, guard):
        observed[observation] += 1
        denominator = observation[0]
        if denominator == 0:
            skipped += 1
            continue
        for name, delta in net(*observation[2:]).items():
            ordered[name].append(F(100*delta, denominator))
    results = {}
    for name, effect in estimate.items():
        guard()
        values = sorted(ordered[name])
        check(len(values)+skipped == count, "lost a paired resample")
        ci = interval(values, F(1, 40))
        v = dict(net=effect, per_100=percent(effect, k), exact=str(F(100*effect, k)) if k else None,
                 ci95=ci, direction=direction(ci, k, goals))
        if name != "primary":
            ci = interval(values, F(1, 200))
            v.update(ci99=ci, direction99=direction(ci, k, goals))
        results[name] = v
    return dict(draws=count, seed=seed, zero_seat_draws=skipped, rows=key(rows),
                totals=totals, resampling=key(sorted(observed.items())), estimates=results)


def verify(ds):
    guard = Watch("accounting")
    stats = ds.report["statistics"]
    same(stats["cohort"], cohort(ds.items), "cohort")
    same(sorted(stats["panels"]), sorted(["2", "5", "10"]), "budget panels")
    inference = None
    for pct in (2, 5, 10):
        table, rows = panels(ds.items, pct)
        same(stats["panels"][str(pct)], table, "paired table "+str(pct))
        if pct == 5:
            inference = rows
        guard()
    expected = bootstrap(inference)
    same(stats["bootstrap"], expected, "unpacked draws, intervals or inference")
    return expected
