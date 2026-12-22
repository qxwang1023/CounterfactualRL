"""Display-only finite-horizon policy evaluation, independent of reachability search."""
from __future__ import annotations

from functools import lru_cache
from math import fsum

from .learn import Frozen, key, observe
from .world import ACTIONS, WON, State, step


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
