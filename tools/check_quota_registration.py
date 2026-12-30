"""Independent, read-only audit of the 024 sample. Python standard library only."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import variance

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("visible", "prefix", "assign", "rank", "audit", "census", "flat", "original", "screen", "price")
TAGS = {"blind": 72, "scene": 9, "within": 72, "random": 72}


def expect(ok, where):
    if not ok:
        raise ValueError("registration check: " + where)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, ensure_ascii=False).encode("utf-8")


def sha(value):
    return sha256(encode(value)).hexdigest()


def unique(items):
    result = dict(items)
    expect(len(result) == len(items), "duplicate JSON key")
    return result


def load(name):
    return json.loads((ROOT / "config" / (name+".json")).read_text(encoding="utf-8"),
                      object_pairs_hook=unique)


def version_checks(d):
    meta = d["provenance"]
    expect(d["schema"] == "quota-registration/1" and d["python"] == ["cpython", 3, 14, 6],
           "experiment identity")
    expect(meta["baseline"] == "acd1d2de8f2d5ba8085d2cf54077f1ed64c387d9" and
           meta["pilot"] == "752f9f6a14fdaa2852b7911f5aaaa87ae43e624b" and
           len(bytes.fromhex(meta["source"])) == 20 and
           datetime.fromisoformat(meta["locked_at"]) >= datetime.fromisoformat(meta["measured_at"]),
           "predecessors")
    old, p = load("screen-lock"), d["pilot"]
    expect(sha(old["design"]) == old["signature"] == p["previous"] and
           d["pilot_hash"] == sha(p) and p["python"] == d["python"], "previous commitments")
    expect(len(p["inputs"]) == 72 and len(old["design"]["files"]) == 50 and
           old["design"]["files"].items() <= p["inputs"].items() and
           set(d["inputs"]) == {"docs/quota-protocol.md", "tools/quota_registration.py"} and
           {"config/quota-sizing.json", "config/quota-plan.json", "tools/quota_rank.py",
            "tools/quota_batch.py", "tools/quota_pilot.py", "tools/quota_census.py",
            "config/quota-development.json"} <= set(p["inputs"]), "locked file inventory")
    for name, key in (p["inputs"] | d["inputs"]).items():
        path = ROOT / name
        expect(path.resolve() == path and ROOT in path.parents and path.is_file(), "non-local file")
        expect(sha256(path.read_bytes()).hexdigest() == key, "source " + name)


def seed_check(d):
    old = load("replication-lock")["design"]
    panel = load("replication-plan")
    used = set(old["history"]["training"] + old["selected"]["training"])
    for tag in ("development", "pilot", "recovery"):
        used.update(panel[tag])
    used.update(range(8419901, 8419933))
    used.update(range(8420001, 8424097))
    forbidden = (used | set(range(9066)) | set(range(7309901, 7311025)) |
                 set(range(12001, 12257)) | {11991, 27122026, 29012027})
    controls = list(range(9629901, 9629997))
    new = list(range(9630001, 9646385))
    intended = controls + new + list(range(14001, 15025)) + [60502431]
    info = d["pilot"]["identities"]
    for name, ids, n in (("earlier", used, 4736), ("excluded", forbidden, 14643),
                         ("reserved", intended, 17505)):
        expect(len(ids) == len(set(ids)) == info[name] == n
               and sha(sorted(ids)) == info[name+"_hash"], name + " identities")
    expect(forbidden.isdisjoint(intended), "reserved number reused")
    expect(d["pilot"]["panels"] == [[a, a+7] for a in controls[:32:8]], "timing panels")
    plan, limits = load("quota-plan"), load("quota-sizing")
    expect(limits["timing"] == d["pilot"]["panels"] and limits["recovery"] == [9629933, 9629940]
           and limits["integration"] == [9629941, 9629964] and limits["engineering"] == [9629965, 9629996]
           and limits["first"] == new[0] and limits["largest"] == len(new), "holdouts")
    draw = plan["diagnostics"]["reshuffle"]
    expect(plan["block"]["tags"] == TAGS and plan["block"]["lottery"] == "quota-lottery-024-v1"
           and plan["bootstrap"]["seed"] == 60502431 and plan["bootstrap"]["draws"] == 20000
           and draw["ticket_trials"] == [14001, 14512] and draw["regroup_trials"] == [14513, 15024]
           and draw["ticket_label"] == "quota-ticket-024" and draw["regroup_label"] == "quota-regroup-024",
           "resampling keys")
    # Compute every key again, including unused tiers. No simulation runs here.
    names = set()

    def add(label):
        key = sha256(label.encode("ascii")).digest()
        expect(key not in names, "overlapping random streams")
        names.add(key)

    roles = ["behavior", "alternative", "source", "priority", "continuation"]
    roles += [f"paid-write|{m}|{t}|0|overflow" for m in ("short", "medium", "long")
              for t in (1500, 3000, 4500)]
    for seed in [*used, *controls, *new]:
        for role in roles:
            add(f"{seed}|{role}")
    expect(len(names) == info["named_training"], "named training streams")
    for i in [*range(512), 10000, 10001]:
        for tag in ("blind", "random", "within", "within_possible"):
            add(f"audit-lottery-023-v1|{i}|{tag}")
    expect(len(names) == info["named_training"] + info["previous_lotteries"], "old lotteries")
    count = len(names)
    for i in [*range(2048), *range(10000, 10032)]:
        for tag in TAGS:
            add(f"quota-lottery-024-v1|{i}|{tag}")
    for j in range(14001, 15025):
        label = "ticket" if j < 14513 else "regroup"
        add(f"quota-{label}-024|{j}")
    expect(len(names)-count == info["lotteries"] and
           all(s.to_bytes(32, "big") not in names for s in [*forbidden, *intended]), "lottery keys")


def permutations(n, label):
    """Explicit rejection and backward swaps. No call to random.shuffle."""
    rng = Random(int(sha256(f"quota-lottery-024-v1|{n}|{label}".encode("ascii")).hexdigest(), 16))
    seq = list(range(TAGS[label]))
    for end in range(len(seq), 1, -1):
        pos = rng.getrandbits(end.bit_length())
        while pos >= end:
            pos = rng.getrandbits(end.bit_length())
        seq[pos], seq[end-1] = seq[end-1], seq[pos]
    return seq


def ticket_check(d):
    for tag in TAGS:
        rows = [permutations(i, tag) for i in range(d["chosen"]["blocks"])]
        if tag == "blind":
            expect(encode(rows) == encode(d["tickets"]["blind"]), "row anonymity")
        expect(sha(rows) == d["tickets"]["by_tag"][tag], tag + " commitment")


def tier_check(d):
    receipts = d["receipts"]
    expect(len(receipts) == 4 and encode([r["index"] for r in receipts]) == encode(list(range(4)))
           and all(set(r) == {"index", "phases"} and set(r["phases"]) == set(STAGES)
                   for r in receipts), "pilot blocks")
    rates = {}
    for name in STAGES:
        rows = [r["phases"][name] for r in receipts]
        units = 8 if name == "original" else 1
        for v in rows:
            expect(set(v) == {"units", "bytes", "seconds", "longest", "peak_mib", "meters"}
                   and type(v["units"]) is int and v["units"] == units
                   and all(type(v[k]) in (float, int) for k in ("seconds", "peak_mib", "longest"))
                   and 0 < v["peak_mib"] < 850 and 0 < v["longest"] <= 150
                   and v["longest"] <= v["seconds"] <= units*150 and type(v["bytes"]) is int
                   and v["bytes"] > 0 and len(bytes.fromhex(v["meters"])) == 32, "meter " + name)
        rates[name] = {k: max(v[k] for v in rows) for k in ("bytes", "seconds")}
    expect(encode(rates) == encode(d["costs"]), "per-phase maximum")
    picked = d["chosen"]
    available = 250_000_000 - d["provenance"]["used_at_sizing_bytes"]
    expect(picked["available_bytes"] == available and picked["available_seconds"] == 32400
           and picked["seconds_limit"] == 25920, "available resources")
    # Enumerate from smallest upward, using decimal elapsed times and integer bytes.
    feasible, candidates = [], {}
    for b in range(64, 2049, 64):
        counts = {name: b for name in STAGES[:7]}
        counts.update(original=min(64, b//16), screen=min(128, b//8), price=min(128, b//8))
        time = Decimal(900)
        payload = 0
        for name, weight in counts.items():
            time += Decimal(str(rates[name]["seconds"]))*weight
            payload += rates[name]["bytes"]*weight
        raw = 1_500_000 - (-payload*115//100)
        reserve = 162_500_000 + 23500*b
        allowed = min(58_000_000, available-reserve)
        candidates[b] = (time, raw, reserve, allowed, counts)
        if time <= 25920 and raw <= allowed:
            feasible.append(b)
    expect(feasible and max(feasible) == picked["blocks"] == 1280, "largest feasible tier")
    b = max(feasible)
    expect(picked["counts"] == candidates[b][4] and picked["raw_limit"] == candidates[b][3],
           "planned operations")
    rows = picked["tiers_checked"]
    expect([r["size"] for r in rows] == list(range(16384, b*8-1, -512)), "search order")
    for trial in rows:
        duration, raw, reserve, allowance, _ = candidates[trial["size"]//8]
        expect(abs(Decimal(str(trial["seconds"]))-duration) <= Decimal("0.000000501")
               and (trial["raw_bytes"], trial["reserve"], trial["available_raw"]) ==
               (raw, reserve, allowance), "tier replay")
    seeds = list(range(9630001, 9630001+8*b))
    ordering = sorted(range(b), key=lambda n: sha256(f"quota-cost-024|{n}".encode()).hexdigest())
    expect(encode(seeds) == encode(picked["training"]) and sha(seeds) == d["training_hash"]
           and encode(ordering[:128]) == encode(picked["timed"])
           and encode(ordering[:64]) == encode(picked["original"]),
           "roster or diagnostic selection")
    historical = load("quota-development")["body"]["planning"]["options"]["alternative"]
    diff = [Fraction(x) for x, n in historical["counts"] for _ in range(n)]
    sigma2 = variance(diff)
    se = (Decimal(sigma2.numerator)/sigma2.denominator/b).sqrt()*100/3
    predicted = dict(historical_blocks=len(diff), mean_seats="3", residual_variance=str(sigma2),
                     projected_seats=3*b, projected_targets=406*b/512, se_per_100=round(float(se), 6),
                     detectable_per_100=round(float(se*Decimal("2.802")), 6))
    expect(encode(predicted) == encode(d["planning"]), "historical sensitivity")


def check(lock):
    d = lock["design"]
    expect(set(lock) == {"design", "signature"} and lock["signature"] == sha(d), "lock signature")
    version_checks(d)
    seed_check(d)
    tier_check(d)
    ticket_check(d)
    return lock["signature"]


if __name__ == "__main__":
    record = load("quota-lock")
    expect((ROOT/"config"/"quota-lock.json").read_bytes() == encode(record) + b"\n", "canonical bytes")
    print("024 cohort, resources, all permutations and stream identities OK", check(record))
