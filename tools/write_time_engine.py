"""Post hoc within-step diagnostics. Evaluation is downstream of all behavior choices."""
from __future__ import annotations

from tools.write_reference import BASE, ORDER, fingerprint, require, weights


def parents(graph):
    incoming = [[] for _ in graph.states]
    for s, row in enumerate(graph.targets):
        for index, child in enumerate(row):
            require(graph.states[s][-2] == graph.states[child][-2]+1, "edge must consume one tick")
            incoming[child].append((s, index))
    return incoming


class Incremental:
    """Exact integer success numerator, propagated to ancestors in time layers."""
    def __init__(self, graph, table, incoming):
        self.graph, self.incoming = graph, incoming
        self.values = graph.terminal.copy()
        self.policy = [None]*len(self.values)
        self.revised = 0
        for s in graph.layers:
            self.policy[s] = weights(len(graph.targets[s]), table.best_indices(s))
            self.values[s] = self.recompute(s)

    def recompute(self, s):
        return sum(w*self.values[child] for w, child in zip(self.policy[s], self.graph.targets[s]))

    def update(self, state, table):
        row = weights(len(self.graph.targets[state]), table.best_indices(state))
        if row == self.policy[state]:
            return self.values[0]
        self.policy[state] = row
        self.revised += 1
        diff = self.recompute(state) - self.values[state]
        change = {state: diff}
        while change:
            above = {}
            for child, delta in change.items():
                if delta == 0:
                    continue
                self.values[child] += delta
                for node, index in self.incoming[child]:
                    above[node] = above.get(node, 0) + delta*self.policy[node][index]
            change = above
        return self.values[0]


def forward(graph, table):
    """Fresh integer propagation from the start, without the backward policy helper."""
    mass = [0]*len(graph.states)
    mass[0] = 1
    success = terminal = 0
    for i, state in enumerate(graph.states):
        m = mass[i]
        if state[-1] != "live":
            end = m * BASE**state[-2]
            terminal += end
            if state[-1] == "won":
                success += end
            continue
        values = table.values.get(i)
        if values is None:
            values = [0.]*len(graph.rows[i])
        high = max(values)
        explore = m*12//len(values)
        exploit = m*588//values.count(high)
        for q, edge in zip(values, graph.rows[i].values(), strict=True):
            mass[edge.dst] += explore + (exploit if q == high else 0)
    require(terminal == graph.denom and 0 <= success <= terminal, "forward mass")
    return success


def gap(row):
    mm, mr, rm, rr = row
    return mm+rm-mr-rr


def moment(index):
    if index is None:
        return None
    return dict(h=(index+1)//2, stage="initial" if not index else "real" if index%2 else "model")


def first_where(values, predicate):
    return next((i for i, value in enumerate(values) if predicate(value)), None)


def describe(series, unit, registered=(0, 16, 128, 512), primary=128):
    """Odd entries are intermediate real writes. Even entries are complete ticks."""
    require(len(series) == 2*registered[-1]+1 and series[0] == 0, "wrong step alignment")
    require(primary in registered and primary < registered[-1] and primary > 0, "primary horizon")
    require(max(map(abs, series)) <= unit, "gap range")
    nonzero = lambda v: abs(v)*10**12 > unit
    large = lambda v: abs(v)*20 >= unit
    final = series[::2]
    big = [i for i, x in enumerate(final) if large(x)]
    active = [i for i, x in enumerate(final) if nonzero(x)]
    peak = max(range(len(final)), key=lambda i: abs(final[i]))
    left = right = primary
    if large(final[primary]):
        while left > 0 and large(final[left-1]):
            left -= 1
        while right+1 < len(final) and large(final[right+1]):
            right += 1
        span = [left, right]
    else:
        span = None
    return dict(first_any=moment(first_where(series, nonzero)),
                first_large_any=moment(first_where(series, large)),
                first=active[0] if active else None, last=active[-1] if active else None,
                first_large=big[0] if big else None, last_large=big[-1] if big else None,
                active_steps=len(active), large_steps=len(big),
                large_spells=sum(not large(final[h-1]) for h in big), primary_spell=span,
                large_at=[h for h in registered if large(final[h])],
                temporary_large=sum(large(series[i]) and not large(series[i-1]) and
                                    not large(series[i+1]) for i in range(1, len(series), 2)),
                peak_after_step=peak if final[peak] else None, peak_signed=final[peak]/unit,
                neighborhood=[final[h]/unit for h in range(primary-1,primary+2)],
                neighborhood_large=[large(final[h]) for h in range(primary-1,primary+2)])


class Sequence:
    """Shadow copies receive the two experienced samples in chronological order."""
    def __init__(self, graph, incoming, guard, horizons, *, exhaustive=False, illustrate=False):
        self.graph, self.incoming, self.guard = graph, incoming, guard
        self.horizons = horizons
        self.exhaustive, self.illustrate = exhaustive, illustrate
        self.values, self.details = [], []
        self.forward_checks = 0

    def capture(self, h, stage, changes=None):
        row = [self.engines[k].values[0] for k in ORDER]
        if self.exhaustive or (stage != "real" and h in self.horizons):
            for k, n in zip(ORDER, row):
                require(forward(self.graph, self.tables[k]) == n, "forward and incremental disagree")
                self.forward_checks += 1
        self.values.append(row)
        if self.illustrate:
            self.details.append(changes)

    def __call__(self, h, tables, pair):
        if h % 16 == 0:
            self.guard()
        if h == 0:
            self.tables = {k: q.copy() for k, q in tables.items()}
            self.engines = {k: Incremental(self.graph, table, self.incoming)
                            for k, table in self.tables.items()}
            self.capture(0, "initial")
            return
        require(len(self.values) == 2*h-1, "non-consecutive observation")
        for stage in ("real", "model"):
            items = {"M":getattr(pair[0], stage), "R":getattr(pair[1], stage)}
            changes = {}
            for key in ORDER:
                q = self.tables[key]
                e = items[key[1]]
                if self.illustrate:
                    before = q.best(e.src)
                    old = q.row(e.src)[e.action]
                q.update(e)
                self.engines[key].update(e.src, q)
                if self.illustrate:
                    changes[key] = dict(s=e.src, action=e.action, old=old, new=q.row(e.src)[e.action],
                                        best_before=list(before), best_after=list(q.best(e.src)))
            self.capture(h, stage, changes)
        for key in ORDER:
            shadow, original = self.tables[key], tables[key]
            require(shadow.writes == original.writes, "shadow update count")
            record = pair[0] if key[1] == "M" else pair[1]
            for index in (record.real.src, record.model.src):
                require(shadow.values[index] == original.values[index], "ordered TD discrepancy")
            if h in self.horizons:
                require(shadow.values == original.values and shadow.seen == original.seen,
                        "shadow table drift")

    def report(self, reference):
        require(len(self.values) == 2*self.horizons[-1]+1, "short sequence")
        for h, row in reference["numerator"].items():
            require(self.values[2*h] == [row[k] for k in ORDER], "checkpoint does not match")
        errors = [gap(row) for row in self.values]
        info = describe(errors, 2*self.graph.denom, self.horizons)
        action = reference["first"]["action"]
        if info["first_any"] is not None:
            require(action is not None and action <= info["first_any"]["h"], "gap before behavior")
        out = dict(**info, t=reference["t"], action=action, series_sha256=fingerprint(self.values),
                   policy_changes={k: v.revised for k, v in self.engines.items()})
        if self.illustrate:
            marks = {0, 2, 2*127, 2*129, *(2*h for h in self.horizons)}
            for when in [info["first"], info["first_large"], info["last_large"],
                         info["peak_after_step"], action, reference["first"]["end"],
                         reference["first"]["model"]]:
                if when is not None:
                    marks.update(range(2*when-2, 2*when+3))
            samples = []
            for i in sorted(t for t in marks if 0 <= t < len(self.values)):
                changes = self.details[i] or {}
                updates = {k: dict(v, s=list(self.graph.states[v["s"]])) for k,v in changes.items()}
                samples.append(dict(**moment(i), counts=self.values[i], updates=updates))
            out["examples"] = samples
        return out
