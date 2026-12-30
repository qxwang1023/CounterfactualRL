"""024 ceilings, scene accounting, rounding, influence and deterministic cases."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F

from lab.quota_stats import CONTROL, PRIMARY, RULES, denominator, rate100, require

NAMES = ("short", "medium", "long")
STEPS = (1500, 3000, 4500)


def intersection_size(a, b):
    return sum(min(count, b.get(label, 0)) for label, count in a.items())


def capacity(block, rule, rate):
    selected = block.selected(rule, rate)
    scene = Counter(i % 9 for i in selected)
    cells = Counter(block.codes[i] for i in selected)
    demand = Counter(i % 9 for i in block.targets)
    target_cells = Counter(block.codes[i] for i in block.targets)
    successes = Counter(i % 9 for i in selected if i in block.targets)
    block_limit = min(len(selected), len(block.targets))
    scene_limit = intersection_size(scene, demand)
    cell_limit = intersection_size(cells, target_cells)
    hits = sum(successes.values())
    require(len(block.targets) >= block_limit >= scene_limit >= cell_limit >= hits,
            "invalid nested capacities")
    return dict(seats=len(selected), targets=len(block.targets), block=block_limit,
                scene=scene_limit, cell=cell_limit, hits=hits,
                shortage=len(block.targets)-block_limit, allocation=block_limit-scene_limit,
                flag=scene_limit-cell_limit, ordering=cell_limit-hits)


def resolution(blocks, rate=5):
    """Change only the feasible constraints, from total seats down to identities."""
    ceilings = {}
    for rule in RULES:
        overall = Counter()
        for block in blocks:
            overall.update(capacity(block, rule, rate))
        require(overall["targets"] == sum(overall[k] for k in
                ("shortage", "allocation", "flag", "ordering", "hits")), "loss partition")
        ceilings[rule] = dict(overall)
    for key in ("block", "scene", "cell"):
        for stem in ("history", "quota", "smooth", "updated"):
            require(ceilings[stem+"_flag"][key] == ceilings[stem+"_p"][key],
                    "changed refinement ceiling")
    old, new = ceilings[CONTROL], ceilings[PRIMARY]
    changes = dict(scene=new["scene"]-old["scene"], flag=old["flag"]-new["flag"],
                   ordering=old["ordering"]-new["ordering"], total=new["hits"]-old["hits"])
    require(sum(changes[k] for k in ("scene", "flag", "ordering")) == changes["total"],
            "capacity reconciliation")
    transfers = Counter()
    for block in blocks:
        before = block.selected(CONTROL, rate)
        after = block.selected(PRIMARY, rate)
        moved = []
        for labels in (lambda i: i % 9, lambda i: block.codes[i], lambda i: i):
            shared = intersection_size(Counter(map(labels, before)), Counter(map(labels, after)))
            moved.append(len(after)-shared)
        require(moved[0] <= moved[1] <= moved[2], "seat transfer count")
        transfers[tuple(moved)] += 1
    return dict(rules=ceilings, primary_gain=changes,
                transfers=[dict(scene=s, cell=c, slot=i, blocks=n) for (s, c, i), n in sorted(transfers.items())])


def subset(blocks, include, rate=5, rules=RULES):
    """Count a stratum without making any new nominations or changing ranks."""
    facts, selected = Counter(), {key: Counter() for key in rules}
    for b in blocks:
        keep = {i for i in b.pool if include(b, i)}
        goals = keep & b.targets
        old = b.found(CONTROL, rate) & keep
        new = b.found(PRIMARY, rate) & keep
        facts.update(pool=len(keep), flags=sum(b.codes[i] % 2 for i in keep),
                     targets=len(goals), target_blocks=int(bool(goals)), gained=len(new-old),
                     lost=len(old-new), common=len(new & old), missed=len(goals-old-new))
        for name in rules:
            chosen = keep.intersection(b.selected(name, rate))
            positive = sum(b.codes[i] % 2 for i in chosen)
            hit = len(chosen & goals)
            selected[name].update(seats=len(chosen), flagged_seats=positive, hits=hit)
    total = sum(b.seats(rate) for b in blocks)
    require(facts["targets"] == sum(facts[k] for k in ("gained", "lost", "common", "missed")),
            "subset transitions")
    methods = {key: dict(**v, recall_pct=rate100(v["hits"], facts["targets"]),
                         per_100_own=rate100(v["hits"], v["seats"])) for key, v in selected.items()}
    net = facts["gained"]-facts["lost"]
    return dict(**facts, net=net, contribution_per_100=rate100(net, total), rules=methods)


def scenes(blocks):
    table = []
    for s in range(9):
        data = subset(blocks, lambda b, i: i % 9 == s)
        for name, values in data["rules"].items():
            # A scene has one target-bearing cell. Count each ceiling per
            # block before summing, never matching spare seats to other blocks.
            limit = cell_limit = empty = 0
            for b in blocks:
                slots = [i for i in b.selected(name) if i % 9 == s]
                goal = sum(i % 9 == s for i in b.targets)
                limit += min(goal, len(slots))
                cell_limit += min(goal, sum(b.codes[i] % 2 for i in slots))
                empty += int(bool(goal) and not slots)
            require(limit >= cell_limit >= values["hits"], "scene accounting")
            values.update(scene_limit=limit, cell_limit=cell_limit, target_blocks_without_seats=empty)
        table.append(dict(scene=s, map=NAMES[s//3], step=STEPS[s % 3], **data))
    return table


def robustness(blocks):
    """Leave a map out of the accounting only. Its spent seats stay spent."""
    selections = {
        "zero_gap": lambda b, i: b.gap[i] == 0,
        "nonzero_gap": lambda b, i: b.gap[i] != 0,
        "no_support": lambda b, i: b.codes[i] % 2 == 0,
        "supported": lambda b, i: b.codes[i] % 2 == 1,
    }
    slices = {k: subset(blocks, pred) for k, pred in selections.items()}
    require(not slices["no_support"]["targets"], "target without possible split")
    inside, outside = {}, {}
    for m, name in enumerate(NAMES):
        inside[name] = subset(blocks, lambda b, i: i % 9//3 == m)
        outside[name] = subset(blocks, lambda b, i: i % 9//3 != m)
    boundary = dict(pool_equal_excluded=sum(sum(100*abs(v) == denominator(i)
                    for i, v in enumerate(b.gap)) for b in blocks),
                    target_equal_included=sum(sum(20*abs(b.online[i]) == denominator(i)
                    for i in b.targets) for b in blocks))
    return dict(slices=slices, maps=inside, without_map=outside, thresholds=boundary)


def leave_one(blocks):
    """Recalculate point estimates only. Preserve all remaining block budgets."""
    counts = [(len(b.found(PRIMARY))-len(b.found(CONTROL)), b.seats()) for b in blocks]
    net, seats = sum(x for x, _ in counts), sum(k for _, k in counts)
    estimates = []
    for b, (change, spent) in zip(blocks, counts, strict=True):
        if seats > spent:
            value = F(100*(net-change), seats-spent)
            estimates.append((value, b.number, net-change, seats-spent))
    result = dict(valid=len(estimates), undefined=len(blocks)-len(estimates),
                  positive=sum(v[0] > 0 for v in estimates),
                  negative=sum(v[0] < 0 for v in estimates), zero=sum(v[0] == 0 for v in estimates))
    if not estimates:
        return dict(result, minimum=None, maximum=None, most_influential=None)
    pooled = F(100*net, seats)

    def pack(row):
        x, n, hits, rest = row
        return dict(omitted=n, net=hits, seats=rest, exact=str(x), per_100=rate100(hits, rest),
                    change=str(x-pooled))

    return dict(result, minimum=pack(min(estimates)), maximum=pack(max(estimates, key=lambda v: v[0])),
                most_influential=pack(max(estimates, key=lambda v: abs(v[0]-pooled))))


def rounding(blocks, rate=5):
    """Hypothetical fractional credit for one more position on the sealed order."""
    total, spent, fractions = 0, 0, Counter()
    hits, next_hit, credit = Counter(), Counter(), Counter()
    for b in blocks:
        k, remainder = divmod(len(b.pool)*rate, 100)
        require(k == b.seats(rate), "floor budget changed")
        total += len(b.pool)
        spent += k
        fractions[remainder] += 1
        for name in RULES:
            hits[name] += len(b.found(name, rate))
            if remainder:
                i = b.orders[name][k]
                next_hit[name] += i in b.targets
                credit[name] += remainder*int(i in b.targets)
    nominal = F(total*rate, 100)
    require(sum(F(v*n, 100) for v, n in fractions.items()) == nominal-spent,
            "fractional capacity")
    rules = {}
    for key in RULES:
        new = hits[key]+F(credit[key], 100)
        rules[key] = dict(integer_hits=hits[key], next_would_hit=next_hit[key],
                          marginal_hits=str(F(credit[key], 100)), fractional_hits=str(new),
                          fractional_per_100=rate100(new, nominal))
    net = F(rules[PRIMARY]["fractional_hits"])-F(rules[CONTROL]["fractional_hits"])
    return dict(nominal=str(nominal), spent=spent, unused=str(nominal-spent),
                unused_pct=rate100(nominal-spent, nominal), fractional_net=str(net),
                fractional_per_100=rate100(net, nominal),
                remainders={str(i): n for i, n in sorted(fractions.items())}, rules=rules)


def profile(b, i):
    d = denominator(i)
    p = b.probability[i]
    return dict(slot=i, scene=i % 9, cell=b.codes[i], anonymous_rank=b.blind.index(i)+1,
                eligible=i in b.pool, target=i in b.targets,
                p_hex=[format(p.numerator, "x"), format(p.denominator, "x")],
                p=round(float(p), 12), gap=b.gap[i], online=b.online[i],
                gap_pp=rate100(b.gap[i], d), online_pp=rate100(b.online[i], d))


def describe(b, rule, i):
    queue = b.orders[rule]
    chosen = b.selected(rule)
    scene = i % 9
    local = [j for j in queue if j % 9 == scene]
    target_scene = [j for j in local if j in b.targets]
    target_cell = [j for j in target_scene if b.codes[j] == b.codes[i]]
    scene_picks = [j for j in chosen if j % 9 == scene]
    cell_picks = [j for j in scene_picks if b.codes[j] == b.codes[i]]
    scene_hits = [j for j in scene_picks if j in b.targets]
    cell_hits = [j for j in cell_picks if j in b.targets]
    false_in = [j for j in cell_picks if j not in b.targets]
    false_out = [j for j in chosen if j % 9 != scene and j not in b.targets]
    missed = i in b.targets and i not in chosen
    quota = missed and len(target_scene) > len(scene_picks) == len(scene_hits)
    ordering = missed and b.codes[i] % 2 == 1 and len(cell_picks) >= len(target_cell)
    require(not (quota and ordering) and (not ordering or bool(false_in)), "miss types")
    local_index = local.index(i)
    witness = (false_in or false_out or list(chosen) or [None])[-1]
    return dict(rule=rule, number=b.number, slot=i, scene=scene, map=NAMES[scene//3],
                step=STEPS[scene % 3], missed=missed, quota=quota, ordering=ordering,
                candidate=profile(b, i), absolute=str(F(abs(b.online[i]), denominator(i))),
                rank=queue.index(i)+1, scene_rank=local_index+1, seats=len(chosen),
                scene_seats=len(scene_picks), scene_targets=len(target_scene), scene_hits=len(scene_hits),
                cell_seats=len(cell_picks), cell_targets=len(target_cell), cell_hits=len(cell_hits),
                scene_extra_needed=max(0, local_index+1-len(scene_picks)),
                next_in_scene=local[len(scene_picks)] if len(scene_picks) < len(local) else None,
                wasted_elsewhere=len(false_out), selected=list(chosen), selected_scene=scene_picks,
                witness=None if witness is None else profile(b, witness))


def examples(blocks):
    """The largest true absolute miss in each specified class, with stable ties."""
    cases = dict(quota=None, ordering=None, largest_primary=None, largest_control=None)

    def keep(key, candidate):
        old = cases[key]
        if old is None or F(candidate["absolute"]) > F(old["absolute"]):
            cases[key] = candidate

    for b in sorted(blocks, key=lambda x: x.number):
        for i in sorted(b.targets):
            for name, key in ((PRIMARY, "largest_primary"), (CONTROL, "largest_control")):
                if i in b.selected(name):
                    continue
                case = describe(b, name, i)
                keep(key, case)
                if name == PRIMARY:
                    for tag in ("quota", "ordering"):
                        if case[tag]:
                            keep(tag, case)
    return cases


def report(blocks, guard=None):
    require(blocks, "empty mechanism panel")
    bounds, integer = {}, {}
    for pct in (2, 5, 10):
        if guard:
            guard()
        bounds[str(pct)] = resolution(blocks, pct)
        integer[str(pct)] = rounding(blocks, pct)
    by_scene = scenes(blocks)
    for key, values in bounds["5"]["rules"].items():
        cells = [scene["rules"][key] for scene in by_scene]
        for tag, k in (("hits", "hits"), ("seats", "seats"), ("scene_limit", "scene"),
                       ("cell_limit", "cell")):
            require(sum(v[tag] for v in cells) == values[k], "scene ceilings do not add up")
    return dict(ceilings=bounds, scenes=by_scene, robustness=robustness(blocks),
                rounding=integer, leave_one_out=leave_one(blocks), cases=examples(blocks))
