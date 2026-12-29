"""Exact paired tie sensitivity for two score orders sharing a single blind shuffle."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from functools import cache
from math import comb, gcd, lcm
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read, write
from tools import screen_evidence, screen_read, screen_summary
from tools.screen_results import RESULTS
from tools.write_reference import require
from tools.write_runtime import batch

PLAN = "config/screen-tie-plan.json"
FILE = "config/screen-ties.json"


def overlap_counts(x, y, z, a, b):
    """Count X/Y/Z words by the numbers of shared slots taken by A and B.

    X belongs only to A, Y only to B, and Z belongs to both. Once one
    quota fills, finish the other by counting all compatible suffixes.
    """
    require(min(x, y, z, a, b) >= 0 and a <= x+z and b <= y+z, "invalid boundary quotas")

    def finish(skip, different, shared, seats):
        # The remaining labels of the completed rule can be anywhere.
        remaining = different+shared
        ways = comb(skip+remaining, skip)
        for count in range(max(0, seats-different), min(seats, shared)+1):
            yield count, ways*comb(seats, count)*comb(remaining-seats, shared-count)

    @cache
    def suffix(i, j, k):
        if i+k == a:
            return {(k, k+t): n for t, n in finish(x-i, y-j, z-k, b-j-k)}
        if j+k == b:
            return {(k+t, k): n for t, n in finish(y-j, x-i, z-k, a-i-k)}
        result = Counter()
        if i < x:
            result.update(suffix(i+1, j, k))
        if j < y:
            result.update(suffix(i, j+1, k))
        if k < z:
            result.update(suffix(i, j, k+1))
        return result

    counts = suffix(0, 0, 0)
    suffix.cache_clear()
    require(sum(counts.values()) == comb(x+y+z, x)*comb(y+z, z), "incomplete type words")
    return counts


def hits(n, t, k, sign):
    """Signed number of targets in a uniform sample of k positions."""
    require(0 <= k <= n and 0 <= t <= n and sign in (-1, 1), "invalid tie population")
    return {sign*i: Fraction(comb(t, i)*comb(n-t, k-i), comb(n, k))
            for i in range(max(0, k-(n-t)), min(t, k)+1)}


def combine(left, right):
    result = Counter()
    for i, x in left.items():
        for j, y in right.items():
            result[i+j] += x*y
    return result


def block_law(first, second, a, b, positive):
    """Paired hit gap for the two last tie groups, excluding all fixed hits."""
    x, y, z = first-second, second-first, first & second
    nx, ny, nz = len(x), len(y), len(z)
    tx, ty, tz = (len(s & positive) for s in (x, y, z))
    ways = overlap_counts(nx, ny, nz, a, b)
    total = sum(ways.values())
    result = Counter()
    for (i, j), count in ways.items():
        exclusive = combine(hits(nx, tx, a-i, 1), hits(ny, ty, b-j, -1))
        # The shorter common prefix cancels. The remaining segment has
        # length abs(i-j) in a uniform order of the intersection.
        shared = hits(nz, tz, abs(i-j), 1 if i >= j else -1)
        for delta, p in combine(exclusive, shared).items():
            result[delta] += Fraction(count, total)*p
    require(sum(result.values()) == 1, "unnormalized paired tie law")
    return result


def boundary(queue, rule, rate, targets):
    """Separate strictly higher ranks and deterministic contributions."""
    seats = queue.selected(rule, rate)
    actual = len(targets.intersection(seats))
    if not seats:
        return 0, set(), 0, 0
    values = queue.scores[rule]
    threshold = screen_read.ratio(values[seats[-1]])
    above = {i for i in queue.pool if screen_read.ratio(values[i]) > threshold}
    tied = {i for i in queue.pool if values[i] == values[seats[-1]]}
    require(above <= set(seats) <= above | tied, "incorrect boundary scores")
    k = len(seats)-len(above)
    if k == len(tied) or not (targets & tied) or tied <= targets:
        return actual, set(), 0, actual
    return len(above & targets), tied, k, actual


def integers(probs):
    factor = lcm(*(p.denominator for p in probs.values()))
    return {i: p.numerator*(factor//p.denominator) for i, p in probs.items()}


def describe(weights, actual, mean):
    require(actual in weights and min(weights.values()) > 0, "unattainable paired difference")
    total = sum(weights.values())
    require(Fraction(sum(i*w for i, w in weights.items()), total) == mean, "tie mean disagrees")
    ordered = sorted(weights)

    def quantile(q):
        cdf = 0
        for i in ordered:
            cdf += weights[i]
            if 40*cdf >= total*q:
                return i
        raise ArithmeticError("unattained tie quantile")

    outcomes = dict(win=Fraction(sum(n for i, n in weights.items() if i > 0), total),
                    tie=Fraction(weights.get(0, 0), total),
                    loss=Fraction(sum(n for i, n in weights.items() if i < 0), total))
    factor = gcd(*weights.values())
    stamp = digest([[i, format(weights[i]//factor, "x")] for i in ordered])
    summary = dict(actual=actual, exact_mean=str(mean), mean=float(mean),
                   support=[ordered[0], ordered[-1]], central_95=[quantile(1), quantile(39)],
                   probability={k: float(p) for k, p in outcomes.items()}, coefficients=stamp)
    return summary, outcomes


def paired(blocks, rate, rule, expectation, guard):
    weights = {0: 1}
    actual = variable = shared = 0
    for n, block in enumerate(blocks):
        if n % 16 == 0:
            guard()
        q, targets = block.queue, block.positive
        fixed_a, first, a, realized_a = boundary(q, "weighted", rate, targets)
        fixed_b, second, b, realized_b = boundary(q, rule, rate, targets)
        law = block_law(first, second, a, b, targets)
        shift = fixed_a-fixed_b
        local = {d+shift: c for d, c in integers(law).items()}
        require(realized_a-realized_b in local, "observed order impossible for a common shuffle")
        weights = combine(weights, local)
        actual += realized_a-realized_b
        variable += int(len(local) > 1)
        shared += int(bool(first & second))
    summary, probabilities = describe(weights, actual, expectation)
    summary.update(variable_blocks=variable, shared_variable_boundaries=shared)
    return summary, probabilities


def best_bounds(rows):
    """Bounds require no independence of the five comparisons within a block."""
    require(rows and all(min(r.values()) >= 0 and sum(r.values()) == 1 for r in rows),
            "invalid direction probabilities")
    win = [max(0, 1-sum(1-r["win"] for r in rows)), min(r["win"] for r in rows)]
    loss = [max(r["loss"] for r in rows), min(1, sum(r["loss"] for r in rows))]
    tie = [max(0, 1-win[1]-loss[1]), min(1-win[0]-loss[0], sum(r["tie"] for r in rows))]
    bounds = dict(win=win, tie=tie, loss=loss)
    require(all(0 <= lo <= hi <= 1 for lo, hi in bounds.values()), "inconsistent bounds")
    return {key: [float(v) for v in pair] for key, pair in bounds.items()}


def compute():
    with batch() as guard:
        plan = read(ROOT/PLAN)
        study = screen_read.load(guard)
        results = screen_evidence.packet(ROOT/RESULTS)
        body = results["body"]
        require(body["inputs"] == study.identification and plan["schema"] == "shared-boundary-permutation/1"
                and plan["queue_seal"] == body["inputs"]["seal"]
                and plan["registration"] == body["inputs"]["registration"]
                and plan["cheap"] == list(screen_summary.CHEAP) and plan["percent"] == [2, 5, 10],
                "different tie design or sample")
    by_rate = {}
    for rate in plan["percent"]:
        with batch() as guard:
            point = body["curve"][str(rate)]
            ties = screen_summary.tie_report(study.main, rate)["rules"]
            if rate == 10:
                require(ties == body["cutoff"]["rules"], "different cutoff estimates")
            comparisons, probabilities = {}, []
            for rule in plan["cheap"]:
                diff = Fraction(ties["weighted"]["exact"])-Fraction(ties[rule]["exact"])
                row, law = paired(study.main, rate, rule, diff, guard)
                require(row["actual"] == point["hits"]-Fraction(point["controls"][rule]["expected_or_observed"]),
                        "different primary or comparator hit count")
                comparisons[rule] = row
                probabilities.append(law)
            by_rate[str(rate)] = dict(audits=point["audits"], hits=point["hits"],
                                      paired=comparisons, best_bounds=best_bounds(probabilities))
    return screen_evidence.envelope(dict(schema="paired-tie-sensitivity/1", plan=digest(plan),
                                         results=results["sha256"], rates=by_rate))


def verify(*, export=False):
    rebuilt = compute()
    with batch():
        path = ROOT/FILE
        require(path.resolve() == path, "non-local tie summary")
        if export and not path.exists():
            write(path, rebuilt)
        require(screen_evidence.packet(path)["sha256"] == rebuilt["sha256"], "different paired tie law")
    return rebuilt


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--export", action="store_true", help="create the supplemental record once")
    print(canonical(verify(export=cli.parse_args().export)))
