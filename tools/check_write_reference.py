"""Rebuild requested cells with the independent integer reference before reading their values."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time
from tools.write_reference import Discrete, ORDER, fingerprint, replay, require, trajectory
from lab.storage import canonical, read, write
from lab.write_grid import jobs_for, job_name
from lab.write_records import RUN, hashes, locked_plan, record_path

AUDIT = ROOT/"runs/014"
SOURCES = ("tools/write_reference.py", "tools/check_write_reference.py", "config/maps.json")


def reference(job, grid, guard, p):
    """The only numerical inputs are the map, integer seed, trial ID and requested grid."""
    name, seed, role = job["map"], job["seed"], job["role"]
    positions = p["interventions"]
    before, records, anchor = trajectory(grid, seed, positions, guard)
    horizons = p["horizons"] if role == "main" else [0, p["primary"]]
    actual = []
    for t in positions:
        if role == "future":
            trials = range(job["first"], job["first"]+job["count"])
            rows = []
            for i in trials:
                guard()
                out = replay(grid, name, seed, t, before[t], records, [p["primary"]], guard,
                             trial=i, details=False)
                rows.append((i, out))
            actual.append(rows)
        else:
            guard()
            actual.append(replay(grid, name, seed, t, before[t], records, horizons, guard,
                                 reverse=role == "reverse"))
    return anchor, actual


def read_original(job, lock):
    raw = read(record_path(ROOT/"runs"/RUN[job["role"]], job))
    require(raw["job"] == job and raw["signature"] == lock["signature"], "record identity")
    require(raw["science"] == fingerprint([lock["signature"], job, raw["result"]]), "cell digest")
    return raw


def compare(job, grid, p, lock, generated):
    anchor, calculated = generated
    raw = read_original(job, lock)
    require(len(calculated) == len(p["interventions"]), "missing reference event")
    if job["role"] == "main":
        require(raw["result"]["anchor"] == anchor, "full factual Q, preferences or counters")
    max_error = 0.
    count = 0
    extra = 0
    exact = []
    for t, observed, event in zip(p["interventions"], calculated, raw["result"]["events"], strict=True):
        require(t == event["t"], "time identity")
        numerators = []
        if job["role"] == "future":
            ref = read_original(dict(role="main", map=job["map"], seed=job["seed"]), lock)
            main, = [e for e in ref["result"]["events"] if e["t"] == t]
            for (i, value), stored in zip(observed, event["trials"], strict=True):
                require(value["source"] == main["source"], "fresh initial conditions")
                require(event["origin"] == fingerprint([value["source"], main["points"][0]]),
                        "origin hash")
                require(i == stored["i"] and value["first"]["action"] == stored["action"],
                        "trial identity or first action")
                numbers = [value["numerator"][p["primary"]][k] for k in ORDER]
                for x, y in zip(numbers, stored["y"], strict=True):
                    require(0 <= y <= 1, "probability range")
                    max_error = max(max_error, abs(x/grid.denom-y))
                    count += 1
                extra += value["extra"]
                numerators.append([i, *numbers])
        else:
            for key in ("source", "first", "decision", "tapes", "end_q", "bills"):
                require(observed[key] == event[key], f"{job_name(job)} t={t} {key}")
            extra += observed["extra"]
            require(list(observed["numerator"]) == [r["h"] for r in event["points"]],
                    "checkpoint grid")
            for saved in event["points"]:
                h = saved["h"]
                row = observed["numerator"][h]
                for key in ORDER:
                    require(0 <= saved[key] <= 1, "probability range")
                    max_error = max(max_error, abs(row[key]/grid.denom-saved[key]))
                    count += 1
                numerators.append([h, *(row[k] for k in ORDER)])
        exact.append(dict(t=t, rows=numerators))
    require(max_error <= p["tolerance"], f"integer reference error {max_error}")
    return dict(original=raw["science"], grid_states=len(grid.states), denominator=grid.denom,
                max_error=max_error, probabilities=count, overflow_words=extra, exact=exact)


def identity(lock):
    return dict(design=lock["signature"], files=hashes(SOURCES),
                columns=["h_or_trial", *ORDER], label="independent audit, no additional training seeds")


def audit_record(file, job, signature):
    stored = read(file)
    require(stored["job"] == job and stored["signature"] == signature, "wrong audit cell")
    expected = fingerprint([signature, job, stored["result"], stored["runtime"]])
    require(stored["checksum"] == expected, "audit checksum")
    return stored


def run(role, *, seed=None, limit=None, fresh=False):
    check_stop()
    p, lock = locked_plan()
    meta = identity(lock)
    signature = fingerprint(meta)
    with batch():
        immutable(AUDIT/"manifest.json", meta)
    jobs = [j for j in jobs_for(p, lock["design"]["selection"], role)
            if seed is None or j["seed"] == seed]
    require(jobs and (limit is None or limit > 0), "role or seed not scheduled")
    layouts = read(ROOT/"config/maps.json")
    grids = {}
    high = mem = seconds = 0.
    covered = new = actual = checked = extras = 0
    for job in jobs:
        check_stop()
        if limit is not None and new >= limit:
            break
        with batch() as guard:
            path = record_path(AUDIT, job)
            if not path.is_file() or fresh:
                started = utc_offset_time()
                if job["map"] not in grids:
                    grids[job["map"]] = Discrete(layouts[job["map"]])
                graph = grids[job["map"]]
                rebuilt = reference(job, graph, guard, p)
                result = compare(job, graph, p, lock, rebuilt)
                guard(probe=True)
                runtime = dict(started=started, seconds=guard.elapsed(), peak_mib=guard.peak)
                if not path.is_file():
                    write(path, dict(signature=signature, job=job, result=result, runtime=runtime,
                                     checksum=fingerprint([signature, job, result, runtime])))
                data = audit_record(path, job, signature)
                require(data["result"] == result, "fresh rebuild changed")
                new += 1
            else:
                data = audit_record(path, job, signature)
                require(data["result"]["original"] == read_original(job, lock)["science"],
                        "audit refers to a different original")
            high = max(high, data["result"]["max_error"])
            checked += data["result"]["probabilities"]
            extras += data["result"]["overflow_words"]
            duration = data["runtime"]["seconds"]
            seconds += duration
            mem = max(mem, data["runtime"]["peak_mib"])
            actual = max(actual, duration)
            covered += 1
        if covered % 12 == 0:
            print(f"{covered}/{len(jobs)} {job_name(job)} max={high:.3g} exact cells={checked}",
                  flush=True)
    check_stop()
    print(canonical(dict(role=role, seed=seed, independent=True, signature=signature, planned=len(jobs),
                         checked=covered, recomputed=new, probabilities=checked, overflow_words=extras,
                         max_error=high, peak_mib=mem, longest=actual, cumulative=seconds)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=tuple(RUN))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--fresh", action="store_true", help="recompute an already verified cell")
    args = parser.parse_args()
    run(args.role, seed=args.seed, limit=args.limit, fresh=args.fresh)
