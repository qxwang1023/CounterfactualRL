"""Check the separate execution ledger for the coupling supplement.

--unit N always recomputes training and all integer scores. By default it
also recomputes each floating evaluation. --reuse opts into the supplement's
deterministic floating cache. Unit numbers here are one-based.
"""
from __future__ import annotations

from argparse import ArgumentParser
from contextlib import nullcontext
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from tools import screen_memo, screen_pairs as pairs
from tools.write_reference import require
from tools.write_runtime import batch, check_stop

PLAN = "config/screen-memo-plan.json"
FILE = "config/screen-memo.json"


def sha(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def settings(*, train=False):
    _, selection, base, signature, jobs = pairs.configuration(train=train)
    plan = read(ROOT / PLAN)
    require(plan["schema"] == "paired-forecast-reuse/1" and signature == plan["registration"] and
            digest(jobs) == plan["job_sha256"] and plan["source_sha256"] == sha("tools/screen_memo.py")
            and len(jobs) == 256 and plan["prefix_units"] == 71, "forecast plan identity")
    return plan, selection, base, signature, jobs


def verify_stats(stats):
    require(type(stats) is dict and set(stats) == {"calls", "reused", "step_calls", "step_reused"}
            and all(type(n) is int for n in stats.values()) and stats["calls"] == 864
            and 0 <= stats["reused"] < 864 and 0 <= stats["step_reused"] < stats["step_calls"],
            "forecast work counts")


def seconds(x):
    return type(x) in (int, float) and isfinite(x) and x > 0


def cold_proof(task, data, confirmation):
    """Rebuild the two-seed checksum, including the cold run's exact trajectory hash."""
    low = 18*task["part"]
    changes = data["blocks"][str(task["number"])]["changed"]
    binding = dict(schema="pair-unit/1", task=task, signature=data["registration"],
                   inputs=data["inputs"])
    aligned = dict(cold=confirmation["cold"], worst=confirmation["worst"],
                   changed=[row for row in changes if low <= row[0] < low+18])
    return digest([binding, aligned])


def attempts(log, split, times):
    """Account for failed work separately. Retained times count only once."""
    prior = 0
    interrupted = []
    total = 0
    for j, event in enumerate(log):
        require(set(event) == {"prefix", "end", "seconds", "timeout", "reuse"} and
                type(event["prefix"]) is int and type(event["end"]) is int and
                prior == event["prefix"] <= event["end"] <= len(times) and
                seconds(event["seconds"]) and event["reuse"] is (prior >= split) and
                event["seconds"] >= sum(times[prior:event["end"]]), "interrupted pair accounting")
        prior = event["end"]
        if j < len(log)-1:
            require(type(event["timeout"]) is int and event["timeout"] == prior+1 and
                    prior < len(times), "timeout boundary")
            interrupted.append(event["timeout"])
        else:
            require(event["timeout"] is None, "last attempt incomplete")
        total += event["seconds"]
    require(prior == len(times), "missing pair receipts")
    return interrupted, total


def verify():
    check_stop()
    plan, _, _, signature, jobs = settings()
    result = pairs.evidence.packet(ROOT / pairs.RESULT)
    data = result["body"]
    doc = pairs.evidence.packet(ROOT / FILE)["body"]
    require(set(doc) == {"schema", "pairs", "plan", "retained", "attempts", "confirmation"}
            and doc["schema"] == "paired-forecast-receipts/1" and doc["pairs"] == result["sha256"]
            and data["registration"] == signature and doc["plan"] == sha(PLAN)
            and len(doc["retained"]) == len(jobs), "forecast ledger")
    cutoff = plan["prefix_units"]
    chain = "0"*64
    times, peaks, calls, hits = [], [], 0, 0
    for j, (task, item) in enumerate(zip(jobs, doc["retained"], strict=True), 1):
        proof = data["blocks"][str(task["number"])]["proofs"][task["part"]]
        require(set(item) == {"science", "seconds", "peak_mib", "reuse"} and item["science"] == proof
                and seconds(item["seconds"]) and item["seconds"] < 150
                and seconds(item["peak_mib"]) and item["peak_mib"] < 850, "pair receipt mismatch")
        times.append(item["seconds"])
        peaks.append(item["peak_mib"])
        if j <= cutoff:
            require(item["reuse"] is None, "cache in the cold prefix")
            chain = digest([chain, f"040 {j}/256", proof])
        else:
            stats = item["reuse"]
            verify_stats(stats)
            calls += stats["calls"]
            hits += stats["reused"]
    costs = data["costs"]
    require(chain == plan["prefix_chain"] and len(times) == costs["batches"] and
            isclose(sum(times), costs["seconds"], rel_tol=1e-14) and max(times) == costs["longest"]
            and max(peaks) == costs["peak_mib"], "pair cost totals")
    stopped, elapsed = attempts(doc["attempts"], cutoff, times)
    require(stopped[:3] == plan["timeouts_before_reuse"],
            "different recorded interruptions")
    test = plan["precheck"]
    confirm = doc["confirmation"]
    require(doc["retained"][test["unit"]-1]["science"] == test["proof"] and
            set(confirm) == {"unit", "science", "cold", "worst", "seed_seconds"} and
            confirm["unit"] == cutoff+1 and confirm["science"] == doc["retained"][cutoff]["science"]
            and pairs.valid_hash(confirm["cold"]) and 0 <= confirm["worst"] <= 1e-12
            and cold_proof(jobs[cutoff], data, confirm) == confirm["science"]
            and len(confirm["seed_seconds"]) == 2
            and all(seconds(t) and t < 150 for t in confirm["seed_seconds"]), "missing cold comparison")
    return dict(uncached=cutoff, cached=len(times)-cutoff, calls=calls, reused=hits, timeouts=stopped,
                collection_seconds=elapsed, retained_seconds=sum(times), cold_check=confirm["unit"])


def replay(unit, *, reuse=False):
    """Leave the outcome file unopened until both seeds have completed."""
    plan, selected, base, signature, jobs = settings(train=True)
    require(type(unit) is int and 1 <= unit <= len(jobs), "invalid pair unit")
    task = jobs[unit-1]
    n, origin = task["number"], 18*task["part"]
    rows, times = [], []
    with (screen_memo.reuse() if reuse else nullcontext()) as cache:
        for seed in task["seeds"]:
            with batch() as guard:
                rows.extend(pairs.engine.regenerate([seed], guard))
                times.append(guard.elapsed())
        stats = cache.reset() if reuse else None
    with batch():
        blocks, seal = pairs.archive.published(selected, base)
        truth = pairs.evidence.packet(ROOT / pairs.evidence.OUTCOMES)
        result = pairs.evidence.packet(ROOT / pairs.RESULT)["body"]
        inputs = dict(base=base, seal=seal, outcomes=truth["sha256"])
        require(result["inputs"] == inputs and result["registration"] == signature, "pair inputs")
        binding = dict(schema="pair-unit/1", task=task, signature=signature, inputs=inputs)
        value = pairs.aligned(rows, range(origin, origin+18), blocks[n], truth["body"]["blocks"][n])
        science = digest([binding, value])
        require(science == result["blocks"][str(n)]["proofs"][task["part"]], "different cold trajectories")
        if unit == plan["precheck"]["unit"]:
            require(value["cold"] == plan["precheck"]["cold"], "different reuse trial")
        if reuse:
            verify_stats(stats)
        return dict(unit=unit, science=science, cold=value["cold"], worst=value["worst"],
                    seed_seconds=times, reuse=stats)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--unit", type=int)
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    if args.reuse and args.unit is None:
        parser.error("select a unit before opting into reuse")
    print(canonical(verify() if args.unit is None else replay(args.unit, reuse=args.reuse)))
