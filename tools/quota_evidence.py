"""024. Join paid receipts to a *completed* census and publish portable projections.

The earlier checkpoints never depend on this module. The default command only
reads published inputs. --raw checks all local units, --raw --create also
writes missing projections without replacing any existing evidence.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction as F
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_prices as prices
from lab import quota_stats as stats
from lab.storage import canonical, digest, read
from lab.world import ROOT
from tools import quota_batch as unit
from tools import quota_blind as blind
from tools import quota_seal as seal
from tools import screen_seal as sparse
from tools.quota_store import commit, fingerprint
from tools.screen_capture import valid_hash
from tools.screen_rank import compact, possible
from tools.write_reference import require
from tools.write_runtime import Guard, batch

FILES = {"outcomes": "quota-outcomes.json", "costs": "quota-costs.json"}
SCHEMA = {"outcomes": "quota-outcomes/1", "costs": "quota-costs/1"}
COLUMNS = dict(difference=["slot", "MM-RR"],
               splits=["slot", "first", "extra", "resets", "apart", "rejoined",
                       "real", "model", "source", "MM", "MR"])
SILENT = [0, None, 0, 0, 0]


@dataclass(frozen=True, slots=True)
class Evidence:
    chain: seal.Chain
    outcomes: dict
    costs: dict
    blocks: tuple[stats.Block, ...]

    @property
    def schedule(self):
        return self.chain.schedule

    @property
    def records(self):
        return self.costs["body"]["blocks"]

    @property
    def signatures(self):
        return {key: getattr(self, key)["sha256"] for key in FILES}


def signed(body):
    return dict(body=body, sha256=digest(body))


def document(schedule, name, previous, rows, metadata):
    require(valid_hash(previous) and [b["number"] for b in rows] == list(schedule.numbers),
            "incomplete evidence")
    return signed(dict(schema=SCHEMA[name], registration=schedule.registration,
                       experiment=schedule.experiment, previous=previous, blocks=rows,
                       metadata=metadata))


def project(n, records, original):
    """Only split paths need both M endpoints. Else MR=MM and RR=RM."""
    differences, splits = [], []
    paths = records["flat"][0]["paths"]
    for i, (cell, path) in enumerate(zip(records["census"][0]["rows"], paths, strict=True)):
        mm, mr, rm, rr = cell["values"]
        if mm != rr:
            differences.append([i, mm-rr])
        if cell["first"] is not None:
            splits.append([i, cell["first"], cell["extra"], cell["resets"], *path, mm, mr])
        else:
            require(mm == mr and rm == rr and not cell["extra"] and path == SILENT,
                    "event on equal trajectories")
    ids = {k: records[k][1] for k in ("census", "flat", "screen", "price") if k in records}
    if original:
        ids["original"] = [v[1] for v in original]
    row = dict(number=n, difference=differences, splits=splits, sources=ids,
               replica=records["flat"][0]["rebuilt"], original=[v[0] for v in original])
    clocks = {k: v[2]["components"] for k, v in records.items()}
    clocks["original"] = [v[2]["components"] for v in original]
    return row, prices.clock_row(n, clocks, records["screen"][0] if "screen" in records else None)


def scientific(chain, n, row):
    """Reassemble the ordered local scientific receipt IDs from public tables."""
    receipts = {**chain.entry("seats", n)["receipts"], "rank": chain.entry("queues", n)["source"],
                "audit": chain.entry("paid", n)["source"], **row["sources"]}
    return {name: seq if name == "original" else [seq] for name, seq in receipts.items()}


def science_totals(chain, rows):
    schedule = chain.schedule
    receipts = {entry["number"]: scientific(chain, entry["number"], entry) for entry in rows}
    return {name: digest([item for n in schedule.blocks(name) for item in receipts[n][name]])
            for name in unit.PHASES}


def ratio(encoded):
    require(type(encoded) is str and encoded.count("/") == 1, "probability representation")
    value = F(*(int(x, 16) for x in encoded.split("/")))
    require(0 < value < 1 and compact(value) == encoded, "noncanonical probability")
    return value


def physical(n, decision):
    perm = tuple(blind.lottery(n, "blind"))
    p = [F(0)]*72
    for j, entry in decision["probability"]:
        p[perm[j]] = ratio(entry)
    orders = {k: tuple(perm[j] for j in indices) for k, indices in decision["orders"].items()}
    return perm, tuple(p), orders


def split_paths(splits, public, online):
    """Validate the physical support, ranges and censoring of each observed split."""
    require(type(splits) is list, "split table")
    paths, events = [], {}
    previous = -1
    for event in splits:
        require(type(event) is list and len(event) == len(COLUMNS["splits"]), "split columns")
        i, first, extra, resets, apart, rejoined, real, model, source, mm, mr = event
        require(all(type(x) is int for x in (*event[:5], *event[6:]))
                and previous < i < 72 and 1 <= first <= 128 and extra >= 0 and 0 <= resets <= 128,
                "split shape")
        previous = i
        require(possible([v for v in public[i]["choices"] if v[0] == first]), "split not supported")
        den = stats.denominator(i)
        require(all(0 <= v <= den for v in (mm, mr, mm-public[i]["gap"], mm-online[i])),
                "grid endpoint range")
        require(0 <= apart <= real <= 129-first and real >= 1 and 0 <= model <= source <= 129-first
                and (rejoined is None or (type(rejoined) is int and apart and first < rejoined <= 128)),
                "split path range")
        events[i] = event
    for i in range(72):
        if i not in events:
            require(online[i] == public[i]["gap"], "missing action split")
            paths.append(SILENT.copy())
        else:
            paths.append(events[i][4:9])
    return paths, events


def check_payments(paid, public, online, events):
    for i, mm, rr, first, extra, resets, _ in paid["observations"]:
        require(mm-rr == online[i], "paid and census values differ")
        if first is None:
            require(i not in events and not extra and rr == mm-public[i]["gap"], "unpaid action split")
        else:
            require(i in events and events[i][1:4] == [first, extra, resets] and mm == events[i][9],
                    "paid path differs")


def receipt_match(chain, n, ids, phase, payload, part=0):
    parent = {k: ids[k] for k in unit.PARENTS[phase]}
    task = chain.schedule.task(phase, n, part)
    bound = unit.binding(task, chain.schedule.experiment, parent, chain.signature("paid"))
    expected = ids[phase][part] if phase == "original" else ids[phase]
    require(digest([bound, payload]) == expected, "derived receipt " + phase)


def validate_entry(chain, n, row, clock):
    schedule = chain.schedule
    require(set(row) == {"number", "difference", "splits", "sources", "replica", "original"}
            and type(row["number"]) is int and row["number"] == n and valid_hash(row["replica"]),
            "outcome columns")
    cohort = ("census", "flat", "screen", "price", "original")
    expected = {k for k in cohort if n in schedule.blocks(k)}
    require(set(row["sources"]) == expected and type(row["original"]) is list
            and len(row["original"]) == (8 if n in schedule.original else 0), "outcome coverage")
    ids = scientific(chain, n, row)
    for key in expected:
        require(type(ids[key]) is list and len(ids[key]) == len(unit.parts(key))
                and all(valid_hash(v) for v in ids[key]), "receipt shape")
    ids = {k: v if k == "original" else v[0] for k, v in ids.items()}
    entry = chain.entry("seats", n)
    public = sparse.restore(entry["inputs"], 128)
    sparse_differences = sparse.sparse(row["difference"])
    online = tuple(sparse_differences.get(i, 0) for i in range(72))
    paths, events = split_paths(row["splits"], public, online)
    check_payments(chain.entry("paid", n), public, online, events)
    receipt_match(chain, n, ids, "flat", dict(paths=paths, rebuilt=row["replica"]))
    for j, item in enumerate(row["original"]):
        require(type(item["max_error"]) in (int, float), "original forward error")
        unit.validate(schedule.task("original", n, j), item, {}, lambda: None)
        receipt_match(chain, n, ids, "original", item, j)
    decision = seal.precise(entry)["decision"]
    require(digest(decision) == chain.entry("queues", n)["decision"], "changed order")
    perm, probability, orders = physical(n, decision)
    result = stats.Block(n, [r["gap"] for r in public], online, probability,
                         perm, blind.lottery(n, "scene"), orders)
    period = schedule.timed.index(n) % 8 if n in schedule.timed else None
    prices.validate(result, clock, period, n in schedule.original)
    if period is not None:
        checks = {k: dict(zip(prices.WORK, prices.screen(clock, k)[-3:], strict=True))
                  for k in prices.TIMED}
        receipt_match(chain, n, ids, "screen", dict(order=clock["diagnostic"]["order"],
                      checks=checks, decisions=digest(decision)))
    return result


def metadata(chain, rows):
    return dict(columns=COLUMNS, scientific=science_totals(chain, rows))


def metered(runtime):
    elapsed = prices.ns(runtime["seconds"])
    peak = runtime["peak_mib"]
    observed = runtime["components"].get("worker_peak_mib", 0)
    return [elapsed, max(peak, observed), runtime["start"], runtime["end"], digest(runtime)]


def phase_totals(schedule, inventory, measurements):
    sizes = {row["phase"]: row["bytes"] for row in inventory["phases"]}
    report = {}
    for name in unit.PHASES:
        rows = [measurements[name][n, j] for n in schedule.blocks(name) for j in unit.parts(name)]
        report[name] = dict(units=len(rows), bytes=sizes[name], clock_digest=digest(rows),
                            sum_ns=sum(v[0] for v in rows), max_ns=max((v[0] for v in rows), default=0),
                            peak_mib=max((v[1] for v in rows), default=0),
                            first=rows[0][2] if rows else None, last=rows[-1][3] if rows else None)
    return dict(columns=prices.columns(), phases=report, raw_limit=inventory["raw_limit"],
                raw_left=inventory["raw_left"], rejected_bytes=inventory["rejected_bytes"])


def validate_metadata(schedule, data):
    require(set(data) == {"columns", "phases", "raw_limit", "raw_left", "rejected_bytes"}
            and data["columns"] == prices.columns() and set(data["phases"]) == set(unit.PHASES)
            and all(type(data[k]) is int and data[k] >= 0 for k in ("raw_limit", "raw_left", "rejected_bytes"))
            and 0 < data["raw_limit"] <= 58_000_000, "raw accounting")
    total = data["raw_left"]+data["rejected_bytes"]
    for k, rec in data["phases"].items():
        count = len(schedule.blocks(k))*len(unit.parts(k))
        require(set(rec) == {"units", "bytes", "clock_digest", "sum_ns", "max_ns", "peak_mib", "first", "last"}
                and all(type(rec[f]) is int and rec[f] >= 0 for f in ("units", "bytes", "sum_ns", "max_ns"))
                and rec["units"] == count and valid_hash(rec["clock_digest"])
                and rec["max_ns"] <= rec["sum_ns"] <= count * rec["max_ns"] < max(1, count*150_000_000_000)
                and type(rec["peak_mib"]) in (float, int) and 0 <= rec["peak_mib"] < 850,
                "phase accounting " + k)
        if count:
            require(rec["bytes"] and rec["max_ns"] and all(datetime.fromisoformat(rec[f]).tzinfo
                    is not None for f in ("first", "last")), "missing active phase meter")
        else:
            require(rec["first"] is rec["last"] is None and not rec["max_ns"], "empty phase meter")
        total += rec["bytes"]
    require(total == data["raw_limit"], "unbalanced raw storage")


def validate(chain, outcomes, costs, *, guard=lambda: None):
    schedule = chain.schedule
    require(tuple(chain.seals) == seal.STAGES, "missing paid checkpoint")
    previous = chain.signature("paid")
    for name, doc in (("outcomes", outcomes), ("costs", costs)):
        body = doc["body"]
        expected = document(schedule, name, previous, body["blocks"], body["metadata"])
        require(set(doc) == {"body", "sha256"} and doc["sha256"] == expected["sha256"]
                and digest(body) == doc["sha256"], "payload digest " + name)
        previous = doc["sha256"]
        guard()
    rows = outcomes["body"]["blocks"]
    costs_body = costs["body"]
    validate_metadata(schedule, costs_body["metadata"])
    blocks = []
    for n, row, clock in zip(schedule.numbers, rows, costs_body["blocks"], strict=True):
        guard()
        blocks.append(validate_entry(chain, n, row, clock))
    require(outcomes["body"]["metadata"] == metadata(chain, rows), "local digest aggregates")
    stats.coverage(blocks, len(schedule.numbers), offset=schedule.offset)
    return Evidence(chain, outcomes, costs, tuple(blocks))


def load_checked(path):
    stamp = fingerprint(path)
    obj = read(path)
    require(path.read_bytes() == (canonical(obj)+"\n").encode() and stamp == fingerprint(path),
            "changed or noncanonical " + path.name)
    return obj


def published(schedule, directory, *, root=ROOT):
    chain = seal.Chain(schedule).load(directory, "paid", Guard(root))
    records = {k: load_checked(directory/v) for k, v in FILES.items()}
    return validate(chain, **records, guard=Guard(root))


def portable():
    from tools.quota_ready import registered
    _, design, cohort, experiment = registered()
    picked = design["chosen"]
    result = published(seal.Schedule.cohort(cohort, experiment, picked), ROOT/"config")
    require(result.costs["body"]["metadata"]["raw_limit"] == picked["raw_limit"], "unregistered limit")
    return result


def reconstruct(study, *, create=False, progress=None):
    """Read every local unit including the eight separate original-learner receipts."""
    require(study.single is None and type(create) is bool, "full study required")
    study.connect("paid", progress=progress)
    inventory = study.inventory(complete=True)
    schedule, chain = study.schedule, study.chain
    outcomes, costs = [], []
    meters = {name: {} for name in unit.PHASES}
    for start in range(0, len(schedule.numbers), 16):
        with batch(study.root) as guard:
            study._stability()
            for n in schedule.numbers[start:start+16]:
                data, orig = {}, []
                for phase in unit.PHASES:
                    if n not in schedule.blocks(phase):
                        continue
                    for j in unit.parts(phase):
                        records = data.copy() if phase == "original" else data
                        result = study._visit(schedule.task(phase, n, j), records, guard)
                        require(not result[3], "verification cannot create a unit")
                        meters[phase][n, j] = metered(result[2])
                        if phase == "original":
                            orig.append(result)
                row, clock = project(n, data, orig)
                outcomes.append(row)
                costs.append(clock)
            if progress:
                progress(dict(event="check", phase="evidence", seen=len(outcomes),
                              expected=len(schedule.numbers), elapsed=guard.elapsed()))
    with batch(study.root) as guard:
        summary = metadata(chain, outcomes)
        timing = phase_totals(schedule, inventory, meters)
        truth = document(schedule, "outcomes", chain.signature("paid"), outcomes, summary)
        prices_doc = document(schedule, "costs", truth["sha256"], costs, timing)
        guard()
    with batch(study.root) as guard:
        result = validate(chain, truth, prices_doc, guard=guard)
        study._stability()
        for name, f in FILES.items():
            guard()
            commit(study.directory/f, getattr(result, name), create=create)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true", help="rebuild projections from runs/044 to 053")
    cli.add_argument("--create", action="store_true", help="create absent projections during --raw")
    opts = cli.parse_args()
    if opts.create and not opts.raw:
        cli.error("--create requires --raw")
    if opts.raw:
        from tools.quota_study import open_study
        data = reconstruct(open_study(), create=opts.create)
    else:
        data = portable()
    print(canonical(dict(blocks=len(data.blocks), **data.signatures)))


if __name__ == "__main__":
    main()
