"""Check compatible behavior reassignments for the locked, explanatory cases only."""
from __future__ import annotations

import argparse
from hashlib import sha256
from math import isclose
from pathlib import Path
from shutil import disk_usage
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read, write
from tools import screen_assign as method
from tools import screen_batch as receipt
from tools import screen_evidence as evidence
from tools import screen_examples as cases
from tools.screen_capture import boards, valid_hash
from tools.screen_dispatch import MAPS
from tools.screen_protocol import registered, trained
from tools.screen_rank import CLOCKS
from tools.screen_results import RESULTS
from tools.write_reference import require
from tools.write_runtime import Halt, batch, check_stop, immutable, utc_offset_time

PLAN = "config/screen-case-plan.json"
FILE = "config/screen-conditional.json"
FILES = ("tools/screen_path.py", "tools/screen_examples.py", "tools/screen_assign.py",
         "tools/screen_reassign.py", "docs/screen-cases.md")
STARTS = range(0, method.TRIALS, method.CHUNK)
MAX_RAW = 4_000_000


def sources():
    return {k: sha256((ROOT / k).read_bytes()).hexdigest() for k in FILES}


def settings(train=False):
    _, d, base = registered(train=train)
    plan = evidence.packet(ROOT / PLAN)
    obj = plan["body"]
    require(obj["registration"] == base and obj["sources"] == sources() and obj["run"] == "041"
            and obj["trials"] == method.TRIALS and obj["chunk"] == method.CHUNK
            and obj["stream"] == method.LABEL and obj["raw_bytes"] == MAX_RAW,
            "conditional example protocol")
    return d["chosen"], base, plan["sha256"]


def inputs(train):
    selected, base, plan = settings(train)
    examples = evidence.packet(ROOT / cases.FILE)
    estimates = evidence.packet(ROOT / RESULTS)
    body = examples["body"]
    require(body["registration"] == base and body["estimates"] == estimates["sha256"]
            and body["roster"]["planned"] == estimates["body"]["examples"], "wrong audit case set")
    expected = {f"{n}/{i}" for n, i in cases.selected_keys(body["roster"])}
    require(set(body["cases"]) == expected and len(expected) <= 8, "conditional roster")
    for key, item in body["cases"].items():
        n, i = item["block"], item["slot"]
        case = item["trace"]
        require(key == f"{n}/{i}" and i in range(72) and case["map"] == MAPS[i % 9//3]
                and case["step"] == CLOCKS[i % 3] and case["seed"] == trained(selected, n)[i//9],
                "conditional training identity")
    return dict(registration=base, plan=plan, cases=examples["sha256"]), body["cases"]


def job(key, start, ids):
    require(start in STARTS, "conditional batch index")
    return dict(schema="compatible-case/1", case=key, start=start, length=method.CHUNK, inputs=ids)


def filename(item):
    return f"case-{item['case'].replace('/', '-')}-{item['start']:04d}.json"


def simulate(item, selected, guard):
    trace = selected["trace"]
    graph = boards()[MAPS.index(trace["map"])]
    return method.experiment(graph, trace["map"], trace["seed"], trace["step"], item["case"],
                             item["start"], item["length"], guard)


def check_result(result, case):
    trace = case["trace"]
    require(set(result) == {"denominator", "gap", "p", "outcomes"}
            and result["denominator"] == trace["denominator"] and result["p"] == trace["p"] and
            result["gap"] == trace["explanation"]["direct"]["numerator"] and
            len(result["outcomes"]) == method.CHUNK, "conditional batch evidence")
    active = {x["lag"] for x in trace["compatible"] if x["common"] < x["compatible"]}
    require(all(h is None or h in active for h, _ in result["outcomes"]), "split outside observed support")
    method.describe(result["outcomes"], result["denominator"], result["gap"], result["p"])


def one(folder, item, case, guard, remaining, verify):
    path = folder / "cells" / filename(item)
    require(path.resolve() == path, "non-local conditional record")
    fresh = not path.is_file()
    if fresh:
        require(not verify, "missing conditional record")
        if disk_usage(folder).free < 250_000_000:
            raise Halt("disk reserve")
        began, t = utc_offset_time(), perf_counter()
        result = simulate(item, case, guard)
        elapsed = perf_counter()-t
        check_result(result, case)
        guard(probe=True)
        costs = dict(start=began, end=utc_offset_time(), seconds=guard.elapsed(), peak_mib=guard.peak,
                     components=dict(compatible=elapsed))
        doc = receipt.receipt(item, result, costs)
        size = len((canonical(doc)+"\n").encode("utf-8"))
        if size > remaining:
            raise Halt("conditional raw bytes")
        guard()
        require(not path.exists(), "unexpected new conditional record")
        write(path, doc)
        require(path.stat().st_size == size, "conditional record length")
    result, proof, timing = receipt.restore(evidence.packet(path), item)
    check_result(result, case)
    return result["outcomes"], proof, timing, fresh, path.stat().st_size


def run(*, verify=False, export=False, limit=None, progress=None):
    require(limit is None or type(limit) is int and limit > 0 and not verify and not export, "new units only")
    verify = verify or export
    folder = ROOT / "runs" / "041"
    with batch():
        ids, chosen = inputs(not verify)
        require(folder.resolve() == folder, "non-local assignments")
        tasks = [job(k, start, ids) for k in sorted(chosen) for start in STARTS]
        path = folder / "manifest.json"
        require(path.resolve() == path and (folder/"cells").resolve() == folder/"cells", "unsafe coverage path")
        header = dict(schema="compatible-only/1", tasks=digest(tasks), ids=ids)
        if not verify:
            require(not folder.exists() or path.exists() or not any(folder.iterdir()), "unregistered folder")
            immutable(path, header)
        require(digest(read(path)) == digest(header), "conditional manifest")
        active = set((folder/"cells").glob("*.json"))
        require(active <= {folder/"cells"/filename(v) for v in tasks}, "unregistered assignment")
        earlier = sum(f.stat().st_size for n in range(30, 41)
                      for f in (ROOT/"runs"/f"{n:03d}").rglob("*.json"))
        left = min(MAX_RAW, 58_000_000-earlier) - path.stat().st_size - sum(p.stat().st_size for p in active)
        require(left > 0, "insufficient raw allowance")
    groups, proofs = {k: [] for k in chosen}, {k: [] for k in chosen}
    times, added, sizes = [], 0, 0
    for task in tasks:
        if limit and added >= limit:
            break
        key = task["case"]
        with batch() as guard:
            outcomes, proof, timing, fresh, size = one(folder, task, chosen[key], guard, left, verify)
            require(len(groups[key]) == task["start"], "assignment order")
            groups[key].extend(outcomes)
            proofs[key].append(proof)
            left -= size if fresh else 0
            times.append(timing)
            added += int(fresh)
            sizes += size
        if progress:
            progress(dict(task=task, runtime=timing, fresh=fresh, bytes=size, scientific=proof,
                          seen=len(times), new=added, expected=len(tasks), raw_left=left,
                          elapsed=guard.elapsed(), peak_mib=guard.peak))
    complete = len(tasks) == len(times)
    result = dict(units=len(times), added=added, complete=complete, cases=len(chosen))
    if verify:
        require(complete, "incomplete conditional cases")
        with batch():
            data = {}
            for key, values in groups.items():
                row = chosen[key]["trace"]
                require(len(values) == method.TRIALS, "wrong reassignment count")
                info = method.describe(values, row["denominator"], row["explanation"]["direct"]["numerator"],
                                       row["p"])
                data[key] = dict(proofs=proofs[key], **info)
            costs = dict(batches=len(tasks), seconds=sum(v["seconds"] for v in times),
                         peak_mib=max((v["peak_mib"] for v in times), default=0.),
                         longest=max((v["seconds"] for v in times), default=0.), bytes=sizes,
                         R_branches=len(tasks)*method.CHUNK, R_steps=128*len(tasks)*method.CHUNK,
                         cold_double_checks=len(tasks))
            doc = evidence.envelope(dict(schema="compatible-outcome-summary/1", inputs=ids, cases=data,
                                         costs=costs))
            path = ROOT / FILE
            require(path.resolve() == path, "local case summary")
            if export and not path.exists():
                write(path, doc)
            require(evidence.packet(path)["sha256"] == doc["sha256"], "different conditional outcomes")
            result["summary"] = doc["sha256"]
    return result


def verify_public():
    ids, roster = inputs(False)
    result = evidence.packet(ROOT / FILE)["body"]
    require(result["inputs"] == ids and set(result["cases"]) == set(roster)
            and result["schema"] == "compatible-outcome-summary/1", "conditional links")
    for key, counts in result["cases"].items():
        trace = roster[key]["trace"]
        den, n = trace["denominator"], counts["trials"]
        histogram = counts["distribution"]
        ensure_order = [x for x, _ in histogram]
        require(len(counts["proofs"]) == len(STARTS) and all(valid_hash(v) for v in counts["proofs"])
                and counts["p"] == trace["p"] and n == method.TRIALS and
                sorted(set(ensure_order)) == ensure_order and counts["distinct"] == len(histogram)
                and counts["minimum"] == ensure_order[0] and counts["maximum"] == ensure_order[-1],
                "assignment summaries")
        require(all(type(x) is int and abs(x) <= den and type(v) is int and v > 0 for x, v in histogram)
                and sum(v for x, v in histogram) == n, "assignment histogram")
        positive = sum(v for x, v in histogram if 20*x >= den)
        negative = sum(v for x, v in histogram if 20*x <= -den)
        mean = 100*sum(x*v for x, v in histogram)/(n*den)
        support = {str(x["lag"]) for x in trace["compatible"] if x["common"] < x["compatible"]}
        require(set(counts["first"]) <= support and all(type(v) is int and v > 0
                for v in counts["first"].values()) and sum(counts["first"].values()) == counts["splits"] <= n
                and positive == counts["positive"] and negative == counts["negative"] and
                positive+negative == counts["hits"] <= counts["splits"] and
                counts["hit_fraction"] == (positive+negative)/n and equal_bound(counts, n) and
                counts["mean_pp"] == mean and 0 <= counts["largest_trial"] < n, "conditional arithmetic")
        gap = trace["explanation"]["direct"]["numerator"]
        require(dict(histogram).get(gap, 0) >= n-counts["splits"], "same M path check")
    costs = result["costs"]
    require(costs["R_branches"] == len(roster)*method.TRIALS and costs["R_steps"] == 128*costs["R_branches"]
            and costs["cold_double_checks"] == costs["batches"] == len(roster)*len(STARTS), "assignment work")
    return result


def equal_bound(counts, n):
    return all(isclose(a, b, rel_tol=0., abs_tol=1e-14) for a, b in
               zip(counts["conditional_wilson"], method.wilson(counts["hits"], n), strict=True))


def replay(key, part=0):
    with batch() as guard:
        ids, chosen = inputs(True)
        require(key in chosen and 0 <= part < len(STARTS), "unknown explanatory case or part")
        task = job(key, STARTS[part], ids)
        proposal = simulate(task, chosen[key], guard)
        check_result(proposal, chosen[key])
        proof = digest([task, proposal])
        require(verify_public()["cases"][key]["proofs"][part] == proof, "different compatible paths")
        return dict(case=key, batch=part, replayed=len(proposal["outcomes"]), proof=proof)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group(required=True)
    for action in ("collect", "verify", "export", "public"):
        options.add_argument("--"+action, action="store_true")
    options.add_argument("--replay", metavar="BLOCK/SLOT")
    cli.add_argument("--part", type=int, default=0)
    cli.add_argument("--limit", type=int)
    args = cli.parse_args()
    check_stop()
    if args.limit is not None and not args.collect:
        cli.error("--limit requires --collect")
    if args.part and not args.replay:
        cli.error("--part requires --replay")
    if args.replay:
        response = replay(args.replay, args.part)
    elif args.public:
        response = verify_public()["costs"]
    else:
        response = run(verify=args.verify, export=args.export, limit=args.limit)
    print(canonical(response))
