"""Reproduce one full training seed using only the source archive. Explicitly runs training.

Neither the original runs directory nor any prior Q table is read. Check integer
probabilities and sequence fingerprints against the frozen display after each
reconstruction. By default also require the locked Python version and reproduce
the entire primary scientific record, including its undisplayed fields.
"""
from __future__ import annotations

import argparse
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read
from lab.write_grid import job_for, run_map
from lab.write_records import locked_plan
from lab.write_view import event_key, measure, payload
from tools.check_write_reference import identity, reference
from tools.write_reference import Discrete, ORDER, require
from tools.write_runtime import batch, check_stop


def reproduce(seed, *, integer_only=False):
    p, lock = locked_plan(training=not integer_only)
    require(seed in lock["design"]["selection"]["seeds"], "seed outside the frozen list")
    layouts = read(ROOT/"config/maps.json")
    summary = dict(seed=seed, python=".".join(map(str, sys.version_info[:3])),
                   engine="integer only" if integer_only else "primary and integer",
                   signature=lock["signature"], probabilities=0, maps={}, max_error=0.)
    means, rows = [], []
    display = None
    for name in p["maps"]:
        check_stop()
        job = job_for("main", seed, name)
        with batch() as guard:
            graph = Discrete(layouts[name])
            anchor, actual = reference(job, graph, guard, p)
            science = None
            if not integer_only:
                result = run_map(job, p, guard)
                require(result["anchor"] == anchor, "different factual C1 anchor")
                science = digest([lock["signature"], job, result])
            if display is None:
                display = payload()
                require(display["audit"] == digest(identity(lock)), "different reference implementation")
            for pos, event in zip(p["interventions"], actual, strict=True):
                guard()
                stored = display["events"][event_key(name, seed, pos)]
                require(science is None or stored["science"] == science, "full scientific digest changed")
                require(event["t"] == pos, "different intervention")
                for k in ("source", "first", "decision", "tapes", "bills"):
                    require(stored[k] == event[k], "different "+k)
                for point in stored["points"]:
                    h = point["h"]
                    y = event["numerator"][h]
                    for cell in ORDER:
                        error = abs(y[cell]/graph.denom - point[cell])
                        require(error <= p["tolerance"], "incorrect success probability")
                        summary["probabilities"] += 1
                        summary["max_error"] = max(summary["max_error"], error)
                    if h == p["primary"]:
                        count = y["MM"]+y["RM"]-y["MR"]-y["RR"]
                        means.append(abs(count)/(2*graph.denom))
                        rows.append(measure(point)["abs_E"])
            guard(probe=True)
            summary["maps"][name] = dict(science=science, reference_anchor=digest(anchor),
                                         seconds=guard.elapsed(), peak_mib=guard.peak)
    require(len(means) == 9 and summary["probabilities"] == 144, "incomplete one-seed grid")
    summary["mean_abs_E"] = fsum(means)/len(means)
    require(abs(summary["mean_abs_E"]-fsum(rows)/len(rows)) <= p["tolerance"], "seed total")
    check_stop()
    return summary


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--seed", type=int, required=True)
    args.add_argument("--integer-only", action="store_true",
                      help="exercise the independent engine only, including across Python versions")
    options = args.parse_args()
    check_stop()
    print(canonical(reproduce(**vars(options))))
