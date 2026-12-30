"""Standalone check of 024 supplemental capacity, allocation and bootstrap tables.

Start from signed portable records. Rebuild the seat orders separately for
each map subset. --convolve uses direct integer addition for every draw,
which can take several minutes on a single CPU for 1,280 blocks.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__:
    from . import check_quota_facts as f, check_quota_intervals as stats
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_facts as f
    import check_quota_intervals as stats

q, check, same = f.queues, f.check, f.same


def recover_subset(item, mask, weights):
    """Use the independent seat-by-seat allocator, ignoring the combined orders."""
    slots = item.blind
    codes = [item.labels[i] if mask >> (i % 9//3) & 1 else -1 for i in slots]
    seats = q.allocation(codes, item.scenes, weights)
    orders = seats["orders"]
    positions = [i for i in range(72) if codes[i] >= 0]
    scores = [item.p[j] for j in slots]
    scenes = [v//2 for v in codes]
    for group in q.REFILLS:
        orders[group+"_p"] = q.fill(orders[group+"_flag"], codes, lambda j: (-scores[j], j))
    orders["history_scene_p"] = q.fill(orders[f.OLD], scenes, lambda j: (-scores[j], j))
    prices = weights["weighted_flag"]
    orders["weighted"] = sorted(positions, key=lambda j: (-prices[scenes[j]]*scores[j], j))
    random = f.reg.permutations(item.number, "random")
    within = f.reg.permutations(item.number, "within")
    orders["random"] = [j for j in random if codes[j] >= 0]
    orders["within"] = q.fill(orders["quota_flag"], scenes, within.index)
    return {name: tuple(slots[i] for i in order) for name, order in orders.items()}


def subsets(items, weights, guard, mask):
    active = [i for i in range(3) if mask >> i & 1]
    maps = [["short", "medium", "long"][i] for i in active]
    keys = []
    count = ksum = no_k = no_goal = 0
    hits = Counter(dict.fromkeys(f.RULES, 0))
    results = Counter(dict.fromkeys(("gained", "lost", "common", "both_missed",
                                     "wins", "draws", "losses"), 0))
    for item in items:
        guard()
        orders = recover_subset(item, mask, weights)
        pool = {i for i in item.pool if (i//3) % 3 in active}
        goals = item.goals & pool
        k = len(pool)*5//100
        count += len(pool)
        ksum += k
        no_k += k == 0
        no_goal += not goals
        taken = {}
        for method in f.RULES:
            all_slots = orders[method]
            check(len(all_slots) == len(pool) and set(all_slots) == pool, "subset membership")
            check(all_slots == tuple(i for i in item.orders[method] if i in pool),
                  "map restriction changed the allocation or order")
            taken[method] = set(all_slots[:k])
            hits[method] += sum(i in goals for i in taken[method])
        keys.append(f.key([item.number, orders]))
        change = 0
        for target in goals:
            old = int(target in taken[f.OLD])
            new = int(target in taken[f.NEW])
            results[("both_missed", "gained", "lost", "common")[2*old+new]] += 1
            change += new-old
        results["wins" if change > 0 else "losses" if change < 0 else "draws"] += 1
    total = sum(results[k] for k in ("gained", "lost", "common", "both_missed"))
    results["net"] = hits[f.NEW]-hits[f.OLD]
    return dict(mask=mask, maps=maps, blocks=len(items), eligible=count, seats=ksum, targets=total,
                zero_budget_blocks=no_k, zero_target_blocks=no_goal, unused_twentieths=count-20*ksum,
                hits=hits, net=stats.net(*(hits[k] for k in f.FOUR)), transitions=results,
                order_digest=f.key(keys))


def constraint(items, method, guard):
    """Match each purchase to a remaining goal with the same partition label."""
    total = Counter(dict.fromkeys(("block", "map", "time", "scene", "cell", "hits"), 0))
    for x in items:
        guard()
        ids = {"block": lambda _: None, "map": lambda i: i//3 % 3, "time": lambda i: i % 3,
               "scene": lambda i: i % 9, "cell": x.labels.__getitem__, "hits": lambda i: i}
        for name, group in ids.items():
            available = [group(i) for i in x.goals]
            for i in x.picks(method):
                g = group(i)
                if g in available:
                    total[name] += 1
                    available.remove(g)
    by_map = [total["block"]-total["map"], total["map"]-total["scene"]]
    by_time = [total["block"]-total["time"], total["time"]-total["scene"]]
    means = dict(map=str(F(by_map[0]+by_time[1], 2)), time=str(F(by_time[0]+by_map[1], 2)))
    return dict(ceilings=dict(total), map_first=by_map, time_first=by_time, mean_loss=means)


def convolve(deltas, guard):
    """One ordinary polynomial multiplication per draw, using no derivatives."""
    low, high = min(deltas), max(deltas)
    steps = Counter(x-low for x in deltas)
    previous = [1]
    for _ in deltas:
        guard()
        new = [0]*(len(previous)+high-low)
        for shift, how_many in steps.items():
            for j, value in enumerate(previous):
                new[j+shift] += how_many*value
        previous = new
    return {low*len(deltas)+i: value for i, value in enumerate(previous) if value}


def last_draw(deltas, guard):
    """Count deficits from the top, conditioning on the last of n exchangeable draws.

    Given deficit k the expected last deficit is k/n. This first gives
    the total number of length-n paths at k from known length-(n-1)
    counts at smaller deficits. Subtract paths with a positive last deficit
    to recover the length-(n-1) count at k.
    """
    n, high = len(deltas), max(deltas)
    counts = Counter(high-d for d in deltas)
    top = counts[0]
    rest = [(d, w) for d, w in counts.items() if d]
    previous = [top**(n-1)]
    answer = {high*n: top**n}
    for k in range(1, n*max(counts)+1):
        if k % 64 == 0:
            guard()
        subtotal = score = 0
        for d, w in rest:
            if d <= k:
                value = w*previous[k-d]
                subtotal += value
                score += d*value
        count, error = divmod(n*score, k)
        remain, remainder = divmod(count-subtotal, top)
        check(error == remainder == 0 and remain >= 0, "exchangeability identity")
        if count:
            answer[high*n-k] = count
        previous.append(remain)
    check(sum(previous) == n**(n-1), "one-short mass")
    return answer


def limits(counts, budget, qtail):
    """Use integer ranks and explicitly recover both adjacent order statistics."""
    size = sum(counts.values())
    values = sorted(counts)

    def one(rank):
        for t in values:
            if rank < counts[t]:
                return F(100*t, budget)
            rank -= counts[t]
        raise ValueError("percentile rank exceeds available counts")

    def endpoint(qvalue):
        rank, r = divmod(qvalue.numerator*(size-1), qvalue.denominator)
        low = one(rank)
        if not r:
            return low
        return (low*(qvalue.denominator-r)+one(rank+1)*r)/qvalue.denominator

    return [endpoint(qtail), endpoint(1-qtail)]


def distribution(deltas, k, baseline, guard, direct):
    n, z = len(k), k.count(0)
    a = (convolve if direct else last_draw)(deltas, guard)
    check(sum(a.values()) == n**n, "draw space")
    if z:
        a[0] -= z**n
        check(a[0] >= 0, "empty denominators")
        if not a[0]:
            del a[0]
    h = sha256()
    split = dict(negative=0, zero=0, positive=0)
    for v, count in sorted(a.items()):
        h.update(("%d %x\n" % (v, count)).encode("ascii"))
        split["positive" if v > 0 else "negative" if v < 0 else "zero"] += count
    with localcontext() as ctx:
        ctx.prec = 12
        signs = {name: str(Decimal(c)/sum(a.values())) if a else None for name, c in split.items()}
    bands = None
    if len(set(k)) == 1 and not z:
        bands = {}
        for label, alpha in (("ci95", F(1, 40)), ("ci99", F(1, 200))):
            if label == "ci99" and (not baseline or label not in baseline):
                continue
            endpoints = limits(a, sum(k), alpha)
            change = None
            if baseline is not None:
                change = [str(v-F(b)) for v, b in zip(endpoints, baseline[label]["exact"], strict=True)]
            bands[label] = dict(exact=list(map(str, endpoints)), minus_registered=change)
    return dict(net=sum(deltas), block_counts=sorted(Counter(deltas).items()),
                valid_support=[min(a), max(a)] if a else None, support_size=len(a),
                frequencies=h.hexdigest(), sign=signs, intervals=bands)


def verify(ds, document, *, direct=False, progress=None):
    check(document["sha256"] == f.key(document["body"]) and set(document) == {"body", "sha256"},
          "diagnostic signature")
    specification = f.reg.load("quota-robustness")
    check(specification["budget_percent"] == 5 and specification["map_subsets"]["masks"] == list(range(1, 8))
          and specification["registration"] == "1b460278e803fca074ff7b084eb58b644006722a75af3ba200366805223f7f36",
          "supplement identity")
    expected = dict(schema="quota-diagnostics/1", plan=f.key(specification),
                    results=ds.docs["results"]["sha256"])
    items = ds.items
    check(len(items) == len(ds.roster.numbers) > 0, "incomplete supplemental sample")
    for number, row in zip(ds.roster.numbers, items, strict=True):
        check(number == row.number, "supplemental block order")
    guard = f.Watch("cross-constraints")
    expected["ceilings"] = {name: constraint(items, name, guard)
                            for name in specification["ceilings"]["methods"]}
    weights = q.coefficients()
    tables = []
    for mask in range(1, 8):
        tables.append(subsets(items, weights, f.Watch("fresh allocation"), mask))
        if progress:
            progress(dict(phase="map subset", seen=mask, expected=7))
    expected["subsets"] = tables
    budgets = [i.budget() for i in items]
    counts = {}
    reference = ds.report["statistics"]["bootstrap"]["estimates"]
    contrasts = specification["exact_resampling"]
    for item in items:
        hits = {k: sum(i in item.goals for i in item.picks(k)) for k in f.RULES}
        differences = stats.net(*(hits[k] for k in f.FOUR))
        check(set(differences) == set(contrasts["original"]), "contrast inventory")
        differences.update({k: hits[l]-hits[r] for k, (l, r) in contrasts["descriptive_only"].items()})
        for name, v in differences.items():
            counts.setdefault(name, []).append(v)
    estimates = {}
    for index, (name, deltas) in enumerate(counts.items(), 1):
        guard = f.Watch("complete draw counts "+name)
        estimates[name] = distribution(deltas, budgets, reference.get(name), guard, direct)
        same(estimates[name], document["body"]["resampling"]["estimates"][name], "counts: "+name)
        guard()
        if progress:
            progress(dict(phase="convolution" if direct else "last draw", seen=index, expected=len(counts)))
    expected["resampling"] = dict(blocks=len(items), zero_budget=budgets.count(0),
             constant_positive_k=min(budgets) if min(budgets) == max(budgets) and min(budgets) else None,
             estimates=estimates)
    same(document["body"], expected, "capacity, resampling or subset decisions")
    return dict(verified=document["sha256"], effects=len(counts), subsets=len(tables),
                blocks=len(items), engine="convolution" if direct else "last draw")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--convolve", action="store_true", help="use repeated multiplication for every contrast")
    args = cli.parse_args()
    base = f.ROOT / "config"
    data = f.read(base, f.registered())
    out = verify(data, f.public(base, "diagnostics"), direct=args.convolve)
    check(not any(k == "lab" or k.startswith("lab.") for k in sys.modules), "unexpected producer import")
    print(json.dumps(out, sort_keys=True))
