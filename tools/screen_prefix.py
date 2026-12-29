"""Causal cross-check using a real-time M stream and sparse table differences.

No saved trajectories, learner, ranking code or online R implementation. A
generator yields an immutable prefix as soon as the requested lag completes.
The sole shared model is the deterministic keys/1 environment.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from heapq import heapify, heappop, heappush
from random import Random

from lab.world import WON, boards, initial, legal, step


def check(ok, why):
    if not ok:
        raise ValueError("prefix check: " + why)


@lru_cache(maxsize=3)
def graph(name):
    return Network(boards()[name])


class Network:
    """Breadth-first numbering of a finite time-expanded graph, including exits."""

    def __init__(self, board):
        states = [initial(board)]
        indices = {states[0]: 0}
        children, rewards, terminal = [], [], []
        for i, s in enumerate(states):
            moves = [step(s, a) for a in legal(s)]
            check((not moves and s.ended) or 2 <= len(moves) <= 4, "unsupported action count")
            links = []
            for move in moves:
                after = move.after
                if after not in indices:
                    indices[after] = len(states)
                    states.append(after)
                j = indices[after]
                check(j > i and s.left == after.left+1, "backward edge")
                links.append(j)
            children.append(tuple(links))
            rewards.append(tuple(m.reward for m in moves))
            terminal.append(600**s.left if s.status == WON else 0)
        parents = [set() for _ in states]
        for i, row in enumerate(children):
            for j in row:
                parents[j].add(i)
        self.children, self.rewards, self.terminal = children, rewards, terminal
        self.parents = [tuple(sorted(p)) for p in parents]
        self.backward = tuple(i for i in reversed(range(len(states))) if children[i])
        self.reset = tuple(i if row else 0 for i, row in enumerate(children))
        self.zeros = tuple((0.,)*len(row) for row in children)
        self.denominator = 600**board.limit


def preferred(row):
    best = max(row)
    return tuple(j for j, q in enumerate(row) if q == best)


def written(row, a, reward, following):
    if following:
        reward += .97*max(following)
    value = row[a] + .45*(reward-row[a])
    return row[:a] + (value,) + row[a+1:]


def suffix(children, row, base, revisions):
    """Frozen epsilon .02. With 600 tickets, 12 explore and 588 exploit."""
    policy = preferred(row)
    explore, exploit = 12//len(children), 588//len(policy)
    result = 0
    for a, j in enumerate(children):
        result += (explore + (exploit if a in policy else 0))*revisions.get(j, base[j])
    return result


def endpoints(net, q, shadow):
    """Sweep MM once. Update RM only where the frozen value may have changed.

    Every direct policy change goes into a max-priority queue. A changed
    suffix can invalidate its immediate parents. All children have a larger
    number, so a state is final when popped, even when parents are shared.
    """
    base = net.terminal.copy()
    changes = {}
    for i in net.backward:
        base[i] = suffix(net.children[i], q[i], base, changes)
    dirty = {i for i, row in shadow.items() if preferred(row) != preferred(q[i])}
    initial_count = len(dirty)
    work = [-i for i in dirty]
    heapify(work)
    while work:
        i = -heappop(work)
        value = suffix(net.children[i], shadow.get(i, q[i]), base, changes)
        if value != base[i]:
            changes[i] = value
            for j in net.parents[i]:
                if j not in dirty:
                    dirty.add(j)
                    heappush(work, -j)
    mm, rm = base[0], changes.get(0, base[0])
    check(0 <= mm <= net.denominator and 0 <= rm <= net.denominator, "frozen probability")
    return (mm, rm), (initial_count, len(dirty), len(changes))


class Columns:
    """Only M chooses actions. Shadow rows see the same observations."""

    def __init__(self, net):
        self.net = net
        self.main = list(net.zeros)
        self.shadow = {}
        self.revisions = 0
        self.maximum = 0

    def put(self, i, a, *, paired=False, source=None):
        net, rows, overlay = self.net, self.main, self.shadow
        j = net.children[i][a]
        row = rows[i]
        after = written(row, a, net.rewards[i][a], rows[j])
        if paired and (source is not None or i in overlay or j in overlay):
            # Compute both updates from the two columns *before* writing M.
            b = a if source is None else source
            k = net.children[i][b]
            other = written(overlay.get(i, row), b, net.rewards[i][b], overlay.get(k, rows[k]))
            if other == after:
                overlay.pop(i, None)
            else:
                overlay[i] = other
            self.revisions += 1
            self.maximum = max(self.maximum, len(overlay))
        rows[i] = after

    def observe(self, h, i, action, left):
        if i not in self.shadow:
            return None
        right = preferred(self.shadow[i])
        if right == left:
            return None
        return (h, len(self.main[i]), sum(1 << j for j in left),
                sum(1 << j for j in right), action)


def noise(seed, tag):
    raw = sha256(f"{seed}|{tag}".encode("ascii")).digest()
    return Random(int.from_bytes(raw, "big"))


@dataclass(frozen=True, slots=True)
class Frame:
    clock: int
    horizon: int
    points: tuple[int, int]
    menus: tuple[tuple[int, ...], ...]
    resets: int
    source_age: int
    revisions: int
    max_rows: int
    live_states: int
    changed_policy: int
    visited: int
    changed_value: int


def stream(net, seed, clocks, horizons, guard, *, random_stream=noise):
    """Yield at t+h without access to any later draw or experience.

    The buffer overwrites one physical slot per real transition. It stores
    only insertion time, state and real action. There is no full tape here.
    """
    check(bool(clocks) and bool(horizons) and tuple(sorted(set(horizons))) == tuple(horizons)
          and horizons[0] > 0 and clocks[0] > 0
          and all(y > x+horizons[-1] for x, y in zip(clocks, clocks[1:])), "overlapping windows")
    behavior, address, proposal = (random_stream(seed, tag) for tag in ("behavior", "source", "alternative"))
    cols = Columns(net)
    ring, state = [], 0
    active = age = n = resets = 0
    menus = []
    for clock in clocks:
        while n < clock+horizons[-1]:
            n += 1
            if n % 128 == 0:
                guard()
            row = cols.main[state]
            best = preferred(row)
            eps = max(.04, .28/(1+(n-1)/2000))
            allowed = range(len(row)) if behavior.random() < eps else best
            a = allowed[int(behavior.random()*len(allowed))]
            next_state = net.children[state][a]
            if active:
                event = cols.observe(n-active, state, a, best)
                if event:
                    menus.append(event)
                resets += int(not net.children[next_state])
            cols.put(state, a, paired=bool(active))
            if n <= 2048:
                ring.append((n, state, a))
            else:
                ring[(n-1) % 2048] = (n, state, a)
            origin, i, b = ring[address.randrange(len(ring))]
            check(0 <= n-origin < 2048, "stale experience")
            rank = proposal.randrange(len(net.children[i])-1)
            alternative = rank + int(rank >= b)
            if n == clock:
                active, age, resets = n, n-origin, 0
                cols.put(i, alternative, paired=True, source=b)
            else:
                cols.put(i, alternative, paired=bool(active))
            state = net.reset[next_state]
            if active and n-active in horizons:
                guard()
                values, counts = endpoints(net, cols.main, cols.shadow)
                yield Frame(active, n-active, values, tuple(menus), resets, age,
                            cols.revisions, cols.maximum, len(net.backward), *counts)
        check(active == clock, "missing intervention")
        cols.shadow.clear()
        cols.maximum = cols.revisions = active = 0
        menus.clear()
