"""Rebuild paired comparisons from the two CSVs. Optionally verify a downloaded pairs JSON."""
from __future__ import annotations

import argparse
import csv
from itertools import pairwise
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, read
from tools.check_traces import unique_fields

REPORT = ROOT / "report"
AXES = ("real", "total")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_cells(folder, config):
    """Integrate adjacent win counts, independent of the saved AUC and browser weights."""
    curves, costs = {}, {}
    fields = ("axis", "method", "map", "seed")
    with (folder / "curves.csv").open(encoding="utf-8", newline="") as src:
        for row in csv.DictReader(src):
            key = tuple(row[k] for k in fields)
            series = curves.setdefault(key, [])
            tick = int(row["budget"])
            wins = int(row["wins"])
            require(tick * config["intervals"] == len(series) * config["budget"] and
                    0 <= wins <= int(row["episodes"]) == config["episodes"], f"invalid checkpoint {key}")
            series.append(wins)
    with (folder / "metrics.csv").open(encoding="utf-8", newline="") as src:
        for row in csv.DictReader(src):
            key = tuple(row[k] for k in fields)
            require(key in curves and key not in costs, f"missing or repeated cell {key}")
            counts = {k: int(row[k]) for k in ("real", "sim", "replay", "updates")}
            require(counts["real"] + counts["sim"] + counts["replay"] == counts["updates"] and
                    counts["real"] + (counts["sim"] if row["axis"] == "total" else 0) == config["budget"],
                    f"budget mismatch {key}")
            costs[key] = dict(raw=row["raw_method"], **counts)
    require(costs.keys() == curves.keys(), "curve and metric cells differ")
    require(all(len(values) == config["intervals"] + 1 for values in curves.values()), "truncated curve")
    return {key: sum(a + b for a, b in pairwise(v)) for key, v in curves.items()}, costs


def references(folder=REPORT):
    study = read(folder / "summary.json")
    cfg = study["config"]
    scores, costs = read_cells(folder, cfg)
    seeds = cfg["seeds"]
    require(len(seeds) == len(set(seeds)) > 1, "need distinct seeds")
    unit = 2 * cfg["episodes"] * cfg["intervals"]
    result = {}
    for level in ("all", *cfg["maps"]):
        maps = cfg["maps"] if level == "all" else [level]
        scale = len(maps) * unit
        pairs = {a: study["views"][a][level]["pairs"] for a in AXES}
        require(pairs["real"].keys() == pairs["total"].keys(), "unpaired methods")
        for name in pairs["real"]:
            if (ROOT / "STOP_REQUESTED").exists():
                raise SystemExit("Pair review stopped by STOP_REQUESTED.")
            left, right = name.split("-")
            rows = [dict(seed=s) for s in seeds]
            counts, summary = {}, {}
            for axis in AXES:
                counts[axis] = {}
                for method in (left, right):
                    charges = [costs[axis, method, m, str(s)] for m in maps for s in seeds]
                    require(all(c == charges[0] for c in charges), f"inconsistent costs {name}")
                    counts[axis][method] = charges[0]
                gaps = []
                for row in rows:
                    s = str(row["seed"])
                    items = [dict(map=m, left=scores[axis, left, m, s], right=scores[axis, right, m, s])
                             for m in maps]
                    x, y = (sum(item[k] for item in items) for k in ("left", "right"))
                    gaps.append(x - y)
                    row[axis] = dict(left=x/scale, right=y/scale, gap=(x-y)/scale, byMap=items)
                n = len(rows)
                leave = [sum(gaps[:i] + gaps[i+1:]) / ((n-1)*scale) for i in range(n)]
                ref = pairs[axis][name]
                mean = sum(gaps)/(n*scale)
                pos, neg = sum(v > 0 for v in gaps), sum(v < 0 for v in gaps)
                require(abs(ref["mean"] - mean) < 1e-12 and (pos, neg, n) ==
                        (ref["positive"], ref["negative"], ref["n"]), f"pair mismatch {axis}/{level}/{name}")
                means = {k: sum(item[k] for row in rows for item in row[axis]["byMap"])/(scale*n)
                         for k in ("left", "right")}
                summary[axis] = dict(**means, gap=mean, positive=pos, tied=n-pos-neg, negative=neg,
                                     interval95=[ref["low"], ref["high"]], leaveOneOut=[min(leave), max(leave)])
            result[f"{level}/{name}"] = dict(
                schema="counterfactualrl.pairs/1", run=study["run"], signature=study["signature"],
                level=level, maps=maps, left=left, right=right, budget=cfg["budget"],
                episodes=cfg["episodes"], intervals=cfg["intervals"], unitsPerMap=unit,
                byMapUnit="sum of endpoint wins plus twice each interior win count divided by unitsPerMap gives normalized area",
                costs=counts, summary=summary, points=rows)
    return result


def verify_download(file, expected):
    if file.stat().st_size > 256 * 1024:
        raise ValueError("pair file exceeds 256 KiB")
    data = json.loads(file.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    require(isinstance(data, dict), "expected an object")
    key = f"{data.get('level')}/{data.get('left')}-{data.get('right')}"
    require(key in expected, "unknown layout or method pair")
    # JSON has one number type. Do not accept true in place of 1 or false for 0.
    def equal(a, b):
        if isinstance(b, dict):
            return isinstance(a, dict) and a.keys() == b.keys() and all(equal(a[k], v) for k, v in b.items())
        if isinstance(b, list):
            return isinstance(a, list) and len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
        return type(a) is not bool and a == b
    for part, value in expected[key].items():
        require(equal(data.get(part), value), f"download differs in {part}")
    require(data.keys() == expected[key].keys(), "unexpected fields")
    return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--with-node", action="store_true", help="check all browser calculations too")
    args = parser.parse_args()
    expected = references()
    for file in args.files:
        print(file.name, verify_download(file, expected), "OK")
    if args.with_node:
        node = shutil.which("node")
        require(node, "Node.js required for --with-node")
        subprocess.run([node, "--single-threaded", "tests/check_pairs.js"], cwd=ROOT, check=True,
                       input=canonical(expected).encode("utf-8"), timeout=60)
    primary = expected["all/C1-B1"]["summary"]
    print(len(expected), "method and layout pairs, both budgets checked from CSV wins")
    for axis in AXES:
        row = primary[axis]
        print(f"C1 - B1 {axis:<5} {row['gap']:+.6f}   leave-one-seed-out "
              f"[{row['leaveOneOut'][0]:+.6f}, {row['leaveOneOut'][1]:+.6f}]")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        sys.exit(f"Pair check failed: {exc}")
