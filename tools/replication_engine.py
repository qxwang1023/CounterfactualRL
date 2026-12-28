"""Fixed-grid replication of the paid-write experiment. No access to the old outcome tables."""
from __future__ import annotations

import base64
from hashlib import sha256
import zlib

from lab.storage import digest, read
from lab.world import ROOT, VERSION
from lab.write_grid import job_for, run_map, validate_plan
from lab.write_records import verify_result
from tools.check_write_equal import compute as paired_controls
from tools.write_reference import Discrete, ORDER, replay, require, trajectory
from tools.write_stress import SIZE, decode, make_block, packed
from tools.write_time_engine import Sequence, parents

PLAN = "config/replication-plan.json"
METHODS = ("main", "reference", "dense", "anchor", "future")


def plans():
    """The old plan supplies mechanics, never the replication's training seed list."""
    spec = read(ROOT / PLAN)
    p = read(ROOT / "config/write-plan.json")
    validate_plan(p, read(ROOT / "config/study.json"))
    for name in ("method", "maps", "interventions", "profile", "horizons", "epsilon",
                 "capacity", "primary", "anchor_steps", "budget"):
        require(spec[name] == p[name], f"changed {name}")
    for name in ("attention", "material", "tail"):
        require(spec["design"][name] == p[name], f"changed {name}")
    for name, value in p["bootstrap"].items():
        require(spec["bootstrap"][name] == value, f"changed resampling {name}")
    require(spec["design"]["zero_tolerance"] == p["tolerance"], "changed zero convention")
    require(spec["environment"] == VERSION == "keys/1", "map version")
    sub = spec["subset"]
    require((sub["first"], sub["last"], sub["stride"]) == (0, 512, 1), "dense grid")
    require(sub["checkpoints"] == p["horizons"] and sub["future_horizon"] == p["primary"],
            "observation times")
    require(sub["future_block"] == SIZE and all(n % SIZE == 0 for n in sub["trials"]),
            "uneven future blocks")
    return spec, p


def subset_order(seeds):
    return sorted(seeds, key=lambda s: sha256(f"dense-022|{s}".encode()).digest())


def primary(p, seed, name, guard):
    job = job_for("main", seed, name)
    data = run_map(job, p, guard)
    verify_result(job, data, p)
    return data


def numeric_grid(p, name, seed, guard, *, dense=False, exhaustive=False):
    """Independent reference from an empty Q table. Do not pass any observed outcome in."""
    graph = Discrete(read(ROOT / "config/maps.json")[name])
    before, records, anchor = trajectory(graph, seed, p["interventions"], guard)
    incoming = parents(graph) if dense else None
    checks, paths = [], []
    for t in p["interventions"]:
        guard()
        series = Sequence(graph, incoming, guard, p["horizons"], exhaustive=exhaustive) if dense else None
        # State separation concerns the next decision state, after any episode reset.
        transition = dict(split=None, rejoin=None, separate_steps=0, departures=0)
        previous = False

        def observe(h, tables, pair):
            nonlocal previous
            series(h, tables, pair)
            if not h:
                return
            x, y = (graph.reset[step.real.dst] for step in pair)
            apart = x != y
            if apart:
                transition["separate_steps"] += 1
                if not previous:
                    transition["departures"] += 1
                    if transition["split"] is None:
                        transition["split"] = h
            elif previous and transition["rejoin"] is None:
                transition["rejoin"] = h
            previous = apart

        result = replay(graph, name, seed, t, before[t], records, p["horizons"], guard,
                        observe=observe if dense else None)
        if dense:
            report = series.report(result)
            rows = series.values[::2]
            code = encode_path(rows, graph.denom)
            require(rows == decode_path(code, graph.denom, len(rows)), "dense round trip")
            paths.append(dict(t=t, state=transition, whole=code, sha256=digest(rows),
                              half_and_whole=report["series_sha256"],
                              forward_cells=series.forward_checks))
        checks.append(result)
    return graph.denom, anchor, checks, paths


def compare(rebuilt, original, p):
    """Compare all raw trajectory, source, decision and budget fields, then cell probabilities."""
    denom, anchor, checks, paths = rebuilt
    require(anchor == original["anchor"], "factual Q table, policy or counters")
    exact, worst, extras = [], 0., 0
    for t, check, raw in zip(p["interventions"], checks, original["events"], strict=True):
        require(check["t"] == raw["t"] == t, "intervention identity")
        for field in ("source", "decision", "first", "tapes", "end_q", "bills"):
            require(check[field] == raw[field], f"independent {field}")
        extras += check["extra"]
        rows = []
        for h, saved in zip(p["horizons"], raw["points"], strict=True):
            require(h == saved["h"], "reference horizon")
            counts = [check["numerator"][h][k] for k in ORDER]
            for k, count in zip(ORDER, counts, strict=True):
                require(0 <= count <= denom and 0 <= saved[k] <= 1, "reference range")
                worst = max(worst, abs(count / denom - saved[k]))
            rows.append([h, *counts])
        exact.append(dict(t=t, rows=rows))
    require(worst <= p["tolerance"], "reference probability")
    reference = dict(denominator=denom, exact=exact, max_error=worst, overflow=extras,
                     original=digest(original))
    return (dict(denominator=denom, paths=paths, reference=digest(reference))
            if paths else reference)


def encode_path(rows, denominator):
    """Fixed-width nonnegative counts in MM, MR, RM, RR order, including step zero."""
    width = (denominator.bit_length() + 7) // 8
    data = b"".join(x.to_bytes(width, "big") for row in rows for x in row)
    return base64.b64encode(zlib.compress(data, 6)).decode("ascii")


def decode_path(encoded, denominator, length=513):
    width = (denominator.bit_length() + 7) // 8
    expected = 4 * width * length
    stream = zlib.decompressobj()
    raw = stream.decompress(base64.b64decode(encoded, validate=True), expected + 1)
    require(stream.eof and not stream.unused_data and len(raw) == expected, "dense path length")
    numbers = [int.from_bytes(raw[j:j+width], "big") for j in range(0, len(raw), width)]
    require(max(numbers) <= denominator, "dense probability")
    return [numbers[j:j+4] for j in range(0, len(numbers), 4)]


def generate(task, p, guard, load_primary):
    """A task is one map and training seed. A future task contains eight matched draws."""
    kind, seed, name = task["kind"], task["seed"], task["map"]
    if kind == "main":
        return primary(p, seed, name, guard)
    if kind in ("reference", "dense"):
        data = numeric_grid(p, name, seed, guard, dense=kind == "dense",
                            exhaustive=task.get("exhaustive", False))
        return compare(data, load_primary(), p)
    if kind == "anchor":
        raw = load_primary()
        record = dict(result=raw, science=digest(raw))
        return paired_controls(job_for("main", seed, name), p, guard, record=record)
    if kind == "future":
        graph = Discrete(read(ROOT / "config/maps.json")[name])
        block = make_block(graph, p, seed, name, [p["primary"]], task["first"], guard)
        original = load_primary()
        require(block["anchor"] == original["anchor"], "future prefix")
        for event, observed in zip(block["events"], original["events"], strict=True):
            require(event["source"] == digest(observed["source"]), "future source")
        out = packed(block)
        require(decode(out) == block, "future round trip")
        return out
    raise ValueError(f"unscheduled task type {kind}")
