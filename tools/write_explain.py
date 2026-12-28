"""Descriptive path and frozen-state identities, separate from the planned estimator."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from tools.write_reference import ORDER, require, weights


@dataclass
class Policy:
    success: list[int]
    occupancy: list[int]
    menus: dict[int, tuple]


def integrate(g, table):
    """Exact backward values and forward visit masses on the same integer grid."""
    value = g.terminal.copy()
    flow = [0]*len(g.states)
    flow[0] = 1
    menus = {}
    for i in g.layers:
        after = g.targets[i]
        w = weights(len(after), table.best_indices(i))
        menus[i] = w
        value[i] = sum(weight*value[j] for weight, j in zip(w, after))
    for i in reversed(g.layers):
        for j, w in zip(g.targets[i], menus[i]):
            flow[j] += flow[i]*w
    total = 0
    win = 0
    for i, row in enumerate(g.states):
        if not g.is_live[i]:
            mass = flow[i]*g.powers[row[-2]]
            total += mass
            if row[-1] == "won":
                win += mass
    require(total == g.denom and win == value[0], "integer forward/backward identity")
    return Policy(value, flow, menus)


def components(g, a, b):
    """Two occupancy decompositions of a-b. Sum their numerators (denominator 2D)."""
    both = {}
    left = right = 0
    for s in g.layers:
        if a.menus[s] == b.menus[s]:
            continue
        delta = tuple(x-y for x, y in zip(a.menus[s], b.menus[s]))
        from_a = a.occupancy[s]*sum(dw*b.success[j] for dw, j in zip(delta, g.targets[s]))
        from_b = b.occupancy[s]*sum(dw*a.success[j] for dw, j in zip(delta, g.targets[s]))
        left += from_a
        right += from_b
        if from_a+from_b:
            both[s] = from_a+from_b
    require(left == right == a.success[0]-b.success[0], "frozen policy decomposition")
    return both


def state_terms(g, q, policies):
    """The training-stream gap averages the two within-row column differences."""
    terms = defaultdict(int)
    for a, b in (("MM", "MR"), ("RM", "RR")):
        for s, contribution in components(g, policies[a], policies[b]).items():
            terms[s] += contribution
    ranked = sorted((s for s in terms if terms[s]), key=lambda i: (-abs(terms[i]), i))
    top = []
    for s in ranked[:3]:
        k = g.states[s]
        visits = {name: p.occupancy[s]/g.powers[g.h-k[-2]] for name, p in policies.items()}
        top.append(dict(state=list(k), term=terms[s], best={name: list(q[name].best(s)) for name in ORDER},
                        reach=visits))
    return dict(total=sum(terms.values()), count=len(ranked), absolute=sum(map(abs, terms.values())),
                top=top)


def hybrid_terms(g, policies, mixed):
    """Real and simulated data switched separately, each order given weight 1/2."""
    fact = {k: v.success[0] for k, v in policies.items()}
    alt = {k: g.success(table) for k, table in mixed.items()}
    mm, rr = fact["MM"]+fact["RM"], fact["MR"]+fact["RR"]
    mr, rm = alt["MMR"]+alt["RMR"], alt["MRM"]+alt["RRM"]
    real = (mm-rm)+(mr-rr)
    model = (mm-mr)+(rm-rr)
    interaction = 2*(mm-mr-rm+rr)
    total = 2*(mm-rr)
    require(real+model == total, "hybrid sum")
    return dict(y={**fact, **alt}, real=real, model=model, interaction=interaction, total=total)


class Explain:
    def __init__(self, g, horizons, guard):
        self.g = g
        self.horizons = horizons
        self.guard = guard
        self.mixed = {}
        self.rows = []
        self.real_differences = self.model_differences = self.cache_differences = 0

    def __call__(self, h, q, pair):
        if not h:
            self.mixed = {i+j: q[i+i].copy() for i in "MR" for j in ("MR", "RM")}
        else:
            a, b = pair
            self.real_differences += a.real != b.real
            self.cache_differences += a.source != b.source
            self.model_differences += a.model != b.model
            for key, table in self.mixed.items():
                table.update(a.real if key[1] == "M" else b.real)
                table.update(a.model if key[2] == "M" else b.model)
        if h not in self.horizons:
            return
        self.guard()
        policies = {name: integrate(self.g, table) for name, table in q.items()}
        states = state_terms(self.g, q, policies)
        hybrid = hybrid_terms(self.g, policies, self.mixed)
        require(states["total"] == hybrid["total"], "diagnostics do not reconstruct E")
        if not self.real_differences:
            require(not self.model_differences and hybrid["total"] == 0,
                    "gap without different training experiences")
        if not self.model_differences:
            require(hybrid["model"] == hybrid["interaction"] == 0, "model-stream identity")
        self.rows.append(dict(h=h, states=states, hybrid=hybrid, real_differences=self.real_differences,
                              model_differences=self.model_differences,
                              sampled_source_differences=self.cache_differences))
