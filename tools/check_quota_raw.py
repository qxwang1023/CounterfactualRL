"""Optional local audit of original 024 receipts using only the standard library.

This pass is separate from both the writer and the portable analysis. It checks
the raw files, not a printed rollup of the writer's verification commands.
"""
from __future__ import annotations

from base64 import b64decode
from datetime import datetime
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys
from zlib import decompressobj

if __package__:
    from . import check_quota_bills as bills, check_quota_facts as f
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_bills as bills
    import check_quota_facts as f

PARENTS = dict(visible=(), prefix=("visible",), assign=("visible",), rank=("visible", "assign"),
               audit=("rank",), census=("visible", "audit"), flat=("visible", "census"),
               original=("visible", "census"), screen=("visible", "rank"), price=("census",))
GATES = {k: None if j < 3 else "seats" if j == 3 else "queues" if j == 4 else "paid"
         for j, k in enumerate(PARENTS)}
LIMIT = 4_000_000


def decode(payload):
    f.check(type(payload) is str and len(payload) <= 2*LIMIT, "payload size")
    stream = decompressobj()
    raw = stream.decompress(b64decode(payload, validate=True), LIMIT+1)
    f.check(stream.eof and not stream.unconsumed_tail and not stream.unused_data
            and len(raw) <= LIMIT, "incomplete or trailing compressed input")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=f.reg.unique)
    f.check(f.reg.encode(value) == raw, "noncanonical compressed data")
    return value


def ns(seconds):
    f.check(type(seconds) in (int, float) and isfinite(seconds) and 0 <= seconds < 150,
            "elapsed clock")
    return round(seconds*10**9)


def count_parts(phase):
    return 8 if phase == "original" else 1


def name(task):
    part = "-"+str(task["part"]) if task["phase"] == "original" else ""
    return "{}-{:04d}{}.json".format(task["phase"], task["number"], part)


def binding(ds, task):
    phase, n = task["phase"], task["number"]
    parents = {p: ds.receipts[n][p] for p in PARENTS[phase]}
    gate = ds.docs[GATES[phase]]["sha256"] if GATES[phase] else None
    return ds.roster.binding(n, phase, task["part"], gate, parents)


def entry(path, ds, task):
    obj = f.canonical_file(path)
    v = obj["body"]
    f.check(set(obj) == {"body", "sha256"} and set(v) == {"binding", "science", "payload", "runtime"}
            and f.key(v) == obj["sha256"], "raw file checksum")
    addressed = binding(ds, task)
    f.same(v["binding"], addressed, "incorrect raw binding")
    payload = decode(v["payload"])
    phase, n, j = task["phase"], task["number"], task["part"]
    source = ds.receipts[n][phase]
    expected = source[j] if phase == "original" else source
    f.check(v["science"] == expected == f.key([addressed, payload]), "raw scientific commitment")
    return payload, v["runtime"]


def runtime(value):
    f.check(set(value) == {"start", "end", "peak_mib", "seconds", "components"}
            and type(value["components"]) is dict, "timing fields")
    start, end = (datetime.fromisoformat(value[k]) for k in ("start", "end"))
    f.check(start.tzinfo and end.tzinfo and start <= end, "unit timing order")
    stack = list(value["components"].values())
    while stack:
        v = stack.pop()
        if type(v) is dict:
            stack.extend(v.values())
        else:
            f.check(type(v) in (int, float) and isfinite(v) and v >= 0, "component range")
    peak = max(value["peak_mib"], value["components"].get("worker_peak_mib", 0))
    f.check(0 < value["peak_mib"] <= peak < 850 and value["seconds"] > 0, "runtime thresholds")
    return [ns(value["seconds"]), peak, value["start"], value["end"], f.key(value)]


def inventory(root, ds):
    f.check(tuple(PARENTS) == f.PHASES and root.resolve() == root, "raw root")
    meta = ds.body("costs")["metadata"]
    s = ds.roster
    paths, sizes = {}, {}
    for run, phase in enumerate(PARENTS, 44):
        guard = f.Watch("manifest "+phase)
        base = root/"runs"/f"{run:03d}"
        f.check(base.resolve() == base and {x.name for x in base.iterdir()} == {"manifest.json", "cells"},
                "run inventory "+phase)
        files = base/"cells"
        f.check(files.resolve() == files and files.is_dir(), "run directory")
        jobs = [s.task(n, phase, j) for n in s.sequence(phase) for j in range(count_parts(phase))]
        manifest = base/"manifest.json"
        f.same(f.canonical_file(manifest), dict(schema="quota-run/1", registration=s.registration,
               experiment=s.experiment, phase=phase, gate=GATES[phase], order=f.key(jobs), count=len(jobs)),
               "manifest identity "+phase)
        names = {name(job) for job in jobs}
        f.check(len(names) == len(jobs) and names == {v.name for v in files.iterdir()},
                "missing or extra raw files "+phase)
        paths[phase] = files
        sizes[phase] = manifest.stat().st_size+sum((files/cell).stat().st_size for cell in names)
        guard()
    quarantine = root/".local"/"quota-incomplete"/s.experiment
    rejected = 0
    if quarantine.exists():
        f.check(quarantine.resolve() == quarantine and quarantine.is_dir(), "fragment location")
        for path in quarantine.iterdir():
            f.check(path.is_file() and path.resolve() == path and path.stat().st_nlink == 1
                    and sha256(path.read_bytes()).hexdigest()[:16] in path.name, "unidentified fragment")
            rejected += path.stat().st_size
    f.check(rejected == meta["rejected_bytes"]
            and sum(sizes.values())+rejected+meta["raw_left"] == s.raw_limit,
            "independent storage accounting")
    return paths, sizes


def grid(ds, b, values):
    """Check all four C1 cells, even outside the candidate pool."""
    n = b.number
    m = values["visible"]
    census = values["census"]
    truth = ds.row("outcomes", n)
    inputs = ds.row("seats", n)["inputs"]
    f.same(m["anchors"], census["anchors"], "factual endpoint")
    f.check(m["horizons"] == [128] and len(m["rows"]) == len(census["rows"]) == 72
            and len(m["anchors"]) == 24 and all(f.queues.is_digest(v) for v in m["anchors"]),
            "raw roster")
    menus, splits, gaps, online, prefix, priced = [], [], [], [], [], []
    receipts = {}
    for i, (row, event, path) in enumerate(zip(m["rows"], census["rows"], values["flat"]["paths"],
                                                strict=True)):
        f.check(set(event) == {"values", "first", "extra", "resets", "q", "proof"}
                and set(row) == {"points", "choices", "resets", "proof"}, "raw grid shape")
        mm, mr, rm, rr = event["values"]
        f.check(all(type(v) is int and 0 <= v <= f.denominator(i) for v in event["values"])
                and row["points"] == [[mm, rm]] and all(f.queues.is_digest(v)
                for v in (row["proof"], event["proof"], event["q"])), "grid endpoints/proofs")
        prefix.append([f.queues.TIMES[i % 3], row["points"][0], row["choices"], row["resets"]])
        if row["choices"]:
            menus.append([i, row["choices"]])
        if mm != rm:
            gaps.append([i, mm-rm])
        if mm != rr:
            online.append([i, mm-rr])
        first, extra, resets = (event[k] for k in ("first", "extra", "resets"))
        f.check(type(resets) is int and 0 <= resets <= 128 and type(extra) is int and extra >= 0,
                "R reset or overflow counts")
        if first is None:
            f.check(mr == mm and rm == rr and not extra and path == [0, None, 0, 0, 0],
                    "unsplit raw path")
        else:
            splits.append([i, first, extra, resets, *path, mm, mr])
        if i in b.pool:
            receipts[i] = [i, rr, first, extra, resets, event["q"]]
            priced.append(receipts[i])
    f.same(values["prefix"], dict(positions=72, projection=f.key(prefix)), "M prefix from zero")
    f.same(dict(gaps={"128": gaps}, choices=menus), inputs, "raw blind projection")
    f.same(online, truth["difference"], "all online differences")
    f.same(splits, truth["splits"], "all split trajectories")
    f.check(values["flat"]["rebuilt"] == truth["replica"], "second grid identity")
    f.same(values.get("original", []), truth["original"], "original learner")
    f.same({method: [receipts[i] for i in b.picks(method)] for method in f.RULES},
           values["audit"], "each paid R branch")
    if n in ds.roster.timed:
        f.same(values["price"], dict(positions=sorted(b.pool), census=f.key(priced)), "price population")
    f.same(values["assign"]["allocation"]["quotas"], ds.row("seats", n)["quotas"], "all quotas")
    f.check(f.key(values["rank"]["decision"]) == ds.row("queues", n)["decision"],
            "raw queue identities")


def clock_table(n, components, values):
    """Independently reproduce the portable integer-nanosecond table."""
    a, r = components["assign"], components["rank"]
    v, c, paid = components["visible"], components["census"], components["audit"]
    rates = {"prefix": ns(components["prefix"]["sparse"]), "classify": a["classify_ns"],
             "assignment_process": ns(a["worker_seconds"]), "exact": r["exact_ns"],
             "sort": r["sort_ns"], "compose": r["compose_ns"],
             "ranking_process": ns(r["worker_seconds"]), "audit_recreation": ns(paid["recreate_facts"]),
             "census_recreation": ns(c["recreate_facts"]), "four_cells": ns(c["four_cells"]),
             "census_process": ns(c["worker_seconds"]), "flat": ns(components["flat"]["flat"])}
    result = dict(number=n, visible=[ns(v[k]) for k in bills.COLUMNS["visible"]],
                  shared=[rates[k] for k in bills.COLUMNS["shared"]],
                  allocation=[a["allocation_ns"][k] for k in bills.COLUMNS["allocation"]],
                  original=[ns(x["original"]) for x in components.get("original", [])],
                  branch=[[ns(paid["by_rule"][k][j]) for j in bills.COLUMNS["branch"]] for k in f.RULES])
    if "screen" in components:
        times = components["screen"]
        price = components["price"]
        actual = []
        for tag in bills.TIMED:
            fields = dict(times["measured"][tag], **values["screen"]["checks"][tag])
            f.check(set(fields) == set(bills.COLUMNS["measured"]), "timing columns")
            actual.append([fields[k] for k in bills.COLUMNS["measured"]])
        f.check(set(map(int, price["branch_ns"])) == set(values["price"]["positions"]), "raw price keys")
        result["diagnostic"] = dict(order=values["screen"]["order"], measured=actual,
            setup=[ns(times["recreate_inputs"]), ns(price["recreate_facts"])],
            prices=[price["branch_ns"].get(str(i), 0) for i in range(72)])
    return result


def summary(ds, sizes, observations):
    last = None
    ordered = []
    for phase in PARENTS:
        run = [observations[phase, n, j] for n in ds.roster.sequence(phase) for j in range(count_parts(phase))]
        timings = [v[0] for v in run]
        starts = [datetime.fromisoformat(v[2]) for v in run]
        ends = [datetime.fromisoformat(v[3]) for v in run]
        f.check(not last or last <= min(starts), "phase ordering "+phase)
        last = max(ends)
        ordered.append(dict(phase=phase, start=min(starts).isoformat(), end=last.isoformat()))
        f.same(ds.body("costs")["metadata"]["phases"][phase],
               dict(bytes=sizes[phase], units=len(run), first=run[0][2], last=run[-1][3],
                    clock_digest=f.key(run), sum_ns=sum(timings), max_ns=max(timings),
                    peak_mib=max(v[1] for v in run)), "raw meters "+phase)
    return dict(units=len(observations), bytes=sum(sizes.values()), phases=ordered,
                max_ns=max(v[0] for v in observations.values()),
                peak_mib=max(v[1] for v in observations.values()))


def verify(ds, root=f.ROOT, *, progress=None):
    folders, sizes = inventory(root, ds)
    s = ds.roster
    measurements = {}
    for start in range(0, len(ds.items), 16):
        guard = f.Watch("raw records")
        for item in ds.items[start:start+16]:
            n = item.number
            payloads, clocks = {}, {}
            for phase in PARENTS:
                if n not in s.sequence(phase):
                    continue
                for j in range(count_parts(phase)):
                    guard()
                    task = s.task(n, phase, j)
                    value, meter = entry(folders[phase]/name(task), ds, task)
                    measurements[phase, n, j] = runtime(meter)
                    if phase == "original":
                        payloads.setdefault(phase, []).append(value)
                        clocks.setdefault(phase, []).append(meter["components"])
                    else:
                        payloads[phase] = value
                        clocks[phase] = meter["components"]
            grid(ds, item, payloads)
            f.same(ds.row("costs", n), clock_table(n, clocks, payloads), "raw clocks")
        if progress:
            progress(dict(phase="raw", seen=min(start+16, len(ds.items)), expected=len(ds.items)))
    return summary(ds, sizes, measurements)
