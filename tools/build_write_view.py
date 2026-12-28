"""Create or audit a portable extract from complete study and integer audit records.

With no flags, render the archived extract. --capture and --verify require the
raw local research runs. No option performs training or draws new samples.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read, write
from lab.write_records import locked_plan, records, record_path
from lab.write_view import (CELLS, DISPLAY, SCHEMA, build, check_display, envelope,
                            event_key, measure, payload, page, require)
from tools.check_write_reference import AUDIT, audit_record, identity
from tools.write_runtime import batch, check_stop
from tools.write_summary import verified_summary

SETTINGS = ("method", "budget", "anchor_steps", "maps", "interventions", "horizons",
            "primary", "epsilon", "capacity", "learning", "bootstrap", "tolerance",
            "material", "tail", "attention", "secondary")


def reduce_group(stats):
    """Keep the saved intervals, rather than estimating them again in a browser."""
    keys = ("D", "FM", "FR", "F", "E", "abs_E", "abs_EM", "abs_ER")
    result = {k: stats[k] for k in ("n", "events", "counts", "largest")}
    result["signs"] = {k: stats["signs"][k] for k in ("D", "FM", "FR", "F", "E")}
    for col in ("mean", "ci95"):
        result[col] = {k: stats[col][k] for k in keys}
    result["quantiles"] = stats["spread"]["abs_E"]
    return result


def examples(events, plan):
    """Explicitly outcome-selected illustrations. These do not enter sampling."""
    values = {key: measure(next(x for x in e["points"] if x["h"] == plan["primary"]))
              for key, e in sorted(events.items())}
    flips = [k for k, v in values.items() if v["D"]*v["F"] < 0 and
             min(abs(v["D"]), abs(v["F"])) >= plan["material"]]
    zeros = [k for k in values if events[k]["first"]["greedy"] is None and
             all(len({y[c] for c in CELLS}) == 1 for y in events[k]["points"])]
    require(zeros, "no fully unchanged control")
    selection = dict(largest=max(values, key=lambda k: values[k]["abs_E"]), zero=zeros[0])
    if flips:
        selection["opposite"] = max(flips, key=lambda k: values[k]["abs_E"])
    positive = [k for k in values if values[k]["D"] >= plan["material"]]
    if positive:
        selection["positive"] = max(positive, key=lambda k: values[k]["D"])
    return selection


def extract(guard):
    p, lock = locked_plan()
    check = identity(lock)
    require(read(AUDIT/"manifest.json") == check, "reference changed")
    audit_id = digest(check)
    maps = read(ROOT/"config/maps.json")
    main, reverse = (verified_summary(role, lock) for role in ("main", "reverse"))
    events, sources = {}, {}
    for role, summary in (("main", main), ("reverse", reverse)):
        hashes = []
        for record in records(p, lock, role, guard):
            job, science = record["job"], record["science"]
            hashes.append(science)
            audit = audit_record(record_path(AUDIT, job), job, audit_id)["result"]
            require(audit["original"] == science and audit["max_error"] <= p["tolerance"],
                    "reference points to another cell")
            for e, exact in zip(record["result"]["events"], audit["exact"], strict=True):
                key = event_key(job["map"], job["seed"], e["t"])
                require(exact["t"] == e["t"], "wrong intervention")
                for y, (h, *nums) in zip(e["points"], exact["rows"], strict=True):
                    require(h == y["h"] and all(abs(y[k]-z/audit["denominator"]) <= p["tolerance"]
                            for k, z in zip(CELLS, nums, strict=True)), "reference probability")
                if role == "main":
                    require(key not in events, "duplicate event")
                    events[key] = {k: e[k] for k in ("source", "first", "decision", "points",
                                                      "bills", "tapes")}
                    events[key]["science"] = science
                else:
                    initial = events[key]
                    primary, = (y for y in initial["points"] if y["h"] == p["primary"])
                    y = e["points"][-1]
                    require(e["source"] == initial["source"] and
                            initial["points"][0] == e["points"][0] and
                            y["MM"] == primary["MM"] and y["RM"] == primary["RM"],
                            "different source or M future")
                    initial["reverse"] = dict(MR=y["MR"], RR=y["RR"], science=science)
        require(digest(hashes) == summary["cells"], "cells differ from published summary")
        sources[role] = dict(summary=digest(summary), cells=digest(hashes))
    groups = {h: {name: reduce_group(group) for name, group in stats.items()}
              for h, stats in main["stats"]["groups"].items()}
    alt = reduce_group(reverse["stats"]["groups"][str(p["primary"])]["all"])
    body = dict(schema=SCHEMA, signature=lock["signature"], frozen=lock["design"]["frozen"],
                seeds=lock["design"]["selection"]["seeds"], maps=maps,
                plan={k: p[k] for k in SETTINGS}, examples=examples(events, p), groups=groups,
                onset=main["stats"]["onset"], audit=audit_id, sources=sources, events=events,
                work=main["work"],
                reverse=dict(comparison=reverse["comparison"], group=alt))
    check_display(body, p, lock, maps)
    return dict(body=body, sha256=digest(body))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--capture", action="store_true", help="write a new immutable extract")
    options.add_argument("--verify", action="store_true", help="compare raw study and rendered page")
    options.add_argument("--check-page", action="store_true", help="check page without raw study")
    args = parser.parse_args()
    check_stop()
    file = ROOT/"config"/DISPLAY
    with batch() as guard:
        if args.capture or args.verify:
            snapshot = extract(guard)
            guard()
            if args.capture and not file.exists():
                write(file, snapshot)
            require(snapshot == envelope(file), "extract differs from complete raw records")
        guard()
        if args.verify or args.check_page:
            expected = page(payload()).encode("utf-8")
            require((ROOT/"report/write.html").read_bytes() == expected, "stale write.html")
        elif not args.capture:
            build()
        guard()
        stored = envelope(file)
        print(canonical(dict(sha256=stored["sha256"], events=len(stored["body"]["events"]),
                             examples=stored["body"]["examples"], seconds=guard.elapsed())))
    check_stop()


if __name__ == "__main__":
    main()
