"""Generate the observed C1 stream and submit bounded anonymous packets.

Only this controller maps block positions back to training identities. No
outcome module is needed to create or to check a seat commitment.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from time import perf_counter

from lab.storage import canonical, digest
from tools import quota_rank as rank
from tools import screen_rank as old
from tools.screen_capture import identities, projected, validate_capture
from tools.screen_visible import observe, risk
from tools.write_reference import Noise, Record, Table, alternate, origin, require

WORKER = Path(__file__).with_name("quota_rank.py")
STREAM = "quota-lottery-024-v1"
TICKETS = ("blind", "scene", "within", "random")
TICKS = old.CLOCKS
ENDS = tuple(t + rank.HORIZON for t in TICKS)


def stream(graph, seed, guard):
    """Yield each M observation *before* the next behavior draw.

    The clock, RNGs, pre-write snapshot and anchor are the original C1.
    A role-specific RNG is never constructed for an online continuation.
    """
    rng = Noise(seed)
    table = Table(graph)
    records, before = [None], {}
    state = 0
    episodes = wins = ends = sim_wins = 0
    for n in range(1, 6001):
        if n % 100 == 0:
            guard()
        pair = rng.pair()
        action, best, menu = table.act(n, state, pair)
        real = graph.rows[state][action]
        error = table.update(real)
        if n in TICKS or n in ENDS:
            before[n] = table.copy()
        slot = rng.position(n)
        source = origin(n, slot)
        sample = real if source == n else records[source].real
        proposed, words = rng.choice.pick(alternate(graph, sample))
        model = graph.rows[sample.src][proposed]
        table.update(model)
        records.append(Record(n, real, error, slot, source, sample, model, best, menu, pair, words))
        episodes += not graph.is_live[real.dst]
        wins += graph.states[real.dst][-1] == "won"
        ends += not graph.is_live[model.dst]
        sim_wins += graph.states[model.dst][-1] == "won"
        state = graph.reset[real.dst]
        if n in ENDS:
            t = n-rank.HORIZON
            require(len(records) == n+1 and table.writes == 2*n, "not at observation boundary")
            points, choices, resets, proof, times = observe(
                graph, before, records, t, (rank.HORIZON,), guard)
            row = dict(points=[list(points[rank.HORIZON])], choices=choices,
                       resets=resets, proof=proof)
            yield t, row, times
            before.clear()
    require(table.writes == 12000 and len(records) == 6001, "incomplete C1")
    counts = dict(real=6000, simulated=6000, replayed=0, updates=table.writes,
                  train_episodes=episodes, train_wins=wins, branch_starts=6000,
                  sim_wins=sim_wins, sim_terminals=ends, covered=len(table.seen))
    yield None, digest(dict(counts=counts, q=table.fingerprint(), policy=table.policy())), {}


def capture(seeds, guard):
    rows, anchors, clocks = [], [], Counter()
    for base, seed, _, graph in identities(seeds):
        guard()
        start = perf_counter()
        for when, data, times in stream(graph, seed, guard):
            if when is None:
                anchors.append(data)
            else:
                require(when == TICKS[len(rows)-base], "window order")
                rows.append(data)
                clocks.update(times)
        clocks["through_anchor"] += perf_counter()-start
    clocks["factual"] = clocks["through_anchor"] - sum(clocks[k] for k in ("project", "replay", "verify"))
    value = dict(rows=rows, horizons=[rank.HORIZON], anchors=anchors)
    validate_capture(value)
    return value, dict(clocks)


def lottery(number, tag):
    require(type(number) is int and number >= 0 and tag in TICKETS, "unknown lottery")
    key = sha256(f"{STREAM}|{number}|{tag}".encode("ascii")).digest()
    seq = list(range(rank.SCENES if tag == "scene" else rank.SIZE))
    Random(int.from_bytes(key, "big")).shuffle(seq)
    return seq


def anonymous(number, rows):
    rank.validate_rows(rows)
    require(all(old.stratum(row) == i % rank.SCENES for i, row in enumerate(rows)), "position order")
    perm = lottery(number, "blind")
    return [rows[i] for i in perm]


def offer_packet(number, rows):
    return dict(stage="assign", rows=anonymous(number, rows), scenes=lottery(number, "scene"))


def precision_packet(number, rows, allocation):
    return dict(stage="rank", rows=anonymous(number, rows), allocation=allocation,
                within=lottery(number, "within"), random=lottery(number, "random"))


def run_worker(packet, *, timeout=25):
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "LANG", "LC_ALL"}}
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "OMP_NUM_THREADS"):
        env[key] = "1"
    start = perf_counter()
    result = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", str(WORKER)],
                            cwd=WORKER.parent, env=env, input=canonical(packet).encode("ascii"),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    elapsed = perf_counter()-start
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").splitlines()[-1:]
        raise ValueError(f"isolated quota worker rejected the packet: {detail}")
    data, timer = json.loads(result.stdout), json.loads(result.stderr)
    require(result.stdout.rstrip() == canonical(data).encode("ascii")
            and result.stderr.rstrip() == canonical(timer).encode("ascii"), "noncanonical output")
    if packet["stage"] == "assign":
        require(set(timer) == {"classify_ns", "allocation_ns"}
                and set(timer["allocation_ns"]) == set(rank.CHEAP), "allocation timings")
        values = [timer["classify_ns"], *timer["allocation_ns"].values()]
    else:
        require(set(timer) == {"exact_ns", "sort_ns", "compose_ns"}, "ranking timings")
        values = list(timer.values())
    require(all(type(v) is int and v >= 0 for v in values), "invalid clock")
    timer["worker_seconds"] = elapsed
    return data, timer


def issue(number, visible, guard, *, assignment=None):
    """None selects the cheap phase. An existing commitment selects refinement."""
    guard()
    validate_capture(visible)
    rows = projected(visible, rank.HORIZON)
    packet = offer_packet(number, rows)
    if assignment is not None:
        verify_assignment(number, rows, assignment)
        packet = precision_packet(number, rows, assignment["allocation"])
    result, timer = run_worker(packet)
    guard()
    key = "allocation" if assignment is None else "decision"
    return {"packet": digest(packet), key: result}, timer


def verify_assignment(number, rows, value):
    packet = offer_packet(number, rows)
    require(set(value) == {"packet", "allocation"} and value["packet"] == digest(packet)
            and digest(value["allocation"]) == digest(rank.assign(packet)), "altered assignment")


def verify_decisions(number, rows, value, result):
    """Check after the assignment is sealed. Reconstruct the original controls."""
    verify_assignment(number, rows, value)
    packet = precision_packet(number, rows, value["allocation"])
    require(set(result) == {"packet", "decision"} and result["packet"] == digest(packet)
            and digest(result["decision"]) == digest(rank.rank(packet)), "altered precision order")
    decisions = result["decision"]
    older = old.decide(dict(rows=packet["rows"], horizon=128, reverse=False,
                            lotteries=dict(random=packet["random"], within=packet["within"],
                                           within_possible=packet["within"])))
    for name in ("history_flag", "weighted", "weighted_flag", "random"):
        require(decisions["orders"][name] == older["orders"][name], "023 parity: "+name)
    expected = []
    for slot in older["pool"]:
        row = packet["rows"][slot]
        p = risk(row["step"], row["choices"])
        if p:
            expected.append([slot, old.compact(p)])
    require(decisions["probability"] == expected, "independent probability count")


def selected(number, decision, rate=5):
    perm = lottery(number, "blind")
    return {rule: [perm[j] for j in decision["selected"][rule][str(rate)]] for rule in rank.RULES}


def prefix(seeds, guard):
    """Independent sparse real-time replay from training step zero."""
    from tools import screen_prefix as sparse
    start = perf_counter()
    rows = []
    for _, seed, name, _ in identities(seeds):
        for frame in sparse.stream(sparse.graph(name), seed, TICKS, (128,), guard):
            rows.append([frame.clock, list(frame.points), list(map(list, frame.menus)), frame.resets])
    return dict(positions=len(rows), projection=digest(rows)), dict(sparse=perf_counter()-start)


def verify_prefix(out, factual):
    records = [[TICKS[i % 3], row["points"][0], row["choices"], row["resets"]]
               for i, row in enumerate(factual["rows"])]
    require(out == dict(positions=rank.SIZE, projection=digest(records)), "prefix mismatch")
