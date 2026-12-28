"""Diagnostics for a settled fork. Future data are never passed to an online learner."""
from __future__ import annotations

from dataclasses import dataclass
from math import fsum

from .learn import CAPACITY, QTable, Sample, greedy, observe
from .probability import continuation, terminal_mass
from .storage import digest
from .world import WON, State, initial
from .write_fork import (Arm, Query, Tick, check, check_table, check_trainer, copy_q,
                         future_streams, inserted_at, paired_tick, q_key, split)

CELLS = ("MM", "MR", "RM", "RR")
EPS = .02
TOL = 1e-12


def state_key(s: State):
    p = s.pose
    return [p.x, p.y, p.key, p.door, p.latch, s.left, s.status]


def sample_data(sample: Sample):
    return [state_key(sample.state), sample.action, sample.reward, state_key(sample.after)]


def frame_data(tick: Tick):
    """Canonical, lossless real-then-model frame. No learning targets or Q values."""
    n, query = tick.number, tick.query
    return [n, 2*n-1, 2*n, tick.real.slot, sample_data(tick.real.sample),
            query.slot, query.inserted, sample_data(query.entry.sample), sample_data(query.answer)]


def row_at(q, state):
    k = q_key(state)
    return q.rows.get(k) or dict.fromkeys(observe(state).actions, 0.)


def top(q, s):
    row = row_at(q, s)
    return greedy(row, tuple(row))


def witness(q, sample, error):
    # QTable.update changes exactly one row and at most one coverage bit.
    row = q.rows[q_key(sample.state)]
    return q.updates, len(q.covered), tuple(row.items()), error


class ObservedQ(QTable):
    """Online evidence is isolated from the replay input."""
    def __init__(self, source):
        super().__init__(source.params)
        self.rows = {k: row.copy() for k, row in source.rows.items()}
        self.covered = source.covered.copy()
        self.updates = source.updates
        self.audit = []

    def update(self, sample):
        error = super().update(sample)
        self.audit.append(witness(self, sample, error))
        return error


def forecast(q, start, *, backwards):
    frozen = q.freeze()
    mass = terminal_mass(start, frozen, EPS)
    check(abs(fsum(mass.values()) - 1) <= TOL, "forward mass")
    p = mass[WON]
    if backwards:
        value = continuation(frozen, EPS)
        back = value(start)
        value.cache_clear()
        check(abs(p - back) <= TOL, "backward probability")
    return p


def source_info(pending: Arm, proposal: Query, m: Arm, r: Arm):
    original = proposal.entry.sample
    state = original.state
    real = pending.pending
    check(real is not None and m.s == r.s, "missing real transition")
    # Saved only for the initial write, after both learners have committed it.
    def bootstrap(item):
        return None if item.after.ended else max(row_at(pending.q, item.after).values())

    return dict(slot=proposal.slot, inserted=proposal.inserted, real=sample_data(real.sample),
                reset=real.sample.after.ended, resume=state_key(m.s),
                original=sample_data(original), proposed=sample_data(proposal.answer),
                bootstrap=dict(M=bootstrap(proposal.answer), R=bootstrap(original)),
                before=row_at(pending.q, state).copy(),
                M=row_at(m.q, state).copy(), R=row_at(r.q, state).copy())


@dataclass(slots=True)
class OnlinePath:
    """One complete online stream plus separate verifiers. No serialized precomputed TD."""
    ticks: list[Tick]
    audit: list[tuple]
    tables: dict[int, QTable]
    bills: dict[int, dict]

    @classmethod
    def start(cls, arm):
        arm.q = ObservedQ(arm.q)
        return cls([], arm.q.audit, {}, {})

    def save(self, h, arm):
        self.tables[h] = copy_q(arm.q)
        self.bills[h] = arm.bill()


def check_bills(n, m, r, writes):
    for arm, write in zip((m, r), writes, strict=True):
        discarded = int(write == "R")
        check(arm.bill() == dict(real=n, charged=n, used=n-discarded, discarded=discarded,
                                  replay_writes=discarded, updates=2*n), "unbalanced charge")
    check(m.episodes >= m.wins and r.episodes >= r.wins, "episode counts")


def collect(pending, layout, seed, horizons, guard, *, anchor=None, trial=0, reverse=False,
            writes=("M", "R")):
    """Record online trajectories first. The factual trainer, when supplied, ticks itself."""
    t = pending.real
    check(horizons and horizons[0] == 0 and list(horizons) == sorted(set(horizons)),
          "invalid horizons")
    check(anchor is None or (not trial and writes[0] == "M" and anchor.real == t-1),
          "invalid factual anchor")
    m, r, proposal = split(pending, writes)
    source = source_info(pending, proposal, m, r)
    spill = future_streams(m, r, seed, layout, t, trial)
    left, right = OnlinePath.start(m), OnlinePath.start(r)
    for h in range(horizons[-1]+1):
        if h % 32 == 0:
            guard()
        if h:
            a, b = paired_tick(m, r, spill, reverse=reverse)
            left.ticks.append(a)
            right.ticks.append(b)
            if writes[0] == writes[1]:
                check(a == b, "identical write changed trajectory")
        check_bills(t+h, m, r, writes)
        if writes[0] == writes[1]:
            check_trainer(m, r)
        if anchor is not None:
            action = anchor.tick()
            check(action == (a.real.sample if h else pending.pending.sample).action and
                  anchor.s == m.s, "M versus factual path")
        if h in horizons:
            if anchor is not None:
                check_trainer(anchor, m)
            left.save(h, m)
            right.save(h, r)
    return source, left, right


def trace_differences(left, right, start):
    """Right censored at the recorded horizon. C1 ignores insertion priorities."""
    first = dict.fromkeys(("greedy", "at_decision", "action", "buffer", "entry", "source",
                           "model", "end", "status", "visit"))
    detail = None
    for h, (a, b) in enumerate(zip(left.ticks, right.ticks, strict=True), 1):
        x, y = a.real.sample, b.real.sample
        check(a.number == b.number and a.real.slot == b.real.slot == (a.number-1) % CAPACITY,
              "real write time")
        check(a.query.slot == b.query.slot and
              a.query.inserted == b.query.inserted == inserted_at(a.number, a.query.slot),
              "paired source identity")
        for name, different in (
            ("visit", x.state != y.state),
            ("at_decision", x.state == y.state and a.real.best != b.real.best),
            ("action", x.action != y.action),
            ("buffer", x != y),
            ("entry", x != y or abs(left.audit[2*h-2][-1]) != abs(right.audit[2*h-2][-1])),
            ("source", a.query.entry.sample != b.query.entry.sample),
            ("model", a.query.answer != b.query.answer),
            ("end", x.after.ended != y.after.ended),
            ("status", x.after.status != y.after.status),
        ):
            if different and first[name] is None:
                first[name] = h
        if first["action"] == h:
            check(x.state == y.state, "first action divergence after different states")
            detail = dict(h=h, real=a.number, state=state_key(x.state),
                          M=x.action, R=y.action, best_M=list(a.real.best), best_R=list(b.real.best))
        for tick in (a, b):
            check(tick.real.sample.state.board == start.board, "different training map")
    check(first["action"] == first["buffer"], "action and first inserted experience")
    return first, detail


def check_stream(path, pending, guard):
    """Independently enforce reset, insertion, origin, action exclusion and ordering."""
    real = pending.pending.sample
    start = initial(real.state.board)
    prev = real.after
    ring = [e.sample for e in pending.buffer]
    check(len(path.audit) == 2*len(path.ticks), "incomplete online audit")
    for h, record in enumerate(path.ticks, 1):
        if h % 64 == 0:
            guard()
        n, item, query = record.number, record.real.sample, record.query
        check(n == pending.real + h and item.state == (start if prev.ended else prev),
              "broken real sequence or reset")
        check(record.real.slot == (n-1) % CAPACITY, "incorrect insertion")
        if n <= CAPACITY:
            ring.append(item)
        else:
            ring[record.real.slot] = item
        check(query.inserted == inserted_at(n, query.slot) and
              ring[query.slot] == query.entry.sample, "wrong source experience")
        check(query.answer.state == query.entry.sample.state and
              query.answer.action in query.entry.alternatives and
              query.answer.action != query.entry.sample.action, "invalid alternative")
        prev = item.after


def apply_pair(qs, left, right, i, a, b):
    """Advance four tables from only the samples. Audit the diagonals after each write."""
    for name in CELLS:
        q = qs[name]
        sample = a if name[1] == "M" else b
        error = q.update(sample)
        if name[0] == name[1]:
            online = left if name == "MM" else right
            check(witness(q, sample, error) == online.audit[i],
                  f"self replay mismatch at {name}, update offset {i+1}")


def evaluate(h, qs, left, right, start, backwards, guard):
    # Online snapshots supply the diagonals. Copies used in replay are checked separately.
    check_table(qs["MM"], left.tables[h])
    check_table(qs["RR"], right.tables[h])
    tables = {**qs, "MM": left.tables[h], "RR": right.tables[h]}
    values = {}
    for name in CELLS:
        guard()
        values[name] = forecast(tables[name], start, backwards=backwards)
    if h == 0:
        check(values["MM"] == values["MR"] and values["RR"] == values["RM"],
              "nonidentical columns at h=0")
    return dict(h=h, **values)


def diagnose(pending, source, left, right, horizons, guard, *, backwards=False, fingerprints=True,
             on_checkpoint=None):
    """Rows choose the starting Q table. Columns choose only the subsequent samples."""
    start = initial(pending.board)
    for path in (left, right):
        check_stream(path, pending, guard)
    first, detail = trace_differences(left, right, start)
    qs = {name: copy_q((left if name[0] == "M" else right).tables[0]) for name in CELLS}
    if greedy(source["M"], tuple(source["M"])) != greedy(source["R"], tuple(source["R"])):
        first["greedy"] = 0
    points = []
    for h in range(horizons[-1]+1):
        if h % 32 == 0:
            guard()
        if h:
            a, b = left.ticks[h-1], right.ticks[h-1]
            for index, (x, y) in enumerate(((a.real.sample, b.real.sample),
                                           (a.query.answer, b.query.answer))):
                apply_pair(qs, left, right, 2*(h-1)+index, x, y)
                if first["greedy"] is None:
                    # Only the keys just written can introduce the first global difference.
                    for s in (x.state, y.state):
                        if top(qs["MM"], s) != top(qs["RR"], s):
                            first["greedy"] = h
                            break
        if h in horizons:
            points.append(evaluate(h, qs, left, right, start, backwards, guard))
            if on_checkpoint:
                on_checkpoint(h, qs)
    if first["action"] is not None:
        check(first["greedy"] is not None and first["greedy"] < first["action"]
              and first["at_decision"] is not None and first["at_decision"] <= first["action"],
              "action divergence without a preceding preference difference")
    out = dict(t=pending.real, source=source, first=first, decision=detail, points=points,
               bills=[dict(h=h, M=left.bills[h], R=right.bills[h]) for h in horizons],
               checks=dict(self_updates=4*horizons[-1], crossed_updates=4*horizons[-1],
                           backward_cells=len(points)*4 if backwards else 0))
    if fingerprints:
        out["tapes"] = {tag: digest([frame_data(t) for t in path.ticks])
                        for tag, path in (("M", left), ("R", right))}
        out["end_q"] = {name: digest(qs[name].values()) for name in CELLS}
    return out


def run_event(pending, layout, seed, horizons, guard, *, anchor=None, trial=0, reverse=False,
              backwards=False, writes=("M", "R"), on_checkpoint=None):
    guard()
    source, left, right = collect(pending, layout, seed, horizons, guard, anchor=anchor,
                                  trial=trial, reverse=reverse, writes=writes)
    out = diagnose(pending, source, left, right, horizons, guard, backwards=backwards,
                   fingerprints=not trial, on_checkpoint=on_checkpoint)
    if writes[0] == writes[1]:
        check(all(value is None for value in out["first"].values()), "same-write diagnostic")
        for p in out["points"]:
            check(len({p[k] for k in CELLS}) == 1, "same-write probability")
    guard()
    return out
