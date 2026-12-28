"""Distill complete local records. Default is comparison with the published evidence."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import (CELLS, MARKS, SCHEMA, TICKET, VALUES, address,
                                  pack, positions, read_panel, small_event, validate_event)
from lab.storage import canonical, digest, read, write
from tools.replicate import inspect_grid, link, read_cell
from tools.replication_design import label, loaded, schedule
from tools.replication_engine import METHODS, decode_path
from tools.write_reference import require
from tools.write_runtime import batch, check_stop
from tools.write_stress import decode


def stable_id(record):
    """Bind all values but omit timings and the platform's choice of DEFLATE coding."""
    job, data = record["task"], record["data"]
    if job["kind"] == "future":
        payload = decode(data)
    elif job["kind"] == "dense":
        payload = dict(data, paths=[{k: v for k, v in row.items() if k != "whole"}
                                    for row in data["paths"]])
    else:
        return record["science"]
    return digest([record["signature"], job, payload])


def fold(job, data, events, bill, p):
    name, seed, kind = job["map"], job["seed"], job["kind"]
    if kind == "reference":
        bill["overflow_words"] += data["overflow"]
        bill["probabilities"] += 4 * len(p["horizons"]) * len(p["interventions"])
        bill["max_error"] = max(bill["max_error"], data["max_error"])
        entries = data["exact"]
    elif kind == "dense":
        entries = data["paths"]
    elif kind == "future":
        trial_block = decode(data)
        entries = trial_block["events"]
        bill["paired_draws"] += trial_block["count"] * len(entries)
    else:
        entries = data["events"]
        if kind == "main":
            bill.update(data["work"])
    for t, event in zip(p["interventions"], entries, strict=True):
        key = address(name, seed, t)
        require(event["t"] == t, "map step")
        if kind == "future":
            if key not in events:
                events[key] = dict(first=job["first"], rows=[], actions=[])
            item = events[key]
            require(item["first"] + len(item["rows"]) == job["first"], "future order")
            item["rows"].extend(event["rows"][str(p["primary"])])
            item["actions"].extend(event["actions"])
            continue
        require(key not in events, "duplicate position")
        if kind == "main":
            events[key] = small_event(event)
            validate_event(key, events[key], p)
            bill["terminal_interventions"] += int(event["source"]["reset"])
        elif kind == "reference":
            row, = (r[1:] for r in event["rows"] if r[0] == p["primary"])
            events[key] = row
        elif kind == "dense":
            events[key] = {k: event[k] for k in ("whole", "sha256", "state", "half_and_whole")}
            bill["forward_cells"] += event["forward_cells"]
            bill["full_step_cells"] += 4 * (max(p["horizons"]) + 1)
        elif kind == "anchor":
            events[key] = dict(y=[[pt[k] for k in CELLS] for pt in event["points"]],
                               first=[event["first"][k] for k in MARKS],
                               same_tapes=event["same_tapes"])
            bill["same_write_pairs"] += len(event["same"])
            bill["same_write_steps"] += len(event["same"]) * max(p["horizons"])
            bill["terminal_interventions"] += int(event["terminal"])


def extract(kind, *, root=ROOT, seed=None):
    """Reopen each unit and its parents. Use bounded batches also on a cold disk."""
    check_stop(root)
    spec, p, selected, signature = loaded()
    expected = [job for job in schedule(spec, selected, kind)
                if seed is None or job["seed"] == seed]
    require(expected, "requested seed is outside this schedule")
    with batch(root):
        inspect_grid(root, spec, selected, kind, signature, complete=seed is None)
    events, identities = {}, {}
    bill = Counter()
    for first in range(0, len(expected), 16):
        with batch(root) as guard:
            for job in expected[first:first+16]:
                saved = read_cell(root, spec, p, job, signature, guard)
                link(saved["data"], root, spec, p, job, signature, guard)
                fold(job, saved["data"], events, bill, p)
                identities[label(job)] = stable_id(saved)
                guard()
    seeds = {job["seed"] for job in expected}
    require(len(expected) == len(identities) and set(events) == set(positions(p, seeds)),
            "published subset coverage")
    body = dict(schema=SCHEMA, kind=kind, signature=signature, run=spec["numbers"][kind],
                units=identities, events=events, work=dict(bill))
    if kind == "main":
        body["fields"] = dict(y=list(CELLS), first=list(MARKS), ticket=list(TICKET),
                              q=list(VALUES), decision=["x", "y", "left", "M", "R"])
    if kind == "future":
        require(all(len(e["rows"]) == len(e["actions"]) == selected["trials"] and
                    e["first"] == spec["subset"]["first_trial"] for e in events.values()),
                "missing future IDs")
    return body


def equivalent(old, new, kind, *, partial=False):
    fields = ("schema", "kind", "signature", "run", "fields")
    require(all(new.get(k) == old.get(k) for k in fields), "changed identity")
    if not partial:
        require(old["work"] == new["work"] and old["units"] == new["units"]
                and old["events"].keys() == new["events"].keys(), "coverage, billing or unit digests")
    for k, value in new["units"].items():
        require(old["units"].get(k) == value, "different numerical record " + k)
    for k, event in new["events"].items():
        source = old["events"][k]
        if kind == "dense":
            require(all(source[a] == event[a] for a in ("sha256", "half_and_whole", "state")),
                    "dense record changed " + k)
            if source["whole"] != event["whole"]:
                maps = read(ROOT / "config/maps.json")
                scale = 600**maps[k.split("/")[0]]["limit"]
                require(decode_path(source["whole"], scale) == decode_path(event["whole"], scale),
                        "dense observations changed " + k)
        else:
            require(source == event, "case mismatch " + k)


def save_panel(body, *, root=ROOT, create=False, partial=False):
    kind = body["kind"]
    dest = root / "config" / f"replication-{kind}.json"
    require(not (create and partial), "cannot publish a subset")
    require(dest.resolve() == dest, "unsafe output")
    with batch(root) as guard:
        if create and not dest.exists():
            write(dest, pack(body))
        old = read_panel(kind, root)
        equivalent(old, body, kind, partial=partial)
        guard(probe=True)
    return dict(kind=kind, positions=len(body["events"]), units=len(body["units"]),
                sha256=digest(old), bytes=dest.stat().st_size, peak=guard.peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=METHODS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seed", type=int, help="compare only one recomputed training seed")
    mode.add_argument("--create", action="store_true", help="also write a missing compact panel")
    args = parser.parse_args()
    result = extract(args.kind, seed=args.seed)
    print(canonical(save_panel(result, create=args.create, partial=args.seed is not None)))


if __name__ == "__main__":
    main()
