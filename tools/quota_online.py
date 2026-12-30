"""Post-seal audit execution. Charge each rule separately, including overlaps."""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from lab.storage import canonical, digest
from tools import quota_rank as rank
from tools import screen_rank as old
from tools.quota_blind import selected
from tools.screen_batch import proof_shape
from tools.screen_capture import identities
from tools.screen_online import audit_one
from tools.write_reference import require, trajectory

WORKER = Path(__file__).with_name("quota_census.py")


def roles_for_slot(rosters, number, slot):
    """Rotate the order of independent executions for a shared position."""
    names = [key for key in rank.RULES if slot in rosters[key]]
    if names:
        start = (number+slot) % len(names)
        names = names[start:] + names[:start]
    return names


def audit(seeds, number, decision, guard):
    rosters = selected(number, decision)
    count = len(rosters[rank.PRIMARY])
    require(set(rosters) == set(rank.RULES) and all(len(set(row)) == len(row) == count
            for row in rosters.values()), "unequal audit counts")
    costs = {name: Counter(restore=0., continuation=0., frozen=0., fingerprint=0.) for name in rosters}
    outputs = {name: {} for name in rosters}
    recreation = 0.
    for base, seed, name, graph in identities(seeds):
        jobs = [(i, key) for i in range(base, base+3) for key in roles_for_slot(rosters, number, i)]
        if not jobs:
            continue
        guard()
        now = perf_counter()
        before, records, _ = trajectory(graph, seed, old.CLOCKS, guard)
        recreation += perf_counter()-now
        for slot, key in jobs:
            t = old.CLOCKS[slot-base]
            # The factual M path is shared. Each call makes a fresh R table,
            # consumes its own continuation and evaluates its own endpoint.
            result, cost = audit_one(graph, name, seed, t, before[t], records, guard)
            outputs[key][slot] = [slot, *result]
            costs[key].update(cost)
        del before, records
    rows = {key: [outputs[key][i] for i in order] for key, order in rosters.items()}
    return rows, dict(recreate_facts=recreation, by_rule={k: dict(v) for k, v in costs.items()})


def verify_audits(number, decision, actual):
    rosters = selected(number, decision)
    require(type(actual) is dict and set(rosters) == set(actual), "audit coverage")
    common = {}
    for tag, order in rosters.items():
        require(type(actual[tag]) is list and all(type(row) is list and len(row) == 6
                for row in actual[tag]), "audit row shape")
        require([row[0] for row in actual[tag]] == order, "wrong roster")
        for i, *proof in actual[tag]:
            require(type(i) is int, "audit position")
            proof_shape(proof, old.DENOMINATORS[(i % 9)//3])
            require(common.setdefault(i, proof) == proof, "inconsistent repeated audits")


def isolated_census(seeds, guard):
    """Allow only a fresh interpreter and the training panel through this boundary."""
    guard()
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "LANG", "LC_ALL"}}
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "OMP_NUM_THREADS"):
        env[key] = "1"
    start = perf_counter()
    deadline = 147
    if hasattr(guard, "elapsed"):
        deadline = max(.1, deadline-guard.elapsed())
    child = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", str(WORKER)],
                           cwd=WORKER.parent, input=canonical(seeds).encode("ascii"), env=env,
                           timeout=deadline, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    wall = perf_counter()-start
    guard()
    if child.returncode:
        reason = child.stderr.decode("utf-8", "replace").splitlines()[-2:]
        raise ValueError(f"census process failed: {reason}")
    grid, costs = json.loads(child.stdout), json.loads(child.stderr)
    require(child.stdout.rstrip() == canonical(grid).encode() and
            child.stderr.rstrip() == canonical(costs).encode() and
            set(costs) == {"recreate_facts", "four_cells", "worker_peak_mib"}, "census receipt")
    costs["worker_seconds"] = wall
    return grid, costs


def prefix(seeds, guard):
    """Independent sparse real-time replay from training step zero."""
    from tools.screen_prefix import graph, stream
    start = perf_counter()
    rows = []
    for _, seed, name, _ in identities(seeds):
        for frame in stream(graph(name), seed, old.CLOCKS, (128,), guard):
            rows.append([frame.clock, list(frame.points), list(map(list, frame.menus)), frame.resets])
    return dict(positions=len(rows), projection=digest(rows)), dict(sparse=perf_counter()-start)


def verify_prefix(out, factual):
    records = [[old.CLOCKS[i % 3], row["points"][0], row["choices"], row["resets"]]
               for i, row in enumerate(factual["rows"])]
    require(out == dict(positions=rank.SIZE, projection=digest(records)), "prefix mismatch")
