"""Reconstruct each training-data contrast two ways. These are diagnostic identities."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time
from tools.check_write_reference import AUDIT, audit_record, identity, read_original
from tools.write_reference import Discrete, ORDER, fingerprint, replay, require, trajectory
from tools.write_explain import Explain
from lab.storage import canonical, read, write
from lab.write_grid import jobs_for, job_name
from lab.write_records import hashes, locked_plan, record_path

PATHS = ROOT/"runs/015"
HORIZONS = (128, 512)


def meta(lock):
    source = (*identity(lock)["files"], "tools/write_explain.py", "tools/check_write_paths.py",
              "docs/write-diagnostics.md")
    return dict(design=lock["signature"], files=hashes(source), horizons=list(HORIZONS),
                label="secondary descriptive identities, no additional training seeds")


def generate(job, graph, p, lock, guard):
    seed = job["seed"]
    positions = p["interventions"]
    pre, history, anchor = trajectory(graph, seed, positions, guard)
    original = read_original(job, lock)
    exact = audit_record(record_path(AUDIT, job), job, fingerprint(identity(lock)))["result"]
    require(exact["original"] == original["science"], "audit from a different run")
    require(anchor == original["result"]["anchor"], "anchor changed")
    events = []
    for t, source, truth in zip(positions, original["result"]["events"], exact["exact"], strict=True):
        guard()
        observer = Explain(graph, HORIZONS, guard)
        out = replay(graph, job["map"], seed, t, pre[t], history, HORIZONS, guard, observe=observer)
        for key in ("first", "decision", "tapes", "end_q", "source"):
            require(source[key] == out[key], f"different {key}")
        reference = {h: numbers for h, *numbers in truth["rows"]}
        for item in observer.rows:
            actual = [item["hybrid"]["y"][k] for k in ORDER]
            require(reference[item["h"]] == actual, "differing integer probabilities")
            require(len(item["states"]["top"]) <= 3, "long trace")
            h = item["h"]
            has_actions = out["first"]["action"] is not None and out["first"]["action"] <= h
            has_model = out["first"]["model"] is not None and out["first"]["model"] <= h
            require(has_actions == bool(item["real_differences"]), "action onset")
            require(has_model == bool(item["model_differences"]), "model onset")
        events.append(dict(t=t, rows=observer.rows))
    # y denominators are D. Components and the interaction have denominator 4D.
    return dict(source=original["science"], denominator=graph.denom, events=events)


def record(file, job, signature):
    data = read(file)
    require(data["signature"] == signature and data["job"] == job, "path identity")
    require(data["checksum"] == fingerprint([signature, job, data["result"], data["runtime"]]),
            "path checksum")
    return data


def summarize(rows):
    totals = Counter()
    for item, denom in rows:
        hybrid = item["hybrid"]
        for k in ("real", "model", "interaction", "total"):
            v = hybrid[k]
            totals["mean_"+k] += v/(4*denom)
            totals["mean_abs_"+k] += abs(v)/(4*denom)
            totals["nonzero_"+k] += int(bool(v))
            totals["material_"+k] += int(100*abs(v) >= 4*denom)
        large = 20*abs(hybrid["total"]) >= 4*denom
        one = item["states"]["count"] == 1
        totals["events"] += 1
        totals["large"] += int(large)
        totals["different_real"] += int(item["real_differences"] > 0)
        totals["different_source"] += int(item["sampled_source_differences"] > 0)
        totals["different_model"] += int(item["model_differences"] > 0)
        totals["one_state"] += int(one)
        totals["opposing_signs"] += int(hybrid["real"]*hybrid["model"] < 0)
        totals["large_without_model_difference"] += int(large and not item["model_differences"])
        totals["large_single_state"] += int(large and one)
    return {k: v/len(rows) if k.startswith("mean_") else v for k, v in totals.items()}


def run(*, seed=None, fresh=False):
    check_stop()
    p, lock = locked_plan()
    metadata = meta(lock)
    signature = fingerprint(metadata)
    with batch():
        immutable(PATHS/"manifest.json", metadata)
    jobs = [j for j in jobs_for(p, lock["design"]["selection"], "main")
            if seed is None or seed == j["seed"]]
    require(jobs, "not a scheduled seed")
    layouts, grids = read(ROOT/"config/maps.json"), {}
    by_horizon = {h: [] for h in HORIZONS}
    ids = []
    peak = longest = total = 0.
    for number, job in enumerate(jobs, 1):
        with batch() as guard:
            path = record_path(PATHS, job)
            if fresh or not path.is_file():
                when = utc_offset_time()
                if job["map"] not in grids:
                    grids[job["map"]] = Discrete(layouts[job["map"]])
                result = generate(job, grids[job["map"]], p, lock, guard)
                guard(probe=True)
                runtime = dict(when=when, seconds=guard.elapsed(), peak_mib=guard.peak)
                if not path.exists():
                    write(path, dict(signature=signature, job=job, result=result, runtime=runtime,
                                     checksum=fingerprint([signature, job, result, runtime])))
                saved = record(path, job, signature)
                require(saved["result"] == result, "different decomposition")
            else:
                saved = record(path, job, signature)
                result = saved["result"]
                require(result["source"] == read_original(job, lock)["science"], "different original")
            ids.append(fingerprint(result))
            peak = max(peak, saved["runtime"]["peak_mib"])
            longest = max(longest, saved["runtime"]["seconds"])
            total += saved["runtime"]["seconds"]
            for event in result["events"]:
                for h, row in zip(HORIZONS, event["rows"], strict=True):
                    require(h == row["h"], "decomposition horizon")
                    by_horizon[h].append((row, result["denominator"]))
        if number % 24 == 0:
            print(number, len(jobs), job_name(job), flush=True)
    with batch():
        out = dict(signature=signature, units=len(jobs), data=fingerprint(ids),
                   summary={str(h): summarize(v) for h, v in by_horizon.items()})
        if seed is None:
            immutable(PATHS/"summary.json", dict(result=out, sha256=fingerprint(out)))
    check_stop()
    print(canonical(dict(**out, peak_mib=peak, longest=longest, cumulative=total)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--fresh", action="store_true")
    run(**vars(parser.parse_args()))
