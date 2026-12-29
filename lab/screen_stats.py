"""Registered endpoint. Independent blocks are the only resampling units."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from math import lcm
from random import Random


def eligible(gap, denominator):
    """Strictly below one point in absolute value, before display rounding."""
    check_margin(gap, denominator)
    return abs(gap)*100 < denominator


def large_effect(gap, denominator):
    """At least five percentage points, with either sign."""
    check_margin(gap, denominator)
    return abs(gap)*20 >= denominator


def check_margin(gap, denominator):
    if type(denominator) is not int or denominator <= 0 or type(gap) is not int or abs(gap) > denominator:
        raise ValueError("invalid exact margin")


def expect(slots, targets, size):
    """Expected discoveries without replacement. Empty queues cannot receive seats."""
    if not all(type(x) is int and x >= 0 for x in (slots, targets, size)) or max(slots, targets) > size:
        raise ValueError("invalid finite population")
    return Fraction(slots*targets, size) if size else Fraction(0)


def matched(groups, selected, positive):
    """Conditional on each stratum's actual allocation, average over row identities."""
    check_roster(set(groups), selected, positive)
    counts = Counter(groups.values())
    seats = Counter(groups[i] for i in selected)
    hits = Counter(groups[i] for i in positive)
    return sum((expect(seats[g], hits[g], n) for g, n in counts.items()), Fraction())


def check_roster(pool, selected, positive):
    for items in (selected, positive):
        if len(set(items)) != len(items) or not set(items) <= pool:
            raise ValueError("duplicate or ineligible positions")


def cutoff(order, scores, slots, positive):
    """Condition on the ranks strictly above the boundary, randomize the last tie."""
    if type(slots) is not int or not 0 <= slots <= len(order) or set(scores) != set(order):
        raise ValueError("invalid ranked pool")
    wanted = set(positive)
    check_roster(set(order), order, positive)
    if not slots:
        return dict(higher=0, fixed=0, tied=0, targets=0, drawn=0, expected=Fraction())
    lo, hi = slots-1, slots
    boundary = scores[order[lo]]
    while lo and scores[order[lo-1]] == boundary:
        lo -= 1
    while hi < len(order) and scores[order[hi]] == boundary:
        hi += 1
    fixed = len(wanted.intersection(order[:lo]))
    targets = len(wanted.intersection(order[lo:hi]))
    return dict(higher=lo, fixed=fixed, tied=hi-lo, targets=targets, drawn=slots-lo,
                expected=fixed + expect(slots-lo, targets, hi-lo))


@dataclass(frozen=True)
class Block:
    eligible: int
    targets: int
    slots: int
    hits: int
    controls: dict[str, int | Fraction] = field(default_factory=dict)

    def __post_init__(self):
        expect(self.slots, self.targets, self.eligible)
        if type(self.hits) is not int or "uniform" in self.controls:
            raise ValueError("observed integer hits and reserved uniform comparison required")
        lo = max(0, self.slots+self.targets-self.eligible)
        hi = min(self.slots, self.targets)
        if any(type(x) not in (int, Fraction) or not lo <= x <= hi
               for x in [self.hits, *self.controls.values()]):
            raise ValueError("infeasible audit count")

    @property
    def uniform(self):
        return expect(self.slots, self.targets, self.eligible)


def numeric(blocks):
    """Use a common denominator so no rounded block rate enters a bootstrap sum."""
    if not blocks:
        raise ValueError("no audit blocks")
    keys = sorted(blocks[0].controls)
    if any(sorted(x.controls) != keys for x in blocks):
        raise ValueError("inconsistent paired comparators")
    names = ["uniform", *keys]
    values = [[row.uniform, *(row.controls[k] for k in keys)] for row in blocks]
    scale = lcm(*(v.denominator for group in values for v in group))
    rows = [(b.eligible, b.targets, b.slots, b.hits,
             *(x.numerator*(scale//x.denominator) for x in group))
            for b, group in zip(blocks, values, strict=True)]
    return names, scale, rows


def per100(x, n):
    return 100*x/n if n else None


def best_comparison(names, cheap):
    if "best_cheap" in names or not set(cheap) <= set(names) - {"uniform"}:
        raise ValueError("unknown or reserved comparison")
    return [names.index(k) for k in cheap]


def summarize(blocks, *, cheap=()):
    names, scale, inputs = numeric(blocks)
    n, t, k, a, *others = map(sum, zip(*inputs))
    controls = {}
    indices = best_comparison(names, cheap)
    if indices:
        names.append("best_cheap")
        others.append(max(others[i] for i in indices))
    for label, value in zip(names, others, strict=True):
        exact = Fraction(value, scale)
        controls[label] = dict(expected_or_observed=str(exact), hits=float(exact),
                               yield_per100=per100(value, scale*k),
                               additional_per100=per100(a*scale-value, scale*k))
    return dict(blocks=len(blocks), eligible=n, targets=t, audits=k, hits=a, missed=t-a,
                coverage_percent=per100(a, t), yield_per100=per100(a, k),
                realized_budget_percent=per100(k, n), controls=controls)


def interval(values, draws):
    """Percentile interpolation at p*(n-1) after excluding undefined ratios."""
    values.sort()

    def quantile(p):
        if not values:
            return None
        i, rem = divmod((len(values)-1)*p, 1000)
        if not rem:
            return values[i]
        return values[i] + (values[i+1]-values[i])*rem/1000

    return dict(low=quantile(25), high=quantile(975), valid=len(values), undefined=draws-len(values))


def bootstrap(blocks, *, seed=29012027, draws=20000, cheap=(), guard=lambda: None):
    """The same B draws of whole blocks supply every numerator and denominator."""
    if type(draws) is not int or draws < 1:
        raise ValueError("positive bootstrap size required")
    labels, scale, inputs = numeric(blocks)
    indices = best_comparison(labels, cheap)
    if indices:
        labels.append("best_cheap")
    choose = Random(seed).randrange
    count = len(inputs)
    yields, base, coverage = [], [], []
    differences = [[] for _ in labels]
    for iteration in range(draws):
        if iteration % 250 == 0:
            guard()
        sampled = [inputs[choose(count)] for _ in range(count)]
        _, targets, slots, hits, *comparators = map(sum, zip(*sampled))
        if slots:
            if indices:
                comparators.append(max(comparators[i] for i in indices))
            yields.append(100*hits/slots)
            base.append(100*comparators[0]/(slots*scale))
            for output, value in zip(differences, comparators, strict=True):
                output.append(100*(hits*scale - value)/(slots*scale))
        if targets:
            coverage.append(100*hits/targets)
    guard()
    return dict(seed=seed, draws=draws, yield_per100=interval(yields, draws),
                uniform_per100=interval(base, draws), coverage_percent=interval(coverage, draws),
                additional_per100={k: interval(v, draws)
                                   for k, v in zip(labels, differences, strict=True)})


def decision(summary, intervals, *, verified):
    """Only the predeclared paired difference from exact uniform can support a claim."""
    if not verified:
        return "unverified"
    if not summary["audits"]:
        return "no_audits"
    if not summary["targets"]:
        return "no_targets"
    bounds = intervals["additional_per100"]["uniform"]
    if not bounds["valid"]:
        return "undefined"
    if bounds["low"] > 0:
        return "higher"
    if bounds["high"] < 0:
        return "lower"
    return "inconclusive"
