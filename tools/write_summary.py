"""Read and aggregate paid-write cells without touching any trainer or retraining."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from io import StringIO
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import batch, check_stop, immutable
from lab.storage import atomic, canonical, digest, read
from lab.write_fork import check
from lab.write_records import RUN, locked_plan, records
from lab.write_replay import CELLS
from lab.write_stats import (MEASURES, analyze, compare_couplings, divergence, read_events,
                             repeated_futures)

DEFAULT_FIELDS = ("seed", "map", "t", "h", *CELLS, *MEASURES, "large", "opposite",
                  "opposite_M", "opposite_R", "opposite_now", "eligible", "eligible_M",
                  "eligible_R", "eligible_now")
ONSET = ("greedy", "at_decision", "action", "buffer", "entry", "source", "model", "visit",
         "end", "status")


def csv_data(events, scores):
    buf = StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([*DEFAULT_FIELDS, *("first_"+name for name in ONSET)])
    for (seed, name, t), event in events.items():
        for point in event["points"]:
            h = point["h"]
            row = dict(seed=seed, map=name, t=t, **point, **scores[seed, name, t, h])
            # Blank means right-censored at this horizon, including h=0.
            first = (event["first"][key] for key in ONSET)
            writer.writerow([*(row[k] for k in DEFAULT_FIELDS),
                             *(x if x is not None and x <= h else "" for x in first)])
    return buf.getvalue()


def folder_for(role):
    return ROOT/"runs"/RUN[role]/"analysis"


def verified_summary(role, lock):
    saved = read(folder_for(role)/(role+".json"))
    check(saved["result"]["signature"] == lock["signature"] and
          saved["result"]["role"] == role and digest(saved["result"]) == saved["sha256"],
          "wrong or corrupt summary")
    return saved["result"]


def aggregate(role, p, lock, guard):
    sample = lock["design"]["selection"]
    index = []
    costs = Counter()

    def stream():
        for record in records(p, lock, role, guard):
            index.append(record["science"])
            costs.update(record["result"]["work"])
            yield record

    comparison = {}
    if role != "main":
        base = read_events(records(p, lock, "main", guard), p, sample["seeds"])
    if role == "future":
        stats = repeated_futures(stream(), base, p, sample, guard)
        table = None
    else:
        events = read_events(stream(), p, sample["seeds"])
        horizons = p["horizons"] if role == "main" else [0, p["primary"]]
        stats, scores = analyze(events, p, sample, horizons, guard)
        stats["onset"] = divergence(events, p, horizons)
        table = csv_data(events, scores)
        if role == "reverse":
            comparison = compare_couplings(base, events, p)
    guard()
    return dict(signature=lock["signature"], role=role, units=len(index), cells=digest(index),
                work=dict(costs), stats=stats, comparison=comparison, csv_digest=digest(table)), table


def run(role, *, verify=False):
    with batch() as guard:
        p, lock = locked_plan()
        selected = lock["design"]["selection"]
        check(role != "future" or selected["repeats"], "no repeated futures scheduled")
        check(role != "reverse" or selected["reverse"], "no second coupling scheduled")
        result, table = aggregate(role, p, lock, guard)
        folder = folder_for(role)
        guard(probe=True)
        if table is not None:
            path = folder/(role+".csv")
            if verify or path.exists():
                check(path.read_bytes() == table.encode("utf-8"), "CSV differs")
            else:
                atomic(path, table)
        checksum = digest(result)
        if verify:
            check(digest(verified_summary(role, lock)) == checksum, "summary differs")
        else:
            immutable(folder/(role+".json"), dict(result=result, sha256=checksum))
            verified_summary(role, lock)
    check_stop()
    stats = result["stats"]
    log = dict(role=role, digest=checksum, seconds=guard.elapsed(), peak_mib=guard.peak,
               units=result["units"], cost=result["work"])
    if role == "future":
        log.update({k: v for k, v in stats.items() if k != "rows"})
    else:
        group = stats["groups"][str(p["primary"])]["all"]
        log.update(mean=group["mean"]["abs_E"], ci95=group["ci95"]["abs_E"],
                   D=group["mean"]["D"], F=group["mean"]["F"], n=group["n"],
                   events=group["events"], largest=group["largest"], comparison=result["comparison"])
    print(canonical(log), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("role", choices=tuple(RUN))
    cli.add_argument("--verify", action="store_true", help="require exact reproduction of saved outputs")
    args = cli.parse_args()
    run(args.role, verify=args.verify)
