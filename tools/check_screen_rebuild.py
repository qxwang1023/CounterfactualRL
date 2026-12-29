"""Compare a new full set of 023 receipts to the published study, allowing new run times.

Use screen_evidence.py --verify to authenticate the original measurement files.
This check reads a completed serial retraining and never writes into config/.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest
from tools import screen_evidence as evidence
from tools.screen_protocol import PHASES
from tools.screen_study import open_study
from tools.write_reference import require
from tools.write_runtime import batch, check_stop


def compare(retrained, published):
    outcomes, costs = retrained
    original, measurements = published
    for data, clock in (retrained, published):
        for packet in (data, clock):
            require(packet["sha256"] == digest(packet["body"]), "bad rebuild packet")
        require(data["body"]["schema"] == evidence.OUTCOME_FORMAT, "wrong outcome format")
        receipt = clock["body"]
        require(receipt["schema"] == evidence.COST_FORMAT and receipt["outcomes"] == data["sha256"],
                "measurements for a different reconstruction")
        require(set(receipt["phases"]) == set(PHASES), "incomplete phase index")

    # Includes the full position panel, all per-block post-seal digests, resets,
    # overflow, intervention bills and maximum disagreement with float scoring.
    require(outcomes["sha256"] == original["sha256"], "outcomes or work counts changed")
    observed, expected = costs["body"], measurements["body"]
    batches = 0
    for phase in PHASES:
        new, old = observed["phases"][phase], expected["phases"][phase]
        require(new["scientific_index"] == old["scientific_index"], f"{phase} outputs changed")
        require(type(new["timed_batches"]) is int and new["timed_batches"] > 0 and
                new["timed_batches"] == old["timed_batches"], f"{phase} batch count changed")
        batches += new["timed_batches"]
    require(batches == observed["batches"] == expected["batches"], "wrong total batch count")
    return dict(outcomes=outcomes["sha256"], phases=len(PHASES), batches=batches,
                positions=outcomes["body"]["checks"]["counts"]["positions"],
                original_cost_ledger_identical=costs["sha256"] == measurements["sha256"],
                here_measured_seconds=observed["measured_seconds"],
                here_peak_mib=observed["peak_mib"])


def verify(progress=None):
    check_stop()
    study = open_study()
    study.connect()
    rebuilt = evidence.build(study, progress=progress)
    with batch():
        expected = tuple(evidence.packet(ROOT / name) for name in (evidence.OUTCOMES, evidence.COSTS))
        return compare(rebuilt, expected)


if __name__ == "__main__":
    def report(number, _signature, _elapsed, _peak):
        if (number + 1) % 32 == 0:
            print(f"Read {number + 1} complete blocks", flush=True)
    print(canonical(verify(progress=report)))
