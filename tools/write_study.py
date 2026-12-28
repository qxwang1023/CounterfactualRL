"""Collect bounded, restartable paid-write units. Never invoked by the offline viewer."""
from __future__ import annotations

import argparse
from math import ceil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import (Halt, batch, check_stop, compute, immutable, plan, utc_offset_time)
from lab.runner import remaining
from lab.storage import canonical, digest, read
from lab.write_fork import check
from lab.write_grid import job_name, jobs_for, validate_plan
from lab.write_records import (ANALYSIS, LOCK, RUN, engine_info, hashes, locked_plan,
                               record_path, verify_record)

TIMING = ROOT/"runs/011"
BLOCK = 8
ROLES = tuple(RUN)


def prior_training_seeds(guard):
    """Index all original configurations, cell names and per-run seed declarations."""
    seen = set()
    count = 0
    for file in sorted((ROOT/"config").glob("*.json")):
        guard()
        if file.name in ("write-lock.json", "write-plan.json"):
            continue
        value = read(file)
        if isinstance(value, dict):
            seen.update(value.get("seeds", []))
    for i in range(1, 11):
        guard()
        folder = ROOT/f"runs/{i:03d}"
        cfg = read(folder/"parameters.json")["config"]
        names = {p.stem for p in (folder/"cells").glob("*.json")}
        check(names == {f"{m}-{s}-{k}" for m in cfg["maps"] for s in cfg["seeds"]
                        for k in cfg["methods"]}, f"historical cell identity {i}")
        count += len(names)
        seen.update(cfg["seeds"])
    return dict(count=count, seeds=sorted(seen))


def timing_design(p):
    validate_plan(p, read(ROOT/"config/study.json"))
    return dict(engine=engine_info(), timing=p["timing"], repeats=BLOCK, block=BLOCK,
                purpose="cost only, excluded from confirmation")


def timing_jobs(p):
    # Use all timing seeds for every role, regardless of the later sampling stride.
    for seed in p["timing"]:
        for role in ROLES:
            selected = dict(seeds=[seed], repeats=BLOCK, block=BLOCK)
            yield from jobs_for(p, selected, role)


def timing():
    p = plan()
    info = timing_design(p)
    signature = digest(info)
    with batch():
        immutable(TIMING/"manifest.json", info)
    for job in timing_jobs(p):
        name = job_name(job)
        receipt = TIMING/"costs"/(name+".json")
        with batch() as guard:
            record, reused = compute(TIMING, job, p, signature, guard)
            if reused:
                check(receipt.is_file(), "orphan timing cell, record a deviation before retry")
                cost = read(receipt)
                check(cost["record"] == record["checksum"], "time receipt mismatch")
            else:
                cost = dict(record=record["checksum"], seconds=guard.elapsed(),
                            bytes=record_path(TIMING, job).stat().st_size,
                            peak_mib=guard.peak)
                immutable(receipt, cost)
        print(name, "reused" if reused else "timed", canonical(cost), flush=True)
    check_stop()


def measured_costs(p, guard):
    design = timing_design(p)
    check(design == read(TIMING/"manifest.json"), "timing design changed")
    costs = {}
    receipts = []
    for job in timing_jobs(p):
        guard()
        path = record_path(TIMING, job)
        row = verify_record(read(path), digest(design), job, p)
        cost = read(TIMING/"costs"/(job_name(job)+".json"))
        check(row["checksum"] == cost["record"] and path.stat().st_size == cost["bytes"] and
              row["runtime"]["seconds"] <= cost["seconds"] < 165 and
              0 <= cost["peak_mib"] < 850, "timing record")
        receipts.append(cost)
        group = costs.setdefault(str(job["seed"]), {})
        total = group.setdefault(job["role"], dict(seconds=0., bytes=0))
        for key in total:
            total[key] += cost[key]
    slow = {role: {key: max(row[role][key] for row in costs.values()) for key in ("seconds", "bytes")}
            for role in ROLES}
    return dict(seeds=costs, worst=slow, receipts=digest(receipts),
                maximum_batch=max(c["seconds"] for c in receipts),
                peak_mib=max(c["peak_mib"] for c in receipts))


def choose(p, costs, seconds, space):
    """Consequently a faster outcome cannot affect the selected sample size."""
    room = {k: int(x*(1-p["reserve"])) for k, x in (("seconds", seconds), ("bytes", space))}
    worst = costs["worst"]
    # Reserve time for audit and reporting, and for the independent recomputation.
    fixed = dict(seconds=900, bytes=20_000_000)
    stride = p["secondary"]["replicate_stride"]

    def forecast(n, k=0, reverse=False):
        replicas = ceil(n/stride)*ceil(k/BLOCK)
        return {unit: fixed[unit] + 2*n*worst["main"][unit] +
                int(reverse)*n*worst["reverse"][unit] + replicas*worst["future"][unit]
                for unit in room}

    def fits(estimate):
        return all(estimate[unit] <= available for unit, available in room.items())

    n = next((size for size in p["tiers"] if fits(forecast(size))), None)
    if n is None:
        raise Halt("no full tier fits, label and document a pilot separately")
    reverse = fits(forecast(n, reverse=True))
    k = next((r for r in p["secondary"]["replicate_tiers"]
              if fits(forecast(n, r, reverse))), 0)
    return dict(seeds=p["candidates"][:n], reverse=reverse, block=BLOCK, repeats=k,
                reserve=p["reserve"], allowance=room, fixed=fixed, available_seconds=seconds,
                available_bytes=space, prediction=forecast(n, k, reverse))


def lock_design():
    check(not LOCK.exists(), "lock already exists")
    p = plan()
    with batch() as guard:
        check(all(not (ROOT/"runs"/k).exists() for k in set(RUN.values())),
              "confirmation directory already exists")
        old = prior_training_seeds(guard)
        check(set(old["seeds"]).isdisjoint(p["candidates"] + p["timing"]), "training seed reused")
        costs = measured_costs(p, guard)
        used = sum(f.stat().st_size for f in TIMING.rglob("*") if f.is_file())
        # Upper bound for project notes, fixtures and preliminary code outside run 011.
        allowance = p["limits"]["added_bytes"] - used - 5_000_000
        selection = choose(p, costs, int(remaining(ROOT, 600)), allowance)
        design = dict(frozen=utc_offset_time(), engine=engine_info(), history=old,
                      analysis=hashes(ANALYSIS), timing=costs, selection=selection)
        guard()
        immutable(LOCK, dict(design=design, signature=digest(design)))
        locked_plan(training=True)
    print(canonical(dict(frozen=design["frozen"], signature=digest(design),
                         timing=costs, selected=selection)))


def collection_name(root, role, replica):
    folder = root/"runs"/RUN[role]
    if replica:
        folder = root/".local"/"write-replica"/RUN[role]
    check(folder.resolve() == folder, "redirected output folder")
    return folder


def collect(role, *, seed=None, replica=False, limit=None, progress=None):
    check_stop()
    p, lock = locked_plan(training=True)
    selection, signature = lock["design"]["selection"], lock["signature"]
    check(role != "reverse" or selection["reverse"], "secondary coupling not scheduled")
    check(not replica or seed is not None, "give one seed for a separate clean replay")
    jobs = list(jobs_for(p, selection, role))
    if seed is not None:
        jobs = [j for j in jobs if j["seed"] == seed]
    check(jobs and (limit is None or limit > 0), "no scheduled job for this request")
    folder = collection_name(ROOT, role, replica)
    with batch():
        immutable(folder/"manifest.json", dict(signature=signature,
                  number=RUN[role], design="config/write-lock.json", separate_copy=replica))
    new = reused = 0
    ceiling = p["limits"]["added_bytes"]
    used = sum(f.stat().st_size for base in [TIMING, ROOT/"runs/012", ROOT/"runs/013",
                                             ROOT/".local/write-replica"]
               for f in base.rglob("*") if f.is_file())
    for i, job in enumerate(jobs, 1):
        check_stop()
        if limit is not None and new >= limit:
            break
        if used >= ceiling - 25_000_000:
            raise Halt("storage reserve reached")
        name = job_name(job)
        if progress:
            progress("starting", job, i-1, len(jobs), None)
        with batch() as guard:
            record, was_done = compute(folder, job, p, signature, guard)
            if replica:
                source = record_path(ROOT/"runs"/RUN[role], job)
                other = verify_record(read(source), signature, job, p)
                check(record["science"] == other["science"], "replica mismatch")
        if not was_done:
            new += 1
            used += record_path(folder, job).stat().st_size
        else:
            reused += 1
        check_stop()
        if progress:
            progress("committed", job, i, len(jobs), record)
        if (not was_done and new <= 2) or i % 12 == 0 or i == len(jobs):
            print(f"{i}/{len(jobs)} {name} new={new} reused={reused} "
                  f"{guard.elapsed():.2f}s peak={guard.peak}MiB", flush=True)
    return dict(role=role, tasks=len(jobs), new=new, reused=reused, unvisited=len(jobs)-new-reused)


def status():
    check_stop()
    p, lock = locked_plan()
    selected = lock["design"]["selection"]
    print("design", lock["signature"], "first", selected["seeds"][0], "n", len(selected["seeds"]))
    for role in ROLES:
        if role == "reverse" and not selected["reverse"]:
            print("reverse not scheduled")
            continue
        jobs = list(jobs_for(p, selected, role))
        folder = ROOT/"runs"/RUN[role]
        missing = [job_name(j) for j in jobs if not record_path(folder, j).is_file()]
        print(role, len(jobs)-len(missing), "/", len(jobs), "unverified files; next", missing[:1])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    for name in ("time", "lock", "status"):
        sub.add_parser(name)
    run = sub.add_parser("collect", help="resume only a locked collection")
    run.add_argument("role", choices=ROLES)
    run.add_argument("--seed", type=int)
    run.add_argument("--replica", action="store_true")
    run.add_argument("--limit", type=int, help="maximum number of new units")
    args = cli.parse_args()
    check_stop()
    if args.action == "collect":
        print(canonical(collect(args.role, seed=args.seed, replica=args.replica, limit=args.limit)))
    else:
        {"time": timing, "lock": lock_design, "status": status}[args.action]()
    check_stop()


if __name__ == "__main__":
    try:
        main()
    except (Halt, ValueError, OSError, KeyboardInterrupt) as exc:
        sys.exit(f"paid-write stop: {exc or type(exc).__name__}")
