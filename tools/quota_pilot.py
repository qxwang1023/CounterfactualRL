"""Four isolated sizing blocks. Emit only time, memory, size and integrity metadata."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from tools import quota_batch as unit
from tools.quota_protocol import expand, inputs, measured, pilot_identity
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable


def tasks(settings):
    for phase in unit.PHASES:
        for i, interval in enumerate(settings["timing"]):
            for part in unit.parts(phase):
                yield unit.job(phase, settings["timing_lottery_offset"]+i, expand(interval), part,
                               i % 8 if phase == "screen" else 0)


def bind_file(root, path, doc, verify):
    with batch(root):
        require(path.resolve() == path and path.is_relative_to(root), "pilot checkpoint location")
        if not verify:
            immutable(path, doc)
        require(canonical(read(path)) == canonical(doc), "changed pilot checkpoint")


def meter_record(task, elapsed, peak, size, science):
    return dict(task=task, seconds=elapsed, peak_mib=peak, bytes=size, science=science)


def measure(*, root=ROOT, verify=False, progress=None, limit=None):
    require(limit is None or (not verify and type(limit) is int and limit > 0), "pilot limit")
    plan, s = inputs()
    info = pilot_identity(train=True)
    signature = digest(info)
    jobs = list(tasks(s))
    folder = root / "runs" / plan["runs"]["pilot"]
    require(folder.resolve() == folder and (not folder.exists() or (folder / "manifest.json").exists()
            or not any(folder.iterdir())), "pilot directory identity")
    bind_file(root, folder/"manifest.json", dict(signature=signature, pilot=info,
              order=digest(jobs), purpose="isolated timing only"), verify)
    allowed = {unit.filename(job) for job in jobs}
    for name in ("meters", "cells"):
        sub = folder / name
        require(sub.resolve() == sub and {p.name for p in sub.glob("*.json")} <= allowed, "pilot file")
    budget = s["disk"]["raw_cap_bytes"] - sum(f.stat().st_size for f in folder.rglob("*.json"))
    anchors, saved, meters = {}, {}, {}
    new = 0
    for task in jobs:
        check_stop(root)
        phase, n, part = (task[k] for k in ("phase", "number", "part"))
        which = unit.GATE[phase]
        if which and which not in anchors:
            prior = unit.GATES[which]
            ids = [saved[j["phase"], j["number"], j["part"]][1] for j in jobs if j["phase"] in prior]
            anchors[which] = digest([signature, which, ids])
            bind_file(root, folder/(which+".json"), dict(units=ids, signature=anchors[which]), verify)
        dep = {p: saved[p, n, 0] for p in unit.PARENTS[phase]}
        bound = unit.binding(task, signature, {k: v[1] for k, v in dep.items()}, anchors.get(which))
        parents = {k: v[0] for k, v in dep.items()}
        target = unit.path_for(folder, task)
        with batch(root) as guard:
            obs, science, timings, fresh = unit.unit(target, bound, parents, guard,
                                                     verify=verify, available=budget)
            saved[phase, n, part] = obs, science
            guard(probe=True)
            size = target.stat().st_size
            meter = folder / "meters" / target.name
            require(meter.resolve() == meter, "meter location")
            if fresh:
                budget -= size
                new += 1
                peak = max(guard.peak, timings["components"].get("worker_peak_mib", 0))
                data = meter_record(task, guard.elapsed(), peak, size, science)
                immutable(meter, dict(cost=data, sha256=digest(data)))
            elif not verify and not meter.exists():
                # A durable cell with a missing clock cannot be timed by a cache hit.
                data = meter_record(task, 150, max(timings["peak_mib"],
                    timings["components"].get("worker_peak_mib", 0)), size, science)
                immutable(meter, dict(cost=data, sha256=digest(data)))
            receipt = read(meter)
            cost = receipt["cost"]
            require(set(receipt) == {"cost", "sha256"} and receipt["sha256"] == digest(cost)
                    and cost["task"] == task and cost["science"] == science and cost["bytes"] == size
                    and timings["seconds"] <= cost["seconds"] <= 150
                    and timings["peak_mib"] <= cost["peak_mib"] < 850, "pilot measurement")
            meters[phase, n, part] = cost
            if fresh:
                if progress:
                    progress(cost)
                print(f"{target.stem} {cost['seconds']:.3f}s {size} B {cost['peak_mib']} MiB", flush=True)
        if limit is not None and new >= limit:
            return None
    for name in ("meters", "cells"):
        require({p.name for p in (folder/name).glob("*.json")} == allowed, "pilot coverage")
    receipts = []
    for i in range(len(s["timing"])):
        summary = {}
        for p in unit.PHASES:
            group = [meters[p, i+s["timing_lottery_offset"], j] for j in unit.parts(p)]
            summary[p] = dict(units=len(group), seconds=sum(a["seconds"] for a in group),
                              longest=max(a["seconds"] for a in group),
                              peak_mib=max(a["peak_mib"] for a in group),
                              bytes=sum(a["bytes"] for a in group), meters=digest(group))
        receipts.append(dict(index=i, phases=summary))
    return dict(pilot_hash=signature, receipts=receipts, costs=measured(receipts))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="check an existing complete timing run")
    result = measure(**vars(cli.parse_args()))
    print(canonical(result["costs"]))
