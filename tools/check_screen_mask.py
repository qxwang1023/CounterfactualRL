"""After the study, test whether private online results could change a sealed decision.

This harness handles outcomes. The isolated worker only receives the 4-column
projection, which must match the packet fixed before any online work.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest
from tools import screen_batch as units
from tools import screen_capture as capture
from tools import screen_evidence as evidence
from tools import screen_seal as archive
from tools.screen_boundary import challenge
from tools.screen_online import census
from tools.screen_protocol import trained
from tools.screen_study import open_study
from tools.write_reference import require
from tools.write_runtime import batch


def separate(seeds, factual, truth):
    """Place genuine hidden data beside a synthetic lag-zero metadata field."""
    left, right = [], []
    for i, (m, online) in enumerate(zip(factual["rows"], truth["rows"], strict=True)):
        mm, mr, rm, rr = online["values"]
        require([mm, rm] == m["points"][0], "masking changed the intervention")
        left.append(dict(points=m["points"], choices=m["choices"]))
        right.append(dict(seed=seeds[i//9], MR=mr, RR=rr, D=mm-rr, first_action=online["first"],
                          initial=dict(h=0, first_action=online["first"]),
                          extra=online["extra"], resets=online["resets"], final=online["q"],
                          proof=online["proof"], factual_receipt=m["proof"]))
    return left, right


def one(study, number, outcome, guard, *, local):
    entry = study.entries[number]
    expected, _ = archive.recover(number, entry)
    seeds = trained(study.selection, number)
    if local:
        cache = {}
        factual = study.visit("visible", number, 0, guard, cache, verify=True)[0]
        truth = study.visit("census", number, 0, guard, cache, verify=True)[0]
    else:
        factual, _ = capture.capture(seeds, guard)
        truth, _ = census(seeds, guard)
    visible = units.bindings(study.key("visible", number), study.signature, {}, None)
    mb = digest([visible, factual])
    require(mb == entry["receipts"]["visible"], "unexpected factual capture")
    parents = dict(visible=mb, audit=outcome["science"]["audit"][0])
    grid = units.bindings(study.key("census", number), study.signature, parents, study.seal)
    require(outcome["science"]["census"] == [digest([grid, truth])], "unexpected four-cell outcomes")
    left, right = separate(seeds, factual, truth)
    # Omit the private dictionary, rotate it across slots, then forbid all
    # non-visible access. Each version goes through a fresh worker process.
    result = challenge(number, left, right, guard)
    require(result["packet"] == expected["packet"] and result["decision"] == digest(expected["decision"]),
            "hidden outcomes changed the original queue")
    return result


def verify(*, number=None, local=False, progress=None):
    with batch():
        study = open_study(train=not local)
        outcomes = evidence.packet(ROOT/evidence.OUTCOMES)["body"]
        require(outcomes["registration"] == study.signature, "outcome registration")
        study.connect()
        require(outcomes["seal"] == study.seal and len(study.entries) == len(outcomes["blocks"]) == 512,
                "outcome coverage")
    require(number is None or type(number) is int and number in range(512), "invalid block")
    numbers = range(512) if number is None else [number]
    tests = []
    for n in numbers:
        with batch() as guard:
            result = one(study, n, outcomes["blocks"][n], guard, local=local)
            tests.append(result)
        if progress:
            progress(n, digest(result), guard.elapsed(), guard.peak)
    splits = sum(t["initial_with_first_action"] for t in tests)
    if number is None:
        require(splits == outcomes["checks"]["counts"]["native_first_actions"], "future-field total")
    return dict(seal=study.seal, blocks=len(tests), positions=72*len(tests), workers=3*len(tests),
                injected_nonempty_first_actions=splits, sha256=digest(tests))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--block", type=int, help="zero-based block")
    group.add_argument("--all", action="store_true", help="check all 512 blocks")
    parser.add_argument("--local", action="store_true", help="use retained M and census receipts")
    options = parser.parse_args()
    print(canonical(verify(number=options.block, local=options.local)))
