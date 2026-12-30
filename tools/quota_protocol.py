"""Prospective eligibility, identity separation, cost ceilings and 024 sample lock."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from math import isfinite

from lab.storage import canonical, digest, read
from lab.world import ROOT, VERSION
from tools import quota_rank as rank
from tools.quota_batch import PHASES, parts
from tools.quota_blind import STREAM, TICKETS
from tools.screen_capture import valid_hash
from tools.screen_protocol import interpreter, registered as previous
from tools.write_reference import key_for, require

PLAN = "config/quota-plan.json"
SIZING = "config/quota-sizing.json"
LOCK = "config/quota-lock.json"
DEVELOPMENT = "config/quota-development.json"
HISTORY = "config/quota-development-plan.json"
PILOT_INPUTS = (
    PLAN, SIZING, DEVELOPMENT, HISTORY, "config/screen-lock.json", "config/screen-queues.json",
    "config/screen-outcomes.json", "config/write-display.json", "config/replication-reference.json",
    "docs/quota-development.md", "tools/screen_prefix.py", "tools/screen_menus.py",
    "tools/quota_development.py", "tools/check_quota_development.py", "tools/quota_rank.py",
    "tools/quota_blind.py", "tools/quota_online.py", "tools/quota_census.py", "tools/quota_cost.py",
    "tools/quota_protocol.py", "tools/quota_batch.py", "tools/quota_pilot.py",
)
MAIN = PHASES[:7]
POST = ("census", "flat", "original", "screen", "price")
REGISTRATION_INPUTS = ("docs/quota-protocol.md", "tools/quota_registration.py")


def expand(span):
    a, b = span
    require(type(a) is int and type(b) is int and 0 <= a <= b < 2**32, "ID range")
    return list(range(a, b+1))


def inputs():
    p, s = read(ROOT / PLAN), read(ROOT / SIZING)
    inherited, dev = read(ROOT / "config/write-plan.json"), read(ROOT / HISTORY)
    require(p["schema"] == "low-budget-quota/1" and s["schema"] == "quota-sizing/1", "protocol")
    v = p["mechanics"]
    require(v["environment"] == VERSION == "keys/1" and
            all(v[k] == inherited[k] for k in ("method", "capacity", "anchor_steps", "learning", "maps"))
            and v["steps"] == inherited["interventions"] == [1500, 3000, 4500]
            and v["evaluation_epsilon"] == inherited["epsilon"] == .02
            and v["horizon"] == inherited["primary"] == 128, "changed C1")
    require(v["pool"] == dict(quantity="abs(MM-RM)", operator="<", fraction=[1, 100])
            and v["target"] == dict(quantity="abs(MM-RR)", operator=">=", fraction=[1, 20]),
            "integer thresholds")
    block = p["block"]
    require(block["lottery"] == STREAM and tuple(block["percent"]) == rank.RATES
            and block["seeds"] == 8 and block["positions_per_seed"] == 9 and
            block["tags"] == {k: 9 if k == "scene" else 72 for k in TICKETS}
            and block["primary_percent"] == p["primary"]["percent"] == 5
            and not block["transfer"] and not block["replacement"], "block invariants")
    require(tuple(p["rules"]) == rank.RULES and set(p["design"]) == set(rank.RULES)
            and p["primary"]["rule"] == rank.PRIMARY and p["primary"]["control"] == rank.CONTROL
            and p["measurement"]["full"] == list(MAIN)
            and p["bootstrap"]["draws"] == 20_000, "estimand")
    require(list(p["runs"]) == ["pilot", *PHASES]
            and list(p["runs"].values()) == [f"{i:03d}" for i in range(43, 54)], "run folders")
    model = read(ROOT / DEVELOPMENT)
    require(model["sha256"] == digest(model["body"]) and model["body"]["use_slope"], "fit identity")
    m = model["body"]["model"]
    require(m["base"] == list(map(str, rank.BASE)) and m["slope"] == str(rank.SLOPE)
            and m["refreshed"] == list(map(str, rank.UPDATED)), "changed seat coefficients")
    reserve = dev["excluded_from_fit"]
    require(s["first"] == dev["candidate_first"] and s["largest"] == dev["maximum_reserved_count"]
            and all(s[k] == reserve[k] for k in ("recovery", "integration", "engineering"))
            and p["bootstrap"]["seed"] == reserve["bootstrap"]
            and s["smallest"] == s["step"] == 512 and s["largest"] % 512 == 0, "reserve ranges")
    require(len(s["timing"]) == 4 and all(len(expand(span)) == 8 for span in s["timing"])
            and sum(map(expand, s["timing"]), []) == expand(reserve["timing"]), "isolated timing")
    draw = p["diagnostics"]["reshuffle"]
    require(expand(draw["ticket_trials"])+expand(draw["regroup_trials"]) ==
            expand(reserve["additional_future_ids"]), "redraw reserve")
    require(s["limits"] == dict(cpu_tasks=1, numerical_threads=1, worker_mib=850,
                                process_tree_mib=900, batch_seconds=150, paid_compute=0), "resource limits")
    return p, s


def old_ids():
    """Use actual 023 training, including the large tier and nested panels."""
    old = read(ROOT / "config/replication-plan.json")
    prior = read(ROOT / "config/replication-lock.json")["design"]
    history = set(prior["history"]["training"] + prior["selected"]["training"]
                  + old["pilot"] + old["development"] + old["recovery"])
    spec, design, _ = previous()
    select = spec["selection"]
    require(len(history) == design["history"]["prior_count"]
            and digest(sorted(history)) == design["history"]["prior_ids"], "previous training set")
    for segment in (*select["pilot"], select["recovery"], select["development"]):
        history.update(expand(segment))
    actual = design["chosen"]["training"]
    require(actual == list(range(8420001, 8424097)), "actual 023 training inventory")
    history.update(actual)
    # Include unused older candidate tiers, reruns, reserved independent futures,
    # historical pilot numbers, and the previous resampling keys.
    forbidden = history | set(range(7309901, 7311025)) | set(range(9066))
    forbidden.update(range(12001, 12257))
    forbidden.update((11991, spec["bootstrap"]["seed"], old["bootstrap"]["seed"]))
    return history, forbidden


def key(label):
    return int.from_bytes(sha256(label.encode("ascii")).digest(), "big")


def check_ids(p, s):
    legacy, forbidden = old_ids()
    reservation = read(ROOT / HISTORY)["excluded_from_fit"]
    new = list(range(s["first"], s["first"]+s["largest"]))
    for role in ("timing", "integration", "engineering", "recovery"):
        new.extend(expand(reservation[role]))
    future = expand(reservation["additional_future_ids"])
    reserved = new + future + [p["bootstrap"]["seed"]]
    require(len(set(reserved)) == len(reserved) and not forbidden.intersection(reserved),
            "historical, timing, training or resampling overlap")
    purposes = ["behavior", "alternative", "source", "priority", "continuation"]
    purposes.extend(f"paid-write|{m}|{t}|0|overflow"
                    for m, t in product(p["mechanics"]["maps"], p["mechanics"]["steps"]))
    names = {key_for(seed, tag) for seed in sorted(legacy.union(new)) for tag in purposes}
    require(len(names) == (len(legacy)+len(new))*len(purposes), "repeated named training stream")
    named = len(names)
    old = read(ROOT / "config/screen-plan.json")["block"]
    for n in [*range(512), 10000, 10001]:
        for tag in old["tags"]:
            names.add(key(f"{old['lottery']}|{n}|{tag}"))
    before = len(names)
    offset = s["timing_lottery_offset"]
    require(offset > s["largest"]//8, "overlapping pilot lottery")
    numbers = [*range(s["largest"]//8), *range(offset, offset+32)]
    for n, tag in product(numbers, TICKETS):
        names.add(key(f"{STREAM}|{n}|{tag}"))
    redraw = p["diagnostics"]["reshuffle"]
    for kind in ("ticket", "regroup"):
        for j in expand(redraw[kind+"_trials"]):
            names.add(key(f"{redraw[kind+'_label']}|{j}"))
    require(len(names)-before == len(numbers)*len(TICKETS)+len(future)
            and names.isdisjoint(reserved) and names.isdisjoint(forbidden), "reused lottery stream")
    return dict(earlier=len(legacy), earlier_hash=digest(sorted(legacy)), excluded=len(forbidden),
                excluded_hash=digest(sorted(forbidden)), reserved=len(reserved),
                reserved_hash=digest(sorted(reserved)), named_training=named,
                lotteries=len(names)-before, previous_lotteries=before-named)


def source_hashes(names):
    return {path: sha256((ROOT / path).read_bytes()).hexdigest() for path in sorted(names)}


def pilot_identity(*, train=False):
    p, s = inputs()
    _, base, signature = previous(train=train)
    files = dict(base["files"])
    files.update(source_hashes(PILOT_INPUTS))
    return dict(schema="quota-pilot/1", previous=signature, inputs=files, panels=s["timing"],
                python=base["python"], identities=check_ids(p, s))


def measured(receipts):
    """The tier chooser is not given any hit count or individual outcome."""
    require(type(receipts) is list and len(receipts) == 4, "pilot coverage")
    for i, record in enumerate(receipts):
        require(set(record) == {"index", "phases"} and record["index"] == i
                and set(record["phases"]) == set(PHASES), "timing block")
        for phase, data in record["phases"].items():
            expected = len(parts(phase))
            require(set(data) == {"units", "seconds", "longest", "bytes", "peak_mib", "meters"}
                    and data["units"] == expected and valid_hash(data["meters"])
                    and type(data["bytes"]) is int and data["bytes"] > 0
                    and all(type(data[k]) in (float, int) and isfinite(data[k])
                            for k in ("longest", "seconds", "peak_mib"))
                    and 0 < data["peak_mib"] < 850 and 0 < data["longest"] <= 150
                    and data["longest"] <= data["seconds"] <= expected*150, "invalid pilot meter")
    return {tag: {k: max(v["phases"][tag][k] for v in receipts) for k in ("seconds", "bytes")}
            for tag in PHASES}


def tiers(s):
    return range(s["largest"], s["smallest"]-1, -s["step"])


def diagnostics(count):
    require(type(count) is int and count > 0 and count % 64 == 0, "invalid block tier")
    ordered = sorted(range(count), key=lambda n: sha256(f"quota-cost-024|{n}".encode("ascii")).digest())
    return ordered[:min(128, count//8)], ordered[:min(64, count//16)]


def allocation(s, costs, free_bytes, seconds):
    """Ascending seed list, first complete affordable tier. No post-lock resizing."""
    require(set(costs) == set(PHASES) and type(free_bytes) is int and type(seconds) is int
            and 0 < free_bytes <= s["disk"]["project_increment_bytes"] and seconds > 0, "allowances")
    clock, disk = s["clock"], s["disk"]
    numerator, divisor = clock["fraction"]
    limit = min(seconds, clock["formal_seconds"]) * numerator//divisor
    mult, base = disk["raw_mult"]
    tested = []
    for size in tiers(s):
        blocks = size//8
        timed, original = diagnostics(blocks)
        counts = dict.fromkeys(MAIN, blocks)
        counts.update(original=len(original), screen=len(timed), price=len(timed))
        elapsed = sum(costs[k]["seconds"]*counts[k] for k in PHASES) + clock["fixed_seconds"]
        raw = sum(costs[k]["bytes"]*counts[k] for k in PHASES)
        reserve = disk["fixed_reserve_bytes"] + blocks*disk["per_block_reserve_bytes"]
        estimate = (raw*mult+base-1)//base + disk["raw_fixed_bytes"]
        allowed = min(free_bytes-reserve, disk["raw_cap_bytes"])
        tested.append(dict(size=size, seconds=round(elapsed, 6), raw_bytes=estimate,
                           reserve=reserve, available_raw=allowed))
        if elapsed <= limit and estimate <= allowed:
            seeds = list(range(s["first"], s["first"]+size))
            return dict(training=seeds, timed=timed, original=original, blocks=blocks,
                        counts=counts, tiers_checked=tested, raw_limit=allowed,
                        seconds_limit=limit, available_bytes=free_bytes, available_seconds=seconds)
    raise ValueError("no complete registered tier fits both limits")


def registered(*, train=False):
    p, s = inputs()
    lock = read(ROOT / LOCK)
    design = lock["design"]
    require(set(lock) == {"design", "signature"} and digest(design) == lock["signature"]
            and design["schema"] == "quota-registration/1", "024 registration digest")
    identity = pilot_identity(train=train)
    require(design["pilot"] == identity and design["pilot_hash"] == digest(identity),
            "changed pilot implementation or sample IDs")
    require(design["inputs"] == source_hashes(REGISTRATION_INPUTS), "changed registered source")
    require(design["python"] == identity["python"] and (not train or interpreter() == design["python"]),
            "cold collection requires the registered Python build")
    costs = measured(design["receipts"])
    chosen = design["chosen"]
    require(canonical(costs) == canonical(design["costs"]) and canonical(chosen) == canonical(
        allocation(s, costs, chosen["available_bytes"], chosen["available_seconds"])), "selection replay")
    return p, design, lock["signature"]
