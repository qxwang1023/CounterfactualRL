"""A C1 tick split *after* the real write. No evaluator or look-ahead in this module."""
from __future__ import annotations

from dataclasses import dataclass
from random import Random

from .design import Method
from .learn import CAPACITY, Entry, QTable, Sample, Trainer, experience, greedy, observe, stream
from .world import WON, State, initial

C1 = Method("C", 1)
RNG_FIELDS = ("rng", "source", "replace", "priority", "continuation")


def check(test, what):
    if not test:
        raise ValueError(what)


def copy_q(source: QTable) -> QTable:
    q = QTable(source.params)
    q.rows = {k: row.copy() for k, row in source.rows.items()}
    q.covered = source.covered.copy()
    q.updates = source.updates
    return q


def q_key(s: State):
    # All experimental tables use exact time. No clock pooling in this experiment.
    return s.pose, s.left


@dataclass(frozen=True, slots=True)
class Pending:
    sample: Sample
    best: tuple[str, ...]
    options: tuple[str, ...]
    slot: int


@dataclass(frozen=True, slots=True)
class Query:
    slot: int
    inserted: int
    entry: Entry
    answer: Sample


@dataclass(frozen=True, slots=True)
class Tick:
    number: int
    real: Pending
    query: Query


def inserted_at(n: int, slot: int) -> int:
    """Slot zero holds writes 1, 2049, ... . Identity is independent of sample equality."""
    check(0 <= slot < min(n, CAPACITY), "invalid source slot")
    return n - ((n - 1 - slot) % CAPACITY)


def check_table(left: QTable, right: QTable):
    check(left.params == right.params and left.updates == right.updates, "update count or params")
    check(left.rows == right.rows and left.covered == right.covered, "Q table or coverage")
    check(left.freeze() == right.freeze(), "ordered greedy sets")


def check_trainer(left: Trainer, right: Trainer):
    """An equality gate, including unconsumed streams and replay priorities."""
    check(left.method == right.method == C1 and left.board == right.board, "non-C1 control")
    check(left.s == right.s, "environment state or reset")
    check(getattr(left, "pending", None) == getattr(right, "pending", None), "mid-tick state")
    check(left.counts() == right.counts(), "trainer counts")
    check(left.buffer == right.buffer, "replay ring")
    for name in RNG_FIELDS:
        check(getattr(left, name).getstate() == getattr(right, name).getstate(),
              f"random state {name}")
    check_table(left.q, right.q)


class Arm(Trainer):
    """The inherited replays counter counts writes, never an extra simulation charge."""

    pending: Pending | None = None

    @classmethod
    def copy_of(cls, source: Trainer):
        check(source.method == C1 and source.params.clock == "exact", "exact C1 required")
        # Pose, Board, State, Method, Learning, Pending, Sample and Entry are immutable.
        arm = cls.__new__(cls)
        arm.__dict__.update(vars(source))
        arm.q = copy_q(source.q)
        arm.buffer = source.buffer.copy()
        for name in RNG_FIELDS:
            clone = Random(0)
            clone.setstate(getattr(source, name).getstate())
            setattr(arm, name, clone)
        return arm

    def start(self, reverse_against: tuple[str, ...] | None = None) -> Pending:
        check(self.pending is None and self.sim == self.real, "unsettled tick")
        s, p = self.s, self.params
        view = observe(s)
        eps = max(p.floor, p.epsilon / (1 + self.real / p.decay))
        best = greedy(self.q.rows.get(q_key(s)), view.actions)
        options = view.actions if self.rng.random() < eps else best
        index = int(self.rng.random() * len(options))
        if reverse_against is not None and options != reverse_against:
            index = len(options) - 1 - index
        sample = experience(s, options[index])
        error = self.q.update(sample)
        self.real += 1
        self.remember(sample, error)
        slot = (self.real - 1) % CAPACITY
        check(len(self.buffer) == min(self.real, CAPACITY) and
              self.buffer[slot].sample is sample, "wrong ring insertion")
        self.pending = Pending(sample, best, options, slot)
        return self.pending

    def ask(self, slot: int, rank: int) -> Query:
        """One call consumes one charge, even if the answer will be discarded."""
        check(self.pending is not None and self.sim + 1 == self.real, "duplicate query")
        entry = self.buffer[slot]
        answer = experience(entry.sample.state, entry.alternatives[rank])
        self.starts += 1
        self.sim += 1
        self.sim_terminals += answer.after.ended
        self.sim_wins += answer.after.status == WON
        return Query(slot, inserted_at(self.real, slot), entry, answer)

    def ask_native(self) -> Query:
        slot = self.source.randrange(len(self.buffer))
        return self.ask(slot, self.replace.randrange(len(self.buffer[slot].alternatives)))

    def settle(self, query: Query, write: str = "M") -> Tick:
        move = self.pending
        check(move is not None and self.sim == self.real and write in ("M", "R"),
              "missing query or invalid write")
        check(self.buffer[query.slot] is query.entry and
              query.inserted == inserted_at(self.real, query.slot), "changed source identity")
        self.q.update(query.answer if write == "M" else query.entry.sample)
        self.replays += write == "R"
        # The real transition is still pending even if the simulated one ended too.
        self.s = move.sample.after
        if self.s.ended:
            self.episodes += 1
            self.wins += self.s.status == WON
            self.s = initial(self.board)
        self.pending = None
        check(self.starts == self.sim == self.real and self.q.updates == 2*self.real,
              "one paid simulation and two Q updates per real tick")
        return Tick(self.real, move, query)

    def bill(self):
        check(self.pending is None, "bill before settlement")
        return dict(real=self.real, charged=self.sim, used=self.sim - self.replays,
                    discarded=self.replays, replay_writes=self.replays, updates=self.q.updates)

    def tick(self, forced=None):
        check(forced is None, "no forced actions in online arms")
        move = self.start()
        self.settle(self.ask_native())
        return move.sample.action


def paired_ranks(a: Random, b: Random, spill: Random, n: int, m: int):
    """Couple two calls to choice without leaking a rejected word into the next tick.

    CPython's randbelow(n) uses the high n.bit_length() bits of one 32-bit
    word per attempt for these tiny menus. Stop the shared words at M's first
    acceptance. R may accept earlier, or finish using an independent stream.
    The two reserved-word streams thus have identical state at every boundary.
    """
    check(1 <= n <= 3 and 1 <= m <= 3, "unexpected number of alternatives")
    shift_a, shift_b = 32-n.bit_length(), 32-m.bit_length()
    right = None
    while True:
        word = a.getrandbits(32)
        check(word == b.getrandbits(32), "alternative word alignment")
        if right is None and word >> shift_b < m:
            right = word >> shift_b
        left = word >> shift_a
        if left < n:
            return left, right if right is not None else spill.randrange(m)


def paired_tick(m: Arm, r: Arm, spill: Random, *, reverse=False) -> tuple[Tick, Tick]:
    """Semantic streams for two independent online learners at the same real time."""
    check(m.real == r.real, "unaligned real clock")
    first = m.start()
    r.start(first.options if reverse else None)
    slot = m.source.randrange(len(m.buffer))
    check(slot == r.source.randrange(len(r.buffer)), "unaligned source")
    am = m.buffer[slot].alternatives
    ar = r.buffer[slot].alternatives
    i, j = paired_ranks(m.replace, r.replace, spill, len(am), len(ar))
    if reverse and am != ar:
        j = len(ar)-1-j
    return m.settle(m.ask(slot, i)), r.settle(r.ask(slot, j))


def split(pending: Arm, writes=("M", "R")):
    """Both arms independently pay for precisely the same proposed alternative."""
    check(pending.pending is not None, "snapshot must follow real insertion")
    m, r = Arm.copy_of(pending), Arm.copy_of(pending)
    a, b = m.ask_native(), r.ask_native()
    check(a == b, "different paid alternative at intervention")
    m.settle(a, writes[0])
    r.settle(b, writes[1])
    return m, r, a


def future_streams(m: Arm, r: Arm, seed: int, layout: str, event: int, trial: int):
    """Trial zero preserves the factual streams. Other trials start after the write."""
    name = f"paid-write|{layout}|{event}|{trial}|"
    if trial:
        for field, tag in (("rng", "behavior"), ("source", "source"), ("replace", "alternative")):
            for arm in (m, r):
                setattr(arm, field, stream(seed, name + tag))
    return stream(seed, name + "overflow")
