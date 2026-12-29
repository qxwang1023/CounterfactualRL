"""Post-audit explanation of a frozen success difference and its ordered experience paths."""
from __future__ import annotations

from tools.screen_visible import factor, observe, risk
from tools.write_reference import ORDER, replay, require, trajectory


def moves(graph, table, s):
    legal = graph.options[s]
    best = table.best(s)
    result = [12//len(legal) + (588//len(best) if a in best else 0) for a in legal]
    require(sum(result) == 600 and min(result) > 0, "invalid frozen distribution")
    return result


def explain(graph, left, right):
    """Exact occupancy under left times one-step advantage against right.

    No division until display. The prefix count uses 600**elapsed and the
    remaining suffix uses 600**time_left. Every term shares one denominator.
    """
    reach = [0]*len(graph.states)
    reach[0] = 1
    future = graph.terminal.copy()
    for i in graph.layers:
        future[i] = sum(w*future[child] for w, child in
                        zip(moves(graph, right, i), graph.targets[i], strict=True))
    terms = []
    for i in reversed(graph.layers):
        options = graph.targets[i]
        weights = moves(graph, left, i)
        value = 0
        for w, child in zip(weights, options, strict=True):
            reach[child] += reach[i]*w
            value += w*future[child]
        delta = reach[i]*(value-future[i])
        if left.best(i) != right.best(i):
            terms.append([i, reach[i], value-future[i], delta])
        else:
            require(not delta, "same policy with a nonzero local contribution")
    terminal = sum(reach[i]*graph.powers[s[-2]] for i, s in enumerate(graph.states) if not graph.is_live[i])
    require(terminal == graph.denom, "left terminal mass")
    diff = graph.success(left)-graph.success(right)
    require(sum(t[3] for t in terms) == diff, "occupancy decomposition identity")
    ordered = sorted(terms, key=lambda t: (-abs(t[3]), t[0]))
    leading = None
    if ordered:
        i, count, advantage, value = ordered[0]
        remain = graph.states[i][-2]
        leading = dict(state=list(graph.states[i]), prefix_count=count, suffix_difference=advantage,
                       numerator=value, left=list(left.best(i)), right=list(right.best(i)),
                       reach=count/graph.powers[graph.h-remain],
                       advantage_pp=100*advantage/graph.powers[remain])
    return dict(numerator=diff, policy_differences=len(terms),
                nonzero=sum(t[3] != 0 for t in terms), positive=sum(max(0, t[3]) for t in terms),
                negative=sum(min(0, t[3]) for t in terms), leading=leading)


def row_log(graph, state, before, initial, pairs, final):
    """Which updates touched the largest RM versus RR contribution?"""
    events = []
    for column, key in enumerate(("RM", "RR")):
        table = before.copy()
        def add(transition, lag, kind):
            if transition.src != state:
                table.update(transition)
                return
            action = transition.action
            old = table.row(state)[action]
            boot = table.maximum(transition)
            greedy = list(table.best(state))
            table.update(transition)
            events.append(dict(cell=key, lag=lag, kind=kind, action=action, reward=transition.reward,
                               before=old, after=table.row(state)[action], bootstrap=boot,
                               best_before=greedy, best_after=list(table.best(state))))
        add(initial.source, 0, "paid_replay")
        for h, pair in enumerate(pairs, 1):
            add(pair[column].real, h, "real")
            add(pair[column].model, h, "model")
        require(table.fingerprint() == final[key].fingerprint(), "critical-state table replay")
    return dict(state=list(graph.states[state]), initial=before.row(state), touched=events,
                final={key: final[key].row(state) for key in ("RM", "RR")})


def path_summary(g, ticks):
    apart = real = simulated = sources = 0
    reunion = None
    for h, (left, right) in enumerate(ticks, 1):
        if g.reset[left.real.dst] != g.reset[right.real.dst]:
            apart += 1
        elif apart and reunion is None:
            reunion = h
        real += left.real != right.real
        simulated += left.model != right.model
        sources += left.source != right.source
    return [apart, reunion, real, simulated, sources]


def trace(g, name, seed, step, guard):
    """Rebuild one position from scratch, with no saved answer or selected score."""
    before, facts, _ = trajectory(g, seed, (step, step+128), guard)
    points, choices, resets, _, _ = observe(g, before, facts, step, (128,), guard)
    pairs = []
    final = {}

    def capture(h, tables, pair):
        if h:
            require(pair[0].origin == pair[1].origin and pair[0].slot == pair[1].slot, "pair identity")
            pairs.append(pair)
        if h == 128:
            final.update(tables)

    run = replay(g, name, seed, step, before[step], facts, list(range(129)), guard, observe=capture)
    end = run["numerator"][128]
    require(len(pairs) == 128 and points[128] == (end["MM"], end["RM"]), "changed M evidence")
    profiles = [[run["numerator"][h][k] for k in ORDER] for h in range(129)]
    for h, (mm, mr, rm, rr) in enumerate(profiles):
        if run["first"]["action"] is None or h < run["first"]["action"]:
            require(mm == mr and rm == rr, "early separation")
    guard()
    effects = {}
    for key, a, b in (("direct", "MM", "RM"), ("paths", "RM", "RR"), ("online", "MM", "RR")):
        effects[key] = explain(g, final[a], final[b])
    require(effects["direct"]["numerator"] + effects["paths"]["numerator"] ==
            effects["online"]["numerator"], "signed path decomposition")
    top = effects["paths"]["leading"]
    updates = (row_log(g, g.id[tuple(top["state"])], before[step], facts[step], pairs, final)
               if top else None)
    coordinates = {}
    def index(i):
        return coordinates.setdefault(i, len(coordinates))
    def frame(transition):
        return [index(transition.src), transition.action, index(transition.dst)]

    steps = []
    for left, right in pairs:
        steps.append([left.slot, left.origin, frame(left.real), frame(right.real),
                      frame(left.source), frame(right.source), frame(left.model), frame(right.model)])
    counted = []
    for lag, width, m, r, action in choices:
        common, total = factor(width, m, r, action, step+lag)
        src = pairs[lag-1][0].real.src
        counted.append(dict(lag=lag, common=common, compatible=total, legal=list(g.options[src]),
                            best_m=[v for i, v in enumerate(g.options[src]) if m >> i & 1],
                            best_rm=[v for i, v in enumerate(g.options[src]) if r >> i & 1],
                            chosen=g.options[src][action]))
    require(sum(not g.is_live[v[0].real.dst] for v in pairs) == resets, "M reset count")
    require(run["bills"][-1]["M"]["charged"] == run["bills"][-1]["R"]["charged"] == step+128,
            "paired cost")
    return dict(map=name, seed=seed, step=step, denominator=g.denom, choices=choices,
                p=str(risk(step, choices)), compatible=counted,
                ticket=run["source"], first=run["first"], decision=run["decision"],
                bills=[run["bills"][0], run["bills"][-1]], extra_words=run["extra"],
                changes=path_summary(g, pairs), final_tables=run["end_q"], tapes=run["tapes"],
                profiles=profiles, states=[list(g.states[i]) for i in coordinates],
                frames=steps, explanation=effects, critical_updates=updates)
