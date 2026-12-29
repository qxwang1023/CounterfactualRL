"""Extract prospective evidence from the observed C1 path.

The simulator has already been paid. There is no online R learner here. The
projection drops action uniforms, exploration flags, proposal words and all
metadata apart from the two ordered M transitions at each complete step.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from time import perf_counter

from tools.check_write_match import multiplicity
from tools.write_reference import Table, Transition, fingerprint, require


@dataclass(frozen=True, slots=True)
class Observation:
    real: Transition
    model: Transition


@dataclass(frozen=True, slots=True)
class Tape:
    step: int
    answer: Transition
    source: Transition
    resume: int
    frames: tuple[Observation, ...]


def project(graph, records, step, length):
    """Seal a finite observation window. Never pass Record objects to replay."""
    ticket = records[step]
    require(ticket.n == step and ticket.model.src == ticket.source.src and
            ticket.model.action != ticket.source.action, "paid alternative")
    require(0 < length and step + length < len(records), "M window")
    resume = graph.reset[ticket.real.dst]
    frames = tuple(Observation(records[i].real, records[i].model)
                   for i in range(step + 1, step + length + 1))
    return Tape(step, ticket.model, ticket.source, resume, frames)


def mask(menu, choices):
    """Number the legal actions in their original order, including ties."""
    require(tuple(a for a in menu if a in choices) == choices and choices, "action order")
    return sum(1 << menu.index(a) for a in choices)


def factor(width, left, right, action, step, reverse=False):
    """Re-use the earlier finite-grid count on anonymized ordered menus."""
    legal = tuple(range(width))
    m = tuple(i for i in legal if left >> i & 1)
    r = tuple(i for i in legal if right >> i & 1)
    epsilon = max(.04, .28 / (1 + (step - 1) / 2000))
    return multiplicity(legal, m, r, action, epsilon, reverse)


def risk(step, differences, *, reverse=False):
    """Probability of any split under independent compatible reassignments."""
    survival = Fraction(1)
    for h, width, left, right, action in differences:
        both, possible = factor(width, left, right, action, step + h, reverse)
        survival *= Fraction(both, possible)
    return 1 - survival


def replay(before: Table, tape: Tape, horizons, guard):
    """Recompute TD targets using each table's own current values.

    Return the two integer success numerators and only those joint decisions
    where unequal greedy lists might matter. An equal pair has match factor 1.
    No action on the unobserved branch is chosen or predicted.
    """
    require(type(tape) is Tape and all(type(x) is Observation for x in tape.frames),
            "unprojected M record")
    require(tuple(horizons) == tuple(sorted(set(horizons))) and
            horizons[0] > 0 and horizons[-1] == len(tape.frames), "visible horizon")
    graph = before.graph
    require(before.writes == 2 * tape.step - 1, "snapshot clock")
    mm, rm = before.copy(), before.copy()
    mm.update(tape.answer)
    rm.update(tape.source)
    state = tape.resume
    differences, points = [], {}
    resets = 0
    for h, frame in enumerate(tape.frames, 1):
        if h % 32 == 0:
            guard()
        a, b = frame.real, frame.model
        require(a.src == state and graph.rows[state][a.action] == a and
                graph.rows[b.src][b.action] == b, "tape transition or reset")
        left, right = mm.best(state), rm.best(state)
        if left != right:
            menu = graph.options[state]
            differences.append([h, len(menu), mask(menu, left), mask(menu, right), menu.index(a.action)])
        for sample in (a, b):
            mm.update(sample)
            rm.update(sample)
        resets += int(not graph.is_live[a.dst])
        state = graph.reset[a.dst]
        if h in horizons:
            require(mm.writes == rm.writes == 2 * (tape.step + h), "replay updates")
            points[h] = (graph.success(mm), graph.success(rm))
    return points, differences, resets, mm, rm


def check_window(graph, records, t, length):
    """Validate ring provenance separately from the information sent to the scorer."""
    resets = 0
    for n in range(t, t + length + 1):
        row = records[n]
        require(row.n == n and 0 <= row.slot < min(n, 2048), "source address")
        require(row.origin == n - ((n - 1 - row.slot) % 2048) and
                row.source == records[row.origin].real, "source identity")
        require(row.source.src == row.model.src and row.source.action != row.model.action,
                "action exclusion")
        resets += int(not graph.is_live[row.real.dst])
    return resets


def observe(graph, before, records, t, horizons, guard):
    """Keep integrity checks and timings outside the decision packet."""
    length = horizons[-1]
    guard()
    start = perf_counter()
    tape = project(graph, records, t, length)
    projected = perf_counter()
    points, differences, resets, mm, rm = replay(before[t], tape, horizons, guard)
    replayed = perf_counter()
    expected = before[t + length].copy()
    expected.update(records[t + length].model)
    require((expected.values, expected.seen, expected.writes) == (mm.values, mm.seen, mm.writes),
            "M self replay")
    require(check_window(graph, records, t, length) == resets + int(not graph.is_live[records[t].real.dst]),
            "reset count")
    proof = fingerprint([records[t].packed(graph),
                         [x.packed(graph) for x in records[t + 1:t + length + 1]],
                         before[t].fingerprint(), mm.fingerprint(), rm.fingerprint()])
    timings = dict(project=projected-start, replay=replayed-projected,
                   verify=perf_counter()-replayed)
    return points, differences, resets, proof, timings
