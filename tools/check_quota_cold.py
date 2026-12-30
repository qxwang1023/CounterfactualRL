"""Portable keys/1 simulator for cold 024 case checks.

Use coordinate tuples, persistent rows and a chronological real history.
No imported learner, environment, audit selection or numerical package. Call
only after the complete study is published. The generator uses no stored
outcomes, path diagnostics or selected decisions to simulate any transition.
"""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from random import Random
import sys
from typing import NamedTuple

if __package__:
    from . import check_quota_facts as f
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_facts as f

MAPS = ("short", "medium", "long")
TIMES = (1500, 3000, 4500)
CELLS = ("MM", "MR", "RM", "RR")
SNAPSHOTS = (0, 1, 8, 16, 32, 64, 96, 128)
MOVES = (("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0))
FIELDS = ("t", "source", "first", "decision", "tapes", "end_q", "bills")


def noise(seed, label):
    return Random(int(sha256(f"{seed}|{label}".encode("ascii")).hexdigest(), 16))


class Room:
    """Enumerate legal moves on demand, with terminal precedence over timeout."""
    def __init__(self, layout):
        self.grid = tuple(layout["grid"])
        self.answer = layout["target"]
        self.limit = layout["limit"]
        (origin,) = [(x, y) for y, row in enumerate(self.grid) for x, tile in enumerate(row) if tile == "S"]
        self.start = (*origin, "", False, "", self.limit, "live")
        self.cache = {}

    def tile(self, x, y):
        return self.grid[y][x] if 0 <= y < len(self.grid) and 0 <= x < len(self.grid[y]) else "#"

    def moves(self, state):
        if state in self.cache:
            return self.cache[state]
        x, y, key, door, lock, left, status = state
        f.check(status == "live" and left > 0, "act after termination")
        choices = {}

        def offer(action, new, final="live"):
            if left == 1 and final == "live":
                final = "timeout"
            reward = {"won": 1., "jammed": -1.}.get(final, 0.)-.01
            choices[action] = (state, action, reward, (*new, left-1, final))

        nearby = False
        for label, dx, dy in MOVES:
            u, v = x+dx, y+dy
            cell = self.tile(u, v)
            nearby |= cell == "D"
            if cell == "#" or (cell == "T" and not key) or (cell == "D" and not door):
                continue
            if lock and (not key or cell in ("J", "A", "B")):
                continue
            latch = cell if cell in ("A", "B") else lock
            offer(label, (u, v, key, door, latch), "won" if cell == "G" else "live")
        if not key and self.tile(x, y) in ("A", "B"):
            offer("PICK", (x, y, lock, door, lock))
        if nearby and key and not door:
            if key == self.answer:
                offer("OPEN", (x, y, key, True, lock))
            else:
                offer("OPEN", state[:5], "jammed")
        offer("WAIT", state[:5])
        self.cache[state] = choices
        return choices

    def resume(self, transition):
        return transition[3] if transition[3][-1] == "live" else self.start


def greedy(room, q, state):
    row = q.get(state)
    if not row:
        return tuple(room.moves(state))
    value = max(row.values())
    return tuple(action for action, x in row.items() if x == value)


def boot(q, transition):
    state = transition[3]
    if state[-1] == "live":
        return max(q[state].values()) if state in q else 0.
    return None


def learn(room, q, experience):
    """Replace a row as a whole, so shallow table copies retain the old row."""
    state, action, reward, _ = experience
    row = q[state].copy() if state in q else dict.fromkeys(room.moves(state), 0.)
    end = boot(q, experience)
    result = reward if end is None else reward+.97*end
    delta = result-row[action]
    row[action] = row[action]+.45*delta
    q[state] = row
    return delta


def signature(q):
    return f.key(sorted([*s[:6], sorted(row.items())] for s, row in q.items()))


def frozen(room, q):
    """Exact backward recursion on reachable states with a finite remaining time."""
    @lru_cache(maxsize=None)
    def value(state):
        if state[-1] != "live":
            return 600**state[5] if state[-1] == "won" else 0
        choices = room.moves(state)
        high = greedy(room, q, state)
        f.check(12 % len(choices) == 0 and 588 % len(high) == 0, "frozen weights")
        all_mass = best_mass = 0
        for action, move in choices.items():
            child = value(move[3])
            all_mass += child
            if action in high:
                best_mass += child
        return all_mass*12//len(choices)+best_mass*588//len(high)

    answer = value(room.start)
    value.cache_clear()
    return answer


def action(room, q, state, trial):
    explore, fraction = trial
    menu = tuple(room.moves(state)) if explore else greedy(room, q, state)
    return room.moves(state)[menu[int(fraction*len(menu))]]


def alternatives(room, source):
    return tuple(move for label, move in room.moves(source[0]).items() if label != source[1])


def frame(n, real, inserted, source, proposed):
    return [n, 2*n-1, 2*n, (n-1) % 2048, real, (inserted-1) % 2048, inserted, source, proposed]


class Tick(NamedTuple):
    behavior: tuple
    real: tuple
    inserted: int
    source: tuple
    model: tuple
    attempts: tuple


def factual(room, seed, guard):
    behavior, address, proposal = [noise(seed, k) for k in ("behavior", "source", "alternative")]
    memories, q, before = [None], {}, {}
    seen = set()
    state = room.start
    for n in range(1, 6001):
        if n % 128 == 0:
            guard()
        threshold = max(.04, .28/(1+(n-1)/2000))
        draw = behavior.random() < threshold, behavior.random()
        experience = action(room, q, state, draw)
        learn(room, q, experience)
        seen.add(experience[:2])
        if n in TIMES:
            before[n] = q.copy()
        # The ring writes at a fixed slot. Work with the matching insertion
        # number directly, without a rotating replay buffer.
        slot = address.randrange(min(n, 2048))
        inserted = n-(n-1-slot) % 2048
        source = memories[inserted].real if inserted < n else experience
        options = alternatives(room, source)
        words = []
        while True:
            words.append(proposal.getrandbits(32))
            j = words[-1] >> (32-len(options).bit_length())
            if j < len(options):
                break
        answer = options[j]
        learn(room, q, answer)
        seen.add(answer[:2])
        memories.append(Tick(draw, experience, inserted, source, answer, tuple(words)))
        state = room.resume(experience)
    real_status = [v.real[3][-1] for v in memories[1:]]
    sim_status = [v.model[3][-1] for v in memories[1:]]
    counts = dict(real=6000, simulated=6000, replayed=0, updates=12000, covered=len(seen),
                  train_episodes=6000-real_status.count("live"), train_wins=real_status.count("won"),
                  branch_starts=6000, sim_terminals=6000-sim_status.count("live"),
                  sim_wins=sim_status.count("won"))
    policy = f.key(dict(clock="exact", rows=sorted([*s[:6], greedy(room, q, s)] for s in q)))
    return memories, before, f.key(dict(counts=counts, q=signature(q), policy=policy))


def right_proposal(options, attempts, spill):
    bits = len(options).bit_length()
    for word in attempts:
        j = word >> (32-bits)
        if j < len(options):
            return options[j], 0
    extra = 0
    while True:
        extra += 1
        candidate = spill.getrandbits(bits)
        if candidate < len(options):
            return options[candidate], extra


def payment(t, h):
    n = t+h
    return dict(h=h, M=dict(charged=n, real=n, used=n, discarded=0, replay_writes=0, updates=2*n),
                R=dict(charged=n, real=n, used=n-1, discarded=1, replay_writes=1, updates=2*n))


def initialize(room, q, tick):
    left, right = q.copy(), q.copy()
    state = tick.source[0]
    learn(room, left, tick.model)
    learn(room, right, tick.source)
    info = dict(real=tick.real, slot=(tick.inserted-1) % 2048, inserted=tick.inserted,
                original=tick.source, proposed=tick.model, reset=tick.real[3][-1] != "live",
                resume=room.resume(tick.real), before=q[state], M=left[state], R=right[state],
                bootstrap=dict(M=boot(q, tick.model), R=boot(q, tick.source)))
    return info, {"MM": left, "MR": left.copy(), "RM": right.copy(), "RR": right}


def observe_menu(room, grid, left, lag):
    state, selected = left.real[:2]
    menu = tuple(room.moves(state))
    choices = [greedy(room, grid[k], state) for k in ("MM", "RM")]
    if choices[0] != choices[1]:
        masks = [sum(1 << j for j, label in enumerate(menu) if label in group) for group in choices]
        return [lag, len(menu), *masks, menu.index(selected)]
    return None


def event(room, name, seed, t, before, tape, guard, *, include_timeline=False):
    data, grid = initialize(room, before, tape[t])
    first = dict.fromkeys(("greedy", "at_decision", "action", "buffer", "entry", "source",
                           "model", "end", "status", "visit"))
    trigger = data["original"][0]
    if greedy(room, grid["MM"], trigger) != greedy(room, grid["RR"], trigger):
        first["greedy"] = 0
    decision = None
    path = {}
    needed = set(SNAPSHOTS if include_timeline else (128,))
    state = data["resume"]
    remote, changes, frames = {}, [], {"M": [], "R": []}
    spill = noise(seed, f"paid-write|{name}|{t}|0|overflow")
    extra = apart = real_diff = model_diff = source_diff = 0
    reunion = None

    def snapshot(h):
        path[h] = [frozen(room, grid[k]) for k in CELLS]

    def notice(tag, different):
        if different and first[tag] is None:
            first[tag] = lag

    if 0 in needed:
        snapshot(0)
    for lag in range(1, 129):
        if lag % 16 == 0:
            guard()
        n = t+lag
        left = tape[n]
        a = left.real
        b = action(room, grid["RR"], state, left.behavior)
        remote[n] = b
        source = remote[left.inserted] if left.inserted > t else left.source
        simulated, words = right_proposal(alternatives(room, source), left.attempts, spill)
        extra += words
        frames["M"].append(frame(n, a, left.inserted, left.source, left.model))
        frames["R"].append(frame(n, b, left.inserted, source, simulated))
        menu = observe_menu(room, grid, left, lag)
        if menu:
            changes.append(menu)
        best_m = greedy(room, grid["MM"], a[0])
        best_r = greedy(room, grid["RR"], b[0])
        notice("visit", a[0] != b[0])
        notice("at_decision", a[0] == b[0] and best_m != best_r)
        notice("action", a[1] != b[1])
        notice("buffer", a != b)
        notice("source", left.source != source)
        notice("model", left.model != simulated)
        notice("status", a[3][-1] != b[3][-1])
        notice("end", (a[3][-1] == "live") != (b[3][-1] == "live"))
        if first["action"] == lag:
            f.check(a[0] == b[0], "first split at different states")
            decision = dict(h=lag, real=n, state=state, M=a[1], R=b[1], best_M=best_m, best_R=best_r)
            if include_timeline:
                if lag-1 not in path:
                    snapshot(lag-1)
                needed.update((lag, lag+1))
        for step, (x, y) in enumerate(((a, b), (left.model, simulated))):
            error_m = learn(room, grid["MM"], x)
            learn(room, grid["MR"], y)
            learn(room, grid["RM"], x)
            error_r = learn(room, grid["RR"], y)
            if step == 0:
                notice("entry", a != b or abs(error_m) != abs(error_r))
            if first["greedy"] is None:
                notice("greedy", any(greedy(room, grid["MM"], v) != greedy(room, grid["RR"], v)
                                     for v in (x[0], y[0])))
        state = room.resume(b)
        if state != room.resume(a):
            apart += 1
        elif apart and reunion is None:
            reunion = lag
        real_diff += a != b
        model_diff += left.model != simulated
        source_diff += left.source != source
        if lag in needed:
            snapshot(lag)
    endpoint = {k: signature(v) for k, v in grid.items()}
    observed = dict(t=t, source=data, first=first, decision=decision,
                    tapes={k: f.key(v) for k, v in frames.items()}, end_q=endpoint,
                    bills=[payment(t, 0), payment(t, 128)])
    receipt = f.key([observed[k] for k in FIELDS])
    ticket = frame(t, tape[t].real, tape[t].inserted, tape[t].source, tape[t].model)
    projection = f.key([ticket, frames["M"], signature(before), endpoint["MM"], endpoint["RM"]])
    resets = [sum(row[4][3][-1] != "live" for row in frames[k]) for k in ("M", "R")]
    row = dict(values=path[128], first=first["action"], proof=receipt, column=projection, resets=resets)
    trace = dict(map=name, step=t, denominator=600**room.limit, trajectory=receipt, event=observed,
                 frames=frames, timeline=[[h, *v] for h, v in sorted(path.items())])
    return row, trace, changes, [apart, reunion, real_diff, model_diff, source_diff], extra


def recover(seed, index, requested, guard):
    """Calculate all nine outcomes for one seed. requested only controls trace retention."""
    layouts = f.reg.load("maps")
    anchors, rows, traces, diagnostics = [], [], [], []
    for name in MAPS:
        guard()
        room = Room(layouts[name])
        tape, prefix, anchor = factual(room, seed, guard)
        anchors.append(anchor)
        for t in TIMES:
            slot = index*9+len(rows)
            row, trace, menus, path, extra = event(room, name, seed, t, prefix[t], tape, guard,
                                                   include_timeline=slot in requested)
            rows.append(row)
            diagnostics.append(dict(choices=menus, path=path, extra=extra, q=trace["event"]["end_q"]["RR"]))
            if slot in requested:
                traces.append(dict(slot=slot, **trace))
    return dict(index=index, anchors=anchors, positions=rows, traces=traces), diagnostics


def subset_expected(ds):
    """Select cases afresh from complete public inputs. No seed substitutions."""
    if __package__:
        from . import check_quota_limits as limits
    else:
        import check_quota_limits as limits
    cases = limits.extreme(ds.items)
    f.same(cases, ds.report["mechanism"]["cases"], "extreme identity")
    selected, assignments = {}, {}
    for label, value in cases.items():
        if value is None:
            selected[label] = None
            continue
        n, i = value["number"], value["slot"]
        b = ds.items[n-ds.roster.offset]
        choice = value["witness"]
        other = choice["slot"] if choice is not None else None
        present = None if other is None else other in b.goals
        selected[label] = dict(number=n, rule=value["rule"], missed=i, selected=other,
            selected_target=present, direct_swap_net=None if present is None else int(not present),
            same_cell=None if other is None else b.labels[i] == b.labels[other],
            next_in_scene=value["scene_rank"] == value["scene_seats"]+1,
            additional_scene_seats=value["scene_rank"]-value["scene_seats"])
        for slot in (i, other):
            if slot is not None:
                assignments.setdefault((n, slot//9), set()).add(slot)
    return selected, assignments


def check_records(ds, n, rebuilt, diagnostic):
    """Compare signed differences, the realized split and every observed audit."""
    item = ds.items[n-ds.roster.offset]
    obs = {r[0]: r for r in ds.row("paid", n)["observations"]}
    splits = {r[0]: r for r in ds.row("outcomes", n)["splits"]}
    public = dict(ds.row("seats", n)["inputs"]["choices"])
    for j, (row, aux) in enumerate(zip(rebuilt["positions"], diagnostic, strict=True)):
        i = rebuilt["index"]*9+j
        mm, mr, rm, rr = row["values"]
        f.check(mm-rm == item.gap[i] and mm-rr == item.online[i]
                and public.get(i, []) == aux["choices"], "cold visible or online difference")
        if row["first"] is None:
            f.check(i not in splits and mm == mr and rm == rr and aux["extra"] == 0,
                    "cold equal path")
        else:
            f.same(splits[i], [i, row["first"], aux["extra"], row["resets"][1], *aux["path"], mm, mr],
                   "cold split")
        if i in obs:
            f.same(obs[i], [i, mm, rr, row["first"], aux["extra"], row["resets"][1], aux["q"]],
                   "cold paid observation")


def examples(ds, document, *, progress=None):
    links, tasks = subset_expected(ds)
    rows = []
    for (n, index), slots in sorted(tasks.items()):
        guard = f.Watch("cold trace")
        rebuilt, diagnostic = recover(ds.roster.seeds(n)[index], index, slots, guard)
        check_records(ds, n, rebuilt, diagnostic)
        rows.append(dict(number=n, **rebuilt))
        guard()
        if progress:
            progress(dict(phase="cold examples", seen=len(rows), expected=len(tasks)))
    contents = dict(schema="quota-extremes/1", results=ds.docs["results"]["sha256"], cases=links,
                    cells=CELLS, seeds=rows)
    f.same(document, dict(body=contents, sha256=f.key(contents)), "independent trajectory proof")
    return dict(seeds=len(rows), positions=9*len(rows), traces=sum(len(v) for v in tasks.values()),
                signature=f.key(contents))


def simulate(seeds, guard):
    """Regenerate the full visible, prefix, census and flat payloads before comparison."""
    f.check(len(seeds) == 8 and len(set(seeds)) == 8, "whole cold block")
    anchors, observed, history, census, replica = [], [], [], [], []
    for z, seed in enumerate(seeds):
        rebuilt, diagnostics = recover(seed, z, (), guard)
        anchors.extend(rebuilt["anchors"])
        for row, aux in zip(rebuilt["positions"], diagnostics, strict=True):
            mm, _, rm, _ = row["values"]
            observed.append(dict(points=[[mm, rm]], choices=aux["choices"],
                                 resets=row["resets"][0], proof=row["column"]))
            history.append([TIMES[len(history) % 3], [mm, rm], aux["choices"], row["resets"][0]])
            detail = dict(values=row["values"], first=row["first"], q=aux["q"],
                          extra=aux["extra"], resets=row["resets"][1])
            census.append(dict(**detail, proof=row["proof"]))
            replica.append(dict(**detail, choices=aux["choices"], path=aux["path"]))
    return dict(visible=dict(anchors=anchors, rows=observed, horizons=[128]),
                prefix=dict(positions=72, projection=f.key(history)),
                census=dict(anchors=anchors, rows=census),
                flat=dict(rebuilt=f.key(dict(anchors=anchors, rows=replica)), paths=[v["path"] for v in replica]))


def attach(ds, n, values):
    """Audit identities enter here, after independent simulation has finished."""
    b = ds.items[n-ds.roster.offset]
    observations = {i: [i, cell["values"][3], cell["first"], cell["extra"], cell["resets"], cell["q"]]
                    for i, cell in enumerate(values["census"]["rows"]) if i in b.pool}
    expected = dict(audit={name: [observations[i] for i in b.picks(name)] for name in f.RULES})
    if n in ds.roster.timed:
        expected["price"] = dict(positions=sorted(b.pool), census=f.key(list(observations.values())))
    return dict(**values, **expected)


def verify_block(ds, n):
    """Rebuild the committed scientific payloads, without the machine-dependent clocks."""
    if __package__:
        from . import check_quota_raw as raw
    else:
        import check_quota_raw as raw
    guard = f.Watch("independent block")
    clean = simulate(ds.roster.seeds(n), guard)
    hashes = {}
    for phase, payload in attach(ds, n, clean).items():
        binding = raw.binding(ds, ds.roster.task(n, phase))
        signature = f.key([binding, payload])
        f.check(signature == ds.receipts[n][phase], "cold scientific value "+phase+" "+str(n))
        hashes[phase] = signature
    guard()
    return dict(number=n, scientific=hashes)


def summary(ds, proofs):
    roster = ds.roster
    f.same([v["number"] for v in proofs], list(roster.numbers), "complete cold replay")
    signatures = {}
    for phase in ("visible", "prefix", "census", "flat", "audit", "price"):
        ordered = [proofs[n-roster.offset]["scientific"][phase] for n in roster.sequence(phase)]
        signatures[phase] = f.key(ordered)
        f.same(signatures[phase], ds.body("outcomes")["metadata"]["scientific"][phase],
               "independent cold phase "+phase)
    return dict(blocks=len(proofs), seeds=len(roster.training), positions=len(proofs)*72,
                endpoints=len(proofs)*72*4, scientific=signatures, ordered=f.key(proofs))


def main():
    import argparse
    import json
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--block", type=int, help="recreate all 72 positions in one numbered block")
    mode.add_argument("--all", action="store_true", help="sequentially recreate every observation")
    args = cli.parse_args()
    directory = f.ROOT/"config"
    ds = f.read(directory, f.registered())
    if args.block is not None:
        output = verify_block(ds, args.block)
    elif args.all:
        output = summary(ds, [verify_block(ds, n) for n in ds.roster.numbers])
    else:
        output = examples(ds, f.public(directory, "extremes"))
    f.check(not any(k == "lab" or k.startswith("lab.") for k in sys.modules),
            "cold path must not use the original learner")
    print(json.dumps(output, sort_keys=True))


if __name__ == "__main__":
    main()
