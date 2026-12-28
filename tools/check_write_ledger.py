"""Read-only audit of the local, numbered studies. Reject gaps, stale parents and extra units."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read
from lab.write_grid import job_name, jobs_for
from lab.write_records import RUN, locked_plan, record_path, verify_record
from tools.check_write_reference import AUDIT, identity, audit_record
from tools.write_runtime import batch, check_stop
from tools.write_reference import require
from tools.write_study import (TIMING, measured_costs, prior_training_seeds, timing_jobs)
from tools.write_summary import verified_summary


def inventory(folder, expected):
    actual = {p.stem for p in (folder/"cells").glob("*.json")}
    require(len(actual) == len(expected) and actual == set(expected),
            f"wrong coverage at {folder.name}, missing {len(set(expected)-actual)}, "
            f"unexpected {len(actual-set(expected))}")


def receipt(rows, *, result_ids=None):
    require(rows, "missing units")
    stamps = []
    for row in rows:
        t = datetime.fromisoformat(row.get("started") or row["when"])
        require(t.tzinfo is not None and 0 < row["seconds"] < 165 and
                0 < row["peak_mib"] < 850, "invalid time or resource measurement")
        stamps.append(t)
    return dict(units=len(rows), earliest=min(stamps).isoformat(), latest_start=max(stamps).isoformat(),
                measured_seconds=fsum(r["seconds"] for r in rows),
                longest=max(r["seconds"] for r in rows), peak_mib=max(r["peak_mib"] for r in rows),
                science=digest(result_ids) if result_ids else None)


def summary(path):
    data = read(path)
    require(data["sha256"] == digest(data["result"]), "summary hash "+str(path.name))
    return data["result"]


def planned(p, lock, guard):
    sample = lock["design"]["selection"]
    old = prior_training_seeds(guard)
    require(not set(old["seeds"]).intersection(sample["seeds"]+p["timing"]), "prior seed overlap")
    measured = measured_costs(p, guard)
    require(old == lock["design"]["history"] and measured == lock["design"]["timing"],
            "original seed census or isolated cost records differ from lock")
    jobs = list(timing_jobs(p))
    inventory(TIMING,[job_name(j) for j in jobs])
    costs = [read(TIMING/"costs"/(job_name(j)+".json")) for j in jobs]
    out = {"011_timing":dict(units=len(jobs), measured_seconds=fsum(r["seconds"] for r in costs),
                            longest=measured["maximum_batch"],peak_mib=measured["peak_mib"],
                            science=measured["receipts"])}
    required, references, primary, bills = {n:[] for n in set(RUN.values())}, [], {}, {}
    proof = identity(lock)
    require(read(AUDIT/"manifest.json") == proof, "integer audit design differs")
    ref = digest(proof)
    for role, number in RUN.items():
        original, replica, hashes, ids = [], [], [], []
        steps = Counter()
        folder = ROOT/"runs"/number
        require(read(folder/"manifest.json") == dict(signature=lock["signature"],number=number,
                design="config/write-lock.json",separate_copy=False),"missing collection identity")
        probabilities = 0
        errors = []
        for job in jobs_for(p,sample,role):
            guard()
            name = job_name(job)
            required[number].append(name)
            references.append(name)
            body = verify_record(read(record_path(folder,job)),lock["signature"],job,p)
            confirmation = audit_record(record_path(AUDIT,job),job,ref)
            checked = confirmation["result"]
            require(checked["original"] == body["science"] and checked["max_error"] <= p["tolerance"],
                    "wrong independent parent")
            original.append(body["runtime"])
            replica.append(confirmation["runtime"])
            hashes.append(body["science"])
            ids.append(digest(checked))
            if role == "main":
                primary[name] = body["science"]
            steps.update(body["result"]["work"])
            probabilities += checked["probabilities"]
            errors.append(checked["max_error"])
        totals = verified_summary(role,lock)
        # Future trials share their h=0 table with the factual position. The original engine
        # evaluates it in every trial and saves its identity. The integer engine reconstructs
        # it once in main and checks the hash and paid source at every repeated draw.
        origin_cells = 4*totals["stats"]["trials"] if role == "future" else 0
        require(totals["cells"] == digest(hashes) and totals["work"] == dict(steps) and
                totals["units"] == len(hashes) and probabilities+origin_cells == steps["forward"],
                "unbalanced execution "+role)
        analysis = summary(AUDIT/"analysis"/(role+".json"))
        require(analysis, "no independent analysis")
        if role == "future":
            require(analysis["parent"] == digest(totals) and
                    analysis["verification"]["probabilities"] == probabilities, "repetition totals")
        out[number+"_"+role] = receipt(original,result_ids=hashes)
        out["014_"+role] = dict(receipt(replica,result_ids=ids),
                                 probabilities=probabilities,shared_initial_cells=origin_cells,
                                 max_error=max(errors))
        bills[role] = dict(steps)
    for number,names in required.items():
        inventory(ROOT/"runs"/number,names)
    inventory(AUDIT,references)
    return out, primary, bills, old["count"]


def path_audit(p, lock, primary, guard):
    from tools.check_write_paths import PATHS, meta, record
    setup = meta(lock)
    sig = digest(setup)
    require(read(PATHS/"manifest.json") == setup,"path controls")
    inventory(PATHS, list(primary))
    costs, ids = [], []
    for job in jobs_for(p,lock["design"]["selection"],"main"):
        guard()
        rec = record(record_path(PATHS,job),job,sig)
        require(rec["result"]["source"] == primary[job_name(job)], "path source mismatch")
        costs.append(rec["runtime"])
        ids.append(digest(rec["result"]))
    totals = summary(PATHS/"summary.json")
    require(totals["signature"] == sig and totals["data"] == digest(ids), "path census")
    return receipt(costs,result_ids=ids)


def extended(guard):
    from tools.write_stress import FOLDER, load, schedule, block_id, read_block, decode
    p, _, d, sig = load()
    jobs = list(schedule(p,d))
    inventory(FOLDER, [block_id(*j) for j in jobs])
    costs, ids = [], []
    for job in jobs:
        guard()
        data = read_block(FOLDER/"cells"/(block_id(*job)+".json"),sig,*job)
        decode(data["result"])
        ids.append(data["result"]["integer_sha256"])
        costs.append(data["runtime"])
    for h in d["horizons"]:
        totals = summary(FOLDER/"analysis"/f"h{h}.json")
        require(totals["signature"] == sig and totals["cells"] == digest(ids) and
                totals["h"] == h, "stress summary mismatch")
    from tools.check_write_conditioning import DEST, SOURCES
    from lab.write_records import hashes
    extra = summary(DEST)
    require(extra["signature"] == sig and extra["records"] == digest(ids) and
            extra["sources"] == hashes(SOURCES),"conditioning parent")
    return receipt(costs,result_ids=ids)


def inspection(p, lock, primary, guard):
    from tools.check_write_stress import FOLDER_CHECK as source, inputs
    _, _, _, setup = inputs()
    spec = read(source/"manifest.json")
    sig = spec["signature"]
    require(digest(spec["design"]) == sig and spec["design"]["meta"] == setup, "inspection controls")
    inventory(source,list(primary))
    costs, ids = [], []
    for job in jobs_for(p,lock["design"]["selection"],"main"):
        guard()
        saved = read(record_path(source,job))
        item, runtime = saved["result"],saved["runtime"]
        require(saved["job"] == job and saved["signature"] == sig and saved["checksum"] ==
                digest([sig,job,item,runtime]) and item["error"] <= p["tolerance"], "invalid inspection")
        costs.append(runtime)
        ids.append(digest(item))
    totals = summary(source/"summary.json")
    require(totals["signature"] == sig and totals["data"] == digest(ids), "inspection summary")
    return receipt(costs,result_ids=ids)


def timing(p,lock,primary,guard):
    from tools.check_write_time import FOLDER, load, load_cell
    _, _, _, sig = load()
    inventory(FOLDER,list(primary))
    costs, ids = [], []
    for job in jobs_for(p,lock["design"]["selection"],"main"):
        guard()
        saved = load_cell(record_path(FOLDER,job),job,sig)
        require(saved["result"]["original"] == primary[job_name(job)], "temporal parent")
        costs.append(saved["runtime"])
        ids.append(digest(saved["result"]))
    totals = summary(FOLDER/"summary.json")
    require(totals["signature"] == sig and totals["cells"] == digest(ids), "timing summary")
    return receipt(costs,result_ids=ids)


def examples(guard):
    from tools.write_case_paths import FOLDER, load, schedule, load_case, tag, read_samples
    d, sig = load()
    jobs = list(schedule(d))
    inventory(FOLDER,[tag(*j) for j in jobs])
    costs, ids = [], []
    for label, first in jobs:
        guard()
        case = d["cases"][label]
        file = FOLDER/"cells"/(tag(label,first)+".json")
        saved = load_case(file,sig,case,first)
        costs.append(saved["runtime"])
        ids.append(saved["result"]["integer_sha256"])
    totals = summary(FOLDER/"summary.json")
    require(totals["signature"] == sig, "case summary")
    validation = summary(FOLDER/"reference.json")
    require(validation["summary"] == digest(totals) and validation["probability_checks"] == 96
            and validation["max_error"] <= 1e-12, "case verification")
    for label in d["cases"]:
        _, _, _, actual = read_samples(d,sig,label,guard)
        require(totals["positions"][label]["data"] == actual, "case trial identities")
    return receipt(costs,result_ids=ids)


def controls(guard,study):
    from tools.check_write_equal import source_record
    p,lock,d,sig = study.load()
    grid = study.jobs(p,d)
    inventory(study.FOLDER,[job_name(job) for job in grid])
    costs, ids = [], []
    for job in grid:
        guard()
        original = source_record(job,p,lock)
        saved = study.load_cell(record_path(study.FOLDER,job),job,sig,original)
        costs.append(saved["runtime"])
        ids.append(digest(saved["result"]))
    totals = summary(study.FOLDER/"summary.json")
    require(totals["signature"] == sig and totals["cells"] == digest(ids), "control summary")
    return receipt(costs,result_ids=ids)


def run(*, core_only=False):
    check_stop()
    with batch() as guard:
        p, lock = locked_plan()
        profiles, parents, work, old = planned(p,lock,guard)
    with batch() as guard:
        profiles["015_paths"] = path_audit(p,lock,parents,guard)
    if not core_only:
        from tools import check_write_equal,check_write_precision
        with batch() as guard:
            profiles["016_stress"] = extended(guard)
        with batch() as guard:
            profiles["016_inspection"] = inspection(p,lock,parents,guard)
        with batch() as guard:
            profiles["017_time"] = timing(p,lock,parents,guard)
        with batch() as guard:
            profiles["018_cases"] = examples(guard)
        with batch() as guard:
            profiles["019_equal"] = controls(guard,check_write_equal)
        with batch() as guard:
            profiles["020_precision"] = controls(guard,check_write_precision)
    check_stop()
    return dict(scope="011-015" if core_only else "011-020", signature=lock["signature"],
                history_cells=old, profiles=profiles, work=work,
                batches=sum(s["units"] for s in profiles.values()),
                longest=max(s["longest"] for s in profiles.values()),
                peak_mib=max(s["peak_mib"] for s in profiles.values()),
                measured_seconds=fsum(s["measured_seconds"] for s in profiles.values()),
                note="Durations cover saved cells only. Wall time, setup, browser tests and rechecks are separate.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--core-only",action="store_true",help="check 011 through 015")
    print(canonical(run(**vars(cli.parse_args()))))
