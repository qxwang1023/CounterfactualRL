"""Standalone second implementation of the audit arithmetic. Standard library only.

With --blind this reads the registration and M-side queues, never online truth.
Without that flag it additionally checks every yield and the primary interval.
Run with 'python -I -S -B tools/check_screen_math.py' in a public checkout.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from itertools import groupby
import json
from math import comb, isclose, lcm
from pathlib import Path
from random import Random
from statistics import quantiles
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
Q = 2**53
DEN = [600**limit for limit in (16, 20, 25) for _ in range(3)]*8
CLOCK = [1500, 3000, 4500]*24
SCHEDULE = (0, 2, 5, 10, 15, 20, 25, 50, 100)
CHEAP = ["history", "possible", "absolute", "weighted_flag", "history_flag"]
# Development counts in the public protocol. Only these fixed constants are used.
TRAIN = [(557,139,22), (576,13,0), (576,1,0), (575,126,0), (564,113,7),
         (565,107,18), (576,114,0), (576,108,0), (575,96,0)]
WEIGHT = [Fraction(t+1, p+16) for _, p, t in TRAIN]
HIST = [Fraction(t, n) for n, _, t in TRAIN]


def ensure(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def poll():
    if (ROOT / "STOP_REQUESTED").exists():
        raise SystemExit("STOP_REQUESTED")


def check_time(start):
    poll()
    if monotonic() - start >= 150:
        raise RuntimeError("single-block time limit")


def identity(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode("utf-8")).hexdigest()


def read(name):
    poll()
    data = json.loads((ROOT / "config" / name).read_bytes())
    key, proof = ("design", "signature") if name == "screen-lock.json" else ("body", "sha256")
    ensure(set(data) == {key, proof} and identity(data[key]) == data[proof], f"wrong checksum for {name}")
    return data[key], data[proof]


@lru_cache(None)
def bin_for(menu, action):
    """Search the actual binary64 decision function for both ends of a rank cell."""
    if action not in menu:
        return 0, 0
    index = menu.index(action)
    def select(x):
        return int((x/Q)*len(menu))
    return tuple(bisect_left(range(Q), k, key=select) for k in (index, index+1))


@lru_cache(None)
def explored(t):
    epsilon = max(.04, .28/(1+(t-1)/2000))
    return bisect_left(range(Q), epsilon, key=lambda k: k/Q)


def probability(when, changes, reverse):
    """Accumulate the two integer counts. Reduce a single ratio only at the end."""
    surviving = compatible = 1
    for lag, width, left, right, action in changes:
        allowed = tuple(range(width))
        a = tuple(i for i in allowed if (left >> i) & 1)
        b = tuple(i for i in allowed if (right >> i) & 1)
        if reverse and a != b:
            b = tuple(reversed(b))
        x = explored(when+lag)
        first, last = bin_for(allowed, action)
        u, v = bin_for(a, action)
        s, t = bin_for(b, action)
        exploring = x*(last-first)
        common = max(0, min(v, t)-max(u, s))
        compatible *= exploring + (Q-x)*(v-u)
        surviving *= exploring + (Q-x)*common
    ensure(0 < surviving <= compatible, "invalid joint action count")
    return Fraction(compatible-surviving, compatible)


def lottery(n, tag):
    code = sha256(f"audit-lottery-023-v1|{n}|{tag}".encode()).hexdigest()
    values = list(range(72))
    Random(int(code, 16)).shuffle(values)
    return values


def expand(rows):
    result = {}
    for slot, x in rows:
        ensure(type(slot) is int and 0 <= slot < 72 and slot not in result and x, "sparse ordering")
        result[slot] = x
    ensure(sorted(result) == list(result), "unordered sparse field")
    return result


def encoded(x):
    return x.numerator if x.denominator == 1 else "%x/%x" % (x.numerator, x.denominator)


@dataclass(slots=True)
class ListAudit:
    eligible: list
    orders: dict
    support: dict
    difference: list
    commitment: str


def reconstruct(number, data, tag="128"):
    ensure(set(data) == {"gaps", "choices"}, "unknown blind column")
    h = 128 if tag == "reverse" else int(tag)
    raw = expand(data["gaps"][str(h)])
    menus = expand(data["choices"])
    margins = [raw.get(i, 0) for i in range(72)]
    visible = []
    for i, gap in enumerate(margins):
        ensure(type(gap) is int and abs(gap) <= DEN[i], "gap not on the probability grid")
        differences = [item for item in menus.get(i, []) if item[0] <= h]
        visible.append(dict(map=(i//3) % 3, step=CLOCK[i], gap=gap, choices=differences))
    blind = lottery(number, "blind")
    tickets = {k: lottery(number, k) for k in ("within", "within_possible", "random")}
    packet = dict(horizon=h, reverse=tag == "reverse", rows=[visible[i] for i in blind], lotteries=tickets)
    index = {i: k for k, i in enumerate(blind)}
    pool = [i for i in blind if abs(margins[i]) < Fraction(DEN[i], 100)]
    p = {i: probability(CLOCK[i], visible[i]["choices"], tag == "reverse") for i in pool}
    flag = {i: int(p[i] != 0) for i in pool}
    scores = {"split": p, "possible": flag, "random": dict.fromkeys(pool, 0),
              "absolute": {i: abs(Fraction(margins[i], DEN[i])) for i in pool},
              "weighted": {i: WEIGHT[i % 9]*p[i] for i in pool},
              "weighted_flag": {i: WEIGHT[i % 9]*flag[i] for i in pool},
              "history": {i: HIST[i % 9] for i in pool},
              "history_flag": {i: HIST[i % 9]*flag[i] for i in pool}}
    orders = {k: sorted(pool, key=lambda i: (-v[i], index[i])) for k, v in scores.items()}
    orders["random"] = [blind[i] for i in tickets["random"] if blind[i] in p]
    for label in ("within", "within_possible"):
        groups = {i: (i % 9, int(label == "within_possible")*flag[i]) for i in pool}
        strata = defaultdict(deque)
        for i in tickets[label]:
            if blind[i] in groups:
                strata[groups[blind[i]]].append(blind[i])
        order = [strata[groups[i]].popleft() for i in orders["weighted"]]
        orders[label] = order
        scores[label] = {i: len(pool)-k for k, i in enumerate(order)}
    tickets_by_rate = {str(k): len(pool)*k//100 for k in SCHEDULE}
    anonymous = {k: [index[i] for i in v] for k, v in orders.items()}
    ties = {}
    for k, seq in orders.items():
        ties[k], cursor = [], 0
        for _, entries in groupby(seq, scores[k].__getitem__):
            length = len(list(entries))
            if length > 1:
                ties[k].append([cursor, cursor+length])
            cursor += length
    choice = {k: {s: seq[:budget] for s, budget in tickets_by_rate.items()} for k, seq in anonymous.items()}
    lines = {k: [encoded(table[i]) for i in pool] for k, table in scores.items()}
    decision = dict(pool=[index[i] for i in pool], k=tickets_by_rate, scores=lines, orders=anonymous,
                    ties=ties, selected=choice)
    proof = identity(dict(packet=identity(packet), permutation=blind, lotteries=tickets, decision=decision))
    return ListAudit(pool, orders, flag, margins, proof)


def blind_phase(entries, secondary):
    """No code path from here opens the online file."""
    sealed = []
    for n, item in enumerate(entries):
        tick = monotonic()
        poll()
        diagnostic = n in secondary
        fields = {"receipts", "inputs", "queues", "selected"}
        ensure(set(item) == (fields | {"secondary"} if diagnostic else fields), "queue schema")
        tags = ["128", "reverse", "16", "64", "256", "512"] if diagnostic else ["128"]
        ensure(set(item["queues"]) == set(tags), "incomplete time profiles")
        jobs = {}
        for tag in tags:
            sample = item["inputs"] if tag == "128" else item["secondary"]
            q = reconstruct(n, sample, tag)
            ensure(q.commitment == item["queues"][tag], f"blind ranking failed in block {n}/{tag}")
            if tag == "128":
                k = len(q.eligible)//10
                ensure(item["selected"] == {j: v[:k] for j, v in q.orders.items()}, "selected roster")
            jobs[tag] = q
        check_time(tick)
        sealed.append(jobs)
    return sealed


def matched(pool, selected, positives, support=None):
    labels = {i: (i % 9, support[i] if support is not None else 0) for i in pool}
    seats = Counter(labels[i] for i in selected)
    sizes = Counter(labels.values())
    return sum((Fraction(seats[labels[i]], sizes[labels[i]]) for i in positives), Fraction())


@dataclass(frozen=True)
class Tally:
    number: int
    population: int
    targets: int
    cost: int
    discovered: int
    expected: Fraction
    control: dict


def count(number, q, sparse, percent):
    cases = expand(sparse)
    ensure(all(type(v) is int and abs(v) <= DEN[i] for i, v in cases.items()), "invalid online margin")
    positives = {i for i in q.eligible if abs(Fraction(cases.get(i, 0), DEN[i])) >= Fraction(1, 20)}
    n, t = len(q.eligible), len(positives)
    k = n*percent//100
    selected = q.orders["weighted"][:k]
    controls = {j: len(positives.intersection(v[:k])) for j, v in q.orders.items() if j != "weighted"}
    controls["same_stratum"] = matched(q.eligible, selected, positives)
    controls["same_support"] = matched(q.eligible, selected, positives, q.support)
    return Tally(number, n, t, k, len(positives.intersection(selected)), Fraction(t*k, n or 1), controls)


def equal(a, b):
    return (a is None and b is None) or (a is not None and b is not None and
                                         isclose(a, b, rel_tol=0., abs_tol=1e-11))


def check_points(observations, row):
    n = sum(b.population for b in observations)
    t = sum(b.targets for b in observations)
    k = sum(b.cost for b in observations)
    a = sum(b.discovered for b in observations)
    expected = sum((b.expected for b in observations), Fraction())
    values = {name: sum(b.control[name] for b in observations) for name in observations[0].control}
    best = max(values[c] for c in CHEAP)
    values.update(uniform=expected, best_cheap=best)
    ensure([row[x] for x in ("blocks","eligible","targets","audits","hits","missed")] ==
           [len(observations), n, t, k, a, t-a], "point totals")
    def rate(value, den):
        return float(100*Fraction(value, den)) if den else None
    ensure(equal(row["coverage_percent"], rate(a, t)) and equal(row["yield_per100"], rate(a, k))
           and equal(row["realized_budget_percent"], rate(k, n)), "point fractions")
    ensure(set(row["controls"]) == set(values), "comparisons")
    for method, hits in values.items():
        other = row["controls"][method]
        ensure(str(hits) == other["expected_or_observed"] and equal(other["hits"], float(hits))
               and equal(other["yield_per100"], rate(hits, k))
               and equal(other["additional_per100"], rate(a-hits, k)), "control " + method)
    ensure(row["best_cheap_rules"] == [x for x in CHEAP if values[x] == best], "cheap maximum")
    return dict(eligible=n, targets=t, audits=k, hits=a, expected=str(expected),
                gain=rate(a-expected, k), cheap_best=best)

def compare_interval(sample, count, published):
    if len(sample) > 1:
        levels = quantiles(sample, n=40, method="inclusive")
        lower, upper = levels[0], levels[-1]
    else:
        lower = upper = sample[0] if sample else None
    ensure(equal(lower, published["low"]) and equal(upper, published["high"]) and
           len(sample) == published["valid"] and count-len(sample) == published["undefined"],
           "paired resampling bounds")


def resample(rows, published, *, seed=29012027, iterations=20_000):
    """Count repeated profiles. Draw indices via bit rejection, independently of the main reducer."""
    ensure(published["seed"] == seed and published["draws"] == iterations, "resampling settings")
    size = len(rows)
    labels = sorted(rows[0].control)
    measures = ["uniform", *labels]
    cheap = [measures.index(k) for k in CHEAP]
    numerators = [[x.expected, *(x.control[k] for k in labels)] for x in rows]
    unit = lcm(*(v.denominator for group in numerators for v in group))
    profiles, number = {}, []
    for vals, row in zip(numerators, rows, strict=True):
        z = (row.targets, row.cost, row.discovered, *(int(v*unit) for v in vals))
        number.append(profiles.setdefault(z, len(profiles)))
    margin = {k: [] for k in [*measures, "best_cheap"]}
    yield_rate, base, coverage = [], [], []
    get = Random(seed).getrandbits
    bits = size.bit_length()
    columns = list(zip(*profiles))
    start = monotonic()
    for turn in range(iterations):
        if turn % 200 == 0:
            check_time(start)
            if turn % 2000 == 0:
                start = monotonic()
        w = [0]*len(profiles)
        for _ in range(size):
            k = get(bits)
            while k >= size:
                k = get(bits)
            w[number[k]] += 1
        t, k, a, *others = [sum(v*x for v, x in zip(column, w)) for column in columns]
        if t:
            coverage.append(100*a/t)
        if k:
            yield_rate.append(100*a/k)
            base.append(100*others[0]/(unit*k))
            others.append(max(others[j] for j in cheap))
            for key, value in zip(margin, others, strict=True):
                margin[key].append(100*(unit*a - value)/(unit*k))
    ensure(set(margin) == set(published["additional_per100"]), "wrong paired comparisons")
    for key, values in margin.items():
        compare_interval(values, iterations, published["additional_per100"][key])
    compare_interval(yield_rate, iterations, published["yield_per100"])
    compare_interval(base, iterations, published["uniform_per100"])
    compare_interval(coverage, iterations, published["coverage_percent"])
    return dict(draws=iterations, distinct_profiles=len(profiles), comparisons=len(margin))


def lottery_law(groups):
    """Exact convolution of independent finite-population draws at fixed labels and seats."""
    coefficients = [1]
    expectation = Fraction()
    for n, t, k in groups:
        ensure(0 <= k <= n and 0 <= t <= n, "invalid lottery population")
        if not k or not t:
            continue
        expectation += Fraction(k*t, n)
        weights = [comb(t, j)*comb(n-t, k-j) for j in range(min(t, k)+1)]
        ensure(sum(weights) == comb(n, k), "lottery normalization")
        out = [0]*(len(coefficients)+len(weights)-1)
        for j, value in enumerate(weights):
            for i, base in enumerate(coefficients):
                out[i+j] += base*value
        coefficients = out
    norm = sum(coefficients)
    mean = Fraction(sum(i*v for i, v in enumerate(coefficients)), norm)
    ensure(mean == expectation, "lottery expectation")
    variance = Fraction(sum(i*i*v for i, v in enumerate(coefficients)), norm) - mean*mean

    def threshold(numerator):
        cumulative = 0
        for index, v in enumerate(coefficients):
            cumulative += v
            if cumulative*40 >= norm*numerator:
                return index
        raise ArithmeticError("lottery quantile")

    return dict(expectation=str(mean), sd=float(variance)**.5, median=threshold(20),
                central_95=[threshold(1), threshold(39)],
                support=[next(i for i, v in enumerate(coefficients) if v), len(coefficients)-1])


def lotteries(blind, blocks, point):
    groups = {k: [] for k in ("uniform", "same_stratum", "same_support")}
    for job, row in zip(blind, blocks, strict=True):
        q = job["128"]
        d = expand(row["difference"])
        audited = set(q.orders["weighted"][:len(q.eligible)//10])
        for name, urns in groups.items():
            by_label = defaultdict(list)
            for i in q.eligible:
                key = (None if name == "uniform" else i % 9,
                       q.support[i] if name == "same_support" else None)
                by_label[key].append(i)
            for pool in by_label.values():
                urns.append((len(pool), sum(20*abs(d.get(i, 0)) >= DEN[i] for i in pool),
                             len(audited.intersection(pool))))
    result = {k: lottery_law(urns) for k, urns in groups.items()}
    for k, distribution in result.items():
        ensure(distribution["expectation"] == point["controls"][k]["expected_or_observed"],
               "conditional mean " + k)
    return result


def evaluate(queues, outcomes, result, *, intervals=True):
    main = []
    for percent in SCHEDULE:
        start = monotonic()
        rows = [count(n, job["128"], outcomes[n]["difference"], percent) for n, job in enumerate(queues)]
        actual = check_points(rows, result["curve"][str(percent)])
        if percent == 10:
            main = rows
            summary = actual
        check_time(start)
    ensure(result["curve"]["10"] == result["primary"], "swapped primary")
    for tag, item in result["diagnostics"].items():
        start = monotonic()
        rows = []
        for n, job in enumerate(queues):
            if "reverse" not in job:
                continue
            q = job["128" if tag in ("independent", "placebo") else tag]
            values = outcomes[n]["difference"] if tag == "128" else outcomes[n]["secondary"][tag]
            rows.append(count(n, q, values, 10))
        check_points(rows, item)
        check_time(start)
    laws = lotteries(queues, outcomes, result["primary"])
    verification = dict(primary=summary, conditional_lotteries=laws)
    if intervals:
        verification["paired"] = resample(main, result["intervals"])
        bounds = result["intervals"]["additional_per100"]["uniform"]
        if not summary["audits"]:
            verdict = "no_audits"
        elif not summary["targets"]:
            verdict = "no_targets"
        else:
            verdict = "higher" if bounds["low"] > 0 else "lower" if bounds["high"] < 0 else "inconclusive"
        ensure(verdict == result["decision"], "incorrect claim")
    return verification


def verify(*, blind_only=False):
    d, registration = read("screen-lock.json")
    body, seal = read("screen-queues.json")
    ensure(body["registration"] == registration and len(body["blocks"]) == 512
           and d["chosen"]["training"] == list(range(8420001, 8424097)), "cohort registration")
    secondary = set(d["chosen"]["secondary_blocks"])
    ensure(len(secondary) == 64, "secondary sample")
    ranked = blind_phase(body["blocks"], secondary)
    checks = dict(registration=registration, seal=seal, blocks=len(ranked),
                  methods=10, settings=sum(len(b) for b in ranked), rates=len(SCHEDULE))
    if blind_only:
        return checks
    truth, checksum = read("screen-outcomes.json")
    result, output = read("screen-results.json")
    ensure(truth["registration"] == registration and truth["seal"] == seal
           and result["inputs"]["outcomes"] == checksum and len(truth["blocks"]) == len(ranked),
           "mismatched online sample")
    ensure(set(result["curve"]) == {str(k) for k in SCHEDULE}
           and set(result["diagnostics"]) == {"16", "64", "128", "256", "512", "reverse",
                                             "independent", "placebo"}, "missing comparison")
    return dict(**checks, findings=output, **evaluate(ranked, truth["blocks"], result))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blind", action="store_true", help="do not open any online outcomes")
    print(json.dumps(verify(blind_only=cli.parse_args().blind), indent=2))
