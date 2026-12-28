"""Supplementary checks of complete policies and all three terminal probabilities.

This numerical path uses the environment's transition interface and sends integer
mass forward from the entrance. The rollout and backward reference are supplied
by write_reference. A memo entry is specific to one board and a full vector of
greedy action sets, regardless of whether its win probability is distinctive.
"""
from __future__ import annotations

from functools import lru_cache

from lab import world
from lab.storage import digest, read
from tools.write_reference import Discrete, ORDER, replay, require, trajectory


def identify(state):
    p = state.pose
    return p.x, p.y, p.key, p.door, p.latch, state.left, state.status


def mask(row):
    high = max(row)
    return sum(1 << i for i, value in enumerate(row) if value == high)


def coefficients(count, best):
    """Precompute all legal nonempty masks in one row using integer shares."""
    require(1 <= best < 1 << count and 12 % count == 0 and 588 % best.bit_count() == 0,
            "invalid greedy mask or row width")
    values = tuple(12//count + (588//best.bit_count() if best & (1 << i) else 0)
                   for i in range(count))
    require(sum(values) == 600, "action weights")
    return values


class Transport:
    """Build a second edge list using the ordinary environment and a new state order."""

    def __init__(self, board, reference):
        pending = [world.initial(board)]
        reached = set(pending)
        for state in pending:
            for action in world.legal(state):
                child = world.step(state, action).after
                if child not in reached:
                    reached.add(child)
                    pending.append(child)
        require(set(map(identify, reached)) == set(reference.states), "reachable map states")
        states = sorted((v for v in reached if not v.ended), key=lambda v: (-v.left, identify(v)))
        require(states[0] == pending[0], "start state")
        identifiers = {s: i for i, s in enumerate(states)}
        self.den = 600**board.limit
        self.refs = [reference.id[identify(s)] for s in states]
        self.idx = {ref: i for i, ref in enumerate(self.refs)}
        self.transitions = []
        self.menus = []
        self.routes = []
        labels = {world.WON: -3, world.JAM: -2, world.OUT: -1}
        for i, s in enumerate(states):
            ref = self.refs[i]
            actions = world.legal(s)
            require(actions == reference.options[ref], "environment action order")
            self.menus.append(actions)
            targets = {}
            outcomes = []
            for action in actions:
                edge = world.step(s, action)
                child = edge.after
                compare = reference.rows[ref][action]
                require(compare.src == ref and child.left == s.left-1 and
                        identify(child) == reference.states[compare.dst] and
                        compare.reward == edge.reward, "environment transition")
                if child.ended:
                    dest = labels[child.status]
                    extension = 600**child.left
                else:
                    dest = identifiers[child]
                    require(dest > i, "time ordering")
                    extension = 1
                targets[action] = (edge.reward, dest)
                outcomes.append((dest, extension))
            self.transitions.append(targets)
            possibilities = [None]
            for best in range(1, 1 << len(actions)):
                shares = coefficients(len(actions), best)
                routes = [(dest, multiplier*share)
                          for (dest, multiplier), share in zip(outcomes, shares, strict=True)]
                possibilities.append(routes)
            self.routes.append(possibilities)
        # Bound the lifetime of this cache to one map job.
        self.evaluate = lru_cache(maxsize=4096)(self.forward)

    def forward(self, policy):
        require(len(policy) == len(self.routes), "incomplete policy")
        mass = [0]*(len(self.routes)+3)
        mass[0] = 1
        for i, best in enumerate(policy):
            require(0 < best < len(self.routes[i]), "invalid frozen mask")
            for dest, multiplier in self.routes[i][best]:
                mass[dest] += mass[i]*multiplier
        values = tuple(mass[-3:])
        require(min(values) >= 0 and sum(values) == self.den, "three terminal outcomes")
        return values


class Shadow:
    """Start just before the paid write and reconstruct each later TD target."""

    def __init__(self, engine, source):
        self.engine = engine
        self.values = [list(source.values[ref]) if ref in source.values else [0.]*len(actions)
                       for ref, actions in zip(engine.refs, engine.menus, strict=True)]
        self.policy = bytearray(mask(row) for row in self.values)
        self.writes = source.writes

    def apply(self, event):
        engine = self.engine
        i = engine.idx[event.src]
        a = engine.menus[i].index(event.action)
        reward, dest = engine.transitions[i][event.action]
        require(event.reward == reward, "training transition reward")
        expected = reward
        if dest >= 0:
            expected += .97*max(self.values[dest])
        row = self.values[i]
        row[a] += .45*(expected-row[a])
        self.policy[i] = mask(row)
        self.writes += 1

    def validate(self, original, expected, touched):
        require(original.writes == self.writes == expected, "update clock")
        for ref in touched:
            require(self.values[self.engine.idx[ref]] == original.values[ref], "independent update")

    def measure(self):
        return self.engine.evaluate(bytes(self.policy))


def difference(row):
    a, b, c, d = row
    return a+c-b-d


def intermediate(series, den):
    """Describe half steps separately. Each completed step has a single intermediate frame."""
    require(len(series) == 1025, "short trajectory")
    gap = [abs(difference(row)) for row in series]
    high = [10*x >= den for x in gap]
    frames = range(1, len(high), 2)
    temporary = [j for j in frames if high[j] and not high[j-1] and not high[j+1]]
    return dict(temporary=len(temporary), first=(temporary[0]+1)//2 if temporary else None,
                inside=sum(high[1::2]), complete=sum(high[::2]),
                extra_peak=max(gap) - max(gap[::2]))


class Observation:
    def __init__(self, transport, prefix, ticket, horizons, full, guard):
        self.transport = transport
        self.horizons, self.full, self.guard = horizons, full, guard
        self.arms = {k: Shadow(transport, prefix) for k in ORDER}
        self.step = ticket.n
        self.results = {}
        self.series = []
        for k, q in self.arms.items():
            q.apply(ticket.model if k[0] == "M" else ticket.source)

    def capture(self, h):
        outcomes = [self.arms[k].measure() for k in ORDER]
        win = [row[0] for row in outcomes]
        if self.full:
            self.series.append(win)
        if h in self.horizons:
            self.results[h] = dict(win=win, jam=[row[1] for row in outcomes],
                                   timeout=[row[2] for row in outcomes])

    def __call__(self, h, tables, pair):
        if h % 16 == 0:
            self.guard()
        if h:
            require(pair[0].n == pair[1].n == self.step+h, "record clock")
            for stage in ("real", "model"):
                for k, arm in self.arms.items():
                    event = getattr(pair[int(k[1] == "R")], stage)
                    arm.apply(event)
                if self.full and stage == "real":
                    self.capture(None)
        for k, arm in self.arms.items():
            if h in self.horizons:
                touched = tables[k].values.keys()
            else:
                tick = pair[int(k[1] == "R")]
                touched = (tick.real.src, tick.model.src)
            arm.validate(tables[k], 2*(self.step+h), touched)
        if self.full or h in self.horizons:
            self.capture(h)

    def finish(self, detail):
        require(set(self.results) == set(self.horizons), "missing observations")
        for h, row in self.results.items():
            require(row["win"] == [detail["numerator"][h][k] for k in ORDER],
                    "reference and forward probability")
            require(sum(map(difference, row.values())) == 0, "terminal contrast")
        if self.full:
            require(all(self.series[2*h] == self.results[h]["win"] for h in self.horizons),
                    "mixed half and full steps")
        return self.results, self.series


def calculate(p, name, seed, full, guard):
    board = read(world.ROOT / "config/maps.json")[name]
    reference = Discrete(board)
    flow = Transport(world.Board.from_dict(board), reference)
    horizons = p["horizons"]
    before, records, _ = trajectory(reference, seed, p["interventions"], guard)
    measured = {}
    try:
        for t in p["interventions"]:
            guard()
            sink = Observation(flow, before[t], records[t], horizons, full, guard)
            result = replay(reference, name, seed, t, before[t], records, horizons, guard,
                            observe=sink, details=False)
            measured[t] = sink.finish(result)
        info = flow.evaluate.cache_info()
        require(info.hits + info.misses == 4*len(measured)*(1025 if full else len(horizons)),
                "coverage of requested frozen policies")
        work = dict(recomputed=info.misses, reused=info.hits, states=len(flow.routes))
        return flow.den, measured, work
    finally:
        flow.evaluate.cache_clear()
        del flow.evaluate


def terms(win, jam, den):
    """Signed components of |E_win|, with denominator 2 * den throughout."""
    require(len(win) == len(jam) == 4 and all(type(a) is int and type(b) is int and
            min(a,b) >= 0 and a+b <= den for a, b in zip(win, jam, strict=True)),
            "terminal probabilities")
    e, j = difference(win), difference(jam)
    t = -e-j
    d = 2*(win[0]-win[3])
    sign = (e > 0) - (e < 0)
    a, b = -sign*j, -sign*t
    require(a+b == abs(e), "signed contributions")
    return dict(error=e, jam=j, timeout=t, jam_term=a, timeout_term=b,
                high=abs(e)*10 >= den, miss=abs(d)*10 >= den and abs(d-e)*50 < den,
                hidden=abs(e)*50 < den <= abs(j)*10)


def compact(measured, den, primary):
    result = {}
    for t, (values, frames) in measured.items():
        event = dict(jam=values[primary]["jam"])
        if frames:
            event.update(half_and_whole=digest(frames), intermediate=intermediate(frames,den))
        result[t] = event
    return result
