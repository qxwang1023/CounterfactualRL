"""Post-lock measurements. Never imported by the isolated queue worker."""
from __future__ import annotations

from collections import Counter
from random import Random
from time import perf_counter

from lab.storage import digest
from tools.screen_capture import identities, scheduled_audits
from tools.screen_rank import CLOCKS, POSITIONS, RULES
from tools.write_reference import ORDER, Table, key_for, replay, require, trajectory

H = 128


def choose(words, width, overflow):
    """Read this step's accepted M prefix only, then independent overflow words."""
    require(1 <= width <= 3 and words, "recorded proposal")
    shift = 32 - width.bit_length()
    for word in words:
        index = word >> shift
        if index < width:
            return index, 0
    extra = 0
    while True:
        extra += 1
        index = overflow.getrandbits(32) >> shift
        if index < width:
            return index, extra


def audit_one(graph, name, seed, t, before: Table, records, guard):
    """Actually run a selected R from the same already-paid ticket for exactly H steps."""
    started = perf_counter()
    ticket = records[t]
    require(before.writes == 2*t-1 and ticket.n == t and ticket.source == records[ticket.origin].real,
            "missing pre-model snapshot")
    table = before.copy()
    table.update(ticket.source)
    state = graph.reset[ticket.real.dst]
    overflow = Random(key_for(seed, f"paid-write|{name}|{t}|0|overflow"))
    init = perf_counter()
    first = None
    recent = []
    resets = extra = charged = 0
    for lag in range(1, H+1):
        if lag % 32 == 0:
            guard()
        n = t + lag
        observed = records[n]
        # Draws are available to the paid auditor only, after the selection seal.
        action, _, _ = table.act(n, state, observed.draws)
        if first is None and action != observed.real.action:
            first = lag
        real = graph.rows[state][action]
        table.update(real)
        recent.append(real)
        source_step = n - (n - 1 - observed.slot) % 2048
        require(source_step == observed.origin and n-2048 < source_step <= n, "audited ring source")
        source = (records[source_step].real if source_step <= t else recent[source_step-t-1])
        menu = tuple(x for x in graph.options[source.src] if x != source.action)
        pick, count = choose(observed.words, len(menu), overflow)
        extra += count
        model = graph.rows[source.src][menu[pick]]
        charged += 1
        table.update(model)
        resets += int(not graph.is_live[real.dst])
        state = graph.reset[real.dst]
    ran = perf_counter()
    require(len(recent) == charged == H and table.writes == 2*(t+H), "audited end clock")
    rr = graph.success(table)
    scored = perf_counter()
    result = [rr, first, extra, resets, table.fingerprint()]
    costs = dict(restore=init-started, continuation=ran-init, frozen=scored-ran,
                 fingerprint=perf_counter()-scored)
    return result, costs


def actual_audits(seeds, orders, guard):
    """Repeat any shared selection for each participating rule, charging each run."""
    rosters = scheduled_audits(orders["128"])
    roles = (*RULES, "sentinel")
    by_role = {role: {} for role in roles}
    times = {role: Counter() for role in roles}
    restore = 0.
    for base, seed, name, graph in identities(seeds):
        targets = [(slot, role) for slot in range(base, base+3) for role in roles
                   if slot in rosters[role]]
        if not targets:
            continue
        guard()
        start = perf_counter()
        before, records, _ = trajectory(graph, seed, CLOCKS, guard)
        restore += perf_counter() - start
        for slot, role in targets:
            t = CLOCKS[slot-base]
            result, costs = audit_one(graph, name, seed, t, before[t], records, guard)
            times[role].update(costs)
            by_role[role][slot] = result
        del before, records
    outcomes = {tag: [[i, *by_role[tag][i]] for i in rosters[tag]] for tag in roles}
    return outcomes, dict(recreate_facts=restore, by_rule={tag: dict(v) for tag, v in times.items()})


def proof(event):
    """Shared only as a serialization contract with the original learner verifier."""
    fields = ("t", "source", "first", "decision", "tapes", "end_q", "bills")
    return digest([event[k] for k in fields])


def census(seeds, guard):
    """Regenerate the full outcome grid independently of the paid audit lists.

    The observed column and the full grid are reconciled only after this pass.
    The few positions outside the pool are retained for threshold diagnostics.
    """
    counters = Counter()
    anchors, rows = [], []
    for base, seed, name, g in identities(seeds):
        guard()
        start = perf_counter()
        before, facts, anchor = trajectory(g, seed, CLOCKS, guard)
        counters["recreate_facts"] += perf_counter()-start
        anchors.append(digest(anchor))
        for step in CLOCKS:
            resets = 0

            def after(h, tables, pair):
                nonlocal resets
                if h:
                    resets += int(not g.is_live[pair[1].real.dst])

            start = perf_counter()
            event = replay(g, name, seed, step, before[step], facts, [0, H], guard, observe=after)
            counters["four_cells"] += perf_counter() - start
            end = event["numerator"][H]
            values = [end[k] for k in ORDER]
            first = event["first"]["action"]
            if first is None:
                require(end["MM"] == end["MR"] and end["RM"] == end["RR"], "unsplit columns")
            require(event["bills"][1]["R"] == dict(real=step+H, charged=step+H, used=step+H-1,
                    discarded=1, replay_writes=1, updates=2*(step+H)), "R census charges")
            rows.append(dict(values=values, first=first, extra=event["extra"], resets=resets,
                             q=event["end_q"]["RR"], proof=proof(event)))
        require(len(rows) == base+3, "census order")
        del before, facts
    return dict(anchors=anchors, rows=rows), dict(counters)


def compare_census(grid, factual, audits):
    require(grid["anchors"] == factual["anchors"] and len(grid["rows"]) == POSITIONS, "C1 identity")
    for row, seen in zip(grid["rows"], factual["rows"], strict=True):
        mm, _, rm, _ = row["values"]
        require([mm, rm] == seen["points"][0], "factual column changed")
        if not seen["choices"]:
            require(row["first"] is None, "unseen split")
    for tag, selected in audits.items():
        for i, *actual in selected:
            row = grid["rows"][i]
            expected = [row["values"][3], row["first"], row["extra"], row["resets"], row["q"]]
            require(actual == expected, "selected R differs from census: " + tag)
