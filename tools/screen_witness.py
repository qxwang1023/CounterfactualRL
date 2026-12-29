"""One compatible pair at a time, strictly after reveal, on the fixed case roster.

The original R history before a changed step can be used to enumerate its
action menu at that step. The alternative R history afterwards must be
simulated again. No part of this module is a screening input.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from fractions import Fraction

from lab.learn import Learning, Trainer
from lab.storage import digest, read
from lab.world import ROOT, boards, initial
from lab.write_fork import C1, future_streams, paired_tick, split
from lab.write_grid import prefix
from lab.write_replay import frame_data, check_bills
from tools.check_write_match import N, interval
from tools.screen_assign import Supplied, rectangles
from tools.screen_online import audit_one
from tools.screen_original import forward_integer
from tools.write_reference import Discrete, require, trajectory

H = 128
PER_PART = 16
PARTS = range(H//PER_PART)


@dataclass(frozen=True)
class Region:
    action: str
    count: int
    pair: tuple[int, int]


def choose(legal, best, epsilon, u, v, size):
    options = legal if u/size < epsilon else best
    return options[int((v/size)*len(options))]


def partition(left, right, observed, epsilon, *, size=N):
    """Restrict the two common ranks to the M action, then split by R action.

    Rows include actions with positive mass only. The representative ranks
    are lower corners, never continuous midpoints or rounded probabilities.
    The two arms can have different legal lists after an earlier split.
    """
    require(type(size) is int and 4 <= size <= N and size & (size-1) == 0, "power-of-two ranks")
    require(0 < epsilon <= 1, "exploration fraction")
    for legal, best in (left, right):
        require(1 <= len(legal) <= 4 and len(set(legal)) == len(legal)
                and len(best) == len(set(best)) and set() < set(best) <= set(legal), "action order")
    support = rectangles(*left, observed, epsilon, size=size)
    cut = support.explore
    weights, witness = Counter(), {}
    for kind, (u0, u1) in enumerate(((0, cut), (cut, size))):
        if u0 >= u1:
            continue
        low, high = interval(left[kind], observed, size)
        for action in right[kind]:
            a, b = interval(right[kind], action, size)
            lo, hi = max(low, a), min(high, b)
            if lo >= hi:
                continue
            for u, v in ((u0, lo), (u1-1, hi-1)):
                require(choose(*left, epsilon, u, v, size) == observed
                        and choose(*right, epsilon, u, v, size) == action, "incompatible corner")
            weights[action] += (u1-u0)*(hi-lo)
            witness.setdefault(action, (u0, lo))
    require(sum(weights.values()) == support.total, "incomplete conditional grid")
    return [Region(a, weights[a], witness[a]) for a in right[0] if a in weights]


def menus(g, snapshot, records, sample):
    """Walk the published native frames, with a separate R table forced along M."""
    step = sample["step"]
    states = [g.id[tuple(s)] for s in sample["states"]]
    m, rm, rr = (snapshot.copy() for _ in range(3))
    m.update(records[step].model)
    for secondary in (rm, rr):
        secondary.update(records[step].source)
    current = g.reset[records[step].real.dst]
    original, patched, conflicts, rows = [], [], [], []
    survival = Fraction(1)
    for h, frame in enumerate(sample["frames"], 1):
        n = step+h
        actual = records[n]
        epsilon = max(.04, .28/(1+(n-1)/2000))
        state = actual.real.src
        left = [g.options[state], m.best(state)]
        right = [g.options[current], rr.best(current)]
        shadow = [left[0], rm.best(state)]
        a = actual.real.action
        pair = actual.draws
        require(m.act(n, state, pair)[0] == a and 0 <= pair[0] < 1 and 0 <= pair[1] < 1,
                "recorded M action")
        b = rr.act(n, current, pair)[0]
        require(list((actual.slot, actual.origin)) == frame[:2] and b == frame[3][1], "native decision")
        regions = partition(left, right, a, epsilon)
        require(b in {v.action for v in regions}, "native R has no conditional mass")
        rows.append((left, right, a, b, regions))
        original.append(pair)
        # On the diagonal the legal lists coincide. The exploration rectangle
        # always has a corner compatible with both arms, even for very high p.
        diagonal = partition(left, shadow, a, epsilon)
        match = next(v for v in diagonal if v.action == a)
        survival *= Fraction(match.count, sum(v.count for v in diagonal))
        if rm.act(n, state, pair)[0] == a:
            patched.append(pair)
        else:
            conflicts.append(h)
            patched.append(tuple(rank/N for rank in match.pair))
        require(rm.act(n, state, patched[-1])[0] == m.act(n, state, patched[-1])[0] == a,
                "repair changed an M action")
        require(g.reset[actual.real.dst] == g.reset[states[frame[2][2]]], "M reset")
        for j in (2, 3, 6, 7):
            src, action, dst = frame[j]
            edge = g.rows[states[src]][action]
            require(edge.dst == states[dst], "frame transition")
            if j % 2 == 0:
                require(edge == (actual.real if j == 2 else actual.model), "changed M experience")
                for table in (m, rm):
                    table.update(edge)
            else:
                if j == 3:
                    require(current == edge.src, "R reset")
                    current = g.reset[edge.dst]
                rr.update(edge)
    require(len(rows) == H and 1-survival == Fraction(sample["p"]) and survival > 0,
            "wrong support probability")
    require((conflicts[0] if conflicts else None) == sample["first"]["action"], "first required replacement")
    mm, _, along, online = sample["profiles"][-1]
    require([g.success(table) for table in (m, rm, rr)] == [mm, along, online], "native endpoints")
    return rows, original, patched, conflicts, m.fingerprint()


def cold(pending, layout, seed, pairs, frames, guard):
    """Recheck all 128 M experiences including the slot and insertion identity."""
    m, r, _ = split(pending)
    overflow = future_streams(m, r, seed, layout, pending.real, 0)
    m.rng, r.rng = Supplied(pairs), Supplied(pairs)
    actions, first = [], None
    for h, expected in enumerate(frames, 1):
        if h % 32 == 0:
            guard()
        left, right = paired_tick(m, r, overflow)
        require(frame_data(left) == expected and left.query.slot == right.query.slot
                and left.query.inserted == right.query.inserted, "changed tape or slot")
        check_bills(pending.real+h, m, r, ("M", "R"))
        actions.append(right.real.sample.action)
        if first is None and left.real.sample.action != actions[-1]:
            first = h
    require(m.rng.used == r.rng.used == 2*H, "behavior clock")
    return first, forward_integer(initial(pending.board), r.q), digest(m.q.values()), digest(r.q.values()), actions


def experiment(sample, part, guard):
    """Enumerate each possible R choice at each of sixteen specified clocks."""
    require(type(part) is int and part in PARTS, "lag group")
    name, seed, step = (sample[k] for k in ("map", "seed", "step"))
    board = boards()[name]
    g = Discrete(board.data())
    before, records, _ = trajectory(g, seed, (step, step+H), guard)
    snapshot = before[step]
    rows, original, patched, conflicts, frozen = menus(g, snapshot, records, sample)
    mm, _, rm, native = sample["profiles"][-1]
    trainer = Trainer(board, seed, Learning(**read(ROOT/"config/study.json")["learning"]), C1)
    pending = prefix(trainer, step, guard)
    history = records[:step+H+1]
    m_frames = [record.packed(g) for record in history[step+1:]]
    copies = list(history)

    def solve(pairs):
        guard()
        for n, pair in enumerate(pairs, step+1):
            copies[n] = replace(history[n], draws=pair)
        answer, _ = audit_one(g, name, seed, step, snapshot, copies, guard)
        first, rr, m, r, actions = cold(pending, name, seed, pairs, m_frames, guard)
        require([rr, first] == answer[:2] and r == answer[4] and m == frozen, "cold outcome mismatch")
        return actions, first, mm-rr

    output = dict(part=part, rows=[])
    if part == 0:
        actions, first, delta = solve(patched)
        require(first is None and delta == mm-rm and actions == [row[2] for row in rows],
                "diagonal replay changed the M record")
        output.update(no_split=dict(changed=conflicts, gap=delta))
    for index in range(part*PER_PART, (part+1)*PER_PART):
        left, right, a, b, regions = rows[index]
        trials = []
        for v in regions:
            pairs = original.copy()
            pairs[index] = tuple(z/N for z in v.pair)
            actions, first, delta = solve(pairs)
            require(actions[index] == v.action and actions[:index] == [row[3] for row in rows[:index]],
                    "unexpected decision before perturbation")
            if v.action == b:
                require(delta == mm-native and first == sample["first"]["action"]
                        and actions == [row[3] for row in rows], "unchanged choice altered the future")
            trials.append([v.action, v.count, first, delta])
        output["rows"].append(dict(lag=index+1, left=[list(v) for v in left], right=[list(v) for v in right],
                                   observed=[a, b], trials=trials))
    return output
