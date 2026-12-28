"""Compare all planned repeated-future records with independent integer probabilities."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest
from lab.write_grid import job_for
from lab.write_records import hashes, locked_plan, records, record_path
from tools.check_write_estimates import KEYS, score
from tools.check_write_reference import AUDIT, audit_record, identity
from tools.write_reference import require
from tools.write_repeat_analysis import analyze_paths, as_key, compact, summarize_positions
from tools.write_runtime import batch, check_stop, immutable
from tools.write_summary import verified_summary

SOURCES = ("docs/write-futures.md", "tools/check_write_futures.py", "tools/write_repeat_analysis.py",
           "tools/write_coupling.py", "tools/check_write_estimates.py")


def sign(x, unit):
    if abs(x)*10**12 <= unit:
        return "zero"
    if abs(x)*100 < unit:
        return "small"
    return "positive" if x > 0 else "negative"


def verify(p, lock, guard):
    sel = lock["design"]["selection"]
    n, h = sel["repeats"], p["primary"]
    seeds = sel["seeds"][::p["secondary"]["replicate_stride"]]
    summary = verified_summary("future", lock)
    stats = summary["stats"]
    require(stats["seeds"] == seeds and stats["repeats"] == n and
            stats["events"] == len(stats["rows"]), "wrong future summary")
    saved = {(r["seed"], r["map"], r["t"]): r for r in stats["rows"]}
    signature = digest(identity(lock))
    exact = defaultdict(list)
    action = defaultdict(list)
    anchors = {}
    jobs = []
    max_abs = 0.
    for cell in records(p, lock, "future", guard):
        job = cell["job"]
        key = job["seed"], job["map"]
        jobs.append(cell["science"])
        ref = audit_record(record_path(AUDIT, job), job, signature)["result"]
        require(cell["science"] == ref["original"], "integer record refers to a different future")
        den = ref["denominator"]
        if key not in anchors:
            primary = job_for("main", *key)
            main = audit_record(record_path(AUDIT, primary), primary, signature)["result"]
            require(den == main["denominator"], "wrong probability denominator")
            anchors[key] = {event["t"]: event["rows"][0][1:] for event in main["exact"]}
        for event, other in zip(cell["result"]["events"], ref["exact"], strict=True):
            require(event["t"] == other["t"], "future position")
            pos = (*key, event["t"])
            for row, (trial, *counts) in zip(event["trials"], other["rows"], strict=True):
                require(trial == row["i"] == len(exact[pos])+1, "missing or duplicate future")
                require(all(0 <= v <= den for v in counts), "invalid integer probability")
                diff = max(abs(x/den-y) for x, y in zip(counts, row["y"], strict=True))
                max_abs = max(max_abs, diff)
                exact[pos].append((den, counts))
                action[pos].append(row["action"])
    require(max_abs <= p["tolerance"] and digest(jobs) == summary["cells"], "summary identity")
    require(set(exact) == set(saved) and len(saved) == stats["events"], "missing position")
    positions = {}
    differences = Counter()
    measure_error = 0.
    signs_checked = value_checks = 0
    for pos, samples in exact.items():
        guard()
        initial = anchors[pos[:2]][pos[-1]]
        denom = samples[0][0]
        require(all(d == denom for d, _ in samples) and len(samples) == n, "conditional scale")
        unit = 2*denom
        ref = saved[pos]
        rows = [counts for _, counts in samples]
        sums = Counter()
        directions = {key: Counter() for key in ("D", "F", "E")}
        for y in rows:
            item = score(y, initial, denom, p)
            sums.update(item)
            for key in directions:
                directions[key][sign(item[key], unit)] += 1
        for key, actual in ref["means"].items():
            if key.startswith("exact_zero_"):
                # Binary-float equality may differ from exact mathematical equality.
                metric = key.removeprefix("exact_zero_")
                differences[metric] += sums["math_zero_"+metric]-round(n*actual)
                continue
            require(key in sums, "unexpected contrast")
            divisor = n*unit if key in KEYS or key.startswith("abs_") else n
            measure_error = max(measure_error, abs(actual-sums[key]/divisor))
            value_checks += 1
        for k, labels in ref["signs"].items():
            for label, count in labels.items():
                require(directions[k][label] == count, "integer sign frequency")
                signs_checked += 1
        require(sum(x is not None for x in action[pos]) == ref["changed_action"], "action count")
        detail = analyze_paths(rows, action[pos], denom, h)
        require(abs(detail["abs_mean_E"]-ref["abs_mean_E"]) <= p["tolerance"], "absolute path mean")
        positions[pos] = detail
    population = summarize_positions(positions, p, seeds, guard)
    require(measure_error <= p["tolerance"] and stats["trials"] == n*len(positions) and
            abs(population["mean"]["abs_E"]-stats["path_mean_abs_E"]) <= p["tolerance"] and
            abs(population["mean"]["abs_mean_E"]-stats["mean_abs_path_mean_E"]) <= p["tolerance"]
            and population["positions"]["split_D"] == stats["opposite_path_D"], "future aggregation")
    return dict(sources=hashes(SOURCES), parent=digest(summary), reference=signature, repeats=n,
                estimates=population, positions={as_key(k): v for k, v in positions.items()},
                verification=dict(probabilities=4*stats["trials"], units=len(jobs), means=value_checks,
                                  signs=signs_checked, max_probability_error=max_abs,
                                  max_mean_error=measure_error, mathematical_minus_binary_zero=dict(differences)))


def main():
    check_stop()
    with batch() as guard:
        p, lock = locked_plan()
        result = verify(p, lock, guard)
        guard(probe=True)
        immutable(AUDIT/"analysis/future.json", dict(result=result, sha256=digest(result)))
    print(canonical(dict(**compact(result["estimates"]), verification=result["verification"],
                         sha256=digest(result), peak=guard.peak, seconds=guard.elapsed())))
    check_stop()


if __name__ == "__main__":
    main()
