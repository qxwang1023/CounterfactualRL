"""Compact, portable observations for the two paid-write cohorts.

A published grid retains the four original binary64 probabilities at the four
scheduled horizons. Dense trajectories use exact integers and a separate scope.
"""
from __future__ import annotations

from math import isfinite

from .storage import digest, read
from .world import ROOT
from .write_fork import check, inserted_at

CELLS = ("MM", "MR", "RM", "RR")
MARKS = ("greedy", "at_decision", "action", "buffer", "entry", "source",
         "model", "end", "status", "visit")
TICKET = ("slot", "inserted", "x", "y", "key", "door", "latch", "left",
          "original", "alternative", "reset")
VALUES = ("original_before", "original_R", "alternative_before", "alternative_M",
          "greedy_before", "greedy_M", "greedy_R")
SCHEMA = "paid-write-observations/1"


def pack(body):
    return dict(body=body, sha256=digest(body))


def checked(path):
    doc = read(path)
    check(set(doc) == {"body", "sha256"} and digest(doc["body"]) == doc["sha256"],
          f"content digest for {path.name}")
    return doc["body"]


def address(layout, seed, step):
    return f"{layout}/{seed}/{step}"


def identify(key):
    layout, seed, step = key.split("/")
    return int(seed), layout, int(step)


def positions(p, seeds):
    for seed in seeds:
        for layout in p["maps"]:
            for step in p["interventions"]:
                yield address(layout, seed, step)


def first_write(event):
    """Two changed entries and the complete best sets. The rest of each row is unchanged."""
    source = event["source"]
    state, original = source["original"][:2]
    alternative = source["proposed"][1]

    def best(label):
        row = source[label]
        top = max(row.values())
        return sorted(k for k, value in row.items() if value == top)

    ticket = [source["slot"], source["inserted"], *state[:-1],
              original, alternative, source["reset"]]
    q = [source["before"][original], source["R"][original],
         source["before"][alternative], source["M"][alternative],
         best("before"), best("M"), best("R")]
    return ticket, q


def small_event(event):
    ticket, values = first_write(event)
    decision = event["decision"]
    where = None
    if decision is not None:
        state = decision["state"]
        where = [*state[:2], state[-2], decision["M"], decision["R"]]
    return dict(y=[[row[k] for k in CELLS] for row in event["points"]],
                first=[event["first"][k] for k in MARKS], ticket=ticket, q=values,
                decision=where)


def validate_event(key, entry, p):
    seed, name, t = identify(key)
    check(name in p["maps"] and t in p["interventions"] and seed >= 0, "position")
    check(len(entry["y"]) == len(p["horizons"]) and len(entry["first"]) == len(MARKS),
          "observation width")
    check(len(entry["ticket"]) == len(TICKET) and len(entry["q"]) == len(VALUES), "ticket width")
    slot, origin = entry["ticket"][:2]
    check(type(slot) is type(origin) is int and origin == inserted_at(t, slot), "ticket identity")
    check(entry["ticket"][-3] != entry["ticket"][-2] and type(entry["ticket"][-1]) is bool,
          "first write or reset")
    check(all(isfinite(q) for q in entry["q"][:4]) and all(entry["q"][4:]), "first Q values")
    first = dict(zip(MARKS, entry["first"], strict=True))
    for field, when in first.items():
        check(when is None or (type(when) is int and int(field != "greedy") <= when <= 512),
              "first difference time")
    action = first["action"]
    check(action == first["buffer"] and (action is None) == (entry["decision"] is None),
          "decision mismatch")
    if action is not None:
        check(first["greedy"] is not None and first["greedy"] < action and
              first["at_decision"] is not None and first["at_decision"] <= action and
              len(entry["decision"]) == 5 and entry["decision"][-1] != entry["decision"][-2],
              "first action")
    for h, row in zip(p["horizons"], entry["y"], strict=True):
        check(len(row) == 4 and all(type(x) in (int, float) and 0 <= x <= 1 for x in row),
              "frozen cell range")
        if action is None or action > h:
            check(row[0] == row[1] and row[2] == row[3], "difference before behavior diverged")


def validate_grid(events, p, seeds):
    check(len(set(seeds)) == len(seeds) and set(events) == set(positions(p, seeds)),
          "position coverage")
    for key, entry in events.items():
        validate_event(key, entry, p)
    return events


def at_horizon(events, p, seeds, h):
    index = p["horizons"].index(h)
    return [(*identify(k), events[k]["y"][index]) for k in positions(p, seeds)]


def history(root=ROOT):
    """Historical estimates come from the archived public package, never from new rows."""
    displayed = checked(root / "config/write-display.json")
    old = read(root / "config/write-plan.json")
    check(displayed["seeds"] == old["candidates"], "prior cohort")
    entries = {key: small_event(event) for key, event in displayed["events"].items()}
    validate_grid(entries, old, displayed["seeds"])
    return displayed["seeds"], entries


def opening(root=ROOT):
    p = read(root / "config/write-plan.json")
    spec = read(root / "config/replication-plan.json")
    lock = read(root / "config/replication-lock.json")
    check(digest(lock["design"]) == lock["signature"], "replication design digest")
    selection = lock["design"]["selected"]
    check(not set(selection["training"]) & set(p["candidates"]), "intersecting cohorts")
    return p, spec, selection, lock["signature"]


def read_panel(kind, root=ROOT):
    p, spec, selected, signature = opening(root)
    panel = checked(root / "config" / f"replication-{kind}.json")
    check(panel["schema"] == SCHEMA and panel["signature"] == signature and
          panel["kind"] == kind and panel["run"] == spec["numbers"][kind], "panel identity")
    data = panel["events"]
    seeds = selected["training" if kind in ("main", "reference") else kind]
    check(set(data) == set(positions(p, seeds)), "incomplete observations")
    if kind == "main":
        check(panel["fields"] == dict(y=list(CELLS), first=list(MARKS), ticket=list(TICKET),
                                      q=list(VALUES), decision=["x", "y", "left", "M", "R"]),
              "field order")
        validate_grid(data, p, seeds)
    return panel
