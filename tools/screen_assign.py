"""Post-decision sensitivity to compatible choices of the two behavior variates.

Only the example study calls these routines. No change is made to a queue,
to the measured online truth, or to either training population.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from fractions import Fraction
from hashlib import sha256
from math import ceil, sqrt
from random import Random

from lab.learn import Learning, Trainer
from lab.storage import digest, read
from lab.world import ROOT, boards, initial
from lab.write_fork import C1, future_streams, paired_tick, split
from lab.write_grid import prefix
from lab.write_replay import check_bills
from tools.check_write_match import N, interval
from tools.screen_online import audit_one
from tools.screen_original import forward_integer
from tools.screen_visible import observe, risk
from tools.write_reference import require, trajectory

LABEL = "compatible-behavior-023"
TRIALS = 4096
CHUNK = 512


@dataclass(frozen=True, slots=True)
class Ranks:
    """A uniform integer chooses a point from two disjoint rectangles."""
    size: int
    explore: int
    low: int
    width: int
    favorite_low: int
    favorite_width: int

    @property
    def total(self):
        return self.explore*self.width + (self.size-self.explore)*self.favorite_width

    def pair(self, index):
        require(type(index) is int and 0 <= index < self.total, "compatible point index")
        boundary = self.explore*self.width
        if index < boundary:
            u, v = divmod(index, self.width)
            return u, self.low+v
        u, v = divmod(index-boundary, self.favorite_width)
        return u+self.explore, v+self.favorite_low


def rectangles(legal, best, action, epsilon, *, size=N):
    require(0 < epsilon <= 1 and action in legal and best, "M action or exploration")
    x = ceil(epsilon*size)
    u, v = interval(legal, action, size)
    a, b = interval(best, action, size)
    table = Ranks(size, x, u, v-u, a, b-a)
    require(0 < table.total <= size*size, "compatible rectangle area")
    return table


def draw(key, index, menus):
    """Separate name for each reassignment. No dependence on the original behavior seed."""
    tag = f"{LABEL}|{key}|{index}"
    rng = Random(int.from_bytes(sha256(tag.encode("ascii")).digest(), "big"))
    pairs = []
    for table, legal, best, chosen, epsilon in menus:
        a, b = table.pair(rng.randrange(table.total))
        u, v = a/N, b/N
        options = legal if u < epsilon else best
        require(options[int(v*len(options))] == chosen, "failed to recover logged action")
        pairs.append((u, v))
    return pairs


def menus_at(g, before, records, step):
    m = before.copy()
    m.update(records[step].model)
    menus = []
    for n in range(step+1, step+129):
        item = records[n]
        s, action = item.real.src, item.real.action
        legal = g.options[s]
        best = m.best(s)
        epsilon = max(.04, .28/(1+(n-1)/2000))
        table = rectangles(legal, best, action, epsilon)
        menus.append((table, legal, best, action, epsilon))
        m.update(item.real)
        m.update(item.model)
    return menus, m.fingerprint()


class Supplied:
    """Give the original online learner exactly the sampled compatible numbers."""
    def __init__(self, pairs):
        self.values = iter(x for pair in pairs for x in pair)
        self.used = 0

    def random(self):
        self.used += 1
        return next(self.values)


def original(pending, name, seed, pairs, guard):
    """Cross-check one new assignment per batch through the old trainer."""
    m, r, _ = split(pending)
    overflow = future_streams(m, r, seed, name, pending.real, 0)
    m.rng = Supplied(pairs)
    r.rng = Supplied(pairs)
    first = None
    for h in range(1, 129):
        if h % 32 == 0:
            guard()
        a, b = paired_tick(m, r, overflow)
        check_bills(pending.real+h, m, r, ("M", "R"))
        if first is None and a.real.sample.action != b.real.sample.action:
            first = h
    require(m.rng.used == r.rng.used == 256, "changed behavior draw count")
    return dict(first=first, m=digest(m.q.values()), r=digest(r.q.values()),
                rr=forward_integer(initial(pending.board), r.q))


def experiment(g, name, seed, step, key, start, count, guard):
    """Replay R in full even on a certified zero, holding non-behavior draws fixed."""
    require(type(start) is int and type(count) is int and count > 0 and 0 <= start < start+count <= TRIALS,
            "assignment range")
    snapshots, records, _ = trajectory(g, seed, (step, step+128), guard)
    values, changes, *_ = observe(g, snapshots, records, step, (128,), guard)
    before = snapshots[step]
    mm, rm = values[128]
    p = risk(step, changes)
    allowed = {v[0] for v in changes if risk(step, [v]) > 0}
    menus, frozen = menus_at(g, before, records, step)
    facts = list(records[:step+129])
    control = Trainer(boards()[name], seed, Learning(**read(ROOT / "config/study.json")["learning"]), C1)
    pending = prefix(control, step, guard)
    results = []
    for j in range(start, start+count):
        guard()
        pairs = draw(key, j, menus)
        for n, pair in enumerate(pairs, step+1):
            facts[n] = replace(records[n], draws=pair)
        audit, _ = audit_one(g, name, seed, step, before, facts, guard)
        rr, first, _, _, final = audit
        if j == start:
            cold = original(pending, name, seed, pairs, guard)
            require(cold == dict(first=first, m=frozen, r=final, rr=rr), "original learner disagreement")
        if first is None:
            require(rm == rr, "same path with different success")
        else:
            require(first in allowed, "unexpected conditional split")
        results.append([first, mm-rr])
    return dict(denominator=g.denom, gap=mm-rm, p=str(p), outcomes=results)


def wilson(successes, trials):
    """Pointwise Monte Carlo uncertainty for these draws, never a study interval."""
    z = 1.959963984540054
    p = successes/trials
    center = p + z*z/(2*trials)
    half = z*sqrt((p*(1-p)+z*z/(4*trials))/trials)
    divisor = 1+z*z/trials
    return [0. if successes == 0 else max(0., (center-half)/divisor),
            1. if successes == trials else min(1., (center+half)/divisor)]


def describe(outcomes, denom, gap, p):
    n = len(outcomes)
    require(n > 0 and 100*abs(gap) < denom and 0 <= Fraction(p) <= 1, "conditional example")
    first, histogram = Counter(), Counter()
    for when, delta in outcomes:
        require(type(delta) is int and abs(delta) <= denom, "outcome denominator")
        if when is not None:
            require(Fraction(p) > 0 and type(when) is int and 1 <= when <= 128, "outside split support")
            first[str(when)] += 1
        else:
            require(delta == gap, "changed margin without a split")
        histogram[delta] += 1
    hits = sum(v for x, v in histogram.items() if 20*abs(x) >= denom)
    signed = sum(v*x for x, v in histogram.items())
    largest = max(range(n), key=lambda i: abs(outcomes[i][1]))
    return dict(trials=n, p=p, splits=sum(first.values()), first=dict(first),
                hits=hits, positive=sum(v for x, v in histogram.items() if 20*x >= denom),
                negative=sum(v for x, v in histogram.items() if 20*x <= -denom),
                hit_fraction=hits/n, conditional_wilson=wilson(hits, n),
                distinct=len(histogram), minimum=min(histogram), maximum=max(histogram),
                mean_pp=100*signed/(n*denom), largest_trial=largest,
                distribution=[[x, v] for x, v in sorted(histogram.items())])
