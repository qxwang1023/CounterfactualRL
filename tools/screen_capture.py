"""Prospective stages. Generate factual M, replay the two rows and seal blind queues."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from time import perf_counter

from lab.storage import digest, read
from lab.world import ROOT
from tools import screen_rank as rank
from tools.screen_dispatch import MAPS, ordered_ids, prepare, public_row, queue
from tools.screen_visible import observe, risk
from tools.write_reference import Discrete, require, trajectory


@lru_cache(maxsize=1)
def boards():
    specs = read(ROOT / "config/maps.json")
    require(tuple(specs) == MAPS, "screen map order")
    graphs = tuple(Discrete(specs[k]) for k in MAPS)
    require(tuple(g.denom for g in graphs) == rank.DENOMINATORS, "screen denominators")
    return graphs


def identities(seeds):
    require(len(seeds) == rank.BLOCK and len(set(seeds)) == rank.BLOCK, "block identities")
    for i, seed in enumerate(seeds):
        for j, name in enumerate(MAPS):
            yield i*9 + j*3, seed, name, boards()[j]


def capture(seeds, guard, *, extended=False):
    """Emit no online R data. Long-window diagnostics are a separate collection."""
    horizons = rank.HORIZONS if extended else (128,)
    ticks = (*rank.CLOCKS, *(t + horizons[-1] for t in rank.CLOCKS))
    rows, anchors, times = [], [], Counter()
    for base, seed, name, graph in identities(seeds):
        guard()
        start = perf_counter()
        before, records, anchor = trajectory(graph, seed, ticks, guard)
        times["factual"] += perf_counter()-start
        require(len(records) == 6001 and anchor["counts"]["updates"] == 12000,
                "C1 anchor length")
        anchors.append(digest(anchor))
        for step in rank.CLOCKS:
            points, choices, resets, proof, timing = observe(graph, before, records, step, horizons, guard)
            times.update(timing)
            rows.append(dict(points=[list(points[h]) for h in horizons], choices=choices,
                             resets=resets, proof=proof))
        require(len(rows) == base + 3, "position order")
        del before, records
    return dict(rows=rows, horizons=list(horizons), anchors=anchors), dict(times)


def valid_hash(value):
    return type(value) is str and len(value) == 64 and not set(value) - set("0123456789abcdef")


def validate_capture(data, *, extended=False):
    horizons = list(rank.HORIZONS) if extended else [128]
    require(set(data) == {"rows", "horizons", "anchors"} and data["horizons"] == horizons,
            "factual capture columns")
    require(len(data["rows"]) == rank.POSITIONS and len(data["anchors"]) == len(MAPS)*rank.BLOCK,
            "factual block coverage")
    require(all(valid_hash(v) for v in data["anchors"]), "factual fingerprints")
    for i, row in enumerate(data["rows"]):
        require(type(row) is dict and set(row) == {"points", "choices", "resets", "proof"},
                "visible evidence columns")
        require(valid_hash(row["proof"]) and type(row["resets"]) is int
                and 0 <= row["resets"] <= horizons[-1], "factual receipt")
        require(type(row["points"]) is list and len(row["points"]) == len(horizons),
                "M checkpoint coverage")
        den = rank.DENOMINATORS[(i % 9)//3]
        for pair in row["points"]:
            require(rank.integers(pair, 2) and all(0 <= x <= den for x in pair),
                    "M column numerators")
        public_row(i, 0, row["choices"], horizons[-1])


def projected(data, horizon):
    index = data["horizons"].index(horizon)
    result = []
    for i, row in enumerate(data["rows"]):
        mm, rm = row["points"][index]
        choices = [v for v in row["choices"] if v[0] <= horizon]
        result.append(public_row(i, mm-rm, choices, horizon))
    return result


def compare_windows(short, extended):
    require(short["anchors"] == extended["anchors"] and
            projected(short, 128) == projected(extended, 128), "short/long M alignment")
    idx = extended["horizons"].index(128)
    for a, b in zip(short["rows"], extended["rows"], strict=True):
        require(a["points"][0] == b["points"][idx], "cross-window M probabilities")


def settings(extended):
    if extended:
        return [("reverse", 128, True)] + [(str(h), h, False) for h in rank.HORIZONS if h != 128]
    return [("128", 128, False)]


def rank_block(number, data, guard, *, extended=False):
    validate_capture(data, extended=extended)
    outputs, costs = {}, {}
    for tag, h, reverse in settings(extended):
        guard()
        start = perf_counter()
        rows = projected(data, h)
        output, timing = queue(number, rows, h, reverse=reverse)
        timing["elapsed"] = perf_counter() - start
        outputs[tag] = output
        costs[tag] = timing
    return outputs, costs


def validate_queues(number, data, outputs, guard, *, extended=False, recount=True):
    require(set(outputs) == {k for k, _, _ in settings(extended)}, "queue settings")
    for tag, h, reverse in settings(extended):
        guard()
        rows = projected(data, h)
        permutation, packet = prepare(number, rows, h, reverse=reverse)
        out = outputs[tag]
        require(set(out) == {"packet", "permutation", "lotteries", "decision"} and
                out["permutation"] == permutation and out["lotteries"] == packet["lotteries"]
                and out["packet"] == digest(packet), "blind input identity")
        d = out["decision"]
        require(digest(d) == digest(rank.decide(packet)), "stored order, score, ties or selected set")
        if recount:
            for j, slot in enumerate(d["pool"]):
                row = packet["rows"][slot]
                p = risk(row["step"], row["choices"], reverse=reverse)
                require(rank.compact(p) == d["scores"]["split"][j], "independent risk")
                weight = rank.WEIGHTS[rank.stratum(row)]
                require(rank.compact(weight*p) == d["scores"]["weighted"][j], "weighted score")


def scheduled_audits(out):
    """One paid R continuation per selected slot in each rule, even across overlaps."""
    selections = {rule: ordered_ids(out, rule, 10) for rule in rank.RULES}
    d = out["decision"]
    zeros = {i for i, v in zip(d["pool"], d["scores"]["possible"], strict=True) if not v}
    selections["sentinel"] = [out["permutation"][i] for i in d["orders"]["random"] if i in zeros][:1]
    return selections
