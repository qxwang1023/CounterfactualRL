"""Recompute one saved training cell and compare all scientific fields in memory."""
from __future__ import annotations

import os
for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def repeat(folder, layout, seed, method, source=ROOT):
    # Import the chosen version once in this process, only after verification.
    sys.path.insert(0, str(source))
    from lab.analysis import parameters, require
    from lab.measure import run_cell
    from lab.runner import job_path, jobs, manifest, remaining, verify_record
    from lab.storage import digest, read
    from lab.world import Board

    limit = perf_counter() + min(165, remaining(ROOT, 3)) - 0.05
    if (ROOT / "STOP_REQUESTED").exists() or limit <= perf_counter():
        raise SystemExit("stopped or session time exceeded")

    def guard():
        if perf_counter() >= limit:
            raise SystemExit("time limit, no file changed")

    info = parameters(folder)
    cfg = info["config"]
    if manifest(cfg) != info:
        raise SystemExit("use the original scientific code, maps and Python minor version. "
                         "Use --historical for the archived development runs.")
    available = {(j["map"], j["seed"], j["method"]): j for j in jobs(info)}
    job = available.get((layout, seed, method))
    if job is None:
        raise SystemExit("not a scheduled map, seed and method")
    saved = read(job_path(folder, job))
    verify_record(saved, job)
    kwargs = {}
    if cfg.get("shared") and method != "A":
        control = available[layout, seed, "A"]
        logged = read(job_path(folder, control))
        verify_record(logged, control)
        kwargs["behavior"] = logged["result"]["behavior"]
    board = Board.from_dict(info["maps"][layout])
    fresh = run_cell(board, seed, cfg, method, guard=guard, **kwargs)
    fresh.pop("seconds")
    require(saved["result"] == fresh, "scientific record mismatch")
    print(f"{folder.name} {layout} {seed} {method} matched, digest={digest(fresh)}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=int)
    p.add_argument("layout", choices=("short", "medium", "long"))
    p.add_argument("seed", type=int)
    p.add_argument("method")
    p.add_argument("--historical", action="store_true", help="use verified old sources in a temporary directory")
    args = p.parse_args()
    folder = ROOT / "runs" / f"{args.run:03d}"
    if args.historical:
        from history import materialize
        (ROOT / ".local").mkdir(exist_ok=True)
        with TemporaryDirectory(dir=ROOT / ".local") as tmp:
            legacy = Path(tmp) / "source"
            materialize(folder, legacy)
            repeat(folder, args.layout, args.seed, args.method, legacy)
    else:
        repeat(folder, args.layout, args.seed, args.method)
