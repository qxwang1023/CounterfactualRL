"""Post-study finite-horizon policy evaluation, independent of reachability search."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from math import fsum, isclose

from .learn import Frozen, key, observe
from .world import ACTIONS, JAM, OUT, WON, State, step


def continuation(policy: Frozen, epsilon: float):
    """Return P(win | s) under the saved policy by integrating every action.

    Every nonterminal step consumes one tick, so this recursion terminates even
    when the policy waits forever or loops between physical positions.
    """
    if not 0 <= epsilon <= 1:
        raise ValueError("exploration probability must lie in [0,1]")

    @lru_cache(maxsize=4096)
    def value(s: State) -> float:
        if s.ended:
            return float(s.status == WON)
        view = observe(s)
        choices = view.actions
        best = policy.preferences.get(key(view, policy.clock), choices)
        base = epsilon / len(choices)
        extra = (1 - epsilon) / len(best)
        result = fsum((base + (extra if a in best else 0.0)) * value(step(s, a).after)
                      for a in choices)
        return min(1.0, max(0.0, result))

    return value


def after_actions(before: State, policy: Frozen, epsilon: float) -> dict[str, float]:
    value = continuation(policy, epsilon)
    return {a: value(step(before, a).after) for a in ACTIONS}


@lru_cache(maxsize=4096)
def _edges(s: State):
    view = observe(s)
    return view, {a: step(s, a).after for a in view.actions}


def terminal_mass(start: State, policy: Frozen, epsilon: float) -> dict[str, float]:
    """Forward check of the backward recursion, accumulating all terminal classes."""
    if not 0 <= epsilon <= 1:
        raise ValueError("exploration probability must lie in [0,1]")
    mass = {WON: 0.0, JAM: 0.0, OUT: 0.0}
    if start.ended:
        mass[start.status] = 1.0
        return mass
    live = {start: 1.0}
    while live:
        following = defaultdict(float)
        for state, weight in live.items():
            view, edges = _edges(state)
            best = policy.preferences.get(key(view, policy.clock), view.actions)
            if not best or any(a not in edges for a in best) or len(set(best)) != len(best):
                raise ValueError("invalid preferred actions for a reachable state")
            # Push the exploration and exploitation components separately.
            for options, fraction in ((view.actions, epsilon), (best, 1 - epsilon)):
                share = weight * fraction / len(options)
                if not share:
                    continue
                for action in options:
                    nxt = edges[action]
                    if nxt.ended:
                        mass[nxt.status] += share
                    else:
                        following[nxt] += share
        live = following
    if not isclose(fsum(mass.values()), 1, rel_tol=0, abs_tol=1e-12):
        raise ArithmeticError("probability mass was not conserved")
    return {k: min(v, 1.0) for k, v in mass.items()}
