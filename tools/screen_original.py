"""Cold verification through the original keys/1 learner and a forward integer evaluator.

This path imports neither the discrete graph nor any audit selection module.
All comparisons to stored runs are performed by its caller after reconstruction.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from time import perf_counter

from lab.learn import Learning, Trainer, greedy, observe
from lab.storage import digest, read
from lab.world import ROOT, WON, boards, initial, step
from lab.write_fork import C1, check, copy_q, q_key
from lab.write_grid import advance, prefix
from lab.write_replay import CELLS, collect, diagnose, frame_data


@lru_cache(maxsize=8192)
def edges(state):
    return tuple((action, step(state, action).after) for action in observe(state).actions)


def forward_integer(start, table):
    """Exact probability mass in units of 1/600 per tick, including early exits."""
    denom = 600**start.left
    terminal = defaultdict(int)
    mass = {start: 1}
    while mass:
        following = defaultdict(int)
        for state, ways in mass.items():
            paths = edges(state)
            actions = tuple(a for a, _ in paths)
            preferred = greedy(table.rows.get(q_key(state)), actions)
            check(12 % len(actions) == 0 and 588 % len(preferred) == 0, "action denominator")
            for action, child in paths:
                move = 12//len(actions) + (588//len(preferred) if action in preferred else 0)
                weight = ways*move
                if child.ended:
                    terminal[child.status] += weight * 600**child.left
                else:
                    following[child] += weight
        mass = following
    check(sum(terminal.values()) == denom, "integer terminal mass")
    return terminal[WON]


def menu_changes(left, right, guard):
    """Use the two post-write tables and only the M stream. Ignore the other tape."""
    m, r = copy_q(left.tables[0]), copy_q(right.tables[0])
    choices = []
    for h, tick in enumerate(left.ticks, 1):
        if h % 32 == 0:
            guard()
        item = tick.real.sample
        state = item.state
        legal = observe(state).actions

        def bits(table):
            best = greedy(table.rows.get(q_key(state)), legal)
            return sum(2**i for i, name in enumerate(legal) if name in best)

        a, b = bits(m), bits(r)
        if a != b:
            choices.append([h, len(legal), a, b, legal.index(item.action)])
        for q in (m, r):
            q.update(item)
            q.update(tick.query.answer)
    return choices, m, r


def one_map(seed, board, name, params, guard):
    trainer = Trainer(board, seed, params, C1)
    rows = []
    horizons = [0, 128]
    for t in (1500, 3000, 4500):
        pending = prefix(trainer, t, guard)
        source, m, r = collect(pending, name, seed, horizons, guard, anchor=trainer)
        integers = []

        def checkpoint(h, tables):
            if h == 128:
                for key in CELLS:
                    guard()
                    integers.append(forward_integer(initial(board), tables[key]))

        event = diagnose(pending, source, m, r, horizons, guard, backwards=True, on_checkpoint=checkpoint)
        worst = max(abs(x/600**board.limit - event["points"][1][key])
                    for key, x in zip(CELLS, integers, strict=True))
        check(worst <= 1e-12, "integer and binary64 disagreement")
        changes, mm, rm = menu_changes(m, r, guard)
        check(digest(mm.values()) == event["end_q"]["MM"] and
              digest(rm.values()) == event["end_q"]["RM"], "self and crossed replay")
        check(m.ticks[-1].number == r.ticks[-1].number == t+128, "full audit length")
        ticket = [t, 2*t-1, 2*t, (t-1) % 2048, source["real"], source["slot"], source["inserted"],
                  source["original"], source["proposed"]]
        projected = digest([ticket, [frame_data(tick) for tick in m.ticks], digest(pending.q.values()),
                            event["end_q"]["MM"], event["end_q"]["RM"]])
        full = digest([event[key] for key in ("t", "source", "first", "decision", "tapes", "end_q", "bills")])
        rows.append(dict(proof=full, column=projected, first=event["first"]["action"],
                         values=integers, choices=changes, max_error=worst,
                         resets=[sum(int(k.real.sample.after.ended) for k in arm.ticks) for arm in (m, r)]))
    advance(trainer, 6000, guard)
    anchor = digest(dict(counts=trainer.counts(), q=digest(trainer.q.values()),
                         policy=digest(trainer.q.freeze().data())))
    return anchor, rows


def rebuild(seeds, guard):
    params = Learning(**read(ROOT / "config/study.json")["learning"])
    layouts = boards()
    start = perf_counter()
    anchors, rows = [], []
    for seed in seeds:
        for name in ("short", "medium", "long"):
            guard()
            anchor, events = one_map(seed, layouts[name], name, params, guard)
            anchors.append(anchor)
            rows.extend(events)
    return dict(rows=rows, anchors=anchors), dict(original=perf_counter()-start)


def verify(rebuilt, factual, census):
    check(rebuilt["anchors"] == factual["anchors"] == census["anchors"], "original C1 path")
    for v, m, r in zip(rebuilt["rows"], factual["rows"], census["rows"], strict=True):
        check(v["column"] == m["proof"] and v["choices"] == m["choices"], "original projected inputs")
        check(v["resets"] == [m["resets"], r["resets"]], "original episode resets")
        check(v["proof"] == r["proof"] and v["first"] == r["first"], "original trajectory receipt")
        check(v["values"] == r["values"], "original integer probabilities")
    return dict(rebuilt=digest(rebuilt), max_error=max(x["max_error"] for x in rebuilt["rows"]),
                maps=len(rebuilt["anchors"]), positions=len(rebuilt["rows"]))
