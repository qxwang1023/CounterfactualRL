"""Table-based learning. This module has no search or diagnostic dependencies."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from random import Random
from typing import NamedTuple

from .design import Method
from .world import Board, Pose, State, WON, initial, legal, step


def stream(seed: int, name: str) -> Random:
    """Stable named streams. Independent of hash randomization and call order."""
    data = f"{seed}|{name}".encode("ascii")
    return Random(int.from_bytes(hashlib.sha256(data).digest(), "big"))


class View(NamedTuple):
    pose: Pose
    left: int
    actions: tuple[str, ...]


def observe(s: State) -> View:
    # A separate table per fixed map. No seed, episode id, label or planner hint.
    return View(s.pose, s.left, legal(s))


def key(view: View, clock: str) -> tuple[Pose, int]:
    if clock == "tail4":
        return view.pose, min(view.left, 5)
    return view.pose, view.left if clock == "exact" else -1


def greedy(row: dict[str, float] | None, choices: tuple[str, ...]) -> tuple[str, ...]:
    if not row:
        return choices
    highest = max(row.values())
    return tuple(a for a in choices if row[a] == highest)


def select(choices: tuple[str, ...], best: tuple[str, ...], epsilon: float,
           u: float, tie: float) -> str:
    pick_from = choices if u < epsilon else best
    return pick_from[int(tie * len(pick_from))]


@dataclass(frozen=True, slots=True)
class Frozen:
    clock: str
    preferences: dict[tuple[Pose, int], tuple[str, ...]]

    def act(self, view: View, epsilon: float, u: float, tie: float) -> str:
        best = self.preferences.get(key(view, self.clock), view.actions)
        return select(view.actions, best, epsilon, u, tie)

    def data(self) -> dict:
        rows = [[p.x, p.y, p.key, p.door, p.latch, left, list(best)]
                for (p, left), best in self.preferences.items()]
        return {"clock": self.clock, "rows": sorted(rows)}

    @classmethod
    def from_data(cls, data: dict) -> Frozen:
        return cls(data["clock"], {(Pose(*r[:5]), r[5]): tuple(r[6]) for r in data["rows"]})


@dataclass(frozen=True, slots=True)
class Learning:
    clock: str
    alpha: float
    gamma: float
    epsilon: float
    floor: float
    decay: int

    def __post_init__(self):
        if self.clock not in ("exact", "pooled", "tail4"):
            raise ValueError("unknown clock representation")
        if not (0 < self.alpha <= 1 and 0 <= self.gamma <= 1
                and 0 <= self.floor <= self.epsilon <= 1 and self.decay > 0):
            raise ValueError("invalid learning parameters")


class Sample(NamedTuple):
    state: State
    action: str
    reward: float
    after: State


def experience(s: State, a: str) -> Sample:
    result = step(s, a)
    return Sample(s, a, result.reward, result.after)


class QTable:
    def __init__(self, params: Learning):
        self.params = params
        self.rows: dict[tuple[Pose, int], dict[str, float]] = {}
        self.covered = set()
        self.updates = 0

    def act(self, view: View, epsilon: float, rng: Random) -> str:
        row = self.rows.get(key(view, self.params.clock))
        return select(view.actions, greedy(row, view.actions), epsilon, rng.random(), rng.random())

    def update(self, sample: Sample) -> float:
        v = observe(sample.state)
        k = key(v, self.params.clock)
        if k not in self.rows:
            self.rows[k] = dict.fromkeys(v.actions, 0.0)
        row = self.rows[k]
        self.covered.add((k, sample.action))
        target = sample.reward
        if not sample.after.ended:
            nxt = self.rows.get(key(observe(sample.after), self.params.clock))
            if nxt:
                target += self.params.gamma * max(nxt.values())
        error = target - row[sample.action]
        row[sample.action] += self.params.alpha * error
        self.updates += 1
        return error

    def freeze(self) -> Frozen:
        return Frozen(self.params.clock, {k: greedy(row, tuple(row)) for k, row in self.rows.items()})

    def values(self):
        return sorted([p.x, p.y, p.key, p.door, p.latch, left, sorted(row.items())]
                      for (p, left), row in self.rows.items())


class Entry(NamedTuple):
    sample: Sample
    alternatives: tuple[str, ...]
    priority: float


CAPACITY = 2048


class Trainer:
    """One real stream, separate from all model sampling and evaluation streams."""

    def __init__(self, board: Board, seed: int, params: Learning, method: Method = Method("A")):
        self.board, self.params = board, params
        self.rng = stream(seed, "behavior")
        self.source = stream(seed, "source")
        self.replace = stream(seed, "alternative")
        self.priority = stream(seed, "priority")
        self.continuation = stream(seed, "continuation")
        self.method = method
        self.buffer: list[Entry] = []
        self.q = QTable(params)
        self.real = self.sim = self.replays = 0
        self.episodes = self.wins = 0
        self.starts = self.sim_wins = self.sim_terminals = 0
        self.s = initial(board)

    def remember(self, sample: Sample, error: float):
        alternatives = tuple(a for a in legal(sample.state) if a != sample.action)
        if self.method.model and not alternatives:
            raise ValueError("selected map has no alternative action at this state")
        entry = Entry(sample, alternatives, abs(error))
        if len(self.buffer) < CAPACITY:
            self.buffer.append(entry)
        else:
            self.buffer[(self.real-1) % CAPACITY] = entry

    def draw(self) -> Entry:
        entry = self.source.choice(self.buffer)
        if self.method.family == "D" and self.priority.random() >= 0.15:
            for _ in range(3):
                candidate = self.priority.choice(self.buffer)
                if candidate.priority > entry.priority:
                    entry = candidate
        return entry

    def extra_updates(self, count: int, eps: float):
        continuation = None
        reverse = []
        for i in range(count):
            if self.method.family == "B":
                self.q.update(self.draw().sample)
                self.replays += 1
                continue
            if continuation is None:
                entry = self.draw()
                state = entry.sample.state
                action = self.replace.choice(entry.alternatives)
                self.starts += 1
            else:
                state = continuation
                action = self.q.act(observe(state), eps, self.continuation)
            sample = experience(state, action)
            if self.method.family == "R":
                reverse.append(sample)
                if sample.after.ended or i+1 == count:
                    for item in reversed(reverse):
                        self.q.update(item)
                    reverse.clear()
            else:
                self.q.update(sample)
            self.sim += 1
            self.sim_terminals += sample.after.ended
            self.sim_wins += sample.after.status == WON
            continuation = (sample.after if self.method.family in ("M", "R")
                            and not sample.after.ended else None)

    def tick(self, forced: str | None = None) -> str:
        p = self.params
        eps = max(p.floor, p.epsilon / (1 + self.real / p.decay))
        if forced is not None and forced not in legal(self.s):
            raise ValueError("invalid real behavior log")
        action = self.q.act(observe(self.s), eps, self.rng) if forced is None else forced
        sample = experience(self.s, action)
        error = self.q.update(sample)
        self.real += 1
        if self.method.k:
            self.remember(sample, error)
            self.extra_updates(self.method.extra(self.real) - (self.sim + self.replays), eps)
        self.s = sample.after
        if self.s.ended:
            self.episodes += 1
            self.wins += self.s.status == WON
            self.s = initial(self.board)
        return action

    def counts(self) -> dict:
        return dict(real=self.real, simulated=self.sim, replayed=self.replays,
                    updates=self.q.updates, train_episodes=self.episodes, train_wins=self.wins,
                    branch_starts=self.starts, sim_wins=self.sim_wins, sim_terminals=self.sim_terminals,
                    covered=len(self.q.covered))
