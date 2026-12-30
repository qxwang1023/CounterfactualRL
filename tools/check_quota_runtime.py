"""Check the 024 JavaScript verifier against coordinate dynamics and integer draws.

Run without a site path. The only seeded stream exercised here is historical.
"""
from __future__ import annotations

from hashlib import sha256
from math import inf, nextafter
import json
import os
from pathlib import Path
from struct import pack
import subprocess
import sys

if __package__:
    from . import check_quota_cold as cold
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_cold as cold

f = cold.f
SEED_023 = 8420001


def decimals():
    values = [0., -0., .45, .97, .99, .28, -.01, 1e-4, 1e-5, 1e16, 1e20, 1e21, 1e-101,
              sys.float_info.min, sys.float_info.max, sys.float_info.epsilon]
    # Include subnormals, the threshold for scientific notation and adjacent binary64 values.
    for e in range(-1074, 1024, 7):
        values.append(2.**e)
    for value in values:
        for x in (value, -value):
            for y in (nextafter(x, -inf), x, nextafter(x, inf)):
                if abs(y) != inf:
                    yield [pack(">d", y).hex(), repr(y)]


def sequence(label):
    source = cold.noise(SEED_023, label)
    sizes = [1, 2, 3, 4, 8, 9, 71, 127, 128, 2047, 2048]
    return f.key([[source.getrandbits(32), int(source.random()*2**53), source.randrange(sizes[i % len(sizes)])]
                  for i in range(2101)])


def metric(room, guard):
    seen = {room.start}
    states = [room.start]
    edges = []
    for state in states:
        guard()
        for move in room.moves(state).values():
            edges.append(move)
            child = move[3]
            if child[-1] == "live" and child not in seen:
                seen.add(child)
                states.append(child)
    cases = []
    for k in range(13):
        guard()
        q, masks = {}, []
        for j, state in enumerate(states):
            moves = room.moves(state)
            if k and (j+k) % 7:
                row = q[state] = {}
                for i, action in enumerate(moves):
                    number = (13*k+7*j+(k+3)*i) % 9
                    row[action] = float(i == k-1) if k <= 3 else (number-4)/8
            greedy = cold.greedy(room, q, state)
            mask = sum(1 << i for i, name in enumerate(moves) if name in greedy)
            masks.append([mask, greedy])
        copy = q.copy()
        cold.learn(room, copy, room.moves(room.start)["WAIT"])
        cases.append([cold.signature(q), str(cold.frozen(room, q)), f.key(masks), cold.signature(copy)])
    return dict(states=len(states), edges=len(edges), moves=f.key(edges), cases=cases)


def plan():
    """This supplemental method is bound separately from the primary registration."""
    entry = f.reg.load("quota-mirror-plan")
    files = ("config/maps.json", "tools/check_quota_cold.py", "tools/check_quota_mirror.py",
             "tools/check_screen_mirror.py", "tools/check_screen_math.py", "tools/quota_mirror.js",
             "web/engine.js", "web/quota_bootstrap.js", "tests/check_quota_mirror.js")
    f.check(entry["schema"] == "quota-mirror-plan/1"
            and entry["ready"] == f.reg.load("quota-ready")["sha256"]
            and entry["registration"] == f.reg.load("quota-lock")["signature"], "mirror plan")
    f.same(entry["inputs"], {name: sha256((f.ROOT/name).read_bytes()).hexdigest() for name in files},
           "mirror plan input files")
    return entry


def run():
    guard = f.Watch("runtime fixtures")
    entry = plan()
    f.check(f.reg.load("screen-lock")["design"]["chosen"]["training"][0] == SEED_023, "023 key")
    labels = ["behavior", "source", "alternative", *(f"paid-write|{name}|{t}|0|overflow"
              for name in cold.MAPS for t in cold.TIMES)]
    data = dict(labels=labels, decimals=list(decimals()))
    boards = f.reg.load("maps")
    expected = dict(metrics=[metric(cold.Room(boards[name]), guard) for name in cold.MAPS],
                    sequences=[sequence(s) for s in labels], decimals=len(data["decimals"]))
    guard()
    answer = subprocess.run(["node", "--single-threaded", "tests/check_quota_mirror.js"], cwd=f.ROOT,
                            check=True, stdout=subprocess.PIPE, input=f.reg.encode(data), timeout=60,
                            env=dict(os.environ, UV_THREADPOOL_SIZE="1"))
    actual = json.loads(answer.stdout, object_pairs_hook=f.reg.unique)
    f.same(actual, expected, "runtime signatures, menus, transition lists, streams and endpoints")
    guard()
    f.same(f.key(actual), entry["runtime_digest"], "registered runtime exercise")
    return dict(states=sum(v["states"] for v in actual["metrics"]), actions=sum(v["edges"] for v in actual["metrics"]),
                tables=sum(len(v["cases"]) for v in actual["metrics"]), decimal_values=actual["decimals"],
                streams=len(labels), triples=2101*len(labels), ordered=f.key(actual))


if __name__ == "__main__":
    print(f.reg.encode(run()).decode())
