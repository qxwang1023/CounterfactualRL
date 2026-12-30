"""Synthetic 024 examples. No learner or training RNG is invoked."""
from __future__ import annotations

from fractions import Fraction as F

from lab import quota_prices, quota_stats as stats
from lab.storage import digest
from tools import quota_batch as unit
from tools import quota_blind as blind
from tools import quota_cost
from tools import quota_rank as rank
from tools import quota_seal as seal
from tools.screen_capture import projected
from tools.screen_rank import DENOMINATORS


def synthetic_schedule(count=1):
    return seal.Schedule(digest("synthetic sample"), digest("synthetic receipts"),
                         tuple(range(8*count)), (), (), 10031)


def capture(size=72, variant=0):
    rows = []
    for i in range(72):
        d = DENOMINATORS[(i % 9)//3]
        mm = d//2
        # Exercise strict membership at zero, just below 1 pp and exactly 1 pp.
        gap = (0 if i % 4 else d//100-1) if i < size else d//100
        menus = ([], [[1, 2, 1, 2, 0]], [[128, 2, 1, 2, 1]],
                 [[12, 3, 7, 3, 1], [80, 4, 2, 5, 1]])
        choice = menus[(variant+i) % len(menus)]
        rows.append(dict(points=[[mm, mm-gap]], choices=choice, resets=i % 8,
                         proof=digest(["projection", i])))
    return dict(horizons=[128], rows=rows, anchors=[digest(["map", i]) for i in range(24)])


def outputs(phase, n, raw, size):
    if phase == "visible":
        return capture(size, n % 4)
    visible = raw["visible"][0]
    if phase == "prefix":
        facts = [[blind.TICKS[i % 3], row["points"][0], row["choices"], row["resets"]]
                 for i, row in enumerate(visible["rows"])]
        return dict(positions=72, projection=digest(facts))
    rows = projected(visible, 128)
    if phase == "assign":
        packet = blind.offer_packet(n, rows)
        return dict(packet=digest(packet), allocation=rank.assign(packet))
    if phase == "rank":
        packet = blind.precision_packet(n, rows, raw["assign"][0]["allocation"])
        return dict(packet=digest(packet), decision=rank.rank(packet))
    if phase != "audit":
        raise ValueError("no synthetic census")
    result = {}
    for key, order in blind.selected(n, raw["rank"][0]["decision"]).items():
        result[key] = []
        for slot in order:
            den = DENOMINATORS[(slot % 9)//3]
            mm, rm = visible["rows"][slot]["points"][0]
            split = (n+slot) % 4 == 1
            rr = mm-den//20 if split else rm
            result[key].append([slot, rr, 1 if split else None, 0, slot % 8, digest(["R", slot])])
    return result


def fixture(sizes=(72,)):
    schedule = synthetic_schedule(len(sizes))
    data = {n: {} for n in schedule.numbers}
    docs, previous = {}, None
    for stage in seal.STAGES:
        entries = []
        for n, size in zip(schedule.numbers, sizes, strict=True):
            raw = data[n]
            for phase in unit.GATES[stage]:
                bound = unit.binding(schedule.task(phase, n), schedule.experiment,
                                     {p: raw[p][1] for p in unit.PARENTS[phase]}, previous)
                out = outputs(phase, n, raw, size)
                unit.validate(schedule.task(phase, n), out,
                              {p: raw[p][0] for p in unit.PARENTS[phase]}, lambda: None)
                raw[phase] = out, digest([bound, out])
            entries.append(seal.from_raw(n, stage, raw))
        doc = seal.document(schedule, stage, previous, entries)
        docs[stage] = doc
        previous = doc["sha256"]
    return schedule, docs, data


def example_block(number=0):
    """Two flags in A, two in B, 36 fillers. The second per scene is a target."""
    gaps = [0 if i < 40 else stats.denominator(i)//100 for i in range(72)]
    values = gaps.copy()
    values[9], values[13] = stats.denominator(9)//20, -stats.denominator(13)//20
    p = [F(0)]*72
    p[0] = p[4] = F(1, 10)
    p[9] = p[13] = F(9, 10)
    tail = [i for i in range(40) if not p[i]]
    orders = {key: [0, 9, 4, 13, *tail] for key in stats.RULES}
    for key in ("history_p", "history_scene_p", "updated_p", "smooth_p"):
        orders[key] = [9, 0, 13, 4, *tail]
    for key in ("quota_flag", "within"):
        orders[key] = [0, 4, 9, 13, *tail]
    for key in ("quota_p", "weighted"):
        orders[key] = [9, 13, 0, 4, *tail]
    orders["random"] = list(range(40))
    return stats.Block(number, gaps, values, p, range(72), range(9), orders)


def empty_block(number, size=0):
    gaps = [0 if i < size else stats.denominator(i)//100 for i in range(72)]
    orders = {key: tuple(range(size)) for key in stats.RULES}
    return stats.Block(number, gaps, gaps, [F(0)]*72, range(72), range(9), orders)


def fake_row(block, period=0, original=False):
    measured = []
    for method in quota_prices.TIMED:
        k = quota_prices.selected_work(block, method)
        again = k if method == "quota_lazy" else 0
        measured.append([20, 17, 10, 5, 2, 3, 72*128+again*128, k, again])
    return dict(number=block.number, visible=[140, 10, 40, 20, 210, 7, 3, 6, 7, 9],
                shared=[40, 7, 12, 1, 2, 3, 6, 35, 100, 50, 160, 44],
                allocation=[1]*5, original=[32]*8 if original else [],
                branch=[[5, 12, 4, 90] if block.seats() else [0]*4 for _ in quota_prices.RULES],
                diagnostic=dict(order=quota_cost.cycle(period), measured=measured, setup=[200, 100],
                                prices=[10 if i in block.pool else 0 for i in range(72)]))
