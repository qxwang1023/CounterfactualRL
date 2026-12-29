"""Check the prospective job plan and sizing arithmetically, without a training run."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from hashlib import sha256
from math import isclose, sqrt
from pathlib import Path
from statistics import variance
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from tools import screen_protocol as protocol
from tools.screen_development import check as check_history
from tools.write_reference import require


def planning_totals():
    old = read(ROOT / "config/replication-reference.json")
    require(old["sha256"] == digest(old["body"]), "022 reference checksum")
    counts, eligible = Counter(), 0
    for key, (mm, _, rm, rr) in old["body"]["events"].items():
        board, seed, _ = key.split("/")
        counts[seed] += 0
        denominator = 600**{"short": 16, "medium": 20, "long": 25}[board]
        if 100*abs(mm-rm) < denominator:
            eligible += 1
            counts[seed] += int(20*abs(mm-rr) >= denominator)
    require(len(counts) == 512 and eligible == 4569 and sum(counts.values()) == 38
            and sum(bool(x) for x in counts.values()) == 37, "022 planning cohort")
    return eligible, counts


def verify_jobs(plan, d):
    selected = d["chosen"]
    require(selected["training"] == list(range(8420001, 8424097)), "main roster")
    order = sorted(range(512), key=lambda i: sha256(b"audit-secondary-023|"+str(i).encode()).digest())
    require(selected["secondary_blocks"] == order[:64], "diagnostic roster")
    jobs = {}
    for k in protocol.PHASES:
        numbers = order[:64] if k in ("secondary_visible", "secondary_order", "stress") else range(512)
        tasks = [dict(phase=k, number=i, seeds=list(range(8420001+8*i, 8420009+8*i)), part=j)
                 for i in numbers for j in range(4 if k == "original" else 1)]
        jobs[k] = dict(count=len(tasks), order=digest(tasks),
                       stage="blind" if k in protocol.PRE else "sealed")
    require(jobs == d["jobs"] and set(plan["runs"]) == {"pilot", *jobs}, "collection order")
    require(d["acceptance"]["requires_global_seal_before_first_R"] is True and
            d["acceptance"]["max_absolute_float_error"] == 1e-12 and
            d["acceptance"]["required_pre"] == list(protocol.PRE), "outcome gate")
    return {k: x["count"] for k, x in jobs.items()}


def verify_costs(plan, d):
    r = d["receipts"]
    chosen = d["chosen"]
    wall, space = 1200, 0
    for phase in protocol.PHASES:
        n = 64 if phase in ("secondary_visible", "secondary_order", "stress") else 512
        wall += n*max(x["phases"][phase]["seconds"] for x in r)
        space += n*max(x["phases"][phase]["bytes"] for x in r)
    size = (11*space+9)//10 + 1500000
    prediction = chosen["candidates"][0]
    require(len(chosen["candidates"]) == 1 and prediction["bytes"] == size <= 58_000_000
            and isclose(prediction["seconds"], wall, rel_tol=0, abs_tol=1e-8) and wall <= 24300,
            "largest fixed tier and resource envelope")
    eligible, old = planning_totals()
    totals = d["planning"]
    require(totals["source_first_moment"] == sum(old.values())/512 and
            totals["source_variance"] == variance(old.values()), "planning variability")
    for n in plan["selection"]["tiers"]:
        row = totals["tiers"][str(n)]
        require(row["seeds"] == n and row["blocks"] == n//8 and row["positions"] == 9*n and
                row["expected_targets"] == n*sum(old.values())/512 and
                row["estimated_candidates"] == n*eligible/512 and
                isclose(row["count_sd"], sqrt(n*variance(old.values()))), "planning precision")
    return dict(sizing_seconds=round(wall, 3), sizing_bytes=size)


def verify():
    p, design, signature = protocol.registered()
    starts = [datetime.fromisoformat(design[k]) for k in ("sized_at", "frozen")]
    require(all(x.tzinfo is not None for x in starts) and starts[0] < starts[1], "design chronology")
    require(design["base"] == "5d46bf4effbcd790eca134ab7ea2baf2b2dc4fc0", "previous release")
    costs = verify_costs(p, design)
    units = verify_jobs(p, design)
    dev = check_history()
    require(design["comparison"]["comparison"] == digest(dev["comparison"]) and
            design["comparison"]["cheap"] == p["development"]["cheap_comparators"]
            and design["comparison"]["rule"] == "weighted", "frozen comparisons")
    diagnostics = design["engineering"]
    require([x["positions"] for x in diagnostics["historical_rebuilds"]] == [576, 4608]
            and diagnostics["disjoint_recovery"]["verified_identical"], "pre-study checks")
    for key, value in diagnostics["tests"].items():
        require(key in {"tools/screen_boundary.py", "tools/screen_recovery.py"} and
                sha256((ROOT / key).read_bytes()).hexdigest() == value, "diagnostic code changed")
    return dict(signature=signature, main_seeds=4096, positions=36864, units=units, **costs)


if __name__ == "__main__":
    print(canonical(verify()))
