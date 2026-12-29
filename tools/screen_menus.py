"""Exploratory paired timing of four sealed policies, using in-memory M records.

See config/screen-work-plan.json for the scope and order. A fresh --block
run checks the answers, never equality of elapsed times across machines.
"""
from __future__ import annotations

from argparse import ArgumentParser
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns, process_time_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import digest, read
from tools import screen_rank as rank
from tools import screen_seal as archive
from tools.screen_capture import identities, valid_hash
from tools.screen_protocol import fingerprint, registered
from tools.screen_visible import Tape, mask, project
from tools.write_reference import require, trajectory
from tools.write_runtime import batch

PLAN = "config/screen-work-plan.json"
FILE = "config/screen-menus.json"
RULES = ("weighted", "weighted_flag", "history_flag", "history")
WINDOW = 128


def balanced_orders(plan, count):
    require(len(plan["cycles"]) == 4 and
            all(rank.integers(row, 4) and sorted(row) == [0, 1, 2, 3] for row in plan["cycles"]),
            "malformed timing order")
    names = [tuple(RULES[i] for i in row) for row in plan["cycles"]]
    require(count > 0 and count % 4 == 0 and
            all(set(r) == set(RULES) for r in zip(*names, strict=True)) and
            len({pair for r in names for pair in zip(r, r[1:])}) == 12, "unbalanced timing order")
    return names*(count//4)


def inputs(*, train=False):
    _, design, signature = registered(train=train)
    data, seal = archive.published(design["chosen"], signature)
    plan = read(ROOT / PLAN)
    require(plan["schema"] == "menu-cost-plan/1" and plan["window"] == WINDOW and
            plan["rules"] == list(RULES) and plan["passes_per_block_and_rule"] == 1 and
            plan["clocks_ns"] == ["perf_counter_ns", "process_time_ns"], "benchmark plan")
    selection = design["chosen"]
    order = selection["secondary_blocks"]
    require(len(order) == len(set(order)) == 64, "benchmark cohort")
    jobs = list(zip(order, balanced_orders(plan, len(order)), strict=True))
    code = fingerprint([PLAN, "tools/screen_menus.py"])
    proof = digest(dict(plan=plan, code=code, registration=signature, seal=seal, jobs=jobs))
    return proof, selection["training"], jobs, data


def windows(seeds, guard):
    """Return projected rows with no training identifiers or behavior ranks."""
    rows, expected = [], []
    for _base, seed, _name, graph in identities(seeds):
        ticks = (*rank.CLOCKS, *(t+WINDOW for t in rank.CLOCKS))
        before, records, _ = trajectory(graph, seed, ticks, guard)
        for t in rank.CLOCKS:
            tape = project(graph, records, t, WINDOW)
            rows.append((before[t], tape))
            final = before[t+WINDOW].copy()
            final.update(tape.frames[-1].model)
            expected.append(graph.success(final))
        del before, records
    return rows, expected


def replay_one(before, tape: Tape, rule, group):
    graph = before.graph
    mm, rm = before.copy(), before.copy()
    mm.update(tape.answer)
    rm.update(tape.source)
    state = tape.resume
    full = rule == "weighted"
    compare = full or rule == "weighted_flag" or (rule == "history_flag" and rank.HISTORY[group] != 0)
    flag, changes = False, []
    for h, frame in enumerate(tape.frames, 1):
        real, model = frame.real, frame.model
        if compare:
            left, right = mm.best(state), rm.best(state)
            if left != right:
                menu = graph.options[state]
                row = [h, len(menu), mask(menu, left), mask(menu, right), menu.index(real.action)]
                if full:
                    changes.append(row)
                elif rank.possible((row,)):
                    flag, compare = True, False
        mm.update(real)
        mm.update(model)
        rm.update(real)
        rm.update(model)
        state = graph.reset[real.dst]
    a, b = graph.success(mm), graph.success(rm)
    score = None
    if abs(a-b)*100 < graph.denom:
        if full:
            score = rank.WEIGHTS[group]*rank.split(tape.step, changes)
        elif rule == "weighted_flag":
            score = rank.WEIGHTS[group]*flag
        elif rule == "history_flag":
            score = rank.HISTORY[group]*flag
        else:
            score = rank.HISTORY[group]
    return (a, b), changes, score


def timed(packets, rule):
    """One timed pass. All integrity checks and the two timers' summaries are outside."""
    require(rule in RULES and len(packets) == 72, "unknown timing pass")
    cpu = process_time_ns()
    start = perf_counter_ns()
    outputs = [replay_one(before, tape, rule, group) for before, tape, group in packets]
    scores = {i: entry[2] for i, entry in enumerate(outputs) if entry[2] is not None}
    order = sorted(scores, key=scores.__getitem__, reverse=True)
    wall = perf_counter_ns()-start
    return [wall, process_time_ns()-cpu], (outputs, scores, order)


def measure(number, rules, training, entry, guard):
    """Generate M once and apply four fixed policies to the identical windows."""
    sealed, features = archive.recover(number, entry)
    decision, perm = sealed["decision"], sealed["permutation"]
    rows, expected = windows(training[number*8:number*8+8], guard)
    packets = [(*rows[i], i % 9) for i in perm]
    timings, answers = {}, {}
    for rule in rules:
        guard()
        timings[rule], answers[rule] = timed(packets, rule)
    guard(probe=True)
    points = [v[0] for v in answers["weighted"][0]]
    for i, slot in enumerate(perm):
        a, b = points[i]
        require(a == expected[slot] and a-b == features[slot]["gap"] and
                answers["weighted"][0][i][1] == features[slot]["choices"], "M replay discrepancy")
    for rule, (outputs, scores, order) in answers.items():
        require([v[0] for v in outputs] == points and list(scores) == decision["pool"] and
                [rank.compact(v) for v in scores.values()] == decision["scores"][rule] and
                order == decision["orders"][rule], "changed frozen scores or order")
    return dict(number=number, order=list(rules), queue=entry["queues"]["128"],
                replay=digest(points), ns=timings)


def verify_row(raw, number, order, entry):
    require(set(raw) == {"number", "order", "queue", "replay", "ns"} and
            type(raw["number"]) is int and raw["number"] == number and raw["queue"] == entry["queues"]["128"] and
            valid_hash(raw["replay"]) and raw["order"] == list(order) and set(raw["ns"]) == set(RULES),
            "misbound timing block")
    for values in raw["ns"].values():
        require(rank.integers(values, 2) and 0 < values[0] < 150*10**9 and
                0 <= values[1] < 150*10**9, "invalid nanosecond count")


def summarize(rows):
    result = {}
    for rule in RULES:
        pairs = [row["ns"][rule] for row in rows]
        savings = [row["ns"]["weighted"][0]-v[0] for row, v in zip(rows, pairs, strict=True)]
        result[rule] = dict(wall_ns=sum(v[0] for v in pairs), process_ns=sum(v[1] for v in pairs),
                            median_saved_ns=median(savings), faster=sum(x > 0 for x in savings))
    return result


def published(bundle):
    proof, _, jobs, data = bundle
    packet = read(ROOT / FILE)
    body = packet["body"]
    require(set(packet) == {"body", "sha256"} and digest(body) == packet["sha256"] and
            set(body) == {"schema", "signature", "blocks"} and body["schema"] == "menu-cost/1" and
            body["signature"] == proof and len(body["blocks"]) == len(jobs), "work packet identity")
    for (n, order), row in zip(jobs, body["blocks"], strict=True):
        verify_row(row, n, order, data[n])
    return {row["number"]: row for row in body["blocks"]}


def main(number):
    bundle = inputs(train=number is not None)
    _, training, jobs, data = bundle
    stored = published(bundle)
    if number is None:
        return summarize(list(stored.values()))
    require(number in stored, "select a registered diagnostic block")
    with batch() as guard:
        row = measure(number, dict(jobs)[number], training, data[number], guard)
        require(stored[number]["replay"] == row["replay"], "different frozen scores")
    return row


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--block", type=int, help="replay a diagnostic block using the registered Python build")
    print(json.dumps(main(parser.parse_args().block), indent=2))
