"""Exact integration of 024 cutoff ties under a common anonymous ticket.

No new draws are made here. See docs/quota-sensitivity.md for the conditional
population, the nested-prefix calculation and the three-candidate example.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from math import comb, lcm, sqrt

from lab.quota_stats import CONTROL, FOUR, PRIMARY, RULES, contrasts, rate100, require
from lab.storage import digest


@dataclass(frozen=True, slots=True)
class Tie:
    items: frozenset[int]
    seats: int

    def __post_init__(self):
        object.__setattr__(self, "items", frozenset(self.items))
        require(type(self.seats) is int and 0 < self.seats < len(self.items), "not a partial tie")

    def expected(self, targets):
        return F(self.seats*len(self.items & targets), len(self.items))

    def variable(self, targets):
        return 0 < len(self.items & targets) < len(self.items)


@dataclass(frozen=True, slots=True)
class Selection:
    fixed: int
    ties: tuple[Tie, ...] = ()

    def expected(self, targets):
        return F(self.fixed)+sum(t.expected(targets) for t in self.ties)


def cutoff(order, count, scores, targets):
    """An order is already sorted by decreasing score within its eligible group."""
    require(0 <= count <= len(order), "tie capacity")
    if count in (0, len(order)) or scores[order[count-1]] != scores[order[count]]:
        return Selection(len(targets.intersection(order[:count])))
    value = scores[order[count]]
    left, right = count-1, count+1
    while left and scores[order[left-1]] == value:
        left -= 1
    while right < len(order) and scores[order[right]] == value:
        right += 1
    return Selection(len(targets.intersection(order[:left])),
                     (Tie(order[left:right], count-left),))


def groups(sequence, labels):
    cells = defaultdict(list)
    for i in sequence:
        cells[labels[i]].append(i)
    return cells


def conditional(order, k, labels, scores, targets):
    """Integrate within the realized quotas. The sequence of labels stays fixed."""
    drawn = Counter(labels[i] for i in order[:k])
    fixed, ties = 0, []
    for label, slots in groups(order, labels).items():
        draw = cutoff(slots, drawn[label], scores, targets)
        fixed += draw.fixed
        ties.extend(draw.ties)
    return Selection(fixed, tuple(ties))


def selections(block, weights, rate):
    """All methods use the same realized physical candidate pool."""
    zero = (0,)*72
    scenes = tuple(i % 9 for i in range(72))
    k = block.seats(rate)
    out = {}
    for rule in RULES:
        order = block.orders[rule]
        if rule in ("history_flag", "updated_flag", "weighted_flag", "smooth_flag"):
            scores = {i: weights[rule][i % 9] if block.codes[i] % 2 else 0 for i in order}
            draw = cutoff(order, k, scores, block.targets)
        elif rule == "weighted":
            scores = {i: weights["weighted_flag"][i % 9]*block.probability[i] for i in order}
            draw = cutoff(order, k, scores, block.targets)
        elif rule == "random":
            draw = cutoff(order, k, zero, block.targets)
        else:
            labels = scenes if rule in ("history_scene_p", "within") else block.codes
            scores = zero if rule in ("quota_flag", "within") else block.probability
            draw = conditional(order, k, labels, scores, block.targets)
        out[rule] = draw
    return out


@lru_cache(maxsize=4096)
def hypergeom(size, marked, k):
    """Probability of each possible count in a uniform k-subset."""
    require(0 <= k <= size and 0 <= marked <= size, "infeasible hypergeometric group")
    denominator = comb(size, k)
    return tuple((j, F(comb(marked, j)*comb(size-marked, k-j), denominator))
                 for j in range(max(0, k-(size-marked)), min(k, marked)+1))


def reallocated_mean(block, control, rate=5):
    """For history_p, average over the old pooled boundary as well as p ties.

    Each scene/flag cell has a constant historical score. It lies entirely in
    the pooled boundary, entirely above, or entirely below. A cell's internal
    order is independent of its number of tickets among the first k.
    """
    require(len(control.ties) <= 1, "control must be a global order")
    cells = groups(block.orders["history_p"], block.codes)
    counts = Counter(block.codes[i] for i in block.selected(CONTROL, rate))
    value = F(0)
    for label, order in cells.items():
        if not label % 2:
            continue
        if control.ties and order[0] in control.ties[0].items:
            group = control.ties[0]
            require(group.items.issuperset(order), "partial historical cell")
            draws = hypergeom(len(group.items), len(order), group.seats)
        else:
            draws = ((counts[label], F(1)),)
        for k, probability in draws:
            chosen = cutoff(order, k, block.probability, block.targets)
            value += probability*chosen.expected(block.targets)
    return value


def plus(left, right):
    """Convolution of independent finite masses. Inputs need not be normalized."""
    out = defaultdict(F)
    for a, p in left.items():
        for b, q in right.items():
            out[a+b] += p*q
    return dict(out)


def signed_draw(slots, difference, targets):
    sign = 1 if difference >= 0 else -1
    return {sign*j: p for j, p in hypergeom(len(slots), len(slots & targets), abs(difference))}


def shared_difference(treatment, control, targets):
    """Exact PMF of treatment minus control hits for a single common permutation."""
    require(len(control.ties) <= 1, "only a single pooled control boundary")
    a, k = (control.ties[0].items, control.ties[0].seats) if control.ties else (frozenset(), 0)
    result = {treatment.fixed-control.fixed: F(1)}
    covered = set()
    within = []
    for tie in treatment.ties:
        subset = tie.items
        require(covered.isdisjoint(subset), "overlapping treatment cells")
        covered.update(subset)
        if subset.isdisjoint(a):
            result = plus(result, signed_draw(subset, tie.seats, targets))
        else:
            require(subset <= a, "non-nested cutoff groups")
            within.append((subset, tie.seats))
    if k:
        # j of the control's k names fall in the current group. The two
        # prefixes overlap in min(j,l) names. Only the segment of length
        # abs(j-l) contributes a random difference, even when j and l tie.
        state = {(0, 0): F(1)}
        rest = len(a)
        for members, limit in [*within, (a-covered, 0)]:
            count = len(members)
            rest -= count
            nxt = defaultdict(F)
            for (used, diff), mass in state.items():
                for j in range(max(0, k-used-rest), min(count, k-used)+1):
                    ways = comb(count, j)
                    for change, chance in signed_draw(members, limit-j, targets).items():
                        nxt[used+j, diff+change] += mass*ways*chance
            state = nxt
        require(rest == 0 and all(i == k for i, _ in state), "control allocation count")
        denominator = comb(len(a), k)
        result = plus(result, {diff: v/denominator for (_, diff), v in state.items()})
    require(sum(result.values()) == 1 and all(p > 0 for p in result.values()), "ticket mass")
    require(sum(x*p for x, p in result.items()) == treatment.expected(targets)-control.expected(targets),
            "shared and separate means")
    return result


def combine(masses, guard=None):
    """Convolve independent block PMFs with integer coefficients and delayed division."""
    shift, den, totals = 0, 1, {0: 1}
    for index, group in enumerate(masses):
        if guard and index % 32 == 0:
            guard()
        require(group and sum(group.values()) == 1 and all(p > 0 for p in group.values()), "block mass")
        if len(group) == 1:
            shift += next(iter(group))
            continue
        base = lcm(*(p.denominator for p in group.values()))
        freq = {j: p.numerator*(base//p.denominator) for j, p in group.items()}
        product = defaultdict(int)
        for left, repeats in totals.items():
            for right, count in freq.items():
                product[left+right] += repeats*count
        totals = product
        den *= base
    require(sum(totals.values()) == den, "combined ticket mass")
    return {j+shift: F(v, den) for j, v in sorted(totals.items())}


def ticket_quantile(mass, q):
    require(0 <= q <= 1, "probability")
    total = F(0)
    for j, p in sorted(mass.items()):
        total += p
        if total >= q:
            return j
    raise ArithmeticError("ticket quantile")


def attribution(hits):
    """Descriptive average of both routes through the two-by-two table."""
    a, b, c, d = map(F, hits)
    allocation = ((c-a)+(d-b))/2
    ordering = ((b-a)+(d-c))/2
    require(allocation+ordering == d-a and ordering-allocation == b-c, "decomposition")
    return dict(allocation=str(allocation), ordering=str(ordering),
                difference=str(b-c), interaction=str(d-b-c+a), total=str(d-a))


def mass_summary(mass, observed):
    require(observed in mass and sum(mass.values()) == 1, "observed difference outside support")
    mean = sum(k*p for k, p in mass.items())
    variance = sum((k-mean)**2*p for k, p in mass.items())
    positive = sum((p for x, p in mass.items() if x > 0), F(0))
    same = mass.get(0, F(0))
    sign = {"positive": positive, "zero": same, "negative": 1-positive-same}
    # Use hex for the full commitment so even long exact products do not
    # rely on a decimal conversion limit. Public signs have the same units.
    rows = [[x, format(p.numerator, "x"), format(p.denominator, "x")] for x, p in sorted(mass.items())]
    return dict(observed=observed, support=[min(mass), max(mass)], distinct=len(mass),
                mean=str(mean), variance=str(variance), sd=round(sqrt(float(variance)), 9),
                central95=[ticket_quantile(mass, F(i, 40)) for i in (1, 39)],
                sign={k: round(float(v), 12) for k, v in sign.items()},
                sign_hex={k: [format(v.numerator, "x"), format(v.denominator, "x")] for k, v in sign.items()},
                distribution=digest(rows))


def report(blocks, weights, rate=5, guard=None):
    require(blocks, "empty ticket sample")
    observed, groups_seen, variable = Counter(), Counter(), Counter()
    expected, mixed = defaultdict(F), F(0)
    pmfs, sensitive, directional = [], 0, 0
    for b in blocks:
        if guard:
            guard()
        specs = selections(b, weights, rate)
        for key, draw in specs.items():
            observed[key] += len(b.found(key, rate))
            groups_seen[key] += len(draw.ties)
            variable[key] += sum(g.variable(b.targets) for g in draw.ties)
            expected[key] += draw.expected(b.targets)
        mixed += reallocated_mean(b, specs[CONTROL], rate)
        if rate == 5:
            pmf = shared_difference(specs[PRIMARY], specs[CONTROL], b.targets)
            actual = len(b.found(PRIMARY))-len(b.found(CONTROL))
            require(actual in pmf, "block ticket support")
            pmfs.append(pmf)
            sensitive += len(pmf) > 1
            directional += min(pmf) < 0 < max(pmf)
    seats = sum(b.seats(rate) for b in blocks)
    rules = {key: dict(observed=observed[key], expected=str(expected[key]),
                       per_100=rate100(expected[key], seats), groups=groups_seen[key],
                       variable_groups=variable[key]) for key in RULES}
    lottery = [expected[k] if k != "history_p" else mixed for k in FOUR]
    result = dict(rules=rules, history_p_with_moving_counts=str(mixed),
                  shared_contrasts={k: str(v) for k, v in contrasts(lottery).items()},
                  paths_observed=attribution([observed[k] for k in FOUR]),
                  paths_expected=attribution(lottery))
    if rate == 5:
        summary = mass_summary(combine(pmfs, guard), observed[PRIMARY]-observed[CONTROL])
        require(summary["mean"] == str(expected[PRIMARY]-expected[CONTROL]), "mean of net distribution")
        result["shared_primary"] = dict(**summary, variable_blocks=sensitive,
                                        blocks_with_both_signs=directional)
    return result
