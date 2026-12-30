"""Independent conditional tie audit by enumerating the old shared winners."""
from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction as F
from functools import lru_cache
from itertools import combinations
from math import comb, sqrt
from pathlib import Path
import sys
from typing import NamedTuple

if __package__:
    from . import check_quota_facts as facts, check_quota_intervals as direct
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_facts as facts
    import check_quota_intervals as direct

check, same = facts.check, facts.same


class Draw(NamedTuple):
    hit: int
    partial: tuple

    def mean(self, goals):
        return F(self.hit)+sum(F(k*len(items & goals), len(items)) for items, k in self.partial)


def ties(item, rule, pct, weights):
    """Partition by equal priority first. Count winners in each stratum afterwards."""
    groups = defaultdict(set)
    for i in item.pool:
        scene, label = i % 9, item.labels[i]
        if rule in facts.queues.WEIGHTED:
            tag = weights[rule][scene] if label % 2 else 0
        elif rule == "weighted":
            tag = weights["weighted_flag"][scene]*item.p[i]
        elif rule == "random":
            tag = 0
        elif rule == "history_scene_p":
            tag = (scene, item.p[i])
        elif rule == "within":
            tag = scene
        elif rule == "quota_flag":
            tag = label
        else:
            tag = (label, item.p[i])
        groups[tag].add(i)
    selected = set(item.picks(rule, pct))
    complete = 0
    partial = []
    for members in groups.values():
        take = len(selected & members)
        if take == len(members):
            complete += len(item.goals & members)
        elif take:
            partial.append((frozenset(members), take))
    return Draw(complete, tuple(partial))


@lru_cache(maxsize=4096)
def proportions(total, successes, seats):
    """The law of a uniform subset, including degenerate and empty groups."""
    check(0 <= successes <= total and 0 <= seats <= total, "invalid urn")
    out = {}
    for v in range(seats+1):
        multiplicity = comb(successes, v)*comb(total-successes, seats-v)
        if multiplicity:
            out[v] = F(multiplicity, comb(total, seats))
    return out


def moving(item, control, pct):
    """Sum a target's chance of fitting after all strictly better members."""
    boundary, limit = control.partial[0] if control.partial else (frozenset(), 0)
    quotas = Counter(item.labels[i] for i in item.picks(facts.OLD, pct))
    mean = F(0)
    for i in item.goals:
        label = item.labels[i]
        peers = frozenset(j for j in item.pool if item.labels[j] == label)
        better = sum(item.p[j] > item.p[i] for j in peers)
        tied = sum(item.p[j] == item.p[i] for j in peers)
        check(not boundary & peers or boundary >= peers, "inconsistent old score within a cell")
        if i in boundary:
            sizes = proportions(len(boundary), len(peers), limit)
        else:
            sizes = {quotas[label]: F(1)}
        for k, chance in sizes.items():
            mean += chance * F(max(0, min(tied, k-better)), tied)
    return mean


def times(left, right):
    result = defaultdict(F)
    for i, px in left.items():
        for j, py in right.items():
            result[i+j] += px*py
    return dict(result)


def conditional(group, take, early, goals):
    """Draw the new winners conditional on the specific old winners, not just their count."""
    prior = group & early
    if len(prior) >= take:
        return proportions(len(prior), len(prior & goals), take)
    already = len(prior & goals)
    remaining = group-prior
    law = proportions(len(remaining), len(remaining & goals), take-len(prior))
    return {already+j: mass for j, mass in law.items()}


def paired(control, new, goals):
    """Explicit old subsets on the overlap. At 5% there are at most three old winners.

    Average over the remaining old positions using a single finite-population
    count. The remaining old order inside each refined tie is uniform conditional
    on the identities that precede the cutoff.
    """
    check(len(control.partial) <= 1, "multiple global old cutoffs")
    group, k = control.partial[0] if control.partial else (frozenset(), 0)
    check(k <= 3, "enumeration applies only to the registered primary rate")
    shared = set()
    independent = {new.hit-control.hit: F(1)}
    dependent = []
    for candidates, count in new.partial:
        if candidates & group:
            check(candidates <= group and not shared & candidates, "overlapping cell boundary")
            shared.update(candidates)
            dependent.append((candidates, count))
        else:
            independent = times(independent, proportions(len(candidates), len(candidates & goals), count))
    rest = group-shared
    law = defaultdict(F)
    for overlap in range(max(0, k-len(rest)), min(k, len(shared))+1):
        weight = F(comb(len(rest), k-overlap), comb(len(group), k))
        tail = proportions(len(rest), len(rest & goals), k-overlap)
        for subset in combinations(sorted(shared), overlap):
            winners = frozenset(subset)
            reverse = {-len(winners & goals)-h: p for h, p in tail.items()}
            for members, count in dependent:
                reverse = times(reverse, conditional(members, count, winners, goals))
            for net, p in reverse.items():
                law[net] += weight*p
    distribution = times(independent, law)
    check(sum(distribution.values()) == 1 and
          sum(x*p for x, p in distribution.items()) == new.mean(goals)-control.mean(goals),
          "incorrect shared ticket mass")
    return distribution


def product(masses, guard):
    """Balanced product of rational polynomials. Combine singleton shifts once."""
    shift = 0
    active = []
    for law in masses:
        check(law and sum(law.values()) == 1 and min(law.values()) > 0, "block polynomial")
        if len(law) == 1:
            shift += next(iter(law))
        else:
            active.append(law)
    while len(active) > 1:
        layer = []
        for j in range(0, len(active), 2):
            guard()
            layer.append(active[j] if j+1 == len(active) else times(active[j], active[j+1]))
        active = layer
    return times({shift: F(1)}, active[0]) if active else {shift: F(1)}


def cdf_pick(law, q):
    rest = q
    for value in sorted(law):
        rest -= law[value]
        if rest <= 0:
            return value
    raise ValueError("ticket CDF below quantile")


def hexadecimal(x):
    return [hex(x.numerator)[2:], hex(x.denominator)[2:]]


def mass_summary(laws, realized, guard):
    law = product(laws, guard)
    check(realized in law, "observed difference not in support")
    mean = sum(x*p for x, p in law.items())
    variance = sum(x*x*p for x, p in law.items())-mean**2
    signs = dict(positive=F(), negative=F(), zero=F())
    for net, p in law.items():
        side = "positive" if net > 0 else ("negative" if net < 0 else "zero")
        signs[side] += p
    signature = facts.key([[v, *hexadecimal(law[v])] for v in sorted(law)])
    return dict(observed=realized, support=[min(law), max(law)], distinct=len(law),
                mean=str(mean), variance=str(variance), sd=facts.digits(sqrt(float(variance))),
                central95=[cdf_pick(law, q) for q in (F(1, 40), F(39, 40))],
                sign={k: round(float(v), 12) for k, v in signs.items()},
                sign_hex={k: hexadecimal(v) for k, v in signs.items()}, distribution=signature,
                variable_blocks=sum(len(d) != 1 for d in laws),
                blocks_with_both_signs=sum(min(d) < 0 and max(d) > 0 for d in laws))


def attribution(hits):
    """Reconstruct path averages from the total and the off-diagonal contrast."""
    a, b, c, d = hits
    difference, total = F(b-c), F(d-a)
    return dict(allocation=str((total-difference)/2), ordering=str((total+difference)/2),
                difference=str(difference), interaction=str(a+d-b-c), total=str(total))


def report(items, pct, weights, guard):
    observed, counts, variable = Counter(), Counter(), Counter()
    means = {k: F() for k in facts.RULES}
    extra = F()
    laws = []
    for item in items:
        guard()
        selections = {k: ties(item, k, pct, weights) for k in facts.RULES}
        for name, sel in selections.items():
            observed[name] += len(item.goals.intersection(item.picks(name, pct)))
            counts[name] += len(sel.partial)
            means[name] += sel.mean(item.goals)
            variable[name] += sum(bool(group & item.goals) and bool(group-item.goals)
                                  for group, _ in sel.partial)
        extra += moving(item, selections[facts.OLD], pct)
        if pct == 5:
            law = paired(selections[facts.OLD], selections[facts.NEW], item.goals)
            actual = [len(item.goals.intersection(item.picks(k))) for k in (facts.OLD, facts.NEW)]
            check(actual[1]-actual[0] in law, "invalid observed block net")
            laws.append(law)
    total = sum(b.budget(pct) for b in items)
    table = {k: dict(observed=observed[k], expected=str(means[k]),
                     per_100=facts.percent(means[k], total), groups=counts[k], variable_groups=variable[k])
             for k in facts.RULES}
    points = [observed[k] for k in facts.FOUR]
    expected = [means[k] for k in facts.FOUR]
    expected[1] = extra
    values = dict(rules=table, history_p_with_moving_counts=str(extra),
                  paths_observed=attribution(points), paths_expected=attribution(expected),
                  shared_contrasts={k: str(v) for k, v in direct.net(*expected).items()})
    if pct == 5:
        values["shared_primary"] = mass_summary(laws, points[3]-points[0], guard)
    return values


def verify(ds):
    weights = facts.queues.coefficients()
    for pct in (2, 5, 10):
        guard = facts.Watch("shared tickets "+str(pct))
        values = report(ds.items, pct, weights, guard)
        same(ds.report["ties"][str(pct)], values, "cutoff expectations or common ticket mass")
        guard()
    return ds.report["ties"]["5"]["shared_primary"]["distribution"]
