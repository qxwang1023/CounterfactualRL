"""Cold diagnostic trajectories. No scoring, ranking or stored outcome inputs."""
from __future__ import annotations

from random import Random

from lab.learn import Learning, Trainer
from lab.storage import digest, read
from lab.world import ROOT, boards, initial
from lab.write_fork import C1, check, future_streams, paired_ranks, split
from lab.write_grid import advance, prefix
from lab.write_replay import CELLS, OnlinePath, check_bills, collect, diagnose, source_info
from tools.screen_original import forward_integer, menu_changes

CLOCKS = (1500, 3000, 4500)
WINDOWS = (16, 64, 128, 256, 512)
FRESH = 12001


def greedy_only(pending, name, seed, guard):
    """Reverse unequal exploitation menus only. Keep exploration and proposal order native.

    This *post-lock* diagnostic copies the next random state to identify the
    exploration decision without taking an extra draw on either arm.
    """
    t = pending.real
    m, r, proposal = split(pending)
    source = source_info(pending, proposal, m, r)
    spill = future_streams(m, r, seed, name, t, 0)
    left, right = OnlinePath.start(m), OnlinePath.start(r)
    check_bills(t, m, r, ("M", "R"))
    left.save(0, m)
    right.save(0, r)
    probe = Random(0)
    for h in range(1, 129):
        if h % 32 == 0:
            guard()
        check(m.real == r.real == t+h-1, "misaligned control")
        p = m.params
        probe.setstate(m.rng.getstate())
        explore = probe.random() < max(p.floor, p.epsilon / (1+m.real/p.decay))
        chosen = m.start()
        r.start(None if explore else chosen.options)
        slot = m.source.randrange(len(m.buffer))
        check(slot == r.source.randrange(len(r.buffer)), "changed physical slot")
        a, b = paired_ranks(m.replace, r.replace, spill, len(m.buffer[slot].alternatives),
                            len(r.buffer[slot].alternatives))
        left.ticks.append(m.settle(m.ask(slot, a)))
        right.ticks.append(r.settle(r.ask(slot, b)))
        check_bills(t+h, m, r, ("M", "R"))
    left.save(128, m)
    right.save(128, r)
    check(m.rng.getstate() == r.rng.getstate() and m.replace.getstate() == r.replace.getstate(),
          "incorrect stream consumption")
    return source, left, right


def score(pending, run, horizons, guard):
    source, left, right = run
    start = initial(pending.board)
    values = {}

    def visit(h, tables):
        if h:
            values[h] = {}
            for k in CELLS:
                guard()
                values[h][k] = forward_integer(start, tables[k])

    event = diagnose(pending, source, left, right, [0, *horizons], guard,
                     backwards=True, on_checkpoint=visit)
    check(sorted(values) == list(horizons), "unobserved checkpoint")
    error = max(abs(values[h][k]/600**start.left-event["points"][j][k])
                for j, h in enumerate(horizons, 1) for k in CELLS)
    check(error <= 1e-12, "diagnostic integer accuracy")
    proof = digest([event[k] for k in ("source", "first", "decision", "tapes", "end_q", "bills")])
    return values, event["first"]["action"], proof, error


def compare_right(left, right, first):
    real, simulated = [], []
    for h, (a, b) in enumerate(zip(left.ticks, right.ticks, strict=True), 1):
        check(a.query.slot == b.query.slot and a.query.inserted == b.query.inserted,
              "different provenance clocks")
        if a.real.sample != b.real.sample:
            real.append(h)
        if a.query.answer != b.query.answer:
            simulated.append(h)
    # The first *real* action split is shared. An alternative proposal may
    # already differ at that same step if the current insertion is sampled.
    check(not real or first is not None and real[0] > first, "different real path before separation")
    check(not simulated or first is not None and simulated[0] >= first, "different proposal before split")
    return [real[0] if real else None, simulated[0] if simulated else None, len(real), len(simulated)]


def at_clock(pending, name, seed, anchor, guard):
    full = collect(pending, name, seed, [0, *WINDOWS], guard, anchor=anchor)
    inverse = collect(pending, name, seed, [0, 128], guard, reverse=True)
    narrow = greedy_only(pending, name, seed, guard)
    fresh = collect(pending, name, seed, [0, 128], guard, trial=FRESH)
    check(full[0] == inverse[0] == narrow[0] == fresh[0], "paid source, answer or settlement changed")
    check(full[1].ticks[:128] == inverse[1].ticks == narrow[1].ticks, "reverse changed M")
    native, first, a, e1 = score(pending, full, WINDOWS, guard)
    back, reversed_first, b, e2 = score(pending, inverse, (128,), guard)
    other, greedy_first, c, e3 = score(pending, narrow, (128,), guard)
    resampled, fresh_first, d, e4 = score(pending, fresh, (128,), guard)
    check(greedy_first == reversed_first, "change before the first split")
    for key in ("MM", "RM"):
        check(native[128][key] == back[128][key] == other[128][key], "different M column")
    changes, m, r = menu_changes(full[1], full[2], guard)
    check(m.values() == full[1].tables[512].values(), "M did not self-replay")
    check(forward_integer(initial(pending.board), r) == native[512]["RM"], "crossed replay")
    altered = compare_right(inverse[2], narrow[2], reversed_first)
    if not any(altered):
        check(back == other, "same ordered samples with different endpoints")
    numerator = native[128]["MM"]
    return dict(native=[native[h]["MM"]-native[h]["RR"] for h in WINDOWS],
                gap=[native[h]["MM"]-native[h]["RM"] for h in WINDOWS], choices=changes,
                reverse=numerator-back[128]["RR"], greedy_only=numerator-other[128]["RR"],
                independent=numerator-resampled[128]["RR"], placebo=numerator-resampled[128]["MM"],
                fresh=resampled[128]["MM"]-resampled[128]["RR"],
                split=[first, reversed_first, fresh_first], changed=altered, proofs=[a, b, c, d],
                worst=max(e1, e2, e3, e4))


def regenerate(seeds, guard):
    """All four reconstructions complete before any comparison with a saved margin."""
    params = Learning(**read(ROOT / "config/study.json")["learning"])
    views = boards()
    rows = []
    for seed in seeds:
        for name in ("short", "medium", "long"):
            guard()
            anchor = Trainer(views[name], seed, params, C1)
            for t in CLOCKS:
                pending = prefix(anchor, t, guard)
                rows.append(at_clock(pending, name, seed, anchor, guard))
            advance(anchor, 6000, guard)
    return rows
