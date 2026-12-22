"""Independent post-training evidence for an individual historical action."""
from __future__ import annotations

from .learn import Frozen, observe
from .measure import rollout, uniforms
from .oracle import Oracle
from .replay import Trace, branch, diagnose, play
from .world import ACTIONS, WON, Board, State, initial, legal, step

DIAGNOSTIC_SAMPLES = 96
TAPE_SEED = 913


def diagnostic_draws(horizon):
    return uniforms(TAPE_SEED, DIAGNOSTIC_SAMPLES, horizon, "intervention")


def policy_at(result: dict, axis: str) -> Frozen:
    """Select the policy at the exact endpoint of the requested budget axis."""
    end = result["views"][axis][-1]
    if end == len(result["points"])-1:
        return Frozen.from_data(result["policy"])
    n = str(result["points"][end]["real"])
    if n not in result.get("other_endpoints", {}):
        raise ValueError("this historical record did not store the alternative endpoint")
    return Frozen.from_data(result["other_endpoints"][n])


def episodes(board: Board, result: dict, cfg: dict, axis: str):
    """Recreate the exact frozen evaluation episodes, never a training trajectory."""
    policy = policy_at(result, axis)
    noise = uniforms(result["seed"], cfg["episodes"], board.limit)
    s = initial(board)
    traces = [play(s, rollout(s, policy, cfg["eval_epsilon"], tape)) for tape in noise]
    point = result["points"][result["views"][axis][-1]]
    if (sum(tr.outcome == WON for tr in traces) != point["wins"]
            or sum(len(tr.actions) for tr in traces) != point["evaluation_steps"]):
        raise ValueError("frozen policy does not reproduce saved evaluation")
    return traces


def outcomes(s: State, policy: Frozen, epsilon: float, tape) -> tuple[bool, ...]:
    answers = []
    for noise in tape:
        current = s
        for u, tie in noise:
            if current.ended:
                break
            action = policy.act(observe(current), epsilon, u, tie)
            current = step(current, action).after
        if not current.ended:
            raise ValueError("diagnostic tape too short")
        answers.append(current.status == WON)
    return tuple(answers)


def compare(trace: Trace, t: int, oracle: Oracle, policy: Frozen, epsilon: float, tape) -> dict:
    """One sample index denotes one shared random path across all seven interventions."""
    if not 1 <= t <= len(trace.actions):
        raise ValueError("action index is one-based")
    before = trace.states[t-1]
    original = trace.actions[t-1]
    next_states = {a: step(before, a).after for a in ACTIONS}
    cache = {s: outcomes(s, policy, epsilon, tape) for s in set(next_states.values())}
    old = cache[next_states[original]]
    candidates = {}
    for a, after in next_states.items():
        same, plan = branch(trace, t, a, oracle)
        wins = cache[after]
        candidates[a] = dict(
            legal=a in legal(before), suffix=same.outcome, changed=same.outcome != trace.outcome,
            viable=oracle.feasible(after), distance=oracle.distance(after), left=after.left,
            same_state=after == next_states[original],
            plan=list(plan.actions[t:]) if oracle.feasible(after) else None,
            wins=sum(wins), n=len(wins),
            gains=sum(now and not prev for prev, now in zip(old, wins)),
            losses=sum(prev and not now for prev, now in zip(old, wins)),
        )
    return dict(decision=diagnose(trace, oracle)[t-1], candidates=candidates)
