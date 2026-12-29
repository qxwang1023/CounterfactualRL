"""Measure two isolated complete blocks before sizing. No pilot outcome enters selection."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read
from tools import screen_batch as unit
from tools.screen_protocol import (PHASES, POST, PRE, expand, measured_costs, pilot_identity,
                                   plan_data)
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable

OFFSET = 10_000  # separate lotteries from every study block


def schedule(p):
    for phase in PHASES:
        for k, segment in enumerate(p["selection"]["pilot"]):
            for part in unit.parts(phase):
                yield unit.job(phase, OFFSET+k, expand(segment), part)


def checkpoint(root, path, value, verify):
    with batch(root):
        if not verify:
            immutable(path, value)
        require(read(path) == value, "pilot manifest or seal changed")


def measure(*, root=ROOT, verify=False, progress=None, limit=None):
    p = plan_data()
    settings = pilot_identity()
    signature = digest(settings)
    folder = root / "runs" / p["runs"]["pilot"]
    require(folder.resolve() == folder, "non-local pilot directory")
    tasks = list(schedule(p))
    checkpoint(root, folder/"manifest.json", dict(signature=signature, identity=settings,
               order=digest(tasks), role="timing only"), verify)
    allowed = {unit.path_for(folder, job) for job in tasks}
    require(set((folder/"cells").glob("*.json")) <= allowed, "unscheduled pilot file")
    budget = p["resources"]["raw_bytes"] - sum(f.stat().st_size for f in folder.rglob("*.json"))
    saved, receipt = {}, {}
    seal = None
    count = 0
    for task in tasks:
        check_stop(root)
        phase, number, part = (task[k] for k in ("phase", "number", "part"))
        if phase in POST and seal is None:
            pre = [saved[k, stage, 0][1] for stage in PRE for k in (OFFSET, OFFSET+1)]
            seal = digest([signature, pre])
            checkpoint(root, folder/"seal.json", dict(pre=pre, seal=seal), verify)
        sources = {key: saved[number, key, 0] for key in unit.PARENTS[phase]}
        bind = unit.bindings(task, signature, {k: v[1] for k, v in sources.items()}, seal)
        parents = {k: v[0] for k, v in sources.items()}
        path = unit.path_for(folder, task)
        with batch(root) as guard:
            data, scientific, timing, fresh = unit.unit(path, bind, parents, guard,
                                                       verify=verify, available=budget)
            guard(probe=True)
            saved[number, phase, part] = data, scientific
            size = path.stat().st_size
            meter = folder / "meters" / path.name
            if fresh:
                cost = dict(task=task, seconds=guard.elapsed(), peak_mib=guard.peak,
                            bytes=size, scientific=scientific, basis="wall")
                budget -= size
                count += 1
                immutable(meter, dict(cost=cost, checksum=digest(cost)))
                if progress:
                    progress(cost, timing)
                print(f"{path.stem}: {cost['seconds']:.3f}s {size} bytes {guard.peak} MiB", flush=True)
            if not verify and not meter.exists():
                # A crash in the narrow interval between the two atomic writes
                # must not turn an unmeasured write cost into a reported time.
                # Use the full guard allowance as the sizing ceiling instead.
                cost = dict(task=task, seconds=150, peak_mib=timing["peak_mib"], bytes=size,
                            scientific=scientific, basis="interrupted-write-ceiling")
                immutable(meter, dict(cost=cost, checksum=digest(cost)))
            metered = read(meter)
            stored = metered["cost"]
            require(metered["checksum"] == digest(stored) and stored["scientific"] == scientific
                    and stored["task"] == task and stored["peak_mib"] >= timing["peak_mib"]
                    and stored["bytes"] == size and stored["seconds"] >= timing["seconds"] > 0,
                    "pilot meter mismatched")
            receipt[number, phase, part] = stored
        if limit and count >= limit:
            return None
    require(set((folder/"cells").glob("*.json")) == allowed, "incomplete pilot")
    costs = []
    for i in range(2):
        phases = {}
        for phase in PHASES:
            rows = [receipt[OFFSET+i, phase, part] for part in unit.parts(phase)]
            phases[phase] = dict(batches=len(rows), bytes=sum(v["bytes"] for v in rows),
                                 ceiling_count=sum(v["basis"] != "wall" for v in rows),
                                 seconds=sum(v["seconds"] for v in rows),
                                 peak_mib=max(v["peak_mib"] for v in rows),
                                 longest=max(v["seconds"] for v in rows), digest=digest(rows))
        costs.append(dict(number=i, phases=phases))
    return dict(pilot_signature=signature, costs=measured_costs(costs), receipts=costs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="only inspect the recorded measurements")
    args = cli.parse_args()
    result = measure(verify=args.verify)
    print(canonical(result["costs"]))
