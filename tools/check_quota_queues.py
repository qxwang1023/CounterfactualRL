"""Portable, standard-library reconstruction of seats, queues and paid receipts.

The three entry points are sequential. In particular --through seats never
loads a queue or computes p, and --through queues never loads an R result.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction as F
from functools import lru_cache
import json
from pathlib import Path
import sys

if __package__:
    from . import check_quota_registration as reg
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_registration as reg

STAGES = ("seats", "queues", "paid")
TIMES = (1500, 3000, 4500)
SCALE = 1 << 53
DEN = tuple(600**h for h in (16, 20, 25))
RATES = (2, 5, 10)
WEIGHTED = ("history_flag", "updated_flag", "smooth_flag", "weighted_flag")
REFILLS = ("history", "quota", "updated", "smooth")


def check(ok, reason):
    if not ok:
        raise ValueError("quota replay: " + reason)


def same(a, b, reason):
    check(reg.encode(a) == reg.encode(b), reason)


def is_digest(x):
    return type(x) is str and len(x) == 64 and all(c in "0123456789abcdef" for c in x)


def coefficients():
    """Derive both sets of weights from the signed historical counts."""
    old, current = reg.load("screen-development"), reg.load("quota-development")
    for data in (old, current):
        check(data["sha256"] == reg.sha(data["body"]), "historical digest")
    panels = old["body"]["comparison"]["counts"]
    past = [[sum(pair) for pair in zip(a, b, strict=True)]
            for a, b in zip(panels["021"], panels["022"], strict=True)]
    check(past == panels["combined"], "old cohorts")
    fit = current["body"]["model"]
    updated = fit["counts"]
    w = tuple(F(t+1, p+16) for _, p, t in updated)
    total = sum(c*f for c, f in zip(fit["pairs"], w, strict=True))
    slope = F(3*sum(fit["signed"]), 2)/(total+16)
    check(0 < slope < 1 and str(slope) == fit["slope"] and list(map(str, w)) == fit["base"],
          "priority coefficients")
    return {"history_flag": tuple(F(t, e) for e, _, t in past),
            "updated_flag": tuple(F(t, e) for e, _, t in updated),
            "smooth_flag": w,
            "weighted_flag": tuple(F(t+1, p+16) for _, p, t in past),
            "slope": slope}


def sparse(rows, field):
    check(type(rows) is list and len(rows) <= 72, "sparse " + field)
    out = {}
    last = -1
    for row in rows:
        check(type(row) is list and len(row) == 2, "dimension " + field)
        i, value = row
        check(type(i) is int and last < i < 72 and value, "position " + field)
        out[i] = value
        last = i
    return out


def restore(features):
    """Validate the M-only projection in physical order, before the blind shuffle."""
    check(set(features) == {"gaps", "choices"} and set(features["gaps"]) == {"128"}, "window")
    gaps = sparse(features["gaps"]["128"], "M numerator")
    choices = sparse(features["choices"], "M menus")
    rows = []
    for i in range(72):
        m, t = divmod(i % 9, 3)
        menus, gap = choices.get(i, []), gaps.get(i, 0)
        check(type(gap) is int and abs(gap) <= DEN[m] and type(menus) is list, "projection")
        last = 0
        for values in menus:
            check(type(values) is list and len(values) == 5 and all(type(k) is int for k in values),
                  "menu fields")
            h, width, a, b, chosen = values
            check(last < h <= 128 and 2 <= width <= 4 and 0 <= chosen < width and a != b
                  and 0 < a < (1 << width) and 0 < b < (1 << width), "invalid menu")
            last = h
        rows.append(dict(map=m, step=TIMES[t], gap=gap, choices=menus))
    return rows


def lower(pred):
    """First grid index at which an increasing predicate becomes true."""
    lo, hi = 0, SCALE
    while lo < hi:
        mid = (lo+hi)//2
        if pred(mid/SCALE):
            hi = mid
        else:
            lo = mid+1
    return lo


@lru_cache(maxsize=8)
def cuts(size):
    return tuple(lower(lambda u: int(u*size) >= i) for i in range(size+1))


@lru_cache(maxsize=16)
def actions(mask):
    return tuple(i for i in range(4) if mask & (1 << i))


def pick(options, draw):
    return options[int((draw/SCALE)*len(options))]


def supports(menus):
    """Inspect the two extreme compatible greedy draws. No probability arithmetic."""
    for _, _, a, b, actual in menus:
        left, right = actions(a), actions(b)
        if actual in left:
            pos = left.index(actual)
            start, end = cuts(len(left))[pos:pos+2]
            if pick(right, start) != actual or pick(right, end-1) != actual:
                return True
    return False


@lru_cache(maxsize=512)
def exploratory_draws(step):
    epsilon = max(0.04, 0.28/(1+(step-1)/2000))
    return lower(lambda u: u >= epsilon)


@lru_cache(maxsize=2048)
def widths(size, a, b, actual):
    """Partition the entire draw grid by the union of all action boundaries."""
    left, right = actions(a), actions(b)
    all_moves = tuple(range(size))
    edges = sorted(set(cuts(size) + cuts(len(left)) + cuts(len(right))))
    explore = greedy = same_action = 0
    for lo, hi in zip(edges, edges[1:]):
        if pick(all_moves, lo) == actual:
            explore += hi-lo
        if pick(left, lo) == actual:
            greedy += hi-lo
            if pick(right, lo) == actual:
                same_action += hi-lo
    return explore, greedy, same_action


def probability(step, menus):
    """Accumulate integer path counts before one final rational division."""
    common = factual = 1
    for h, size, a, b, actual in menus:
        explore, greedy, paired = widths(size, a, b, actual)
        e = exploratory_draws(step+h)
        common *= e*explore + (SCALE-e)*paired
        factual *= e*explore + (SCALE-e)*greedy
    check(0 < common <= factual, "conditional path count")
    return F(factual-common, factual)


def compact(f):
    if f.denominator == 1:
        return int(f)
    return format(f.numerator, "x") + "/" + format(f.denominator, "x")


def scene(row):
    return 3*row["map"] + TIMES.index(row["step"])


def codes(rows):
    return [2*scene(r) + int(supports(r["choices"])) if abs(r["gap"])*100 < DEN[r["map"]] else -1
            for r in rows]


@lru_cache(maxsize=512)
def marginal(base, slope, m, already):
    return base*(F(1) + slope*(m - 1 - 2*already)/(m+1))


def incremental(labels, scene_tickets, weights):
    """Fill the next seat of the best nonempty scene, one seat at a time."""
    waiting = [[] for _ in range(9)]
    fallback = []
    for i, label in enumerate(labels):
        if label >= 0:
            (waiting[label//2] if label % 2 else fallback).append(i)
    order, used = [], [0]*9
    while True:
        winner, best = None, F(-1)
        for s in scene_tickets:
            if used[s] < len(waiting[s]):
                score = marginal(weights["smooth_flag"][s], weights["slope"], len(waiting[s]), used[s])
                if score > best:
                    winner, best = s, score
        if winner is None:
            break
        order.append(waiting[winner][used[winner]])
        used[winner] += 1
    return order + fallback


def allocation(labels, scene_tickets, weights):
    pool = [i for i, v in enumerate(labels) if v != -1]
    budgets = {str(rate): len(pool)*rate//100 for rate in RATES}
    orders = {"quota_flag": incremental(labels, scene_tickets, weights)}
    for name in WEIGHTED:
        # Preserve ties across scenes, in particular the original pooled zero tier.
        table = weights[name]
        orders[name] = sorted(pool, key=lambda i: (table[labels[i]//2] if labels[i] % 2 else 0),
                              reverse=True)
    quotas = {}
    for method, order in orders.items():
        quotas[method] = {}
        for tag, k in budgets.items():
            freq = Counter(labels[i] for i in order[:k])
            quotas[method][tag] = [freq[j] for j in range(18)]
    return dict(codes=labels, seats=budgets, orders=orders, quotas=quotas)


def fill(roster, labels, key):
    """Collect each cell's seat indices, and sort that cell independently."""
    locations = defaultdict(list)
    for index, slot in enumerate(roster):
        locations[labels[slot]].append(index)
    out = [None]*len(roster)
    for indices in locations.values():
        members = sorted((roster[i] for i in indices), key=key)
        for i, slot in zip(indices, members, strict=True):
            out[i] = slot
    return out


def decisions(rows, seats, within, uniform, weights):
    labels = seats["codes"]
    pool = [j for j, v in enumerate(labels) if v >= 0]
    p = {j: probability(rows[j]["step"], rows[j]["choices"]) for j in pool}
    check(all(bool(p[j]) == bool(labels[j] % 2) for j in pool), "support identity")
    order = seats["orders"].copy()
    scene_ids = [v//2 for v in labels]
    for stem in REFILLS:
        order[stem+"_p"] = fill(order[stem+"_flag"], labels, lambda j: (-p[j], j))
    order["history_scene_p"] = fill(order["history_flag"], scene_ids, lambda j: (-p[j], j))
    old = weights["weighted_flag"]
    order["weighted"] = sorted(pool, key=lambda j: (-old[scene_ids[j]]*p[j], j))
    prices = {j: rank for rank, j in enumerate(within)}
    order["within"] = fill(order["quota_flag"], scene_ids, prices.get)
    order["random"] = [j for j in uniform if labels[j] >= 0]
    selected = {name: {rate: seq[:k] for rate, k in seats["seats"].items()} for name, seq in order.items()}
    check(len(order) == 13 and all(sorted(q) == pool for q in order.values()), "decision coverage")
    return dict(probability=[[j, compact(p[j])] for j in pool if p[j]], orders=order, selected=selected), p


def science(phase, n, seeds, experiment, gate, parents, result):
    job = dict(phase=phase, number=n, seeds=seeds, part=0, period=0)
    binding = dict(schema="low-budget-unit/1", task=job, registration=experiment,
                   parents=parents, gate=gate)
    return reg.sha([binding, result])


def check_seats(item, n, seeds, experiment, weights):
    physical = restore(item["inputs"])
    blind = reg.permutations(n, "blind")
    scenes = reg.permutations(n, "scene")
    rows = [physical[i] for i in blind]
    data = allocation(codes(rows), scenes, weights)
    packet = dict(stage="assign", rows=rows, scenes=scenes)
    ids = item["receipts"]
    check(set(ids) == {"visible", "prefix", "assign"} and all(is_digest(v) for v in ids.values()),
          "assignment sources")
    reference = science("assign", n, seeds, experiment, None, {"visible": ids["visible"]},
                        dict(packet=reg.sha(packet), allocation=data))
    check(ids["assign"] == reference, "assignment digest")
    expected = dict(number=n, inputs=item["inputs"], receipts=ids,
                    budgets=data["seats"], quotas=data["quotas"])
    same(expected, item, "individual seat counts")
    return rows, blind, data


def check_queues(item, n, seeds, experiment, gate, ids, seats, weights):
    rows, blind, data = seats
    within, uniform = (reg.permutations(n, name) for name in ("within", "random"))
    result, p = decisions(rows, data, within, uniform, weights)
    packet = dict(stage="rank", rows=rows, allocation=data, within=within, random=uniform)
    key = science("rank", n, seeds, experiment, gate, {k: ids[k] for k in ("visible", "assign")},
                  dict(packet=reg.sha(packet), decision=result))
    lists = {rate: {name: [blind[i] for i in seq[:k]] for name, seq in result["orders"].items()}
             for rate, k in data["seats"].items()}
    check(is_digest(item["marginals"]), "M commitment")
    same(item, dict(number=n, source=key, decision=reg.sha(result), members=lists, marginals=item["marginals"]),
         "queue digest or selected sets")
    return result, p


def check_paid(item, n, seeds, experiment, gate, decisions_entry, inputs):
    orders = decisions_entry["members"]["5"]
    union = sorted(set().union(*orders.values()))
    observed = item["observations"]
    check(type(observed) is list and all(type(v) is list and len(v) == 7 for v in observed),
          "paid shape")
    same([v[0] for v in observed], union, "paid positions")
    check(reg.sha([row[:2] for row in observed]) == decisions_entry["marginals"],
          "M was changed after the decision")
    receipts, drops = {}, {}
    gaps = dict(inputs["gaps"]["128"])
    menus = dict(inputs["choices"])
    for i, mm, rr, first, extra, resets, table in observed:
        den = DEN[i % 9//3]
        gap = gaps.get(i, 0)
        check(all(type(x) is int for x in (mm, rr, extra, resets)) and
              min(mm, mm-gap, rr) >= 0 and max(mm, mm-gap, rr) <= den and abs(gap)*100 < den
              and (first is None or (type(first) is int and 1 <= first <= 128))
              and 0 <= resets <= 128 and extra >= 0 and is_digest(table), "paid result")
        if first is None:
            check(rr == mm-gap and extra == 0, "no paid action diverged")
        else:
            check(any(v[0] == first and supports([v]) for v in menus.get(i, [])),
                  "observed split outside M support")
        receipts[i] = [i, rr, first, extra, resets, table]
        drops[i] = mm-rr
    raw = {name: [receipts[i] for i in seq] for name, seq in orders.items()}
    ref = science("audit", n, seeds, experiment, gate, {"rank": decisions_entry["source"]}, raw)
    same(item, dict(number=n, source=ref, purchases=sum(len(v) for v in raw.values()),
                    observations=observed), "ordered audit receipts")
    return drops


def validate_headers(docs, through, registration, experiment, count, offset):
    previous = None
    for stage in STAGES[:STAGES.index(through)+1]:
        doc = docs[stage]
        blocks = doc["body"]["blocks"]
        check(isinstance(blocks, list) and len(blocks) == count and
              [v["number"] for v in blocks] == list(range(offset, offset+count)), "coverage " + stage)
        body = dict(schema="quota-"+stage+"/1", registration=registration, experiment=experiment,
                    previous=previous, blocks=blocks)
        same(doc, dict(body=body, sha256=reg.sha(body)), stage + " chain")
        previous = doc["sha256"]


def replay(docs, through, registration, experiment, training, offset=0, consume=None, guard=None):
    """Read stages in order. Derived exact p is exposed to consumers only after seats."""
    check(through in STAGES and training and len(training) % 8 == 0, "whole blocks")
    count = len(training)//8
    validate_headers(docs, through, registration, experiment, count, offset)
    w = coefficients()
    totals = Counter()
    for b in range(count):
        if guard is not None:
            guard()
        n = b + offset
        seeds = list(training[8*b:8*b+8])
        entry = docs["seats"]["body"]["blocks"][b]
        parsed = check_seats(entry, n, seeds, experiment, w)
        totals["blocks"] += 1
        totals["eligible"] += sum(k >= 0 for k in parsed[2]["codes"])
        totals["seats"] += entry["budgets"]["5"]
        if through == "seats":
            continue
        order = docs["queues"]["body"]["blocks"][b]
        result, p = check_queues(order, n, seeds, experiment, docs["seats"]["sha256"],
                                 entry["receipts"], parsed, w)
        totals["orders"] += len(result["orders"])
        if through == "queues":
            continue
        pay = docs["paid"]["body"]["blocks"][b]
        observed = check_paid(pay, n, seeds, experiment, docs["queues"]["sha256"], order, entry["inputs"])
        totals["paid"] += pay["purchases"]
        totals["distinct"] += len(observed)
        if consume is not None:
            consume(n, parsed, result, p, observed)
    if through == "paid":
        check(totals["paid"] == 13*totals["seats"], "unequal paid review totals")
    return dict(totals)


def read_doc(directory, stage):
    check(stage in STAGES, "unknown checkpoint")
    path = Path(directory).absolute() / ("quota-"+stage+".json")
    check(path.is_file() and path.resolve() == path, "missing or redirected " + stage)
    raw = path.read_bytes()
    val = json.loads(raw, object_pairs_hook=reg.unique)
    check(reg.encode(val)+b"\n" == raw, "noncanonical " + stage)
    return val


def verify(through="paid", *, directory=None, consume=None):
    locked = reg.load("quota-lock")
    registration = reg.check(locked)
    ready = reg.load("quota-ready")
    check(ready["body"]["registration"] == registration and ready["sha256"] == reg.sha(ready["body"])
          and ready["body"]["schema"] == "quota-ready/1", "implementation version")
    experiment = ready["sha256"]
    root = directory if directory is not None else reg.ROOT/"config"
    docs = {stage: read_doc(root, stage) for stage in STAGES[:STAGES.index(through)+1]}
    return replay(docs, through, registration, experiment, locked["design"]["chosen"]["training"],
                  consume=consume)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--through", choices=STAGES, default="paid")
    cli.add_argument("--directory", type=Path, help="directory of independently produced checkpoint files")
    args = cli.parse_args()
    print(json.dumps(verify(**vars(args)), sort_keys=True))
