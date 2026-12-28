"""Keep the realized supplemental designs and deterministic result hashes portable.

No training. The only command that populates runs/ writes manifests to fixed,
numbered paths. It checks every existing destination before writing any of them.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read
from lab.write_records import hashes, locked_plan
from lab.write_view import DISPLAY, envelope
from tools import (check_write_equal, check_write_precision, check_write_stress, check_write_time,
                   write_case_paths, write_stress)
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable

ARCHIVE = ROOT/"config/write-manifests.json"
DESIGNS = ("016", "016/inspection", "017", "018", "019", "020")
SUMMARIES = (
    "012/analysis/main", "013/analysis/reverse", "013/analysis/future",
    "014/analysis/main", "014/analysis/reverse", "014/analysis/future", "015/summary",
    "016/analysis/h16", "016/analysis/h128", "016/analysis/h512",
    "016/inspection/summary", "017/summary", "018/summary", "018/reference", "019/summary",
    "016/analysis/conditioning", "020/summary",
)
CSV_FILES = ("012/analysis/main.csv", "013/analysis/reverse.csv")
SCHEMA = "paid-write-reproduction/1"


def actual_summaries(guard):
    recorded = {}
    for name in SUMMARIES:
        guard()
        doc = read(ROOT/"runs"/(name+".json"))
        require(doc["sha256"] == digest(doc["result"]), "invalid summary "+name)
        recorded[name+".json"] = doc["sha256"]
    for name in CSV_FILES:
        guard()
        recorded[name] = sha256((ROOT/"runs"/name).read_bytes()).hexdigest()
    return recorded


def validate(doc):
    p, lock = locked_plan()
    saved = envelope(ROOT/"config"/DISPLAY)
    display = saved["body"]
    body = doc["body"]
    require(digest(body) == doc["sha256"] and body["schema"] == SCHEMA, "record checksum")
    require(body["main"] == display["signature"] == lock["signature"] and
            body["display"] == saved["sha256"], "different main study")
    files = body["summaries"]
    require(set(files) == {n+".json" for n in SUMMARIES} | set(CSV_FILES)
            and all(len(x) == 64 and all(c in "0123456789abcdef" for c in x)
                    for x in files.values()), "wrong result list")
    require(files["012/analysis/main.json"] == display["sources"]["main"]["summary"] and
            files["013/analysis/reverse.json"] == display["sources"]["reverse"]["summary"],
            "wrong parent summary")
    plans = body["manifests"]
    require(set(plans) == set(DESIGNS), "wrong supplemental study list")
    for directory in DESIGNS:
        item = plans[directory]
        require(set(item) == {"design", "signature"} and
                digest(item["design"]) == item["signature"], "design digest "+directory)
    stress, inspect, timing, cases, equal, precision = (plans[k]["design"] for k in DESIGNS)
    seeds = lock["design"]["selection"]["seeds"]
    parent = plans["016"]["signature"]
    require(stress["timing"] == write_stress.stamp(lock) and stress["training"] == seeds and
            stress["horizons"] == p["horizons"][1:] and
            stress["repeats"] == lock["design"]["selection"]["repeats"] == 128,
            "conditional grid")
    require(inspect["meta"] == dict(signature=parent, code=hashes(check_write_stress.SOURCES))
            and inspect["count"] in (1, 2), "inspection plan")
    require(timing["setup"] == check_write_time.stamp(lock) and timing["training"] == seeds and
            timing["checkpoints"] == p["horizons"] and set(timing["full"]) <= set(seeds) and
            timing["examples"] == sorted(set(display["examples"].values())), "time plan")
    require(cases["spec"] == dict(study=lock["signature"], parent=parent, view=saved["sha256"],
            files=hashes(write_case_paths.SOURCES), size=write_case_paths.PER_UNIT) and
            cases["repeats"] in write_case_paths.COUNTS and cases["inherited"] == stress["repeats"]
            and cases["h"] == p["primary"] and set(cases["cases"]) == set(display["examples"]),
            "conditional example plan")
    for label, key in display["examples"].items():
        name, seed, t = key.split("/")
        require(cases["cases"][label] == dict(key=key, map=name, seed=int(seed), t=int(t),
                source=digest(display["events"][key]["source"])), "example identity")
    n = len(equal["training"])
    require(equal["setup"] == check_write_equal.stamp(lock) and n in (64, 32, 16, 8, 4) and
            equal["training"] == seeds[:n], "same-write audit plan")
    n = len(precision["training"])
    require(precision["setup"] == check_write_precision.stamp(lock) and n in (64, 32, 16, 8, 4) and
            precision["training"] == seeds[:n], "rational arithmetic audit plan")
    return plans


def install(parent, plans, guard):
    """Replay only the archived choices. No run data or timing files are synthesized."""
    files = [(parent/k/"manifest.json", plans[k]) for k in DESIGNS]
    for path, expected in files:
        guard()
        require(path.resolve().is_relative_to(parent.resolve()), "manifest outside run root")
        if path.exists():
            require(read(path) == expected, "different existing manifest "+str(path.parent.name))
        else:
            entries = list(path.parent.iterdir()) if path.parent.exists() else []
            require(not entries, "nonempty directory without a matching manifest")
    for path, expected in files:
        guard()
        immutable(path, expected)


def main(action):
    check_stop()
    with batch() as guard:
        if action == "capture":
            _, lock = locked_plan()
            view = envelope(ROOT/"config"/DISPLAY)
            body = dict(schema=SCHEMA, main=lock["signature"], display=view["sha256"],
                        manifests={k:read(ROOT/"runs"/k/"manifest.json") for k in DESIGNS},
                        summaries=actual_summaries(guard))
            doc = dict(body=body, sha256=digest(body))
            validate(doc)
            immutable(ARCHIVE, doc)
        doc = read(ARCHIVE)
        plans = validate(doc)
        if action == "restore":
            install(ROOT/"runs", plans, guard)
        if action != "check":
            for directory in DESIGNS:
                guard()
                require(read(ROOT/"runs"/directory/"manifest.json") == plans[directory],
                        "installed plan "+directory)
        if action in ("capture", "compare"):
            require(actual_summaries(guard) == doc["body"]["summaries"], "result identity")
    check_stop()
    print(canonical(dict(action=action, sha256=doc["sha256"], designs=len(plans),
                         compared=len(doc["body"]["summaries"]) if action in ("capture","compare") else 0)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("capture", "check", "restore", "compare"),
                        help="capture once, check source, restore designs only, or compare raw summaries")
    main(parser.parse_args().action)
