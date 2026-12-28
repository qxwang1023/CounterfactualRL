"""Audit the balanced exploratory census and compare it with the prespecified subset."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read, write
from lab.write_grid import job_for
from lab.write_records import hashes
from lab.write_view import DISPLAY, REPETITIONS, envelope
from tools.check_write_reference import AUDIT, read_original
from tools.write_coupling import compare
from tools.write_reference import BASE, require
from tools.write_repeat_analysis import (analyze_paths, as_key, compact, paired_difference,
                                         summarize_positions)
from tools.write_runtime import batch, check_stop
from tools.write_stress import (FOLDER, SIZE, block_id, decode, existing_future, load, read_block,
                                schedule)

SOURCES = ("docs/write-futures.md", "tools/write_repeat_analysis.py",
           "tools/write_stress_summary.py", "tools/check_write_futures.py")


def reference_future():
    saved = read(AUDIT/"analysis/future.json")
    require(digest(saved["result"]) == saved["sha256"], "damaged repeated-future audit")
    return saved


def group(p, lock, design, signature, seed, name, denom, planned, guard):
    ids = []
    original = read_original(job_for("main", seed, name), lock)
    events = {e["t"]: e for e in original["result"]["events"]}
    actions = defaultdict(list)
    tables = defaultdict(list)
    overlaps = 0
    n = design["repeats"]
    for first in range(1, n+1, SIZE):
        guard()
        path = FOLDER/"cells"/(block_id(seed, name, first)+".json")
        raw = read_block(path, signature, seed, name, first)
        data = decode(raw["result"])
        ids.append(raw["result"]["integer_sha256"])
        require(data["anchor"] == original["result"]["anchor"] and data["denominator"] == denom,
                "stress prefix or probability units")
        require(data["overlap"] is planned and
                [e["t"] for e in data["events"]] == p["interventions"], "coverage mismatch")
        if planned:
            known = existing_future(seed, name, first, lock)
            other = read_original(job_for("future", seed, name, first=first, count=SIZE), lock)
            onsets = {e["t"]: {v["i"]: v["action"] for v in e["trials"]}
                      for e in other["result"]["events"]}
        for item in data["events"]:
            t = item["t"]
            require(item["source"] == digest(events[t]["source"]), "incorrect starting write")
            require(set(item["rows"]) == set(map(str, design["horizons"])), "stress horizons")
            require(len(item["actions"]) == SIZE and all(len(x) == 2 for x in item["actions"]),
                    "two action onsets per path")
            require(len(actions[t]) == first-1, "non-consecutive trial")
            actions[t].extend(item["actions"])
            for h in design["horizons"]:
                chunk = item["rows"][str(h)]
                require(len(chunk) == SIZE, "stress trial count")
                tables[t,h].extend(chunk)
                if planned and h == p["primary"]:
                    for i, row in enumerate(chunk, first):
                        a = item["actions"][i-first][0]
                        require(known[t][i] == row[:4] and
                                (a if a is not None and a <= h else None) == onsets[t][i],
                                "replicated trial is different")
                        overlaps += 1
    results = {}
    for (t,h), rows in tables.items():
        require(len(rows) == n == len(actions[t]), "unbalanced repetition count")
        require(all(x is None or 1 <= x <= max(design["horizons"]) for pair in actions[t] for x in pair),
                "invalid action onset")
        a, b = zip(*actions[t])
        left = [row[:4] for row in rows]
        other = [(mm, cross, rm, alt) for mm, _, rm, _, cross, alt in rows]
        normal = analyze_paths(left, a, denom, h)
        alternate = analyze_paths(other, b, denom, h)
        delta = paired_difference(normal, alternate, compare(left, other, denom))
        results[t,h] = dict(primary=normal, reverse=alternate, difference=delta)
    return results, ids, overlaps


def aggregate(rows, p, seeds, guard):
    out = {}
    for key in ("primary", "reverse", "difference"):
        fields = {}
        if key == "difference":
            fields["fields"] = tuple(next(iter(rows.values()))[key])
        data = {pos: values[key] for pos, values in rows.items()}
        out[key] = summarize_positions(data, p, seeds, guard, **fields)
    for field in ("D","F","E","abs_E","abs_mean_E"):
        delta = out["reverse"]["mean"][field] - out["primary"]["mean"][field]
        require(abs(delta-out["difference"]["mean"]["delta_"+field]) < p["tolerance"],
                "paired summary")
    return out


def freeze_display(p, lock, design, summary):
    snapshot = envelope(ROOT/"config"/DISPLAY)
    require(snapshot["body"]["signature"] == lock["signature"], "inconsistent display parent")
    rows = summary["positions"]
    n = design["repeats"]
    planned = design["training"][::p["secondary"]["replicate_stride"]]
    body = dict(schema="paid-write-repeats/1", parent=snapshot["sha256"], h=p["primary"],
                source=digest(summary), n=n, plannedSeeds=planned, positions={})
    for key, row in rows.items():
        a = row["primary"]
        body["positions"][key] = dict(D=a["D"], F=a["F"], E=a["E"], abs_E=a["abs_E"],
            abs_mean_E=a["abs_mean_E"], positive=round(n*a["positive_D"]),
            negative=round(n*a["negative_D"]), large=round(n*a["large"]),
            reverse_abs_E=row["reverse"]["abs_E"])
    require(set(rows) == set(snapshot["body"]["events"]), "missing position in display")
    file = ROOT/"config"/REPETITIONS
    expected = dict(body=body, sha256=digest(body))
    if not file.exists():
        write(file, expected)
    require(envelope(file) == expected, "different conditional estimates in display")


def run(capture=False):
    check_stop()
    with batch() as guard:
        p, lock, design, signature = load()
        sel = lock["design"]["selection"]
        require(design["repeats"] == sel["repeats"] and sel["block"] == SIZE,
                "a partial census needs separate overlap accounting")
        planned = sel["seeds"][::p["secondary"]["replicate_stride"]]
        older = reference_future()
        files = {block_id(*job)+".json" for job in schedule(p,design)}
        require(files == {f.name for f in (FOLDER/"cells").glob("*.json")},
                "incomplete stress grid or unexpected block")
        maps = read(ROOT/"config/maps.json")
        code = hashes(SOURCES)
        guard()
    positions = {h: {} for h in design["horizons"]}
    identities = []
    overlap = 0
    for seed in design["training"]:
        for name in p["maps"]:
            with batch() as guard:
                rows, ids, checked = group(p, lock, design, signature, seed, name,
                    BASE**maps[name]["limit"], seed in planned, guard)
                overlap += checked
                identities.extend(ids)
                for (t,h), item in rows.items():
                    key = (seed,name,t)
                    if h == p["primary"] and seed in planned:
                        prior = older["result"]["positions"][as_key(key)]
                        require(prior == item["primary"], "subgroup point estimates differ")
                    positions[h][key] = item
    require(overlap == len(older["result"]["positions"])*sel["repeats"] and
            len(identities) == len(files), "overlap audit")
    for h, rows in positions.items():
        with batch() as guard:
            require(hashes(SOURCES) == code, "analysis changed during execution")
            groups = aggregate(rows, p, design["training"], guard)
            require(guard.peak < 850, "memory limit")
            out = dict(schema="paid-write-census/1", exploratory=True, signature=signature,
                       sources=code, cells=digest(identities), units=len(identities),
                       h=h, n=design["repeats"], planned_parent=older["sha256"],
                       reused_trials=overlap if h == p["primary"] else 0,
                       estimates=groups, positions={as_key(k): v for k, v in rows.items()})
            guard(probe=True)
            saved = FOLDER/"analysis"/f"h{h}.json"
            # Compact but lossless floats and content hashes.
            checksum = digest(out)
            if not saved.exists():
                write(saved, dict(result=out, sha256=checksum))
            require(read(saved) == dict(result=out, sha256=checksum), "different stored census")
            if capture and h == p["primary"]:
                freeze_display(p, lock, design, out)
        print(canonical(dict(h=h, sha256=checksum, seconds=guard.elapsed(), peak=guard.peak,
                             primary=compact(groups["primary"]), reverse=compact(groups["reverse"]),
                             differences=groups["difference"]["mean"], overlap=out["reused_trials"])))
    check_stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true", help="also create the compact page supplement")
    run(parser.parse_args().capture)
