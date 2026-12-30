"""Assess 024 information boundaries using the earlier 023 development panel only."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
from unittest.mock import patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab.storage import canonical, digest, read
from lab.world import ROOT
from tools import check_quota_queues as ref
from tools import quota_blind as blind
from tools import quota_rank as rank
from tools import screen_dispatch as earlier
from tools.screen_capture import boards, projected
from tools.screen_rank import DENOMINATORS
from tools.write_reference import Noise, require
from tools.write_runtime import Guard

CONTROLS = ("history_flag", "weighted_flag", "weighted", "random")
HIDDEN = ("MR", "RR", "symmetric", "trajectory_R", "first_action", "first_difference",
          "future_draws", "seed", "filename", "exploration", "action_uniforms")


def development():
    data = read(ROOT / "config/screen-queues.json")
    require(digest(data["body"]) == data["sha256"] and len(data["body"]["blocks"]) == 512,
            "missing historical decisions")
    return data["body"]["blocks"]


def original(blocks, guard):
    """Use the actual older lottery on all previous blocks, without any outcomes."""
    coeff = ref.coefficients()
    totals, paid, pool = [], 0, 0
    for n, block in enumerate(blocks):
        guard()
        rows = ref.restore(block["inputs"])
        perm, packet = earlier.prepare(n, rows, 128)
        draw, anonymous = packet["lotteries"], packet["rows"]
        scenes = list(range(9))
        allocation = rank.assign(dict(stage="assign", rows=anonymous, scenes=scenes))
        independent = ref.allocation(ref.codes(anonymous), scenes, coeff)
        require(canonical(independent) == canonical(allocation), "old anonymous capacity or tie order")
        result = rank.rank(dict(stage="rank", rows=anonymous, allocation=allocation,
                               within=draw["within"], random=draw["random"]))
        ordered, _ = ref.decisions(anonymous, independent, draw["within"], draw["random"], coeff)
        require(digest(result) == digest(ordered), "old block independent decisions")
        k = allocation["seats"]["10"]
        paid += k
        pool += len(result["orders"]["history_flag"])
        row = {}
        for key in CONTROLS:
            seq = [perm[j] for j in result["orders"][key][:k]]
            require(block["selected"][key] == seq, "original 023 disagreement: " + key)
            row[key] = seq
        totals.append(row)
    return dict(blocks=len(blocks), eligible=pool, original_seats=paid, methods=list(CONTROLS),
                orders=digest(totals))


def sample_view(rows, variant):
    """Synthetic canaries occupy non-decision fields, never actual future labels."""
    require(variant in ("masked", "marked", "permuted"), "unknown canary")
    observations, marks = [], []
    for i, row in enumerate(rows):
        den = DENOMINATORS[row["map"]]
        gap = row["gap"]
        # Many different pairs can have this gap. Shift both levels together.
        slot = 0 if variant == "masked" else i+1 if variant == "marked" else (i+19) % 72+1
        base = (den-abs(gap))*slot//72
        mm, rm = base+max(0, gap), base+max(0, -gap)
        canaries = {key: None if not slot else f"canary-{key}-{slot}" for key in HIDDEN}
        mark = digest(canaries)
        observations.append(dict(points=[[mm, rm]], choices=deepcopy(row["choices"]),
                                 resets=slot, proof=mark))
        marks.append(mark)
    return dict(rows=observations, anchors=marks[:24], horizons=[128])


def masking(block, guard, *, worker=True):
    """Change identifiers, private-field canaries, hashes, resets and absolute levels."""
    rows = ref.restore(block["inputs"])
    reference, variants = [], []
    n = 10031
    for label in ("masked", "marked", "permuted"):
        guard()
        view = sample_view(rows, label)
        variants.append(digest(view))
        if worker:
            first, _ = blind.issue(n, view, guard)
            second, _ = blind.issue(n, view, guard, assignment=first)
        else:
            visible = projected(view, 128)
            a = blind.offer_packet(n, visible)
            first = dict(packet=digest(a), allocation=rank.assign(a))
            b = blind.precision_packet(n, visible, first["allocation"])
            second = dict(packet=digest(b), decision=rank.rank(b))
        require(projected(view, 128) == rows, "changed M projection")
        blind.verify_decisions(n, rows, first, second)
        reference.append([first["packet"], digest(first), second["packet"], digest(second)])
    require(len(set(variants)) == 3 and reference[0] == reference[1] == reference[2],
            "decision influenced by non-decision fields")
    a = blind.offer_packet(n, rows)
    b = blind.precision_packet(n, rows, first["allocation"])
    denied = 0
    for name in HIDDEN:
        for command, packet in ((rank.assign, a), (rank.rank, b)):
            for location in ("row", "request"):
                forged = deepcopy(packet)
                target = forged["rows"][4] if location == "row" else forged
                target[name] = 0
                try:
                    command(forged)
                except ValueError:
                    denied += 1
                else:
                    raise ValueError("forbidden input accepted: " + name)
    return dict(changed_views=len(set(variants)), rejected=denied,
                isolated_requests=6 if worker else 0, decisions=reference[0])


def fenced(graph, seed, guard, change_after=None):
    """Forbid prefetch at every emission. Invert later behavior draws in a control."""
    until = blind.ENDS[0]
    counts = [0, 0]

    class Limited(Noise):
        def pair(self):
            counts[0] += 1
            require(counts[0] <= until, "read a later M behavior pair")
            original = super().pair()
            if change_after is not None and counts[0] > change_after:
                return tuple(((1 << 53)-1-int(x*(1 << 53)))/(1 << 53) for x in original)
            return original

        def position(self, n):
            counts[1] += 1
            require(counts[1] == n <= until, "read a later replay slot")
            return super().position(n)

    expected = blind.observe
    masked = []

    def observe(graph, before, records, t, horizons, guard):
        require(len(records) == t+129, "later records in observation buffer")
        data = expected(graph, before, records, t, horizons, guard)
        # The integrity proof uses actual transitions. Uniforms and auxiliary
        # behavior logs are private, so replacing them must also preserve it.
        cut = list(records)
        for j in range(t, t+129):
            cut[j] = replace(records[j], draws=None, words=None, priority=None, options=None, best=None)
        shadow = expected(graph, before, cut, t, horizons, guard)
        require(shadow[:4] == data[:4], "private action draw reached a window")
        masked.append(t)
        return data

    with patch.object(blind, "Noise", Limited), patch.object(blind, "observe", observe):
        source = blind.stream(graph, seed, guard)
        data = []
        for index, t in enumerate(blind.TICKS):
            until = t+128
            stamp, row, _ = next(source)
            require(stamp == t and counts == [until, until] and masked[index] == t, "emission timing")
            data.append(row)
        until = 6000
        final, fingerprint, _ = next(source)
        require(final is None and counts == [6000, 6000] and next(source, None) is None, "M completion")
    return data, fingerprint


def cutoff(block, guard):
    prior = read(ROOT/"config/screen-lock.json")["design"]["chosen"]["training"][0]
    rows = ref.restore(block["inputs"])
    checks = []
    for m, graph in enumerate(boards()):
        seen, end = fenced(graph, prior, guard)
        for j, row in enumerate(seen):
            mm, rm = row["points"][0]
            public = rows[3*m+j]
            require(mm-rm == public["gap"] and row["choices"] == public["choices"],
                    "original C1 visible record")
        for j, last in enumerate(blind.ENDS):
            alternative, new_end = fenced(graph, prior, guard, change_after=last)
            require(visible_equal(seen[:j+1], alternative[:j+1]) and new_end != end,
                    "future perturbation or cutoff")
            checks.append([m, last, digest(seen[:j+1]), end, new_end])
    return dict(cutoffs=len(checks), masked_windows=3*4*3, checks=digest(checks))


def visible_equal(left, right):
    return canonical(left) == canonical(right)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--all-history", action="store_true", help="also replay all original 023 decisions")
    opts = cli.parse_args()
    guard = Guard()
    old = development()
    report = dict(canaries=masking(old[263], guard), causal=cutoff(old[0], guard))
    if opts.all_history:
        report["controls"] = original(old, guard)
    guard(probe=True)
    print(canonical(report))


if __name__ == "__main__":
    main()
