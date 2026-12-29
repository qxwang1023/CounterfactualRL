"""Registration, disjoint identities and cost-based sizing of the prospective study."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from math import isfinite
import sys

from lab.storage import digest, read
from lab.world import ROOT, VERSION
from tools import screen_rank as rank
from tools.screen_dispatch import MAPS, STREAM
from tools.write_reference import require

PLAN = "config/screen-plan.json"
LOCK = "config/screen-lock.json"
SEAL = "config/screen-queues.json"
PRIOR = "config/replication-lock.json"
PRE = ("visible", "order", "secondary_visible", "secondary_order")
POST = ("audit", "census", "original", "replica", "stress")
PHASES = PRE + POST
SUPPLEMENT = ("secondary_visible", "secondary_order", "stress")
# Limit the longest cold pass to two complete seeds at a time.
ORIGINAL_PARTS = 4
PILOT_INPUTS = (
    PLAN, PRIOR, "config/screen-development.json", "docs/screen-counts.md",
    "tools/check_write_match.py", "tools/screen_visible.py", "tools/screen_rank.py",
    "tools/screen_dispatch.py", "tools/screen_capture.py", "tools/screen_online.py",
    "tools/screen_original.py", "tools/screen_replica.py", "tools/screen_stress.py",
    "tools/screen_protocol.py", "tools/screen_batch.py", "tools/screen_development.py",
    "tools/screen_pilot.py")
DESIGN_INPUTS = (*PILOT_INPUTS, "docs/screen-protocol.md", "tools/screen_study.py",
                 "tools/screen_seal.py", "lab/screen_stats.py")


def fingerprint(names):
    # Include all inherited scientific dependencies, even if they remain unchanged.
    prior = read(ROOT / PRIOR)
    old = prior["design"]["inputs"]
    require(digest(prior["design"]) == prior["signature"], "inherited registration")
    files = {k: sha256((ROOT / k).read_bytes()).hexdigest() for k in (*old, *names)}
    require(all(files[k] == v for k, v in old.items()), "prior scientific inputs changed")
    return files


def interpreter():
    return [sys.implementation.name, *sys.version_info[:3]]


def expand(pair):
    return list(range(pair[0], pair[1]+1))


def history(plan):
    old = read(ROOT / "config/replication-plan.json")
    prior = read(ROOT / PRIOR)["design"]
    training = sorted(set(prior["history"]["training"] + prior["selected"]["training"]
                          + old["pilot"] + old["development"] + old["recovery"]))
    held = set(training) | set(range(old["candidate_first"], old["candidate_first"]+max(old["tiers"])))
    trials = [[1, 8192], [old["subset"]["first_trial"],
                           old["subset"]["first_trial"] + max(old["subset"]["trials"])-1]]
    settings = plan["selection"]
    start = settings["candidate_first"]
    full = list(range(start, start + max(settings["tiers"])))
    pilots = [s for segment in settings["pilot"] for s in expand(segment)]
    reserved = full + pilots + expand(settings["recovery"]) + expand(settings["development"])
    independent = plan["sensitivity"]["independent_R_trial"]
    require(len(set(reserved)) == len(reserved) and min(reserved) > independent > max(b for a, b in trials)
            and max(reserved) < 2**32 and not held.intersection(reserved), "experimental overlap")
    require(len(settings["pilot"]) == 2 and all(
        len(expand(segment)) == rank.BLOCK for segment in
        (*settings["pilot"], settings["recovery"], settings["development"])), "sizing blocks")
    require(plan["bootstrap"]["seed"] not in set(reserved) | held, "bootstrap ID overlap")
    return dict(prior_count=len(training), prior_ids=digest(training), excluded_trials=trials,
                excluded_training_tier=[old["candidate_first"], old["candidate_first"]+max(old["tiers"])-1],
                earlier_index=prior["history"]["original_index"])


def plan_data():
    p = read(ROOT / PLAN)
    old = read(ROOT / "config/write-plan.json")
    require(VERSION == p["environment"] == "keys/1" and p["schema"] == "paid-write-audit/1",
            "study version")
    require(all(p[k] == old[k] for k in ("method", "maps", "anchor_steps", "epsilon", "capacity"))
            and tuple(p["maps"]) == MAPS and tuple(p["steps"]) == rank.CLOCKS
            and p["steps"] == old["interventions"] and p["horizon"] == old["primary"] == 128,
            "mechanics")
    require(p["pool"] == dict(quantity="abs(MM-RM)", operator="<", fraction=[1, 100], includes_zero=True)
            and p["target"] == dict(quantity="abs(MM-RR)", operator=">=", fraction=[1, 20]),
            "unrounded criteria")
    b = p["block"]
    require(b["seeds"] == rank.BLOCK == 8 and b["positions_per_seed"] == 9
            and b["main_percent"] == 10 and b["lottery"] == STREAM and not b["replacement"]
            and tuple(b["tags"]) == ("blind", *rank.LOTTERIES)
            and tuple(b["rates_percent"]) == rank.RATES, "queue allocation")
    require(tuple(p["rules"]) == rank.RULES and p["development"]["rule"] == "weighted"
            and tuple(p["sensitivity"]["horizons"]) == rank.HORIZONS
            and p["sensitivity"]["independent_R_trial"] == 12001, "rule mismatch")
    for tiers in (p["selection"]["tiers"], p["selection"]["secondary_tiers"]):
        require(sorted(set(tiers), reverse=True) == tiers and
                all(type(n) is int and n > 0 and n % rank.BLOCK == 0 for n in tiers), "complete tiers")
    require(set(p["runs"]) == {"pilot", *PHASES} and
            set(p["runs"].values()) == {f"{i:03d}" for i in range(30, 40)}, "run inventory")
    return p


def subset(n, count):
    order = sorted(range(n//rank.BLOCK), key=lambda k:
                   sha256(f"audit-secondary-023|{k}".encode("ascii")).digest())
    return order[:count//rank.BLOCK]


def pilot_identity():
    p = plan_data()
    return dict(schema="audit-pilot/1", history=history(p), panels=p["selection"]["pilot"],
                python=interpreter(), files=fingerprint(PILOT_INPUTS))


def measured_costs(receipts):
    require(len(receipts) == 2, "pilot count")
    for i, item in enumerate(receipts):
        require(item["number"] == i and set(item["phases"]) == set(PHASES), "pilot coverage")
        for phase, v in item["phases"].items():
            count = ORIGINAL_PARTS if phase == "original" else 1
            require(v["batches"] == count and 0 <= v["ceiling_count"] <= count and
                    0 < v["longest"] <= 150 and 0 < v["peak_mib"] < 850
                    and v["longest"] <= v["seconds"] <= 150*count and isfinite(v["seconds"])
                    and type(v["bytes"]) is int and v["bytes"] > 0, "invalid cost")
    return {phase: {key: max(v["phases"][phase][key] for v in receipts) for key in ("seconds", "bytes")}
            for phase in PHASES}


def assignment(p, costs, remaining_bytes, remaining_seconds):
    res, opts = p["resources"], p["selection"]
    numerator, divisor = res["time_reserve"]
    scale, base = res["size_buffer"]
    allowance = dict(bytes=min(res["raw_bytes"], remaining_bytes // 4),
                     seconds=min(res["formal_seconds"], remaining_seconds)*(divisor-numerator)//divisor)
    trials = []
    a, b = opts["secondary_fraction_max"]
    for n, m in product(opts["tiers"], opts["secondary_tiers"]):
        if m*b > n*a:
            continue
        blocks = {k: (m if k in SUPPLEMENT else n)//rank.BLOCK for k in PHASES}
        usage = {key: sum(blocks[k]*costs[k][key] for k in PHASES) for key in allowance}
        size = (usage["bytes"]*scale + base-1)//base + res["fixed_bytes"]
        duration = usage["seconds"] + res["fixed_seconds"]
        trials.append(dict(training=n, secondary=m, seconds=duration, bytes=size))
        if size <= allowance["bytes"] and duration <= allowance["seconds"]:
            start = opts["candidate_first"]
            return dict(training=list(range(start, start+n)), secondary_blocks=subset(n, m),
                        allowance=allowance, candidates=trials, counts=blocks,
                        available_seconds=remaining_seconds, available_bytes=remaining_bytes)
    raise ValueError("No complete fixed tier fits the two pilot ceilings.")


def blocks(selection, phase):
    if phase in SUPPLEMENT:
        return selection["secondary_blocks"]
    require(phase in PHASES, "unregistered phase")
    return list(range(len(selection["training"]) // rank.BLOCK))


def trained(selection, number):
    group = selection["training"][number*rank.BLOCK:(number+1)*rank.BLOCK]
    require(len(group) == rank.BLOCK and number >= 0, "unregistered block")
    return group


def registered(*, train=False):
    p = plan_data()
    lock = read(ROOT / LOCK)
    d = lock["design"]
    require(digest(d) == lock["signature"] and d["schema"] == "audit-registration/1",
            "registration digest")
    require(d["files"] == fingerprint(DESIGN_INPUTS), "changed registered inputs")
    require(d["history"] == history(p), "exclusion list")
    if train:
        require(d["python"] == interpreter(), "retraining requires the registered Python build")
    pilot = dict(schema="audit-pilot/1", history=d["history"], panels=p["selection"]["pilot"],
                 python=d["python"], files=fingerprint(PILOT_INPUTS))
    require(digest(pilot) == d["pilot_signature"], "timing input identity")
    costs = measured_costs(d["receipts"])
    s = d["chosen"]
    require(d["costs"] == costs and assignment(p, costs, s["available_bytes"], s["available_seconds"]) == s,
            "resource assignment")
    return p, d, lock["signature"]
