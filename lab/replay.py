"""Trajectories, one-based decision indices and deterministic interventions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .world import ACTIONS, VERSION, Board, State, Transition, boards, initial, legal, step
from .oracle import Oracle


@dataclass(frozen=True, slots=True)
class Trace:
    states: tuple[State, ...]
    actions: tuple[str, ...]
    transitions: tuple[Transition, ...]

    @property
    def last(self) -> State:
        return self.states[-1]

    @property
    def outcome(self) -> str:
        return self.last.status if self.last.ended else "unfinished"

    def export(self, seed: int = 0) -> dict:
        if self.states[0] != initial(self.last.board):
            raise ValueError("export a full episode from the initial state")
        return {"environment": VERSION, "board": self.last.board.data(),
                "seed": seed, "actions": list(self.actions),
                "states": [s.data() for s in self.states]}


def play(s: State, actions: Iterable[str]) -> Trace:
    states, used, transitions = [s], [], []
    for action in actions:
        if s.ended:
            break
        change = step(s, action)
        used.append(action)
        transitions.append(change)
        s = change.after
        states.append(s)
    return Trace(tuple(states), tuple(used), tuple(transitions))


def restore(data: dict) -> Trace:
    if data.get("environment") != VERSION or type(data.get("seed")) is not int:
        raise ValueError("unknown version or seed")
    board = Board.from_dict(data["board"])
    actions = data["actions"]
    if type(actions) is not list or len(actions) > board.limit or any(a not in ACTIONS for a in actions):
        raise ValueError("bad action sequence")
    trace = play(initial(board), actions)
    if trace.export(data["seed"]) != data:
        raise ValueError("snapshot mismatch or actions after termination")
    return trace


def diagnose(trace: Trace, oracle: Oracle) -> list[dict]:
    """Distinguish a loss of feasibility from a later visible failure."""
    rows = []
    for t, (s, action, nxt) in enumerate(zip(trace.states, trace.actions, trace.states[1:]), 1):
        choices = [a for a in legal(s) if a != action and oracle.feasible(step(s, a).after)]
        before, after = oracle.distance(s), oracle.distance(nxt)
        if not oracle.feasible(s):
            kind = "already_unreachable"
        elif not oracle.feasible(nxt):
            kind = "critical" if choices else "no_alternative"
        elif nxt.pose == s.pose:
            kind = "neutral"
        elif after + 1 > before:
            kind = "recoverable"
        else:
            kind = "progress"
        rows.append(dict(t=t, action=action, kind=kind, left=nxt.left,
                         before=before, after=after, alternatives=choices))
    return rows


def critical(trace: Trace, oracle: Oracle) -> int | None:
    return next((row["t"] for row in reversed(diagnose(trace, oracle))
                 if row["kind"] == "critical"), None)


def branch(trace: Trace, t: int, action: str, oracle: Oracle) -> tuple[Trace, Trace]:
    """Return full traces including the unchanged prefix. No completion of a spent suffix."""
    if not 1 <= t <= len(trace.actions):
        raise ValueError("t must be a one-based action index")
    prefix = trace.actions[:t - 1]
    s = trace.states[t - 1]
    nxt = step(s, action).after

    def attach(rest):
        tail = play(s, (action, *rest))
        return Trace(trace.states[:t - 1] + tail.states, prefix + tail.actions,
                     trace.transitions[:t - 1] + tail.transitions)

    return attach(trace.actions[t:]), attach(oracle.plan(nxt) or ())


def cases() -> list[dict]:
    board = boards()["short"]
    examples = [
        ("wrong", "无法挽回", "E S PICK E N E E OPEN", 2, "N"),
        ("detour", "可恢复", "E N PICK E S S N S N S N S N E E OPEN", 6, "E"),
        ("equal", "改了也一样", "E W E N PICK E S E E OPEN E E", 2, "WAIT"),
    ]
    return [dict(id=name, label=label, source="manual", t=t, alt=alt,
                 trace=play(initial(board), actions.split()))
            for name, label, actions, t, alt in examples]
