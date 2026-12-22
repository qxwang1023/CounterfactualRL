"""Compare a single changed factor across matched cells, including missing attainment."""
import argparse
import os
for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

from pathlib import Path
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.analysis import AXES, group, load_run, paired, require
from lab.runner import job_path, jobs
from lab.storage import read


def compare(a, b, left, right, identical=False):
    one, x = load_run(a)
    two, y = load_run(b)
    require(one["maps"] == two["maps"], "maps differ")
    for name in ("seeds", "budget", "intervals", "episodes", "eval_epsilon", "threshold"):
        require(one["config"][name] == two["config"][name], f"split or metric mismatch: {name}")
    print(f"{a.name} {left} minus {b.name} {right}")
    if identical:
        require(left == right, "use the same method to audit a common control")
        checked = 0
        for job in jobs(one):
            if job["method"] not in (left, left+"T"):
                continue
            newer = read(job_path(a, job))["result"]
            older = read(job_path(b, job))["result"]
            for key in ("q_hash", "policy", "views"):
                require(newer[key] == older[key], f"control differs: {job} {key}")
            for p, q in zip(newer["points"], older["points"], strict=True):
                require(all(p[k] == q[k] for k in p.keys() & q.keys()), "point mismatch")
            checked += 1
        require(checked > 0, "control not found")
        print(f"identical Q values, preferences, schedules and common counters in {checked} cells")
    for axis in AXES:
        xx = [r for r in x if r["method"] == left and r["axis"] == axis]
        yy = [r for r in y if r["method"] == right and r["axis"] == axis]
        for layout in ["all", *one["config"]["maps"]]:
            l = [r for r in xx if layout == "all" or layout == r["map"]]
            r = [r for r in yy if layout == "all" or layout == r["map"]]
            effect = paired(l, r)
            print(f"{axis:<5} {layout:<6} {effect['mean']:+.4f} "
                  f"[{effect['low']:+.4f},{effect['high']:+.4f}]  "
                  f"mean AUC {fmean(i['auc'] for i in l):.4f} / {fmean(i['auc'] for i in r):.4f}")
    for (name, method), rows in group([r for r in x if r["axis"] == "real"
                                       and r["method"] in (left, right)], "map", "method").items():
        points = [read(a/"cells"/f"{name}-{r['seed']}-{r['raw_method']}.json")["result"]["points"][-1]
                  for r in rows]
        metrics = ("branch_starts", "sim_wins", "covered", "train_wins")
        print(name, method, {k: fmean(p[k] for p in points) for k in metrics if k in points[0]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_a", type=int)
    parser.add_argument("method_a")
    parser.add_argument("run_b", type=int)
    parser.add_argument("method_b")
    parser.add_argument("--identical", action="store_true")
    args = parser.parse_args()
    compare(ROOT/"runs"/f"{args.run_a:03d}", ROOT/"runs"/f"{args.run_b:03d}",
            args.method_a, args.method_b, args.identical)
