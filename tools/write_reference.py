"""Independent discrete reference for the paid-write experiment.

No imports from lab, no learned-policy input. States have integer indices in a
time-expanded graph. M is generated once by the standard library's choice;
R consumes recorded proposals and an independent overflow. The evaluator uses
integer arithmetic with one common denominator per map.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from random import Random

MOVES = (("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0))
BASE = 600
RING = 2048
ORDER = ("MM", "MR", "RM", "RR")


def require(condition, message):
    if not condition:
        raise ValueError("reference: " + message)


def fingerprint(data):
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def key_for(seed, purpose):
    return int(sha256(f"{seed}|{purpose}".encode("ascii")).hexdigest(), 16)


class WordLog(Random):
    """Let choice perform the rejection sampling, recording one full word per request."""
    def __init__(self, seed):
        super().__init__(seed)
        self.words = []

    def getrandbits(self, k):
        word = super().getrandbits(32)
        self.words.append(word)
        return word >> (32-k)

    def pick(self, options):
        self.words.clear()
        selected = self.choice(options)
        return selected, tuple(self.words)


class OtherWords(Random):
    def __init__(self, seed):
        super().__init__(seed)
        self.remaining = []
        self.extra = 0

    def getrandbits(self, k):
        if self.remaining:
            return self.remaining.pop() >> (32-k)
        self.extra += 1
        return super().getrandbits(k)

    def pick(self, menu, proposals):
        self.remaining = list(reversed(proposals))
        return self.choice(menu)


@dataclass(frozen=True, slots=True)
class Transition:
    src: int
    action: str
    reward: float
    dst: int


@lru_cache(maxsize=32)
def weights(size, best):
    # epsilon/|A| = 12/(600 |A|), (1-epsilon)/|G| = 588/(600 |G|)
    require(12 % size == 0 and 588 % len(best) == 0, "not an original legal action count")
    mass = tuple(12//size + (588//len(best) if a in best else 0) for a in range(size))
    require(sum(mass) == BASE, "lost probability mass")
    return mass


class Discrete:
    """Reconstruct a graph from grid characters, without the project transition engine."""

    def __init__(self, board):
        self.h = board["limit"]
        self.target = board["target"]
        self.tile = {(x, y): c for y, row in enumerate(board["grid"])
                     for x, c in enumerate(row) if c != "#"}
        start, = [spot for spot, c in self.tile.items() if c == "S"]
        first = (*start, "", False, "", self.h, "live")
        self.states = [first]
        self.id = {first: 0}
        self.rows = []
        self.options = []
        self.is_live = []
        self.reset = []
        self.terminal = []
        self.powers = [BASE**i for i in range(self.h+1)]
        # Expanding a layer inserts new nodes one tick later in this array.
        for i, state in enumerate(self.states):
            live = state[-1] == "live"
            self.is_live.append(live)
            self.reset.append(i if live else 0)
            self.terminal.append(self.powers[state[-2]] if state[-1] == "won" else 0)
            row = {}
            if live:
                for action, outcome in self.edges(state):
                    dest = self.id.get(outcome)
                    if dest is None:
                        self.states.append(outcome)
                        self.id[outcome] = dest = len(self.states)-1
                    require(dest > i and state[-2]-1 == outcome[-2], "graph order")
                    reward = {"won": .99, "jammed": -1.01}.get(outcome[-1], -.01)
                    row[action] = Transition(i, action, reward, dest)
                require(2 <= len(row) <= 4, "unsupported action count")
            self.rows.append(row)
            self.options.append(tuple(row))
        self.denom = self.powers[self.h]
        self.layers = [i for i in reversed(range(len(self.states))) if self.is_live[i]]
        self.targets = [tuple(e.dst for e in row.values()) for row in self.rows]

    def edges(self, s):
        x, y, key, opened, room, left, _ = s
        ordinary = "timeout" if left == 1 else "live"
        here = self.tile[x, y]
        if not room or key:
            for letter, dx, dy in MOVES:
                dest = x+dx, y+dy
                cell = self.tile.get(dest)
                if cell is None or (room and cell in "JAB"):
                    continue
                if (cell == "D" and not opened) or (cell == "T" and not key):
                    continue
                new_room = cell if cell in "AB" else room
                yield letter, (*dest, key, opened, new_room, left-1, "won" if cell == "G" else ordinary)
        if here in "AB" and not key:
            yield "PICK", (x, y, here, opened, room, left-1, ordinary)
        if key and not opened and any(self.tile.get((x+dx, y+dy)) == "D" for _, dx, dy in MOVES):
            match = key == self.target
            yield "OPEN", (x, y, key, match, room, left-1, ordinary if match else "jammed")
        yield "WAIT", (x, y, key, opened, room, left-1, ordinary)

    def data(self, e):
        return [list(self.states[e.src]), e.action, e.reward, list(self.states[e.dst])]

    def success(self, table):
        """Exactly P(win)*600**h. A success at tick d has 600**(h-d) continuations."""
        value = self.terminal.copy()
        for s in self.layers:
            dest = self.targets[s]
            best = table.best_indices(s)
            probs = weights(len(dest), best)
            value[s] = sum(w*value[x] for w, x in zip(probs, dest))
        require(0 <= value[0] <= self.denom, "integer probability")
        return value[0]


class Table:
    """Rows are lists aligned to each state's menu. Missing rows mean all zeros."""
    def __init__(self, graph):
        self.graph = graph
        self.values = {}
        self.writes = 0
        self.seen = set()

    def copy(self):
        new = Table(self.graph)
        new.values = {s: row[:] for s, row in self.values.items()}
        new.writes = self.writes
        new.seen = self.seen.copy()
        return new

    def row(self, state):
        menu = self.graph.options[state]
        return dict(zip(menu, self.values.get(state, [0.]*len(menu)), strict=True))

    def maximum(self, e):
        if not self.graph.is_live[e.dst]:
            return None
        return max(self.values[e.dst]) if e.dst in self.values else 0.

    def update(self, e):
        s = e.src
        boot = self.maximum(e)
        target = e.reward if boot is None else e.reward + .97*boot
        menu = self.graph.options[s]
        if s not in self.values:
            self.values[s] = [0.]*len(menu)
        a = menu.index(e.action)
        row = self.values[s]
        residual = target-row[a]
        row[a] = row[a] + .45*residual
        self.writes += 1
        self.seen.add((s, a))
        return abs(residual)

    def best_indices(self, state):
        values = self.values.get(state)
        if values is None:
            return tuple(range(len(self.graph.options[state])))
        high = max(values)
        return tuple(i for i, v in enumerate(values) if v == high)

    def best(self, state):
        menu = self.graph.options[state]
        return tuple(menu[i] for i in self.best_indices(state))

    def act(self, n, state, pair, opposite=None):
        threshold = max(.04, .28/(1 + (n-1)/2000))
        best = self.best(state)
        menu = self.graph.options[state] if pair[0] < threshold else best
        candidates = menu if opposite is None or opposite == menu else menu[::-1]
        return candidates[int(pair[1]*len(menu))], best, menu

    def fingerprint(self):
        rows = [[*self.graph.states[i][:-1], sorted(self.row(i).items())] for i in self.values]
        return fingerprint(sorted(rows))

    def policy(self):
        rows = [[*self.graph.states[i][:-1], list(self.best(i))] for i in self.values]
        return fingerprint(dict(clock="exact", rows=sorted(rows)))


@dataclass(frozen=True, slots=True)
class Record:
    n: int
    real: Transition
    priority: float
    slot: int
    origin: int
    source: Transition
    model: Transition
    best: tuple
    options: tuple
    draws: tuple
    words: tuple

    def packed(self, world):
        return [self.n, 2*self.n-1, 2*self.n, (self.n-1) % RING, world.data(self.real),
                self.slot, self.origin, world.data(self.source), world.data(self.model)]


def origin(n, slot):
    return slot+1 + ((n-slot-1)//RING)*RING


def alternate(graph, item):
    return tuple(a for a in graph.options[item.src] if a != item.action)


class Noise:
    def __init__(self, seed, prefix=""):
        self.behavior = Random(key_for(seed, prefix+"behavior"))
        self.source = Random(key_for(seed, prefix+"source"))
        self.choice = WordLog(key_for(seed, prefix+"alternative"))

    def pair(self):
        return self.behavior.random(), self.behavior.random()

    def position(self, n):
        return self.source.choice(range(min(n, RING)))


def trajectory(g, seed, interventions, guard):
    """Generate the C1 facts and save the true pre-model tables, no input records."""
    rng = Noise(seed)
    table = Table(g)
    state = 0
    history = [None]
    before = {}
    records = [None]
    counts = dict(real=6000, simulated=6000, replayed=0, updates=12000, train_episodes=0,
                  train_wins=0, branch_starts=6000, sim_wins=0, sim_terminals=0)
    for n in range(1, 6001):
        if n % 100 == 0:
            guard()
        pair = rng.pair()
        action, best, menu = table.act(n, state, pair)
        real = g.rows[state][action]
        error = table.update(real)
        history.append(real)
        if n in interventions:
            before[n] = table.copy()
        slot = rng.position(n)
        index = origin(n, slot)
        item = history[index]
        label, words = rng.choice.pick(alternate(g, item))
        model = g.rows[item.src][label]
        table.update(model)
        records.append(Record(n, real, error, slot, index, item, model, best, menu, pair, words))
        counts["train_episodes"] += not g.is_live[real.dst]
        counts["train_wins"] += g.states[real.dst][-1] == "won"
        counts["sim_terminals"] += not g.is_live[model.dst]
        counts["sim_wins"] += g.states[model.dst][-1] == "won"
        state = g.reset[real.dst]
    counts["covered"] = len(table.seen)
    anchor = dict(counts=counts, q=table.fingerprint(), policy=table.policy())
    return before, records, anchor


def replay(g, name, seed, t, before, records, horizons, guard, *, reverse=False,
           trial=0, observe=None, details=True):
    """Rebuild one fork from the pre-update table. Use no saved study values."""
    prefix = f"paid-write|{name}|{t}|{trial}|"
    extra = OtherWords(key_for(seed, prefix+"overflow"))
    fresh = Noise(seed, prefix) if trial else None
    ticket = records[t]
    q = {k: before.copy() for k in ORDER}
    for k in ORDER:
        q[k].update(ticket.model if k[0] == "M" else ticket.source)
    mm, rr = q["MM"], q["RR"]
    s = ticket.source.src
    states = [g.reset[ticket.real.dst]]*2
    source = dict(slot=ticket.slot, inserted=ticket.origin, real=g.data(ticket.real),
                  reset=not g.is_live[ticket.real.dst], resume=list(g.states[states[0]]),
                  original=g.data(ticket.source), proposed=g.data(ticket.model),
                  bootstrap=dict(M=before.maximum(ticket.model), R=before.maximum(ticket.source)),
                  before=before.row(s), M=mm.row(s), R=rr.row(s))
    first = dict.fromkeys(("greedy", "at_decision", "action", "buffer", "entry",
                           "source", "model", "end", "status", "visit"))
    if mm.best(s) != rr.best(s):
        first["greedy"] = 0
    decision = None
    streams = {"M": [], "R": []}
    experienced = [{}, {}]
    scores = {}
    last = max(horizons)

    def changed(h, a, b):
        if first["greedy"] is None and any(mm.best(i) != rr.best(i) for i in (a.src, b.src)):
            first["greedy"] = h

    def sample(i, index):
        return records[index].real if index <= t else experienced[i][index]

    def capture(h):
        if h in horizons:
            scores[h] = {k: g.success(q[k]) for k in ORDER}

    capture(0)
    if observe:
        observe(0, q, None)
    for h in range(1, last+1):
        if h % 64 == 0:
            guard()
        n = t+h
        random_pair = fresh.pair() if fresh else records[n].draws
        a, best_a, menu_a = mm.act(n, states[0], random_pair)
        b, best_b, menu_b = rr.act(n, states[1], random_pair, menu_a if reverse else None)
        x = g.rows[states[0]][a]
        y = g.rows[states[1]][b]
        experienced[0][n], experienced[1][n] = x, y
        delta_x, delta_y = mm.update(x), rr.update(y)
        q["RM"].update(x)
        q["MR"].update(y)
        changed(h, x, y)
        slot = fresh.position(n) if fresh else records[n].slot
        index = origin(n, slot)
        left, right = sample(0, index), sample(1, index)
        l_options, r_options = alternate(g, left), alternate(g, right)
        if fresh:
            act, words = fresh.choice.pick(l_options)
        else:
            act, words = records[n].model.action, records[n].words
        other = extra.pick(r_options[::-1] if reverse and r_options != l_options else r_options, words)
        u, v = g.rows[left.src][act], g.rows[right.src][other]
        mm.update(u)
        rr.update(v)
        q["RM"].update(u)
        q["MR"].update(v)
        changed(h, u, v)
        if not fresh:
            require((x, u, left, delta_x) == (records[n].real, records[n].model, records[n].source,
                                             records[n].priority), "factual alignment")
        if details or observe:
            step_m = Record(n, x, delta_x, slot, index, left, u, best_a, menu_a, random_pair, words)
            step_r = Record(n, y, delta_y, slot, index, right, v, best_b, menu_b, random_pair, words)
            if details:
                streams["M"].append(step_m.packed(g))
                streams["R"].append(step_r.packed(g))
            if observe:
                observe(h, q, (step_m, step_r))
        for kind, different in (
                ("visit", states[0] != states[1]),
                ("at_decision", states[0] == states[1] and best_a != best_b),
                ("action", a != b), ("buffer", x != y), ("entry", (x, delta_x) != (y, delta_y)),
                ("source", left != right), ("model", u != v),
                ("end", g.is_live[x.dst] != g.is_live[y.dst]),
                ("status", g.states[x.dst][-1] != g.states[y.dst][-1])):
            if different and first[kind] is None:
                first[kind] = h
        if a != b and decision is None:
            decision = dict(h=h, real=n, state=list(g.states[states[0]]), M=a, R=b,
                            best_M=list(best_a), best_R=list(best_b))
        states = [g.reset[x.dst], g.reset[y.dst]]
        capture(h)
    out = dict(t=t, numerator=scores, first=first, source=source, decision=decision,
               extra=extra.extra)
    if details:
        out["tapes"] = {arm: fingerprint(frames) for arm, frames in streams.items()}
        out["end_q"] = {k: table.fingerprint() for k, table in q.items()}
        out["bills"] = [dict(h=h, M=dict(real=t+h, charged=t+h, used=t+h, discarded=0,
                                           replay_writes=0, updates=2*(t+h)),
                             R=dict(real=t+h, charged=t+h, used=t+h-1, discarded=1,
                                    replay_writes=1, updates=2*(t+h))) for h in horizons]
    return out
