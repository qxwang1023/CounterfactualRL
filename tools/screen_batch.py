"""Atomic audit receipts, dependency checks and one bounded unit of work."""
from __future__ import annotations

import base64
from datetime import datetime
import json
from math import isfinite
from pathlib import Path
from shutil import disk_usage
import zlib

from lab.storage import canonical, digest, read, write
from tools import screen_capture as capture
from tools import screen_rank as rank
from tools.screen_protocol import ORIGINAL_PARTS, PHASES, POST
from tools.write_reference import require
from tools.write_runtime import Halt, utc_offset_time

PARENTS = {
    "visible": (),
    "order": ("visible",),
    "secondary_visible": ("visible",),
    "secondary_order": ("secondary_visible",),
    "audit": ("order",),
    "census": ("visible", "audit"),
    "original": ("visible", "census"),
    "replica": ("visible", "census"),
    "stress": ("secondary_visible", "secondary_order", "census"),
}
FORMAT = "audit-block/1"
MAX_BYTES = 4_000_000


def parts(phase):
    return range(ORIGINAL_PARTS if phase == "original" else 1)


def label(phase, number, part=0):
    require(phase in PHASES and type(number) is int and 0 <= number and type(part) is int
            and part in parts(phase), "invalid job key")
    suffix = f"-{part}" if phase == "original" else ""
    return f"{phase}-{number:04d}{suffix}"


def job(phase, number, seeds, part=0):
    label(phase, number, part)
    require(rank.integers(seeds, rank.BLOCK) and len(set(seeds)) == rank.BLOCK, "registered block")
    return dict(phase=phase, number=number, seeds=seeds, part=part)


def path_for(folder: Path, task):
    name = label(task["phase"], task["number"], task["part"])
    result = folder / "cells" / (name + ".json")
    require(result.is_absolute() and result.resolve() == result, "non-local record path")
    return result


def pack(data):
    raw = canonical(data).encode("utf-8")
    require(len(raw) <= MAX_BYTES, "observation size")
    return base64.b64encode(zlib.compress(raw, 6)).decode("ascii")


def unpack(value):
    require(type(value) is str and len(value) <= 2*MAX_BYTES, "record size")
    try:
        stream = zlib.decompressobj()
        raw = stream.decompress(base64.b64decode(value, validate=True), MAX_BYTES+1)
        require(stream.eof and not stream.unused_data and not stream.unconsumed_tail and
                len(raw) <= MAX_BYTES, "incomplete or trailing compressed bytes")
        data = json.loads(raw)
        require(canonical(data).encode("utf-8") == raw, "noncanonical observation")
    except (TypeError, UnicodeError, ValueError, zlib.error) as exc:
        raise ValueError("invalid compressed audit record") from exc
    return data


def bindings(task, signature, parents, seal):
    phase = task["phase"]
    require(set(parents) == set(PARENTS[phase]), "missing input phase")
    require(capture.valid_hash(signature) and all(capture.valid_hash(v) for v in parents.values()),
            "invalid identity digest")
    require(capture.valid_hash(seal) if phase in POST else seal is None, "queue seal boundary")
    return dict(schema=FORMAT, task=task, registration=signature, parents=parents, seal=seal)


def validate_timing(cost):
    require(set(cost) == {"start", "end", "seconds", "peak_mib", "components"}, "clock fields")
    for k in ("start", "end"):
        require(datetime.fromisoformat(cost[k]).tzinfo is not None, "clock timezone")
    require(0 < cost["seconds"] < 150 and 0 < cost["peak_mib"] < 850, "runtime bounds")

    def finite(obj):
        if type(obj) is dict:
            return all(finite(x) for x in obj.values())
        return type(obj) in (int, float) and isfinite(obj) and obj >= 0
    require(type(cost["components"]) is dict and finite(cost["components"]), "invalid stage meter")


def receipt(binding, result, runtime):
    validate_timing(runtime)
    science = digest([binding, result])
    body = dict(binding=binding, science=science, payload=pack(result), runtime=runtime)
    return dict(body=body, sha256=digest(body))


def restore(doc, binding):
    require(set(doc) == {"body", "sha256"} and digest(doc["body"]) == doc["sha256"], "record checksum")
    body = doc["body"]
    require(set(body) == {"binding", "payload", "runtime", "science"} and
            canonical(body["binding"]) == canonical(binding), "cached inputs or trial identity changed")
    validate_timing(body["runtime"])
    result = unpack(body["payload"])
    require(body["science"] == digest([binding, result]), "scientific digest")
    return result, body["science"], body["runtime"]


def view(block, part):
    """Verification partitions never change the statistical block."""
    width = rank.BLOCK // ORIGINAL_PARTS
    origin = width*part
    return dict(rows=block["rows"][9*origin:9*(origin+width)],
                anchors=block["anchors"][3*origin:3*(origin+width)])


def compute(task, parents, guard):
    phase, n, seeds, part = (task[k] for k in ("phase", "number", "seeds", "part"))
    if phase in ("visible", "secondary_visible"):
        return capture.capture(seeds, guard, extended=phase == "secondary_visible")
    if phase in ("order", "secondary_order"):
        return capture.rank_block(n, parents[PARENTS[phase][0]], guard,
                                  extended=phase == "secondary_order")
    # The outcome programs are reached only by the post-lock dispatcher.
    if phase == "audit":
        from tools.screen_online import actual_audits
        return actual_audits(seeds, parents["order"], guard)
    if phase == "census":
        from tools.screen_online import census
        return census(seeds, guard)
    if phase == "original":
        from tools import screen_original
        size = rank.BLOCK//ORIGINAL_PARTS
        independent, times = screen_original.rebuild(seeds[part*size:(part+1)*size], guard)
        return screen_original.verify(independent, view(parents["visible"], part),
                                      view(parents["census"], part)), times
    if phase == "replica":
        from tools import screen_replica
        independent, times = screen_replica.rebuild(seeds, guard)
        return screen_replica.verify(independent, parents["visible"], parents["census"]), times
    if phase == "stress":
        from tools import screen_stress
        data, times = screen_stress.outcomes(seeds, guard)
        return screen_stress.reconcile(data, parents["secondary_visible"], parents["census"]), times
    raise ValueError("unknown experiment phase")


def proof_shape(row, den):
    rr, first, extra, resets, q = row
    require(type(rr) is int and 0 <= rr <= den and capture.valid_hash(q), "R result")
    require(first is None or (type(first) is int and 1 <= first <= 128), "R first split")
    require(type(extra) is int and extra >= 0 and type(resets) is int and 0 <= resets <= 128,
            "R reset or proposal count")


def validate(task, result, parents, guard):
    phase, n = task["phase"], task["number"]
    if phase in ("visible", "secondary_visible"):
        capture.validate_capture(result, extended=phase == "secondary_visible")
        if phase == "secondary_visible":
            capture.compare_windows(parents["visible"], result)
    elif phase in ("order", "secondary_order"):
        capture.validate_queues(n, parents[PARENTS[phase][0]], result, guard,
                                extended=phase == "secondary_order")
    elif phase == "audit":
        planned = capture.scheduled_audits(parents["order"]["128"])
        require(set(result) == set(planned), "audit rules")
        for tag, roster in planned.items():
            require([v[0] for v in result[tag]] == roster, "audit selections")
            for slot, *row in result[tag]:
                require(type(slot) is int, "audit slot")
                proof_shape(row, rank.DENOMINATORS[(slot % 9)//3])
    elif phase == "census":
        from tools.screen_online import compare_census
        require(set(result) == {"anchors", "rows"}, "census columns")
        compare_census(result, parents["visible"], parents["audit"])
        for i, row in enumerate(result["rows"]):
            require(set(row) == {"values", "first", "extra", "resets", "q", "proof"}, "census fields")
            den = rank.DENOMINATORS[(i % 9)//3]
            require(rank.integers(row["values"], 4) and all(0 <= x <= den for x in row["values"])
                    and capture.valid_hash(row["proof"]), "census range")
            mm, mr, rm, rr = row["values"]
            proof_shape([rr, row["first"], row["extra"], row["resets"], row["q"]], den)
            if row["first"] is None:
                require(mm == mr and rm == rr, "mismatch before action split")
            if not rank.possible(parents["visible"]["rows"][i]["choices"]):
                require(row["first"] is None, "zero score split")
    elif phase == "original":
        require(set(result) == {"maps", "positions", "rebuilt", "max_error"} and
                result["maps"] == rank.BLOCK*3//ORIGINAL_PARTS and
                result["positions"] == rank.POSITIONS//ORIGINAL_PARTS and
                capture.valid_hash(result["rebuilt"]) and 0 <= result["max_error"] <= 1e-12,
                "original reconstruction")
    elif phase == "replica":
        require(set(result) == {"rebuilt", "paths"} and capture.valid_hash(result["rebuilt"]) and
                len(result["paths"]) == rank.POSITIONS, "flat reconstruction")
        for path, event in zip(result["paths"], parents["census"]["rows"], strict=True):
            apart, rejoined, real, model, source = path
            require(all(type(x) is int and 0 <= x <= 128 for x in (apart, real, model, source)) and
                    model <= source and (rejoined is None or
                    (type(rejoined) is int and apart and 1 <= rejoined <= 128)), "path diagnostics")
            require((real == 0) == (event["first"] is None), "first action versus real experiences")
    elif phase == "stress":
        require(set(result) == {"rebuilt", "rows"} and capture.valid_hash(result["rebuilt"]) and
                len(result["rows"]) == rank.POSITIONS, "diagnostic sample")
        for i, row in enumerate(result["rows"]):
            den = rank.DENOMINATORS[(i % 9)//3]
            require(set(row) == {"gaps", "reverse", "independent", "placebo", "fresh", "split"},
                    "diagnostic columns")
            require(rank.integers(row["gaps"], len(rank.HORIZONS)) and
                    all(type(v) is int and abs(v) <= den for v in
                        (*row["gaps"], row["reverse"], row["independent"], row["placebo"], row["fresh"])),
                    "diagnostic difference")
            require(len(row["split"]) == 3 and all(x is None or (type(x) is int and 1 <= x <= limit)
                    for x, limit in zip(row["split"], (512, 128, 128), strict=True)), "diagnostic times")
            mm, _, _, rr = parents["census"]["rows"][i]["values"]
            require(row["gaps"][2] == mm-rr and row["independent"] == row["placebo"] + row["fresh"],
                    "diagnostic re-pairing")
    else:
        raise ValueError("unknown receipt")


def unit(path, binding, parents, guard, *, verify=False, available=0, worker=compute):
    """Do not overwrite a stale, interrupted or foreign unit. Only a complete file commits."""
    guard()
    task = binding["task"]
    if path.exists():
        result, science, costs = restore(read(path), binding)
        validate(task, result, parents, guard)
        return result, science, costs, False
    require(not verify, "missing record for " + path.name)
    if disk_usage(path.parent if path.parent.exists() else path.parent.parent).free < 250_000_000:
        raise Halt("disk reserve")
    started = utc_offset_time()
    data, timings = worker(task, parents, guard)
    validate(task, data, parents, guard)
    guard(probe=True)
    costs = dict(start=started, end=utc_offset_time(), seconds=guard.elapsed(), peak_mib=guard.peak,
                 components=timings)
    doc = receipt(binding, data, costs)
    size = len(canonical(doc).encode("utf-8")) + 1
    if size > available:
        raise Halt("audit raw byte allowance")
    guard()
    require(not path.exists(), "record appeared during calculation")
    write(path, doc)
    require(path.stat().st_size == size, "record size changed")
    saved = restore(read(path), binding)
    guard(probe=True)
    return *saved, True
