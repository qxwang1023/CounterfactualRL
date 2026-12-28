"""Outcome-blind capacity assignment and immutable input inventories."""
from __future__ import annotations

from itertools import product
import sys

from lab.storage import digest, read
from lab.world import ROOT
from lab.write_records import ENGINE, hashes
from tools.replication_engine import METHODS, PLAN, plans, subset_order
from tools.write_reference import require

LOCK = "config/replication-lock.json"
PILOT_FILES = tuple(dict.fromkeys((*ENGINE, PLAN, "lab/write_stats.py",
    "tools/write_reference.py", "tools/check_write_reference.py", "tools/write_time_engine.py",
    "tools/check_write_equal.py", "tools/write_stress.py", "tools/replication_engine.py",
    "tools/replication_design.py")))
DESIGN_FILES = (*PILOT_FILES, "config/write-lock.json", "docs/replication-protocol.md",
                "lab/replication_stats.py", "tools/replicate.py")


def candidate_seeds(spec):
    first = spec["candidate_first"]
    return list(range(first, first + max(spec["tiers"])))


def excluded(spec, original):
    seeds = set(original["development"] + original["timing"] + original["candidates"])
    for i in ("smoke", "validation", "depth", "order", "pooling", "tail", "shared",
              "study", "logged", "clockcheck"):
        seeds.update(read(ROOT / "config" / f"{i}.json")["seeds"])
    seeds.update(read(ROOT / "config/write-lock.json")["design"]["history"]["seeds"])
    proposed = candidate_seeds(spec)
    held = spec["development"] + spec["recovery"] + spec["pilot"]
    require(not set(proposed + held) & seeds, "historical training seeds")
    require(len(set(proposed + held)) == len(proposed + held), "reused pilot or debug seed")
    require(all(type(s) is int and 0 <= s < 2**32 for s in proposed + held), "seed domain")
    require(spec["subset"]["first_trial"] > 8192 and min(proposed + held) >
            spec["subset"]["first_trial"] + max(spec["subset"]["trials"]), "old future IDs")
    return sorted(seeds)


def assignment(spec, costs, seconds, available_bytes):
    """Lexicographic order is fixed. Each tier includes both retesting and temporal diagnostics."""
    sub = spec["subset"]
    resources = spec["resources"]
    allowance = dict(seconds=int(seconds * (1 - resources["reserve_fraction"])),
                     bytes=min(resources["raw_bytes"], int(available_bytes * .5)))
    for n, dense, anchor, future, trials in product(
            spec["tiers"], sub["dense"], sub["anchor"], sub["futures"], sub["trials"]):
        if dense > n * sub["dense_fraction"] or max(anchor, future) > dense:
            continue
        if anchor > n // 4 or future > n // 4:
            continue
        expected = dict(main=n, reference=n, dense=dense, anchor=anchor,
                        future=future * trials // sub["future_block"])
        # Exhaustive checking includes both half and complete steps. A conservative
        # extra allowance avoids relying on a subtraction of noisy pilot timings.
        full = sub["full_forward_seeds"]
        expected["exhaustive"] = full
        prediction = {k: sum(expected[tag] * costs[tag][k] for tag in expected)
                      for k in ("seconds", "bytes")}
        prediction["seconds"] += resources["fixed_seconds"]
        prediction["bytes"] += 1_000_000
        if all(prediction[k] <= allowance[k] for k in prediction):
            seeds = candidate_seeds(spec)[:n]
            perm = subset_order(seeds)
            return dict(training=seeds, dense=perm[:dense], exhaustive=perm[:full],
                        anchor=perm[:anchor], future=perm[:future], trials=trials,
                        allowance=allowance, predicted=prediction, available_seconds=seconds,
                        available_bytes=available_bytes)
    raise ValueError("No registered complete tier fits this budget")


def pilot_identity():
    return dict(inputs=hashes(PILOT_FILES), python=[sys.implementation.name, *sys.version_info[:3]])


def pilot_tasks(spec):
    for seed in spec["pilot"]:
        for name in spec["maps"]:
            for kind in (*METHODS, "exhaustive"):
                yield task(kind, name, seed, spec)


def task(kind, name, seed, spec, first=None):
    if kind == "exhaustive":
        return dict(kind="dense", seed=seed, map=name, exhaustive=True)
    if kind == "future":
        if first is None:
            first = spec["subset"]["first_trial"]
        return dict(kind=kind, seed=seed, map=name, first=first)
    require(kind in METHODS, "unknown operation")
    return dict(kind=kind, seed=seed, map=name)


def schedule(spec, selected, kind):
    require(kind in METHODS, "unscheduled lane")
    sub = spec["subset"]
    seeds = selected[kind if kind in ("dense", "anchor", "future") else "training"]
    for s in seeds:
        for name in spec["maps"]:
            if kind == "future":
                begin = sub["first_trial"]
                for j in range(begin, begin + selected["trials"], sub["future_block"]):
                    yield task(kind, name, s, spec, j)
            else:
                full = kind == "dense" and s in selected["exhaustive"]
                yield task("exhaustive" if full else kind, name, s, spec)


def label(job):
    suffix = f"-{job['first']}" if "first" in job else ""
    kind = "exhaustive" if job.get("exhaustive") else job["kind"]
    return f"{kind}-{job['seed']}-{job['map']}{suffix}"


def costs(spec, receipts):
    require([r["task"] for r in receipts] == list(pilot_tasks(spec)), "pilot inventory")
    result = {}
    for kind in (*METHODS, "exhaustive"):
        sample = [r for r in receipts if label(r["task"]).split("-")[0] == kind]
        require(all(0 < r["seconds"] < 165 and 0 < r["peak_mib"] < 850 and
                    0 < r["bytes"] for r in sample), "invalid pilot resource record")
        result[kind] = {key: max(sum(r[key] for r in sample if r["task"]["seed"] == s)
                                  for s in spec["pilot"]) for key in ("seconds", "bytes")}
    return result


def validate_lock(lock, *, train=False):
    spec, original = plans()
    design = lock["design"]
    require(digest(design) == lock["signature"], "replication signature")
    require(hashes(DESIGN_FILES) == design["inputs"], "changed scientific input")
    require(excluded(spec, original) == design["history"]["training"], "history")
    if train:
        require(design["pilot"]["python"] == [sys.implementation.name, *sys.version_info[:3]],
                "training needs the registered CPython version")
    require(all(design["inputs"][k] == v for k, v in design["pilot"]["inputs"].items())
            and set(design["pilot"]["inputs"]) == set(PILOT_FILES), "pilot code drift")
    selected = design["selected"]
    worst = costs(spec, design["receipts"])
    require(worst == design["costs"], "pilot cost totals")
    require(assignment(spec, worst, selected["available_seconds"], selected["available_bytes"])
            == selected, "selection or order")
    return spec, original, selected


def loaded(*, train=False):
    lock = read(ROOT / LOCK)
    return (*validate_lock(lock, train=train), lock["signature"])
