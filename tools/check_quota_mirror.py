"""Cross-check published 024 blocks with a separate JavaScript learner after reveal.

Only a seed, its index in the block and optional trace slots cross the input
pipe. The learner reads config/maps.json itself. This parent compares the
reconstructed residues, paths, Q tables and endpoint fingerprints in Python.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

if __package__:
    from . import check_quota_facts as f, check_quota_raw as raw
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_facts as f
    import check_quota_raw as raw

PHASES = ("visible", "prefix", "census", "flat", "audit", "price")
MAXIMUM_BYTES = 4_000_000


def ask(proc, seed, index, slots):
    request = f.reg.encode(dict(seed=seed, index=index, trace=list(slots)))
    proc.stdin.write(request+b"\n")
    proc.stdin.flush()
    response = proc.stdout.readline(MAXIMUM_BYTES+1)
    f.check(response and len(response) <= MAXIMUM_BYTES, "no or oversized mirror response")
    value = json.loads(response, object_pairs_hook=f.reg.unique)
    f.check(response.rstrip(b"\r\n") == f.reg.encode(value) and set(value) == {"record", "details"},
            "mirror encoding")
    row, detail = value["record"], value["details"]
    f.check(row["index"] == index and len(row["anchors"]) == 3 and len(row["positions"]) == len(detail) == 9
            and [trace["slot"] for trace in row["traces"]] == list(slots), "mirror coverage")
    return row, detail


@contextmanager
def worker():
    """A single synchronous learner. Never pass a result or a named output path to the child."""
    command = ["node", "--single-threaded", "tools/quota_mirror.js", "--pipe"]
    environment = {k: v for k, v in os.environ.items() if k.upper() in
                   {"PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "LANG", "LC_ALL"}}
    environment.update(UV_THREADPOOL_SIZE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
                       MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=f.ROOT,
                          env=environment, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        try:
            yield lambda seed, index, slots: ask(proc, seed, index, slots)
            proc.stdin.close()
            f.check(proc.wait(timeout=10) == 0 and not proc.stdout.read(1), "mirror termination")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


def combine(records):
    """Compose four scientific payloads independently of the rank or paid list."""
    f.same([row["index"] for row, _ in records], list(range(8)), "mirror seed order")
    anchors, visible, observation, census, replica = [], [], [], [], []
    for record, detail in records:
        anchors.extend(record["anchors"])
        for j, (entry, aux) in enumerate(zip(record["positions"], detail, strict=True)):
            mm, mr, rm, rr = entry["values"]
            f.check(all(type(x) is int and 0 <= x <= f.denominator(j) for x in (mm, mr, rm, rr)),
                    "mirror endpoint")
            resets_m, resets_r = entry["resets"]
            visible.append(dict(points=[[mm, rm]], choices=aux["choices"], resets=resets_m, proof=entry["column"]))
            observation.append([1500*(j % 3+1), [mm, rm], aux["choices"], resets_m])
            four = dict(values=entry["values"], first=entry["first"], q=aux["q"], extra=aux["extra"],
                        resets=resets_r)
            census.append(dict(**four, proof=entry["proof"]))
            replica.append(dict(**four, choices=aux["choices"], path=aux["path"]))
    f.check(len(anchors) == 24 and len(visible) == 72, "eight complete seed groups")
    return dict(visible=dict(anchors=anchors, rows=visible, horizons=[128]),
                prefix=dict(positions=72, projection=f.key(observation)), census=dict(anchors=anchors, rows=census),
                flat=dict(rebuilt=f.key(dict(anchors=anchors, rows=replica)), paths=[v["path"] for v in replica]))


def simulate(call, seeds, requested, guard):
    """Finish the full generated block before consulting any receipt or audit membership."""
    f.check(len(seeds) == len(set(seeds)) == 8, "mirror block")
    values, traces = [], []
    for index, seed in enumerate(seeds):
        guard()
        slots = sorted(requested.get(index, ()))
        record, details = call(seed, index, slots)
        values.append((record, details))
        if slots:
            traces.append(record)
    guard()
    return combine(values), traces


def attach(ds, n, contents):
    item = ds.items[n-ds.roster.offset]
    answers = {}
    for slot, row in enumerate(contents["census"]["rows"]):
        if slot in item.pool:
            answers[slot] = [slot, row["values"][3], row["first"], row["extra"], row["resets"], row["q"]]
    audit = {rule: [answers[i] for i in item.picks(rule)] for rule in f.RULES}
    full = dict(contents, audit=audit)
    if n in ds.roster.timed:
        full["price"] = dict(positions=list(answers), census=f.key(list(answers.values())))
    return full


def proof(ds, n, contents):
    artifacts = attach(ds, n, contents)
    scientific = {}
    for phase, value in artifacts.items():
        identifier = f.key([raw.binding(ds, ds.roster.task(n, phase)), value])
        f.check(identifier == ds.receipts[n][phase], "JavaScript reconstruction "+phase+" block "+str(n))
        scientific[phase] = identifier
    return dict(number=n, scientific=scientific)


def one_block(ds, n, call, requested=None):
    guard = f.Watch("JavaScript reconstruction")
    f.check(type(n) is int and n in ds.roster.numbers, "unknown block")
    inputs, traces = simulate(call, ds.roster.seeds(n), requested or {}, guard)
    result = proof(ds, n, inputs)
    guard()
    return result, [dict(number=n, **row) for row in traces]


def assigned(cases):
    tasks = {}
    for case in cases.values():
        if case is not None:
            for slot in (case["missed"], case["selected"]):
                if slot is not None:
                    f.check(type(slot) is int and 0 <= slot < 72, "trace slot")
                    tasks.setdefault(case["number"], {}).setdefault(slot//9, set()).add(slot)
    return tasks


def complete(ds, proofs):
    f.same([v["number"] for v in proofs], list(ds.roster.numbers), "mirror block roster")
    scientific = {}
    for phase in PHASES:
        sequence = ds.roster.sequence(phase)
        items = [proofs[n-ds.roster.offset]["scientific"][phase] for n in sequence]
        scientific[phase] = f.key(items)
        f.same(scientific[phase], ds.body("outcomes")["metadata"]["scientific"][phase],
               "mirror aggregate "+phase)
    return dict(blocks=len(proofs), seeds=8*len(proofs), positions=72*len(proofs), endpoints=288*len(proofs),
                scientific=scientific, ordered=f.key(proofs))


def verify(ds, *, index=None, extremes=None, progress=None):
    requested = {}
    if extremes is not None:
        f.check(index is None and extremes["results"] == ds.docs["results"]["sha256"], "mirror records")
        requested = assigned(extremes["cases"])
        numbers = sorted(requested)
    else:
        numbers = ds.roster.numbers if index is None else [index]
    proofs, cases = [], []
    with worker() as call:
        for n in numbers:
            start = monotonic()
            receipt, examples = one_block(ds, n, call, requested.get(n))
            proofs.append(receipt)
            cases.extend(examples)
            if progress:
                progress(dict(number=n, blocks=len(proofs), total=len(numbers), seconds=monotonic()-start,
                              receipt=receipt))
    if extremes is not None:
        f.same(cases, extremes["seeds"], "mirror traces and timelines")
        return dict(blocks=len(proofs), seeds=len(proofs)*8, traces=sum(len(row["traces"]) for row in cases),
                    example_seeds=len(cases), positions=72*len(proofs), endpoints=288*len(proofs),
                    ordered=f.key(proofs), examples=f.key(cases))
    if index is not None:
        return proofs[0]
    return complete(ds, proofs)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--block", type=int, help="rebuild all 72 positions of a single block")
    mode.add_argument("--all", action="store_true", help="sequentially rebuild every eight-seed block")
    args = cli.parse_args()
    directory = f.ROOT/"config"
    data = f.read(directory, f.registered())
    card = None
    if args.block is None and not args.all:
        card = f.public(directory, "extremes")["body"]

    def progress(event):
        if event["blocks"] % 16 == 0 or event["blocks"] == event["total"]:
            print("JavaScript blocks", event["blocks"], "/", event["total"], file=sys.stderr, flush=True)

    result = verify(data, index=args.block, extremes=card, progress=progress)
    f.check(not any(name == "lab" or name.startswith("lab.") for name in sys.modules), "learner import")
    print(f.reg.encode(result).decode("utf8"))


if __name__ == "__main__":
    main()
