"""One atomic unit of the low-budget study, with explicit phase boundaries."""
from __future__ import annotations

from pathlib import Path
from shutil import disk_usage

from lab.storage import canonical, digest, read, write
from tools import quota_blind as blind
from tools import quota_rank as rank
from tools import screen_batch as codec
from tools.screen_capture import projected, valid_hash, validate_capture
from tools.screen_rank import DENOMINATORS
from tools.write_reference import require
from tools.write_runtime import Halt, utc_offset_time

# The ordered stages are also the registration's list of paid operations.
# Depend only on immediate data, and bind each later phase to a global seal.
PARENTS = {
    "visible": (),
    "prefix": ("visible",),
    "assign": ("visible",),
    "rank": ("visible", "assign"),
    "audit": ("rank",),
    "census": ("visible", "audit"),
    "flat": ("visible", "census"),
    "original": ("visible", "census"),
    "screen": ("visible", "rank"),
    "price": ("census",),
}
PHASES = tuple(PARENTS)
GATES = {"seats": ("visible", "prefix", "assign"), "queues": ("rank",), "paid": ("audit",)}
GATE = {name: (None if name in GATES["seats"] else "seats" if name == "rank" else
               "queues" if name == "audit" else "paid") for name in PHASES}
FORMAT = "low-budget-unit/1"
RESERVE = 250_000_000


def parts(phase):
    require(phase in PARENTS, "unknown phase")
    return range(8 if phase == "original" else 1)


def job(phase, number, seeds, part=0, period=0):
    require(type(number) is int and number >= 0 and type(part) is int and part in parts(phase),
            "unit index")
    require(type(seeds) is list and len(seeds) == len(set(seeds)) == 8 and
            all(type(x) is int and 0 <= x < 2**32 for x in seeds), "eight seeds required")
    require(type(period) is int and 0 <= period < (8 if phase == "screen" else 1), "timing period")
    return dict(phase=phase, number=number, seeds=seeds, part=part, period=period)


def filename(task):
    checked = job(**task)
    suffix = f"-{checked['part']}" if checked["phase"] == "original" else ""
    return f"{checked['phase']}-{checked['number']:04d}{suffix}.json"


def path_for(folder, task):
    path = folder / "cells" / filename(task)
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(), "non-local receipt")
    return path


def binding(task, registration, parents, gate):
    phase = task["phase"]
    require(canonical(task) == canonical(job(**task)), "invalid task")
    require(valid_hash(registration) and set(parents) == set(PARENTS[phase])
            and all(valid_hash(v) for v in parents.values()), "unit input digests")
    require(valid_hash(gate) if GATE[phase] else gate is None, "unsealed or misplaced gate")
    return dict(schema=FORMAT, task=task, registration=registration, parents=parents, gate=gate)


def view(data, i):
    return dict(rows=data["rows"][9*i:9*i+9], anchors=data["anchors"][3*i:3*i+3])


def compute(task, parents, guard):
    phase, number, seeds = task["phase"], task["number"], task["seeds"]
    if phase == "visible":
        return blind.capture(seeds, guard)
    if phase == "prefix":
        return blind.prefix(seeds, guard)
    if phase in ("assign", "rank"):
        return blind.issue(number, parents["visible"], guard, assignment=parents.get("assign"))
    if phase == "audit":
        from tools.quota_online import audit
        return audit(seeds, number, parents["rank"]["decision"], guard)
    if phase == "census":
        from tools.quota_online import isolated_census
        return isolated_census(seeds, guard)
    if phase == "flat":
        from tools import screen_replica
        rebuilt, times = screen_replica.rebuild(seeds, guard)
        return screen_replica.verify(rebuilt, parents["visible"], parents["census"]), times
    if phase == "original":
        from tools import screen_original
        i = task["part"]
        rebuilt, times = screen_original.rebuild([seeds[i]], guard)
        return screen_original.verify(rebuilt, view(parents["visible"], i),
                                      view(parents["census"], i)), times
    if phase == "screen":
        from tools.quota_cost import cycle, screen
        return screen(number, seeds, parents["visible"], parents["rank"]["decision"],
                      cycle(task["period"]), guard)
    if phase == "price":
        from tools.quota_cost import price
        return price(seeds, parents["census"], guard)
    raise ValueError("unknown task")


def check_cost_work(task, data, sources):
    from tools.quota_cost import RULES, cycle
    require(set(data) == {"order", "checks", "decisions"} and data["order"] == cycle(task["period"])
            and set(data["checks"]) == set(RULES)
            and data["decisions"] == digest(sources["rank"]["decision"]), "timing identity")
    for key, record in data["checks"].items():
        require(set(record) == {"menu_pairs", "precise", "second_passes"}
                and all(type(v) is int and v >= 0 for v in record.values())
                and record["menu_pairs"] <= 2*72*128 and record["precise"] <= 72
                and record["second_passes"] == (record["precise"] if key == "quota_lazy" else 0),
                "screening work: " + key)


def check_prices(data, grid):
    reference = []
    for i, row in enumerate(grid["rows"]):
        mm, _, rm, rr = row["values"]
        if 100*abs(mm-rm) < DENOMINATORS[(i % 9)//3]:
            reference.append([i, rr, row["first"], row["extra"], row["resets"], row["q"]])
    require(canonical(data) == canonical(dict(positions=[x[0] for x in reference],
                                              census=digest(reference))), "branch pricing population")


def validate(task, data, parents, guard):
    phase, n = task["phase"], task["number"]
    guard()
    if phase == "visible":
        validate_capture(data)
    elif phase == "prefix":
        blind.verify_prefix(data, parents["visible"])
    elif phase in ("assign", "rank"):
        rows = projected(parents["visible"], rank.HORIZON)
        if phase == "assign":
            blind.verify_assignment(n, rows, data)
        else:
            blind.verify_decisions(n, rows, parents["assign"], data)
    elif phase == "audit":
        from tools.quota_online import verify_audits
        verify_audits(n, parents["rank"]["decision"], data)
    elif phase in ("census", "flat"):
        compatible = codec.job("replica" if phase == "flat" else phase, n, task["seeds"])
        codec.validate(compatible, data, parents, guard)
    elif phase == "original":
        require(set(data) == {"maps", "positions", "rebuilt", "max_error"}
                and data["maps"] == 3 and data["positions"] == 9
                and valid_hash(data["rebuilt"]) and 0 <= data["max_error"] <= 1e-12,
                "original learner check")
    elif phase == "screen":
        check_cost_work(task, data, parents)
    elif phase == "price":
        check_prices(data, parents["census"])
    else:
        raise ValueError("invalid unit for verification")


def times(phase, data, values):
    """Runtime fields never enter a scientific digest."""
    if phase == "screen":
        measured = values["measured"]
        require(set(measured) == set(data["order"]), "measurement names")
        for rec in measured.values():
            require(all(type(v) is int for v in rec.values()) and rec["wall_ns"] > 0
                    and rec["wall_ns"] == sum(rec[k] for k in
                        ("replay_ns", "assign_ns", "exact_ns", "finish_ns")), "screen clock sum")
    elif phase == "price":
        prices = values["branch_ns"]
        require(set(prices) == {str(i) for i in data["positions"]} and
                all(type(v) is int and v > 0 for v in prices.values()), "branch price")
    elif phase == "audit":
        require(set(values["by_rule"]) == set(rank.RULES), "audit meter")
        for k, v in values["by_rule"].items():
            require(set(v) == {"restore", "continuation", "frozen", "fingerprint"}
                    and (v["continuation"] > 0 if data[k] else not any(v.values())), "R continuation")
    elif phase == "census":
        require(0 < values["worker_seconds"] <= 150 and 0 <= values["worker_peak_mib"] < 850,
                "census worker clock")


def read_unit(path, bound):
    require(path.is_file() and path.resolve() == path, "missing or redirected " + path.name)
    doc = read(path)
    require(path.read_bytes() == (canonical(doc)+"\n").encode("utf-8"), "modified file encoding")
    result, science, runtime = codec.restore(doc, bound)
    times(bound["task"]["phase"], result, runtime["components"])
    return result, science, runtime


def unit(path: Path, bound, parents, guard, *, verify=False, available=0, worker=compute):
    """Validate before committing. Never treat interrupted output as a cached unit."""
    guard()
    task = bound["task"]
    if path.exists():
        result, science, runtime = read_unit(path, bound)
        validate(task, result, parents, guard)
        return result, science, runtime, False
    require(not verify, "missing raw unit " + path.name)
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(), "unsafe destination")
    if disk_usage(path.parent if path.parent.exists() else path.parent.parent).free < RESERVE:
        raise Halt("disk reserve")
    start = utc_offset_time()
    data, components = worker(task, parents, guard)
    validate(task, data, parents, guard)
    times(task["phase"], data, components)
    guard(probe=True)
    costs = dict(start=start, end=utc_offset_time(), seconds=guard.elapsed(), peak_mib=guard.peak,
                 components=components)
    doc = codec.receipt(bound, data, costs)
    size = len(canonical(doc).encode()) + 1
    if size > available:
        raise Halt("raw storage allowance")
    guard()
    require(not path.exists() and path.resolve() == path, "unit appeared during collection")
    write(path, doc)
    require(path.stat().st_size == size, "changed receipt size")
    saved = read_unit(path, bound)
    guard(probe=True)
    return *saved, True
