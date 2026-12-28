"""Build the numerical report from portable observations, without fitting any learner."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.inspection import schedule_review
from lab.replication_data import (CELLS, MARKS, checked, history, identify, opening, pack,
                                  positions, read_panel)
from lab.replication_stats import METRICS, category, contrast
from lab.replication_tables import anchor_table, dense_table, future_table, main_table
from lab.storage import atomic, canonical, digest, read, write
from tools.replication_engine import METHODS, decode_path
from tools.write_reference import require
from tools.write_runtime import batch, check_stop

SUMMARY = "config/replication-summary.json"


def csv_data(events, p, seeds):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["seed", "map", "t", "h", *CELLS, *METRICS, "large", "screen",
                     "screen_M", "screen_R", *("first_"+k for k in MARKS)])
    for key in positions(p, seeds):
        event = events[key]
        for h, y in zip(p["horizons"], event["y"], strict=True):
            stats = contrast(y)
            writer.writerow([*identify(key), h, *y, *(stats[k] for k in METRICS),
                             int(stats["abs_E"] >= p["tail"]),
                             *(category(stats["D"], stats[k], p["material"])
                               for k in ("F", "FM", "FR")), *event["first"]])
    return stream.getvalue().encode("utf-8")


def save_local(root, name, value, guard):
    """Convenience output for a full recomputation. Installed public files do not depend on it."""
    guard()
    path = root / "runs/022/analysis" / name
    require(path.resolve() == path, "unsafe local report path")
    if not path.exists():
        atomic(path, value)
    require(path.read_bytes() == value, "local evidence mismatch " + name)


def integer_check(primary, reference, p, denoms, seeds, guard):
    """Recover the primary endpoint independently from the published exact cells."""
    counts = Counter()
    maximum = 0.
    idx = p["horizons"].index(p["primary"])
    scale = 2*max(denoms.values())
    sum_abs = 0
    for key in positions(p, seeds):
        if counts["positions"] % 256 == 0:
            guard()
        den = denoms[identify(key)[1]]
        row = reference[key]
        require(len(row) == 4 and all(type(v) is int and 0 <= v <= den for v in row),
                "exact numerator")
        y = primary[key]["y"][idx]
        maximum = max(maximum, *(abs(v/den-b) for v, b in zip(row, y, strict=True)))
        a, b, c, d = row
        gap = a+c-b-d
        signed = 2*(a-d)
        fixed = a+b-c-d
        require(signed-fixed == gap, "integer identity")
        require(scale % (2*den) == 0, "incompatible map denominators")
        sum_abs += abs(gap) * (scale//(2*den))
        counts.update(positions=1, strict_zero=int(not gap),
                      zero=int(abs(gap)*10**12 <= 2*den), tail=int(abs(gap)*10 >= den),
                      missed=int(abs(signed)*50 >= den > abs(fixed)*50),
                      reversal=int(signed*fixed < 0 and min(abs(signed), abs(fixed))*50 >= den))
    require(maximum <= p["tolerance"], "integer comparison failed")
    return dict(counts, maximum_error=maximum, abs_E=sum_abs/(scale*counts["positions"]))


def summarize(root=ROOT, *, local=False, primary_only=False):
    check_stop(root)
    p, spec, selected, signature = opening(root)
    seeds = selected["training"]
    denoms = {k: 600**v["limit"] for k, v in read(root / "config/maps.json").items()}
    panels = {}
    work = {}

    def panel(kind):
        chart = read_panel(kind, root)
        panels[kind] = digest(chart)
        work[kind] = chart["work"]
        return chart["events"]

    with batch(root) as guard:
        current = panel("main")
        main, by_seed = main_table(current, p, seeds, guard)
        data = csv_data(current, p, seeds)
        csv_hash = sha256(data).hexdigest()
        if local:
            save_local(root, "main.csv", data, guard)
            save_local(root, "main.json", (canonical(pack(dict(main, by_seed=by_seed)))+"\n").encode(), guard)
        del data, by_seed
    result = dict(schema="paid-write-tables/1", signature=signature, panels=panels,
                  primary_csv=csv_hash, work=work, current=main)
    if primary_only:
        return result
    with batch(root) as guard:
        prior_seeds, prior = history(root)
        result["prior"] = main_table(prior, p, prior_seeds, guard)[0]
        del prior
        exact = integer_check(current, panel("reference"), p, denoms, seeds, guard)
        table = main["tables"][str(p["primary"])]["overall"]
        screening = table["screening"]["F"]
        require(abs(exact["abs_E"] - table["mean"]["abs_E"]) <= 1e-12 and
                (exact["zero"], exact["tail"], exact["reversal"], exact["missed"]) ==
                (table["zero"], table["tail"], screening["reversal"], screening["miss"]),
                "integer thresholds or primary endpoint")
        result["exact"] = exact
    with batch(root) as guard:
        paths = panel("dense")
        dense, details = dense_table(paths, current, p, selected["dense"], guard,
                                     decode_path, denoms)
        result["dense"] = dense
        if local:
            save_local(root, "dense.json", (canonical(pack(details))+"\n").encode(), guard)
        del details
    with batch(root) as guard:
        review = schedule_review(paths, selected["dense"], denoms, p, guard, decode_path)
        require(review["grids"]["registered"]["caught"] == dense["overall"]["caught"] and
                review["ever"] == dense["overall"]["ever"], "mismatched schedule review")
        result["schedules"] = review
        del paths
    with batch(root) as guard:
        result["anchor"] = anchor_table(panel("anchor"), current, p, selected["anchor"], guard)
    with batch(root) as guard:
        future, entries = future_table(panel("future"), current, p, selected["future"], guard,
                                       denoms, selected["trials"], spec["subset"]["first_trial"])
        result["future"] = future
        if local:
            save_local(root, "future.json", (canonical(pack(entries))+"\n").encode(), guard)
    require(set(panels) == set(METHODS), "incomplete report")
    return result


def report(body):
    table = body["current"]["tables"]["128"]
    overall = table["overall"]
    print(f"{table['seeds']} training seeds, {overall['n']} positions, h=128")
    print("Percentage points, paired intervals")
    for k in ("D", "FM", "FR", "F", "E", "abs_EM", "abs_ER", "abs_E"):
        lo, hi = table["intervals"][k]["ci"]
        print(f"{k:8s} {100*overall['mean'][k]:10.6f} [{100*lo:.6f}, {100*hi:.6f}]")
    print("Decision:", table["decision"], "| Tail:", overall["tail"], "| Seeds:", table["tail_seeds"])
    print("Screen:", overall["screening"]["F"])
    print("Highest contribution:", table["influence"])
    print("Illustrations:", body["current"]["examples"])
    if "dense" in body:
        a = body["dense"]["overall"]
        print("Dense:", {k: a[k] for k in ("n", "ever", "caught", "missed", "capture", "censored")})
        print("Unobserved at all four:", body["dense"]["examples"]["hidden"])
        print("R anchor:", body["anchor"]["tables"]["128"])
        print("Future means:", body["future"]["means"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="write immutable CSV and detail files in runs/022")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--primary-only", action="store_true", help="provisional report before the independent check")
    mode.add_argument("--create", action="store_true", help="also write the complete report when missing")
    args = parser.parse_args()
    if args.local:
        from tools.replication_design import loaded
        from tools.replicate import inspect_grid
        spec, _, selected, signature = loaded()
        inspect_grid(ROOT, spec, selected, "main", signature, complete=True)
    result = summarize(primary_only=args.primary_only, local=args.local)
    if args.primary_only:
        print("Provisional diagnostics only. Excludes the independent and dense checks.")
    else:
        path = ROOT / SUMMARY
        with batch() as guard:
            if args.create and not path.exists():
                write(path, pack(result))
            require(checked(path) == result, "tables differ from published report")
            guard()
        print("Verified", digest(result))
    report(result)


if __name__ == "__main__":
    main()
