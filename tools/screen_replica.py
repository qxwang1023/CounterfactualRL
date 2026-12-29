"""Second outcome-blind reconstruction with flat action arrays.

Only the environment is shared with the original implementation. This verifier
does not call Trainer, Table, trajectory, replay, the scorer or a stored-record
reader. Its simultaneous learners are used strictly after the queues are sealed.
"""
from __future__ import annotations

from hashlib import sha256
from random import Random
from time import perf_counter

from lab.storage import digest
from lab.world import WON, boards, initial, legal, step

STEPS = (1500, 3000, 4500)
LAST = 128
RING = 2048


def ensure(condition, explanation):
    if not condition:
        raise ValueError("flat replay: " + explanation)


def stream(seed, purpose):
    key = sha256((str(seed) + "|" + purpose).encode("ascii")).digest()
    return Random(int.from_bytes(key, "big"))


def unit(rng):
    """Construct the original 53-bit uniform from two consecutive words."""
    return (((rng.getrandbits(32) >> 5) << 26) + (rng.getrandbits(32) >> 6)) / (1 << 53)


def slot(rng, length):
    shift = 32 - length.bit_length()
    while True:
        value = rng.getrandbits(32) >> shift
        if value < length:
            return value


def coupled(rng, size, other_size, overflow):
    """M always consumes up to its acceptance, regardless of R's result."""
    a, b = 32 - size.bit_length(), 32 - other_size.bit_length()
    right = None
    while True:
        word = rng.getrandbits(32)
        if right is None and word >> b < other_size:
            right = word >> b
        if word >> a < size:
            left = word >> a
            break
    extra = 0
    while right is None:
        extra += 1
        x = overflow.getrandbits(32) >> b
        if x < other_size:
            right = x
    return left, right, extra


class Edges:
    """One integer per state-action pair. The physical ring stores these indices."""

    def __init__(self, board):
        self.states = [initial(board)]
        ids = {self.states[0]: 0}
        self.actions, self.names, self.src, self.dst, self.rewards = [], [], [], [], []
        self.other = []
        for s, state in enumerate(self.states):
            choices = []
            for name in legal(state):
                transition = step(state, name)
                after = transition.after
                if after not in ids:
                    ids[after] = len(self.states)
                    self.states.append(after)
                choices.append(len(self.names))
                self.names.append(name)
                self.src.append(s)
                self.dst.append(ids[after])
                self.rewards.append(transition.reward)
            self.actions.append(tuple(choices))
            self.other.extend(tuple(j for j in choices if i != j) for i in choices)
        self.next = [0 if self.states[j].ended else j for j in self.dst]
        self.won = [self.states[j].status == WON for j in self.dst]
        self.weights = [600**s.left if s.status == WON else 0 for s in self.states]
        self.reverse = [s for s in range(len(self.states)-1, -1, -1) if self.actions[s]]
        ensure(all(i < j for i, j in zip(self.src, self.dst, strict=True)), "time-expanded order")


class FlatQ:
    def __init__(self, graph):
        self.g = graph
        self.q = [0.] * len(graph.names)
        self.seen = set()
        self.writes = 0

    def clone(self):
        other = FlatQ(self.g)
        other.q = self.q.copy()
        other.seen = self.seen.copy()
        other.writes = self.writes
        return other

    def best(self, state):
        menu = self.g.actions[state]
        high = max(map(self.q.__getitem__, menu))
        return tuple(index for index in menu if self.q[index] == high)

    def put(self, index):
        target = self.g.rewards[index]
        available = self.g.actions[self.g.dst[index]]
        if available:
            target += .97*max(map(self.q.__getitem__, available))
        self.q[index] += .45*(target - self.q[index])
        self.seen.add(index)
        self.writes += 1

    def success(self):
        g = self.g
        scores = g.weights.copy()
        for state in g.reverse:
            menu, best = g.actions[state], self.best(state)
            scores[state] = ((12//len(menu))*sum(scores[g.dst[i]] for i in menu)
                             + (588//len(best))*sum(scores[g.dst[i]] for i in best))
        return scores[0]

    def checksum(self, policy=False):
        data = []
        g = self.g
        for index in {g.src[j] for j in self.seen}:
            state = g.states[index]
            p = state.pose
            row = ([g.names[j] for j in self.best(index)] if policy else
                   sorted((g.names[j], self.q[j]) for j in g.actions[index]))
            data.append([p.x, p.y, p.key, p.door, p.latch, state.left, row])
        return digest(dict(clock="exact", rows=sorted(data)) if policy else sorted(data))


def pair(g, seed, name, guard):
    behavior, source, model = (stream(seed, purpose) for purpose in
                               ("behavior", "source", "alternative"))
    ring = [None]*RING
    m = FlatQ(g)
    state = 0
    episodes = wins = sim_wins = sim_ends = 0
    results = []
    fork = None
    for n in range(1, 6001):
        if n % 64 == 0:
            guard()
        explore = unit(behavior) < max(.04, .28/(1+(n-1)/2000))
        u = unit(behavior)
        best = m.best(state)
        menu = g.actions[state] if explore else best
        actual = menu[int(len(menu)*u)]
        if fork is not None:
            lag = n-fork
            rival = rm.best(state)
            if best != rival:
                legal_ids = g.actions[state]
                bm = sum(1 << legal_ids.index(index) for index in best)
                br = sum(1 << legal_ids.index(index) for index in rival)
                changes.append([lag, len(legal_ids), bm, br, legal_ids.index(actual)])
                alt = legal_ids if explore else rival
                if first_on_tape is None and actual != alt[int(len(alt)*u)]:
                    first_on_tape = lag
            choices = g.actions[other_state] if explore else r.best(other_state)
            other = choices[int(len(choices)*u)]
            if g.names[actual] != g.names[other] and first is None:
                first = lag
            remote[(n-1) % RING] = (n, other)
            r.put(other)
            rm.put(actual)
            mr.put(other)
        ring[(n-1) % RING] = (n, actual)
        m.put(actual)
        index = slot(source, min(n, RING))
        origin, sample = ring[index]
        ensure(n-RING < origin <= n and (origin-1) % RING == index, "C1 origin")
        possible = g.other[sample]
        if fork is not None:
            stamp, taken = remote[index]
            ensure(stamp == origin, "paired slot origins")
            alternatives = g.other[taken]
            a, b, spill = coupled(model, len(possible), len(alternatives), overflow)
            left, right = possible[a], alternatives[b]
            extra += spill
            r.put(right)
            rm.put(left)
            mr.put(right)
            other_state = g.next[other]
            resets += other_state == 0
            if g.next[actual] != other_state:
                apart += 1
            elif apart and rejoined is None:
                rejoined = lag
            real_diff += actual != other
            sim_diff += left != right
            source_diff += sample != taken
        else:
            left = possible[slot(model, len(possible))]
        if n in STEPS:
            ensure(fork is None and m.writes == 2*n-1, "overlapping interventions")
            fork = n
            remote = ring.copy()
            r = m.clone()
            r.put(sample)
            rm = r.clone()
            overflow = stream(seed, f"paid-write|{name}|{n}|0|overflow")
            changes = []
            resets = extra = apart = real_diff = sim_diff = source_diff = 0
            first = first_on_tape = rejoined = None
            other_state = g.next[actual]
        m.put(left)
        state = g.next[actual]
        episodes += state == 0
        wins += g.won[actual]
        sim_wins += g.won[left]
        sim_ends += g.next[left] == 0
        if n in STEPS:
            mr = m.clone()
        if fork is not None and n == fork+LAST:
            tables = (m, mr, rm, r)
            ensure(first == first_on_tape, "actual split versus first action on the M column")
            ensure(all(q.writes == 2*n for q in tables), "per-table update budget")
            results.append(dict(values=[q.success() for q in tables], first=first, choices=changes,
                                q=r.checksum(), extra=extra, resets=resets,
                                path=[apart, rejoined, real_diff, sim_diff, source_diff]))
            fork = None
    ensure(fork is None and len(results) == 3, "incomplete map")
    counts = dict(real=6000, simulated=6000, replayed=0, updates=m.writes, train_episodes=episodes,
                  train_wins=wins, branch_starts=6000, sim_wins=sim_wins, sim_terminals=sim_ends,
                  covered=len(m.seen))
    return digest(dict(counts=counts, q=m.checksum(), policy=m.checksum(True))), results


def rebuild(seeds, guard):
    start = perf_counter()
    graphs = {k: Edges(v) for k, v in boards().items()}
    anchors, rows = [], []
    for seed in seeds:
        for name in ("short", "medium", "long"):
            guard()
            anchor, events = pair(graphs[name], seed, name, guard)
            anchors.append(anchor)
            rows.extend(events)
    return dict(anchors=anchors, rows=rows), dict(flat=perf_counter()-start)


def verify(rebuilt, factual, census):
    ensure(rebuilt["anchors"] == factual["anchors"] == census["anchors"], "base C1 timeseries")
    paths = []
    for row, m, r in zip(rebuilt["rows"], factual["rows"], census["rows"], strict=True):
        ensure(row["choices"] == m["choices"], "greedy masks")
        for key in ("values", "first", "q", "extra", "resets"):
            ensure(row[key] == r[key], "R replay " + key)
        paths.append(row["path"])
    return dict(rebuilt=digest(rebuilt), paths=paths)
