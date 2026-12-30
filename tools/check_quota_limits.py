"""Independent cross-checks of integer budgets, miss ceilings and extremes."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import sys

if __package__:
    from . import check_quota_facts as f
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_facts as f

MAPS = ("short", "medium", "long")
STEPS = (1500, 3000, 4500)


def shared(first, second, labels):
    common = Counter(map(labels, first)) & Counter(map(labels, second))
    return sum(common.values())


def ceilings(items, rate):
    """Match individual targets to a multiset of slots at each resolution."""
    wanted = sum(len(b.goals) for b in items)
    k = sum(b.budget(rate) for b in items)
    full = sum(min(b.budget(rate), len(b.goals)) for b in items)
    by_rule = {}
    for name in f.RULES:
        scene = cell = observed = 0
        for b in items:
            seats = b.picks(name, rate)
            scene += shared(seats, b.goals, lambda i: i % 9)
            cell += shared(seats, b.goals, b.labels.__getitem__)
            observed += len(set(seats) & b.goals)
        by_rule[name] = dict(seats=k, targets=wanted, block=full, scene=scene, cell=cell,
                             hits=observed, shortage=wanted-full, allocation=full-scene,
                             flag=scene-cell, ordering=cell-observed)
    old, new = by_rule[f.OLD], by_rule[f.NEW]
    gains = dict(scene=old["allocation"]-new["allocation"], flag=old["flag"]-new["flag"],
                 ordering=old["ordering"]-new["ordering"], total=new["hits"]-old["hits"])
    reallocated = Counter()
    for b in items:
        x, y = [b.picks(method, rate) for method in (f.OLD, f.NEW)]
        a = len(x)-shared(x, y, lambda i: i % 9)
        c = len(y)-shared(x, y, b.labels.__getitem__)
        d = len(set(x)-set(y))
        reallocated[a, c, d] += 1
    moves = [dict(scene=s, cell=c, slot=j, blocks=count)
             for (s, c, j), count in sorted(reallocated.items())]
    return dict(rules=by_rule, primary_gain=gains, transfers=moves)


def fractions(items, rate):
    """Compute the interpolated rule value as weighted rank credits."""
    seats = sum(b.budget(rate) for b in items)
    capacity = [F(rate*len(b.pool), 100) for b in items]
    weights = [available-int(available) for available in capacity]
    nominal = sum(capacity)
    spare = sum(weights)
    f.check(nominal == seats+spare, "nominal budget identity")
    counts = Counter(str(int(100*r)) for r in weights)
    total = {}
    for name in f.RULES:
        hits = sum(len(b.goals.intersection(b.picks(name, rate))) for b in items)
        credits = [fraction for b, fraction in zip(items, weights, strict=True)
                   if fraction and b.orders[name][b.budget(rate)] in b.goals]
        value = hits+sum(credits)
        total[name] = dict(integer_hits=hits, next_would_hit=len(credits),
                           marginal_hits=str(sum(credits)), fractional_hits=str(value),
                           fractional_per_100=f.percent(value, nominal))
    net = F(total[f.NEW]["fractional_hits"])-F(total[f.OLD]["fractional_hits"])
    return dict(nominal=str(nominal), spent=seats, unused=str(spare), unused_pct=f.percent(spare, nominal),
                fractional_net=str(net), fractional_per_100=f.percent(net, nominal),
                remainders=dict(counts), rules=total)


class Index:
    """All entries use global physical position IDs for disjoint-set accounting."""
    def __init__(self, items):
        self.pool = {72*b.number+i for b in items for i in b.pool}
        self.targets = {72*b.number+i for b in items for i in b.goals}
        self.flags = {72*b.number+i for b in items for i in b.pool if b.p[i]}
        self.equal = {72*b.number+i for b in items for i in b.pool if b.gap[i] == 0}
        self.decisions = {name: {72*b.number+i for b in items for i in b.picks(name)} for name in f.RULES}
        self.total = len(self.decisions[f.OLD])

    def subset(self, ids, *, scene=False):
        pool = self.pool & ids
        target = self.targets & pool
        a = self.decisions[f.OLD] & target
        d = self.decisions[f.NEW] & target
        denominator = len(target)
        ready = Counter(i//72 for i in target)
        rules = {}
        for name, positions in self.decisions.items():
            chosen = positions & pool
            flags = chosen & self.flags
            hits = len(chosen & target)
            row = dict(seats=len(chosen), flagged_seats=len(flags), hits=hits,
                       recall_pct=f.percent(hits, denominator), per_100_own=f.percent(hits, len(chosen)))
            if scene:
                seats_by_block = Counter(i//72 for i in chosen)
                flags_by_block = Counter(i//72 for i in flags)
                row.update(scene_limit=sum((seats_by_block & ready).values()),
                           cell_limit=sum((flags_by_block & ready).values()),
                           target_blocks_without_seats=len(set(ready)-set(seats_by_block)))
            rules[name] = row
        return dict(pool=len(pool), flags=len(self.flags & pool), targets=denominator, target_blocks=len(ready),
                    gained=len(d-a), lost=len(a-d), common=len(a & d), missed=len(target-(a | d)),
                    net=len(d)-len(a), contribution_per_100=f.percent(len(d)-len(a), self.total), rules=rules)

    def scenes(self):
        return [dict(scene=j, map=MAPS[j//3], step=STEPS[j % 3],
                     **self.subset({i for i in self.pool if i % 9 == j}, scene=True)) for j in range(9)]

    def robustness(self, items):
        maps = {name: {i for i in self.pool if MAPS[i % 9//3] == name} for name in MAPS}
        exact = sum(F(abs(g), f.denominator(i)) == F(1, 100)
                    for b in items for i, g in enumerate(b.gap))
        target_edge = sum(F(abs(b.online[i]), f.denominator(i)) == F(1, 20) for b in items for i in b.goals)
        return dict(slices=dict(no_support=self.subset(self.pool-self.flags),
                                supported=self.subset(self.flags), zero_gap=self.subset(self.equal),
                                nonzero_gap=self.subset(self.pool-self.equal)),
                    maps={k: self.subset(v) for k, v in maps.items()},
                    without_map={k: self.subset(self.pool-v) for k, v in maps.items()},
                    thresholds=dict(pool_equal_excluded=exact, target_equal_included=target_edge))


def deletion(items):
    # Recalculate from prefix and suffix sums around the omitted block.
    series = [(len(b.goals.intersection(b.picks(f.NEW)))-len(b.goals.intersection(b.picks(f.OLD))),
               b.budget()) for b in items]
    net, seats = map(sum, zip(*series, strict=True))
    rate = F(net*100, seats) if seats else None
    before = [(0, 0)]
    after = [(0, 0)]
    for x, y in zip(series, reversed(series), strict=True):
        before.append((before[-1][0]+x[0], before[-1][1]+x[1]))
        after.append((after[-1][0]+y[0], after[-1][1]+y[1]))
    rows = []
    for j, b in enumerate(items):
        a, c = before[j], after[-j-2]
        gain, denominator = a[0]+c[0], a[1]+c[1]
        if denominator:
            value = F(100*gain, denominator)
            rows.append(dict(omitted=b.number, net=gain, seats=denominator, exact=str(value),
                             per_100=f.digits(value), change=str(value-rate)))
    return dict(valid=len(rows), undefined=len(items)-len(rows), positive=sum(x["net"] > 0 for x in rows),
                negative=sum(x["net"] < 0 for x in rows), zero=sum(x["net"] == 0 for x in rows),
                minimum=min(rows, default=None, key=lambda r: F(r["exact"])),
                maximum=max(rows, default=None, key=lambda r: F(r["exact"])),
                most_influential=max(rows, default=None, key=lambda r: abs(F(r["change"]))))


def profile(b, i):
    scale = f.denominator(i)
    x = b.p[i]
    return dict(slot=i, scene=i % 9, cell=b.labels[i], anonymous_rank=b.blind.index(i)+1,
                eligible=i in b.pool, target=i in b.goals, p_hex=[hex(v)[2:] for v in x.as_integer_ratio()],
                p=round(float(x), 12), gap=b.gap[i], online=b.online[i],
                gap_pp=f.percent(b.gap[i], scale), online_pp=f.percent(b.online[i], scale))


def case(b, rule, i):
    order = b.orders[rule]
    purchased = b.picks(rule)
    seen = set(purchased)
    s = i % 9
    same_scene = [j for j in order if j % 9 == s]
    group = set(same_scene)
    flags = {j for j in group if b.p[j]}
    local = list(filter(seen.__contains__, same_scene))
    goals = b.goals & group
    wasted = seen-b.goals
    misplaced = wasted-group
    witness = None
    for possibilities in (wasted & flags, misplaced, seen):
        if possibilities:
            witness = next(j for j in reversed(purchased) if j in possibilities)
            break
    rank = same_scene.index(i)+1
    is_quota = bool(goals-seen) and not wasted & group
    is_ordering = len(seen & flags) >= len(goals & flags)
    f.check(i not in seen and i in b.goals and i in flags and not (is_quota and is_ordering),
            "extreme case classification")
    return dict(rule=rule, number=b.number, slot=i, scene=s, map=MAPS[s//3], step=STEPS[s % 3],
                missed=True, quota=is_quota, ordering=is_ordering, candidate=profile(b, i),
                absolute=str(F(abs(b.online[i]), f.denominator(i))),
                rank=order.index(i)+1, scene_rank=rank, seats=len(seen), scene_seats=len(local),
                scene_targets=len(goals), scene_hits=len(goals & seen), cell_seats=len(flags & seen),
                cell_targets=len(goals & flags), cell_hits=len(goals & flags & seen),
                scene_extra_needed=rank-len(local),
                next_in_scene=next((j for j in same_scene if j not in seen), None),
                wasted_elsewhere=len(misplaced), selected=list(purchased), selected_scene=local,
                witness=profile(b, witness) if witness is not None else None)


def extreme(items):
    candidates = {"quota": [], "ordering": [], "largest_primary": [], "largest_control": []}
    for b in items:
        for key, rule in (("largest_control", f.OLD), ("largest_primary", f.NEW)):
            for i in b.goals.difference(b.picks(rule)):
                record = case(b, rule, i)
                candidates[key].append(record)
                if rule == f.NEW:
                    for reason in ("quota", "ordering"):
                        if record[reason]:
                            candidates[reason].append(record)

    def sort_key(x):
        return -F(x["absolute"]), x["number"], x["slot"]

    return {key: min(records, key=sort_key, default=None) for key, records in candidates.items()}


def verify(ds):
    guard = f.Watch("mechanisms")
    src = ds.report["mechanism"]
    for rate in (2, 5, 10):
        guard()
        f.same(src["ceilings"][str(rate)], ceilings(ds.items, rate), "capacity accounting")
        f.same(src["rounding"][str(rate)], fractions(ds.items, rate), "fractional accounting")
    guard()
    views = Index(ds.items)
    f.same(src["scenes"], views.scenes(), "by scene")
    f.same(src["robustness"], views.robustness(ds.items), "map and support subsets")
    f.same(src["leave_one_out"], deletion(ds.items), "block influence")
    f.same(src["cases"], extreme(ds.items), "deterministic extremes")
    guard()
    return f.key(src)
