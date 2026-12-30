"""Descriptive checks registered after sizing and before measurement.

No additional seats or random draws. The exact empirical bootstrap is a
numerical diagnostic, never the rule that determines primary support.
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction as F
from hashlib import sha256

from lab import quota_stats as stats
from lab.quota_mechanism import NAMES, intersection_size
from lab.quota_stats import CONTROL, FOUR, PRIMARY, RULES, require
from lab.storage import digest

CAPACITY = (*FOUR, "updated_flag", "smooth_flag", "weighted")
EXTRA = {
    "updated_over_old": ("updated_flag", CONTROL),
    "smoothed_over_updated": ("smooth_flag", "updated_flag"),
    "marginal_over_smoothed": ("quota_flag", "smooth_flag"),
    "primary_over_updated": (PRIMARY, "updated_flag"),
    "primary_over_smoothed": (PRIMARY, "smooth_flag"),
    "ordering_minus_allocation": ("history_p", "quota_flag"),
}


def ceilings(blocks, guard=lambda: None):
    """Add per-block oracle ceilings, taking both possible constraint orders."""
    counts = {method: Counter() for method in CAPACITY}
    for block in blocks:
        guard()
        labels = {"map": lambda i: i % 9//3, "time": lambda i: i % 3,
                  "scene": lambda i: i % 9, "cell": block.codes.__getitem__}
        targets = {key: Counter(map(fn, block.targets)) for key, fn in labels.items()}
        for method, totals in counts.items():
            picks = block.selected(method)
            row = {key: intersection_size(targets[key], Counter(map(fn, picks)))
                   for key, fn in labels.items()}
            row.update(block=min(len(picks), len(block.targets)), hits=len(block.targets.intersection(picks)))
            require(row["block"] >= max(row["map"], row["time"])
                    and min(row["map"], row["time"]) >= row["scene"] >= row["cell"] >= row["hits"],
                    "capacity order")
            totals.update(row)
    out = {}
    for method, row in counts.items():
        a, b, c, d = (row[k] for k in ("block", "map", "time", "scene"))
        x, y = F(a-b+c-d, 2), F(a-c+b-d, 2)
        require(x+y == a-d and min(x, y) >= 0, "allocation loss accounting")
        out[method] = dict(ceilings=dict(row), map_first=[a-b, b-d], time_first=[a-c, c-d],
                           mean_loss={"map": str(x), "time": str(y)})
    return out


def map_subset(blocks, mask, guard=lambda: None):
    """Filter *full* orders before applying each new budget. Never filter just the purchases."""
    require(type(mask) is int and 1 <= mask <= 7, "map subset")
    maps = [name for j, name in enumerate(NAMES) if mask & (1 << j)]
    eligible = targets = seats = zeros = empty = 0
    hits = dict.fromkeys(RULES, 0)
    gained = lost = common = missed = wins = draws = losses = 0
    proofs = []
    allowed = {i for i in range(72) if mask & (1 << (i % 9//3))}
    for b in blocks:
        guard()
        pool = b.pool & allowed
        goals = b.targets & allowed
        k = len(pool)//20
        eligible += len(pool)
        targets += len(goals)
        seats += k
        zeros += not k
        empty += not goals
        orders = {}
        for method in RULES:
            order = tuple(i for i in b.orders[method] if i in allowed)
            require(len(order) == len(pool), "restricted order")
            hits[method] += len(goals.intersection(order[:k]))
            orders[method] = order
        before, after = (goals.intersection(orders[name][:k]) for name in (CONTROL, PRIMARY))
        gained += len(after-before)
        lost += len(before-after)
        common += len(before & after)
        missed += len(goals-before-after)
        wins += len(after) > len(before)
        losses += len(after) < len(before)
        draws += len(after) == len(before)
        proofs.append(digest([b.number, orders]))
    require(common+gained == hits[PRIMARY] and common+lost == hits[CONTROL]
            and common+gained+lost+missed == targets and wins+draws+losses == len(blocks),
            "subset accounting")
    transitions = dict(gained=gained, lost=lost, common=common, both_missed=missed, net=gained-lost,
                       wins=wins, draws=draws, losses=losses)
    return dict(mask=mask, maps=maps, blocks=len(blocks), eligible=eligible, targets=targets, seats=seats,
                unused_twentieths=eligible-20*seats, zero_budget_blocks=zeros, zero_target_blocks=empty,
                hits=hits, net=stats.contrasts([hits[k] for k in FOUR]), transitions=transitions,
                order_digest=digest(proofs))


def ordered_counts(values, guard=lambda: None):
    """Exact polynomial power via F G' = n F' G. All coefficients are integers."""
    n = len(values)
    require(n and all(type(x) is int and -6 <= x <= 6 for x in values), "block differences")
    freq = Counter(values)
    m = min(freq)
    tail = [(x-m, v) for x, v in freq.items() if x > m]
    g = [freq[m]**n]
    for j in range(1, n*(max(freq)-m)+1):
        if not j % 64:
            guard()
        total = sum(((n+1)*i-j)*amount*g[j-i] for i, amount in tail if i <= j)
        count, remainder = divmod(total, j*freq[m])
        require(not remainder and count >= 0, "non-integral resampling count")
        g.append(count)
    mass = {n*m+j: count for j, count in enumerate(g) if count}
    ways = n**n
    require(sum(mass.values()) == ways and sum(k*v for k, v in mass.items()) == ways*sum(values),
            "resampling count or mean")
    return mass


def probability(count, total):
    """Twelve significant decimal digits, preserving nonzero tails and exact zeros."""
    if not total:
        return None
    with localcontext() as ctx:
        ctx.prec = 12
        return str(Decimal(count)/Decimal(total))


def fingerprint(mass):
    h = sha256()
    for key in sorted(mass):
        h.update(f"{key} {mass[key]:x}\n".encode("ascii"))
    return h.hexdigest()


def distribution(values, budgets, registered=None, guard=lambda: None):
    """Handle all-zero samples separately. A variable denominator permits signs only."""
    n = len(values)
    require(n and len(budgets) == n and all(type(k) is int and 0 <= k <= 3 and abs(v) <= 2*k
                                            for k, v in zip(budgets, values)), "budget vector")
    mass = ordered_counts(values, guard)
    zero = budgets.count(0)
    if zero:
        require(mass.get(0, 0) >= zero**n, "missing zero-budget draws")
        mass[0] -= zero**n
        if not mass[0]:
            del mass[0]
    total = n**n-zero**n
    require(sum(mass.values()) == total, "valid resamples")
    signs = [sum(v for k, v in mass.items() if k < 0), mass.get(0, 0),
             sum(v for k, v in mass.items() if k > 0)]
    indices = sorted(mass)
    record = dict(net=sum(values), block_counts=[list(x) for x in sorted(Counter(values).items())],
                  valid_support=[indices[0], indices[-1]] if indices else None, support_size=len(indices),
                  frequencies=fingerprint(mass),
                  sign=dict(zip(("negative", "zero", "positive"),
                                (probability(c, total) for c in signs), strict=True)), intervals=None)
    if registered is not None:
        require(registered["net"] == sum(values), "changed registered paired contrast")
    if min(budgets) != max(budgets) or zero:
        return record
    scale = F(100, sum(budgets))
    record["intervals"] = {}
    for label, tail in (("ci95", F(1, 40)), ("ci99", F(1, 200))):
        if label == "ci99" and (registered is None or label not in registered):
            continue
        bounds = [scale*stats.percentile(mass, q) for q in (tail, 1-tail)]
        delta = None
        if registered is not None:
            observed = list(map(F, registered[label]["exact"]))
            delta = [str(a-b) for a, b in zip(bounds, observed, strict=True)]
        record["intervals"][label] = dict(exact=list(map(str, bounds)), minus_registered=delta)
    return record


def effects(blocks, registered, guard=lambda: None):
    """Recreate all paired differences independently of the Monte Carlo draws."""
    require(set(registered) == set(stats.CONTRASTS), "registered effects")
    values = {name: [] for name in (*stats.CONTRASTS, *EXTRA)}
    budgets = []
    for block in blocks:
        hits = {name: len(block.found(name)) for name in RULES}
        totals = stats.contrasts([hits[k] for k in FOUR])
        totals.update({name: hits[a]-hits[b] for name, (a, b) in EXTRA.items()})
        require(sum(totals[k] for k in ("updated_over_old", "smoothed_over_updated",
                "marginal_over_smoothed", "ordering_at_new")) == totals["primary"],
                "decomposition by available history")
        for k, v in totals.items():
            values[k].append(v)
        budgets.append(block.seats())
    rows = {}
    for key, sample in values.items():
        guard()
        rows[key] = distribution(sample, budgets, registered.get(key), guard)
    return dict(blocks=len(blocks), zero_budget=budgets.count(0),
                constant_positive_k=budgets[0] if len(set(budgets)) == 1 and budgets[0] else None,
                estimates=rows)
