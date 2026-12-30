"""024 block accounting and paired inference. Standard library, no learner."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction as F
from math import isfinite
from random import Random
from types import MappingProxyType
from typing import Mapping

from lab.storage import digest

DEN = tuple(600**n for n in (16, 20, 25))
POSITIONS = 72
RATES = (2, 5, 10)
RULES = ("history_flag", "quota_flag", "updated_flag", "smooth_flag", "weighted_flag",
         "history_p", "quota_p", "updated_p", "smooth_p", "history_scene_p", "weighted",
         "within", "random")
REFILLS = ("history", "quota", "updated", "smooth")
FOUR = ("history_flag", "history_p", "quota_flag", "quota_p")
CONTROL, PRIMARY = FOUR[0], FOUR[-1]
CONTRASTS = {
    "primary": (-1, 0, 0, 1),
    "allocation_at_lottery": (-1, 0, 1, 0),
    "ordering_at_old": (-1, 1, 0, 0),
    "allocation_at_p": (0, -1, 0, 1),
    "ordering_at_new": (0, 0, -1, 1),
    "interaction": (1, -1, -1, 1),
}
COMPARISONS = {
    "primary": (PRIMARY, CONTROL),
    "allocation_at_lottery": ("quota_flag", CONTROL),
    "ordering_at_old": ("history_p", CONTROL),
    "allocation_at_p": (PRIMARY, "history_p"),
    "ordering_at_new": (PRIMARY, "quota_flag"),
    "refreshed_history": ("updated_flag", CONTROL),
    "smoothing": ("smooth_flag", "updated_flag"),
    "slope_at_lottery": ("quota_flag", "smooth_flag"),
    "slope_at_p": (PRIMARY, "smooth_p"),
    "new_over_updated": (PRIMARY, "updated_flag"),
    "new_over_smooth": (PRIMARY, "smooth_flag"),
    "new_over_weighted": (PRIMARY, "weighted"),
    "historical_zero": ("history_scene_p", "history_p"),
}
SEED = 60502431
DRAWS = 20_000


def require(ok, msg):
    if not ok:
        raise ValueError("quota statistics: " + msg)


def denominator(i):
    return DEN[(i % 9)//3]


def permutation(values, population):
    return len(values) == len(population) and all(type(i) is int for i in values) and set(values) == population


@dataclass(frozen=True, slots=True)
class Block:
    """Physical slots throughout. Both estimands and masks are exact integers."""
    number: int
    gap: tuple[int, ...]
    online: tuple[int, ...]
    probability: tuple[F, ...]
    blind: tuple[int, ...]
    scenes: tuple[int, ...]
    orders: Mapping[str, tuple[int, ...]]
    pool: frozenset[int] = field(init=False)
    targets: frozenset[int] = field(init=False)
    codes: tuple[int, ...] = field(init=False)

    def __post_init__(self):
        require(type(self.number) is int and self.number >= 0, "block number")
        for key in ("gap", "online", "probability", "blind", "scenes"):
            object.__setattr__(self, key, tuple(getattr(self, key)))
        all_orders = {name: tuple(order) for name, order in self.orders.items()}
        object.__setattr__(self, "orders", MappingProxyType(all_orders))
        require(permutation(self.blind, set(range(72))) and permutation(self.scenes, set(range(9))),
                "tickets")
        for values in (self.gap, self.online):
            require(len(values) == POSITIONS and
                    all(type(v) is int and abs(v) <= denominator(i) for i, v in enumerate(values)),
                    "signed integer numerators")
        require(len(self.probability) == POSITIONS and
                all(isinstance(p, F) and 0 <= p < 1 for p in self.probability), "exact risk")
        pool = frozenset(i for i, gap in enumerate(self.gap) if 100*abs(gap) < denominator(i))
        targets = frozenset(i for i in pool if 20*abs(self.online[i]) >= denominator(i))
        require(not any(self.probability[i] for i in range(72) if i not in pool),
                "outside-pool scores must be omitted")
        require(all(self.probability[i] or self.online[i] == self.gap[i] for i in pool),
                "online change without split support")
        codes = tuple(2*(i % 9)+int(bool(self.probability[i])) if i in pool else -1 for i in range(72))
        require(set(all_orders) == set(RULES) and all(permutation(row, pool) for row in all_orders.values()),
                "complete orders for every rule")
        for stem in REFILLS:
            first, second = (all_orders[stem+suffix] for suffix in ("_flag", "_p"))
            require(all(codes[i] == codes[j] for i, j in zip(first, second, strict=True)),
                    "refinement changed a cell")
        for key, source in (("within", "quota_flag"), ("history_scene_p", CONTROL)):
            require(all(i % 9 == j % 9 for i, j in zip(all_orders[key], all_orders[source], strict=True)),
                    "scene control changed a quota")
        object.__setattr__(self, "pool", pool)
        object.__setattr__(self, "targets", targets)
        object.__setattr__(self, "codes", codes)

    def seats(self, rate=5):
        require(type(rate) is int and rate in RATES, "unregistered budget")
        return len(self.pool)*rate//100

    def selected(self, rule, rate=5):
        return self.orders[rule][:self.seats(rate)]

    def found(self, rule, rate=5):
        return self.targets.intersection(self.selected(rule, rate))


def coverage(blocks, count, *, offset=0):
    """Use a designated roster size, never the number of successfully read files."""
    require(type(count) is int and count > 0 and len(blocks) == count
            and all(isinstance(block, Block) and block.number == i+offset
                    for i, block in enumerate(blocks)), "missing, duplicate or reordered blocks")


def rate100(value, total):
    return round(float(F(100*value, total)), 9) if total else None


def summarize_cohort(blocks):
    multiplicity = Counter()
    for block in blocks:
        by_seed = Counter(i//9 for i in block.targets)
        multiplicity.update(by_seed.get(i, 0) for i in range(8))
    return dict(blocks=len(blocks), seeds=8*len(blocks), positions=POSITIONS*len(blocks),
                eligible=sum(len(b.pool) for b in blocks),
                flagged=sum(sum(map(bool, b.probability)) for b in blocks),
                targets=sum(len(b.targets) for b in blocks),
                target_seeds=8*len(blocks)-multiplicity.get(0, 0),
                targets_per_seed={str(k): multiplicity[k] for k in range(10)},
                zero_target_blocks=sum(not b.targets for b in blocks),
                zero_gap_targets=sum(sum(b.gap[i] == 0 for i in b.targets) for b in blocks))


def paired(blocks, rate, left, right):
    """Position transitions, including gains and losses that cancel within blocks."""
    wins = draws = losses = both = neither = gained = lost = swapped = touched = 0
    for b in blocks:
        a, c = (set(b.selected(method, rate)) for method in (left, right))
        require(len(a) == len(c) == b.seats(rate), "mismatched selected counts")
        swap = len(a-c)
        swapped += swap
        touched += int(swap > 0)
        ac, cc = a & b.targets, c & b.targets
        both += len(ac & cc)
        neither += len(b.targets - ac - cc)
        plus, minus = len(ac-cc), len(cc-ac)
        gained += plus
        lost += minus
        wins += plus > minus
        losses += plus < minus
        draws += plus == minus
    require(gained+lost+both+neither == sum(len(b.targets) for b in blocks)
            and wins+draws+losses == len(blocks), "paired conservation")
    return dict(left=left, right=right, gained=gained, lost=lost, common=both,
                both_missed=neither, net=gained-lost, swapped_each_way=swapped, changed_blocks=touched,
                wins=wins, draws=draws, losses=losses)


def panel(blocks, rate):
    k = sum(b.seats(rate) for b in blocks)
    population = sum(len(b.pool) for b in blocks)
    targets = sum(len(b.targets) for b in blocks)
    summary = {}
    for rule in RULES:
        hits = sum(len(b.found(rule, rate)) for b in blocks)
        require(0 <= hits <= min(k, targets), "endpoint totals")
        summary[rule] = dict(hits=hits, missed=targets-hits, per_100=rate100(hits, k),
                             recall_pct=rate100(hits, targets))
    pairs = {}
    for key, (left, right) in COMPARISONS.items():
        item = paired(blocks, rate, left, right)
        require(summary[left]["hits"] == item["gained"] + item["common"]
                and summary[right]["hits"] == item["lost"] + item["common"], "paired identity")
        pairs[key] = dict(**item, per_100=rate100(item["net"], k))
    return dict(nominal_pct=rate, seats=k, actual_pct=rate100(k, population),
                zero_budget_blocks=sum(b.seats(rate) == 0 for b in blocks),
                by_seats={str(j): n for j, n in sorted(Counter(b.seats(rate) for b in blocks).items())},
                rules=summary, comparisons=pairs)


def inference_rows(blocks):
    """Order: seats, targets and the four hits in the registered order."""
    return [(b.seats(), len(b.targets), *(len(b.found(name)) for name in FOUR)) for b in blocks]


def contrasts(hits):
    return {key: sum(w*h for w, h in zip(row, hits, strict=True)) for key, row in CONTRASTS.items()}


def sample_totals(rows, count, *, seed=SEED, guard=None):
    """Paired randrange draws. Pack nonnegative block columns without carry.

    Each column is at most 72 per sampled block. One field therefore holds
    every possible sum of B observations, including B copies of one block.
    Unpack each draw before computing any ratio. This avoids floating-point
    accumulation and does not assume that all blocks have the same budget.
    """
    b = len(rows)
    require(b > 0 and type(count) is int and count > 0 and type(seed) is int, "resampling scope")
    width = (POSITIONS*b).bit_length()
    mask = (1 << width)-1
    packed = []
    for row in rows:
        require(len(row) == 6 and all(type(x) is int and 0 <= x <= POSITIONS for x in row)
                and max(row[2:]) <= min(row[0], row[1]), "invalid block totals")
        packed.append(sum(value << (j*width) for j, value in enumerate(row)))
    draw = Random(seed).randrange
    for repeat in range(count):
        if guard is not None and repeat % 64 == 0:
            guard()
        result = sum(packed[draw(b)] for _ in range(b))
        yield tuple((result >> (j*width)) & mask for j in range(6))


def percentile(histogram, q):
    """Exact interpolated quantile of a rational-valued histogram, including ties."""
    size = sum(histogram.values())
    require(type(q) is F and 0 <= q <= 1 and all(type(n) is int and n > 0 for n in histogram.values()),
            "percentile arguments")
    if not size:
        return None
    cut = q*(size-1)
    lo = int(cut)
    hi = lo+int(cut != lo)
    done, left = 0, None
    for number, n in sorted(histogram.items()):
        done += n
        if left is None and done > lo:
            left = number
        if done > hi:
            return left+(cut-lo)*(number-left)
    raise ArithmeticError("percentile count")


def interval(histogram, level):
    require(level in (95, 99), "unsupported interval")
    q = F(100-level, 200)
    low, high = percentile(histogram, q), percentile(histogram, 1-q)
    if low is None:
        return dict(valid=0, exact=None, limits=None)
    require(0 < sum(histogram.values()) and low <= high and isfinite(float(low)) and isfinite(float(high)),
            "bad confidence limits")
    return dict(valid=sum(histogram.values()), exact=[str(low), str(high)],
                limits=[round(float(low), 9), round(float(high), 9)])


def support(ci, *, seats, targets):
    if not seats or not targets or not ci["valid"]:
        return "undefined"
    low, high = map(F, ci["exact"])
    if low > 0:
        return "positive"
    if high < 0:
        return "negative"
    return "inconclusive"


def bootstrap(rows, *, draws=DRAWS, seed=SEED, guard=None):
    original = tuple(map(sum, zip(*rows, strict=True)))
    require(len(original) == 6, "insufficient block data")
    seats, targets, *hits = original
    observed = contrasts(hits)
    require(observed["primary"] == observed["allocation_at_lottery"] + observed["ordering_at_new"]
            == observed["ordering_at_old"]+observed["allocation_at_p"]
            and observed["interaction"] == observed["ordering_at_new"]-observed["ordering_at_old"]
            == observed["allocation_at_p"]-observed["allocation_at_lottery"], "factorial identity")
    frequencies = Counter(sample_totals(rows, draws, seed=seed, guard=guard))
    histograms = {key: Counter() for key in CONTRASTS}
    no_seats = 0
    for totals, times in frequencies.items():
        k = totals[0]
        if k:
            for key, n in contrasts(totals[2:]).items():
                histograms[key][F(100*n, k)] += times
        else:
            no_seats += times
    result = {}
    for key, hist in histograms.items():
        ci = interval(hist, 95)
        require(ci["valid"] + no_seats == draws, "lost draws")
        item = dict(net=observed[key], exact=str(F(100*observed[key], seats)) if seats else None,
                    per_100=rate100(observed[key], seats), ci95=ci,
                    direction=support(ci, seats=seats, targets=targets))
        if key != "primary":
            item["ci99"] = interval(hist, 99)
            item["direction99"] = support(item["ci99"], seats=seats, targets=targets)
        result[key] = item
    return dict(draws=draws, seed=seed, zero_seat_draws=no_seats, rows=digest(rows), totals=list(original),
                resampling=digest(sorted(frequencies.items())), estimates=result)


def report(blocks, count, *, offset=0, guard=None):
    coverage(blocks, count, offset=offset)
    sample = summarize_cohort(blocks)
    tables = {str(r): panel(blocks, r) for r in RATES}
    uncertainty = bootstrap(inference_rows(blocks), guard=guard)
    primary = uncertainty["estimates"]["primary"]
    require(primary["net"] == tables["5"]["comparisons"]["primary"]["net"] and
            uncertainty["totals"][:2] == [tables["5"]["seats"], sample["targets"]],
            "primary analysis disagrees with observed counts")
    return dict(cohort=sample, panels=tables, bootstrap=uncertainty)
