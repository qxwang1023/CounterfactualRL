"""Authenticate original-learner restart boundaries against the published block proofs."""
from __future__ import annotations

import argparse
from datetime import datetime
from math import fsum, isfinite
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest
from tools import screen_batch, screen_evidence, screen_original
from tools.screen_protocol import SEAL, registered, trained
from tools.write_reference import require
from tools.write_runtime import batch

FILE = "config/screen-continuity.json"


def check_attempts(attempts, ordered):
    """Each resumed pass reads the same prefix before computing the next missing pair."""
    checkpoints = ["0"*64]
    for key in ordered:
        checkpoints.append(digest([checkpoints[-1], key]))
    last_count = 0
    end = None
    interrupted = set()
    require(bool(attempts), "missing pass")
    for i, row in enumerate(attempts):
        count = row["finished"]
        require(type(count) is int and last_count <= count <= len(ordered)
                and type(row["new"]) is int and row["new"] == count-last_count,
                "duplicate or missing successful unit")
        require(row["prefix"] == checkpoints[count], "different receipt prefix")
        start = datetime.fromisoformat(row["start"])
        finish = datetime.fromisoformat(row["end"])
        seconds = row["seconds"]
        require(start.utcoffset() is not None and finish.utcoffset() is not None and
                (end is None or end <= start) and finish >= start and isfinite(seconds) and seconds > 0
                and abs((finish-start).total_seconds()-seconds) < 2, "inconsistent attempt clock")
        if i+1 == len(attempts):
            require(row["status"] == "complete" and count == len(ordered), "missing final pass")
        else:
            require(row["status"] == "time limit" and count < len(ordered), "undeclared interruption")
            interrupted.add(count//4)
        end = finish
        last_count = count
    return interrupted


def replay(number, seeds, stored):
    """One fresh call on the full eight seeds, with no access to saved training directories."""
    with batch() as guard:
        result, clock = screen_original.rebuild(seeds, guard)
        for part in range(4):
            group = screen_batch.view(result, part)
            rebuilt = dict(rebuilt=digest(group), max_error=max(r["max_error"] for r in group["rows"]),
                           positions=len(group["rows"]), maps=len(group["anchors"]))
            require(digest(rebuilt) == digest(stored[part]), "continuous reconstruction mismatch")
        return dict(block=number, positions=len(result["rows"]), seconds=clock["original"])


def verify(*, cold=False):
    with batch():
        plan, registration, signature = registered(train=cold)
        queue = screen_evidence.packet(ROOT/SEAL)
        truth = screen_evidence.packet(ROOT/screen_evidence.OUTCOMES)
        costs = screen_evidence.packet(ROOT/screen_evidence.COSTS)
        proof = screen_evidence.packet(ROOT/FILE)["body"]
        require(proof["schema"] == "original-restarts/1" and proof["registration"] ==
                truth["body"]["registration"] == queue["body"]["registration"] == signature and
                proof["seal"] == truth["body"]["seal"] == queue["sha256"] and
                proof["outcomes"] == costs["body"]["outcomes"] == truth["sha256"] and
                proof["costs"] == costs["sha256"] and proof["limit"] == plan["resources"]["batch_seconds"],
                "different study for recovery")
        blocks = truth["body"]["blocks"]
        series = [b["science"]["original"] for b in blocks]
        ordered = [v for group in series for v in group]
        ledger = costs["body"]["phases"]["original"]
        sequence = [[n, part, item] for n, group in enumerate(series) for part, item in enumerate(group)]
        require(len(series) == 512 and all(len(g) == 4 for g in series)
                and len(ordered) == ledger["timed_batches"] == sum(r["new"] for r in proof["attempts"])
                and digest(sequence) == ledger["scientific_index"] and digest(ordered) == proof["ordered"],
                "recovery coverage")
        interrupted = check_attempts(proof["attempts"], ordered)
        require(set(map(str, interrupted)) == set(proof["continuous"]), "missing interrupted block")
        total = fsum(r["seconds"] for r in proof["attempts"])
        require(total >= ledger["measured_seconds"], "understated run time")
        pending = []
        for n in sorted(interrupted):
            seeds = trained(registration["chosen"], n)
            saved = proof["continuous"][str(n)]
            require(len(saved["parts"]) == 4 and 0 < saved["seconds"] < proof["limit"],
                    "incomplete continuous block")
            parents = dict(visible=queue["body"]["blocks"][n]["receipts"]["visible"],
                           census=blocks[n]["science"]["census"][0])
            for j, summary in enumerate(saved["parts"]):
                job = screen_batch.job("original", n, seeds, j)
                binding = screen_batch.bindings(job, signature, parents, queue["sha256"])
                require(summary["positions"] == 18 and summary["maps"] == 6 and
                        0 <= summary["max_error"] <= 1e-12 and digest([binding, summary]) == series[n][j],
                        "continuous block and retained part disagree")
            pending.append((n, seeds, saved["parts"]))
    return dict(passes=len(proof["attempts"]), parts=len(ordered), blocks=sorted(interrupted),
                attempted_seconds=total, retained_seconds=ledger["measured_seconds"],
                replayed=[replay(*group) for group in pending] if cold else [])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--replay", action="store_true", help="also retrain each interrupted block in one call")
    print(canonical(verify(cold=cli.parse_args().replay)))
