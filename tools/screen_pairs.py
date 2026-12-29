"""Supplemental reconstruction of the registered diagnostic blocks, after the census."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from shutil import disk_usage
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read, write
from tools import screen_batch as receipts
from tools import screen_evidence as evidence
from tools import screen_pair_engine as engine
from tools import screen_seal as archive
from tools.screen_capture import valid_hash
from tools.screen_protocol import registered, trained
from tools.screen_read import denominator
from tools.write_reference import require
from tools.write_runtime import Halt, batch, check_stop, immutable, utc_offset_time

PLAN = "config/screen-pair-plan.json"
RESULT = "config/screen-pairs.json"
FILES = ("docs/screen-coupling.md", "tools/screen_pair_engine.py", "tools/screen_pairs.py")
PARTS = range(4)
MAX_RAW = 4_000_000


def sources():
    return {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}


def schedule(selected):
    for n in selected["secondary_blocks"]:
        group = trained(selected, n)
        for j in PARTS:
            yield dict(number=n, part=j, seeds=group[2*j:2*j+2])


def configuration(*, train=False):
    p, d, signature = registered(train=train)
    lock = evidence.packet(ROOT / PLAN)
    add = lock["body"]
    work = list(schedule(d["chosen"]))
    require(add["schema"] == "audit-pair-reconstruction/1" and add["base"] == signature
            and add["blocks"] == d["chosen"]["secondary_blocks"]
            and add["run"] == "040" and add["job_sha256"] == digest(work) and len(work) == add["batches"]
            and add["files"] == sources() and add["raw_bytes"] == MAX_RAW
            and add["native_horizons"] == list(engine.WINDOWS)
            and add["independent_trial"] == p["sensitivity"]["independent_R_trial"] == engine.FRESH,
            "paired diagnostic registration")
    return p, d["chosen"], signature, lock["sha256"], work


def aligned(rows, positions, features, truth):
    """Compare only after finishing the independent cold reconstruction."""
    require(len(rows) == len(positions) == 18, "two complete diagnostic seeds")
    extended = features["secondary"]
    secondary = truth["secondary"]
    choices = archive.sparse(extended["choices"])
    gaps = {h: archive.sparse(extended["gaps"][str(h)]) for h in engine.WINDOWS}
    differences = {h: archive.sparse(truth["difference"] if h == 128 else secondary[str(h)])
                   for h in engine.WINDOWS}
    modes = {k: archive.sparse(secondary[k]) for k in ("reverse", "independent", "placebo", "fresh")}
    split = {i: rest for i, *rest in secondary["first"]}
    changed = []
    for i, row in zip(positions, rows, strict=True):
        require(row["gap"] == [gaps[h].get(i, 0) for h in engine.WINDOWS] and
                row["choices"] == choices.get(i, []), "cross-window menus or M scores")
        require(row["native"] == [differences[h].get(i, 0) for h in engine.WINDOWS],
                "independent horizon disagreement")
        require(row["split"] == split.get(i, [None, None, None]) and all(
                row[k] == v.get(i, 0) for k, v in modes.items()), "different coupling or first split")
        if any(row["changed"]):
            changed.append([i, row["greedy_only"], *row["changed"]])
        else:
            require(row["greedy_only"] == row["reverse"], "unchanged trajectory, changed difference")
    return dict(cold=digest(rows), changed=changed, worst=max(x["worst"] for x in rows))


def check_changes(changed, truth, lo, hi):
    split = {i: reverse for i, _, reverse, _ in truth["secondary"]["first"]}
    previous = lo-1
    for i, alternative, real, model, count, proposals in changed:
        require(type(i) is int and previous < i < hi and i in split and split[i] is not None,
                "noncanonical changed position")
        require(type(alternative) is int and abs(alternative) <= denominator(i), "alternative probability")
        require(type(count) is int and type(proposals) is int and count+proposals > 0,
                "changed sample counts")
        for first, amount, lower in ((real, count, split[i]+1), (model, proposals, split[i])):
            if first is None:
                require(amount == 0, "count without a changed sample")
            else:
                require(type(first) is int and lower <= first <= 128 and 1 <= amount <= 129-first,
                        "changed samples before divergence")
        previous = i


def filename(task):
    return f"block-{task['number']:04d}-{task['part']}.json"


def unit(root, task, signature, inputs, features, truth, guard, remaining, *, verify):
    folder = root / "runs" / "040"
    path = folder / "cells" / filename(task)
    require(path.resolve() == path, "supplemental record path")
    binding = dict(schema="pair-unit/1", task=task, signature=signature, inputs=inputs)
    start, fresh = 18*task["part"], not path.exists()
    if fresh:
        require(not verify, "missing diagnostic reconstruction")
        if disk_usage(folder).free < 250_000_000:
            raise Halt("disk reserve")
        began = utc_offset_time()
        t = perf_counter()
        rows = engine.regenerate(task["seeds"], guard)
        training = perf_counter()-t
        payload = aligned(rows, range(start, start+18), features, truth)
        check_changes(payload["changed"], truth, start, start+18)
        guard(probe=True)
        runtime = dict(start=began, end=utc_offset_time(), seconds=guard.elapsed(), peak_mib=guard.peak,
                       components=dict(training=training))
        doc = receipts.receipt(binding, payload, runtime)
        size = len((canonical(doc)+"\n").encode("utf-8"))
        if size > remaining:
            raise Halt("diagnostic raw byte allowance")
        require(not path.exists(), "unexpected diagnostic receipt")
        guard()
        write(path, doc)
        require(path.stat().st_size == size, "supplemental record length")
    result, identity, runtime = receipts.restore(read(path), binding)
    require(set(result) == {"cold", "changed", "worst"} and valid_hash(result["cold"]) and
            0 <= result["worst"] <= 1e-12, "diagnostic receipt")
    check_changes(result["changed"], truth, start, start+18)
    return result, identity, runtime, fresh, path.stat().st_size


def gather(*, root=ROOT, verify=False, limit=None, number=None, progress=None):
    check_stop(root)
    p, selection, base, signature, tasks = configuration(train=not verify)
    require(number is None or type(number) is int and number in selection["secondary_blocks"],
            "not a diagnostic block")
    require(limit is None or type(limit) is int and limit > 0 and not verify and number is None,
            "invalid supplemental limit")
    folder = root / "runs" / "040"
    require(folder.resolve() == folder, "supplemental run path")
    with batch(root) as guard:
        entries, seal = archive.published(selection, base)
        data = evidence.packet(ROOT / evidence.OUTCOMES)
        require(data["body"]["registration"] == base and data["body"]["seal"] == seal,
                "diagnostic outcomes need the official seal")
        for n in selection["secondary_blocks"]:
            guard()
            archive.recover(n, entries[n], "reverse")
        inputs = dict(base=base, seal=seal, outcomes=data["sha256"])
        manifest = dict(schema="audit-pair-run/1", registration=signature,
                        inputs=inputs, jobs=digest(tasks), units=len(tasks))
        path = folder / "manifest.json"
        require(path.resolve() == path and (folder / "cells").resolve() == folder / "cells",
                "unsafe supplement location")
        if not verify:
            require(not folder.exists() or path.exists() or not any(folder.iterdir()),
                    "supplemental run without manifest")
            immutable(path, manifest)
        require(digest(read(path)) == digest(manifest), "different diagnostic plan")
        actual = set((folder / "cells").glob("*.json"))
        expected = {folder / "cells" / filename(task) for task in tasks}
        require(actual <= expected, "unexpected supplemental record")
        used = path.stat().st_size+sum(x.stat().st_size for x in actual)
        prior = sum(x.stat().st_size for code in p["runs"].values()
                    for x in (root / "runs" / code).rglob("*.json"))
        left = min(MAX_RAW, p["resources"]["raw_bytes"]-prior) - used
        require(left >= 0, "raw record budget")
    records, times = {}, []
    added = 0
    for task in tasks:
        n = task["number"]
        if number is not None and number != n:
            continue
        if limit is not None and added >= limit:
            break
        with batch(root) as guard:
            truth = data["body"]["blocks"][n]
            result, proof, timing, fresh, size = unit(root, task, signature, inputs,
                entries[n], truth, guard, left, verify=verify)
            if fresh:
                left -= size
                added += 1
            record = records.setdefault(str(n), dict(proofs=[], changed=[], worst=0))
            record["proofs"].append(proof)
            record["changed"].extend(result["changed"])
            record["worst"] = max(record["worst"], result["worst"])
            times.append(dict(runtime=timing, size=size))
        if progress:
            progress(dict(task=task, runtime=timing, fresh=fresh, bytes=size, scientific=proof, seen=len(times),
                          new=added, expected=len(tasks) if number is None else 4, raw_left=left,
                          elapsed=guard.elapsed(), peak_mib=guard.peak))
    complete = len(times) == len(tasks)
    return dict(inputs=inputs, registration=signature, blocks=records), times, complete


def meter(times):
    return dict(batches=len(times), bytes=sum(x["size"] for x in times),
                seconds=sum(v["runtime"]["seconds"] for v in times),
                longest=max(v["runtime"]["seconds"] for v in times),
                peak_mib=max(v["runtime"]["peak_mib"] for v in times),
                start=min(v["runtime"]["start"] for v in times),
                end=max(v["runtime"]["end"] for v in times))


def run(*, export=False, verify=False, limit=None, progress=None):
    body, times, complete = gather(verify=verify or export, limit=limit, progress=progress)
    counts = meter(times)
    if verify or export:
        require(complete, "all supplemental records required")
        doc = evidence.envelope(dict(schema="audit-pair-reconstruction-results/1", **body, costs=counts))
        with batch():
            path = ROOT / RESULT
            require(path.resolve() == path, "public supplemental path")
            if export and not path.exists():
                write(path, doc)
            require(evidence.packet(path)["sha256"] == doc["sha256"], "pair export differs")
    return dict(complete=complete, scientific=digest(body), costs=counts)


def cold(number, progress=None):
    base = ROOT / ".local"
    base.mkdir(exist_ok=True)
    require(base.resolve() == base, "non-local cold verification directory")
    with TemporaryDirectory(dir=base, prefix="audit-pair-") as folder:
        root = Path(folder).resolve()
        require(root.parent == base, "unsafe scratch directory")
        rebuilt, times, _ = gather(root=root, number=number, progress=progress)
        with batch(root):
            official = evidence.packet(ROOT / RESULT)["body"]
            require(rebuilt["inputs"] == official["inputs"] and rebuilt["registration"] == official["registration"]
                    and digest(rebuilt["blocks"][str(number)]) == digest(official["blocks"][str(number)]),
                    "different cold diagnostic")
        return dict(number=number, positions=72, verified=True, costs=meter(times))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--collect", action="store_true")
    options.add_argument("--verify", action="store_true")
    options.add_argument("--export", action="store_true")
    options.add_argument("--replay", type=int)
    parser.add_argument("--limit", type=int, help="limit new collection units")
    args = parser.parse_args()
    if args.limit is not None and not args.collect:
        parser.error("--limit requires --collect")

    def show(event):
        if event["fresh"]:
            print(f"{event['seen']}/{event['expected']} in {event['elapsed']:.2f}s", flush=True)

    if args.replay is not None:
        print(canonical(cold(args.replay, show)))
    else:
        print(canonical(run(export=args.export, verify=args.verify, limit=args.limit, progress=show)))
