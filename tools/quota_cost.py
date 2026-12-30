"""In-memory deployment timings for fixed, preselected blocks.

Each implementation starts from the same observed M tapes. Time only the
5% decision required by one rule. Reprice each candidate R separately after
the census, outside the paid selections. Every answer must match the seal.
"""
from __future__ import annotations

from collections import Counter
from time import perf_counter, perf_counter_ns, process_time_ns

from lab.storage import digest
from tools import quota_rank as rank
from tools import screen_rank as old
from tools.quota_blind import lottery
from tools.screen_capture import identities
from tools.screen_menus import windows
from tools.screen_online import audit_one
from tools.screen_visible import mask
from tools.write_reference import require, trajectory

RULES = ("history_flag", "history_p", "quota_flag", "quota_p",
         "updated_flag", "smooth_flag", "weighted", "quota_lazy")
CYCLE = (0, 1, 7, 2, 6, 3, 5, 4)
FULL = ("history_p", "quota_p", "weighted")


def cycle(index):
    """Eight orders balance each period and each directed neighbor once."""
    return [RULES[(i+index) % len(RULES)] for i in CYCLE]


def replay(before, tape, *, collect, skip=False, score=True):
    """A full MM/RM horizon, optionally short-circuiting only menu checks."""
    g = before.graph
    mm, rm = before.copy(), before.copy()
    mm.update(tape.answer)
    rm.update(tape.source)
    state = tape.resume
    flag = False
    lookups = 0
    changes = []
    for h, frame in enumerate(tape.frames, 1):
        a, b = frame.real, frame.model
        if not skip:
            lookups += 1
            left, right = mm.best(state), rm.best(state)
            if left != right:
                legal = g.options[state]
                item = [h, len(legal), mask(legal, left), mask(legal, right), legal.index(a.action)]
                if collect:
                    changes.append(item)
                elif old.possible((item,)):
                    flag, skip = True, True
        mm.update(a)
        mm.update(b)
        rm.update(a)
        rm.update(b)
        state = g.reset[a.dst]
    if collect:
        flag = old.possible(changes)
    return (g.success(mm), g.success(rm)) if score else None, flag, changes, lookups


def contested(order, codes, k):
    """Only partial, positive cells can change the set under exact ranking."""
    capacities = Counter(codes)
    drawn = Counter(codes[i] for i in order[:k])
    return {s for s, n in drawn.items() if s % 2 and n < capacities[s]}


def timed(group, scene_order, rule):
    """Do not charge another rule's order, receipts, hashing or output checks."""
    require(rule in RULES and len(group) == rank.SIZE, "timing method")
    cpu = process_time_ns()
    wall = perf_counter_ns()
    outputs, codes, comparisons = [], [], 0
    for before, tape, s in group:
        # If the coefficient is zero, the cheap global score is already zero.
        skip = rule in rank.FLAG_WEIGHT and rank.FLAG_WEIGHT[rule][s] == 0
        points, flag, changes, looked = replay(before, tape, collect=rule in FULL, skip=skip)
        comparisons += looked
        outputs.append((points, changes))
        mm, rm = points
        codes.append(2*s + int(flag) if 100*abs(mm-rm) < before.graph.denom else -1)
    ready = perf_counter_ns()
    pool = [i for i, label in enumerate(codes) if label >= 0]
    k = len(pool)//20
    if rule == "weighted":
        order = pool
    elif rule in ("quota_flag", "quota_p", "quota_lazy"):
        order = rank.quota_order(codes, scene_order)
    else:
        base = rank.REFINED.get(rule, rule)
        order = rank.flag_order(codes, rank.FLAG_WEIGHT[base])
    assigned = perf_counter_ns()
    p = {}
    extra = 0
    if rule == "weighted":
        for i in pool:
            p[i] = old.split(group[i][1].step, outputs[i][1])
    elif rule in ("quota_p", "history_p", "quota_lazy"):
        active = contested(order, codes, k)
        for i in pool:
            if codes[i] not in active:
                continue
            before, tape, s = group[i]
            if rule == "quota_lazy":
                _, _, changes, looked = replay(before, tape, collect=True, score=False)
                comparisons += looked
                extra += 1
            else:
                changes = outputs[i][1]
            p[i] = old.split(tape.step, changes)
    counted = perf_counter_ns()
    if rule == "weighted":
        order = sorted(pool, key=lambda i: -(p[i]*old.WEIGHTS[codes[i]//2]))
    elif p:
        # Noncontested cells need no comparison. Preserve the ticket there.
        preference = sorted(pool, key=lambda i: -p.get(i, 0))
        order = rank.refill(order, preference, codes)
    seats = order[:k]
    done = perf_counter_ns()
    cpu = process_time_ns()-cpu
    costs = dict(wall_ns=done-wall, process_ns=cpu, replay_ns=ready-wall,
                 assign_ns=assigned-ready, exact_ns=counted-assigned, finish_ns=done-counted)
    work = dict(menu_pairs=comparisons, precise=len(p), second_passes=extra)
    return seats, outputs, work, costs


def screen(number, seeds, factual, decisions, order, guard):
    require(sorted(order) == sorted(RULES), "benchmark order")
    before = perf_counter()
    rows, expected = windows(seeds, guard)
    restore = perf_counter()-before
    perm = lottery(number, "blind")
    packets = [(*rows[i], i % 9) for i in perm]
    scene_order = lottery(number, "scene")
    clocks, counts = {}, {}
    for rule in order:
        guard()
        seats, outputs, work, times = timed(packets, scene_order, rule)
        key = "quota_p" if rule == "quota_lazy" else rule
        actual = decisions["selected"][key]["5"]
        require(sorted(seats) == sorted(actual), "timed implementation changed selection: " + rule)
        if key not in ("history_p", "quota_p"):
            require(seats == actual, "timed ordered shortlist: " + rule)
        for i, slot in enumerate(perm):
            item = factual["rows"][slot]
            (mm, rm), changes = outputs[i]
            require(mm == expected[slot] and [mm, rm] == item["points"][0], "changed replay")
            if rule in FULL:
                require(changes == item["choices"], "timed menu list")
        counts[rule] = work
        clocks[rule] = times
    return dict(order=order, checks=counts, decisions=digest(decisions)), dict(
        recreate_inputs=restore, measured=clocks)


def price(seeds, grid, guard):
    """Observer-only cost calibration. Never add these to the primary seats."""
    restore = 0.
    actual = []
    elapsed = []
    for base, seed, name, graph in identities(seeds):
        guard()
        positions = []
        for j, t in enumerate(old.CLOCKS):
            mm, _, rm, _ = grid["rows"][base+j]["values"]
            if abs(mm-rm)*100 < graph.denom:
                positions.append((base+j, t))
        if not positions:
            continue
        start = perf_counter()
        before, records, _ = trajectory(graph, seed, old.CLOCKS, guard)
        restore += perf_counter()-start
        for i, t in positions:
            row, cost = audit_one(graph, name, seed, t, before[t], records, guard)
            cell = grid["rows"][i]
            require(row == [cell["values"][3], cell["first"], cell["extra"],
                            cell["resets"], cell["q"]], "diagnostic R price branch")
            actual.append([i, *row])
            elapsed.append(round(1e9 * sum(cost[k] for k in ("restore", "continuation", "frozen"))))
        del before, records
    return dict(positions=[i[0] for i in actual], census=digest(actual)), dict(
        recreate_facts=restore, branch_ns={str(i): v for (i, *_), v in zip(actual, elapsed, strict=True)})
