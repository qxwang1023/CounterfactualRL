"""Reconstruct selected cases without passing truth or previously saved paths to the simulator."""
from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, write
from tools import screen_evidence as evidence
from tools import screen_read as reader
from tools.screen_capture import boards
from tools.screen_dispatch import MAPS
from tools.screen_path import trace
from tools.screen_protocol import registered, trained
from tools.screen_rank import CLOCKS, RATES
from tools.screen_results import RESULTS
from tools.screen_summary import example_indices
from tools.write_reference import require
from tools.write_runtime import batch, check_stop

FILE = "config/screen-examples.json"
SCHEMA = "paid-write-cases/1"


def same_score_targets(blocks, percent):
    """Prefer a cutoff tie within one block, then compare the same score under different competition."""
    groups = defaultdict(lambda: {True: [], False: []})
    for b in blocks:
        q = b.queue
        selected = set(q.selected("weighted", percent))
        for i in sorted(b.positive):
            score = q.scores["weighted"][i]
            groups[score][i in selected].append((q.number, i))
    pairs = []
    for group in groups.values():
        for a in group[True]:
            for b in group[False]:
                pairs.append((a[0] != b[0], a, b))
    if pairs:
        other_block, hit, missed = min(pairs)
        return dict(percent=percent, same_block=not other_block, hit=list(hit), missed=list(missed))
    return None


def roster(blocks):
    """Registered picks first. Smaller-budget misses and zero witnesses are labeled separately."""
    main = example_indices(blocks)
    extra = {}
    if "omission" not in main:
        for percent in (5, 2):
            losses = [(Fraction(abs(b.delta[i]), reader.denominator(i)), b.queue.number, i)
                      for b in blocks for i in b.positive if i not in b.queue.selected("weighted", percent)]
            if losses:
                _, n, i = min(losses, key=lambda row: (-row[0], row[1:]))
                extra["smaller_budget_omission"] = dict(percent=percent, row=[n, i])
                break
    for b in blocks:
        if b.queue.sentinel:
            extra["zero_check"] = dict(percent=10, row=[b.queue.number, b.queue.sentinel[0]])
            break
    for percent in (10, 5, 2):
        pair = same_score_targets(blocks, percent)
        if pair:
            for key in ("hit", "missed"):
                extra["equal_score_"+key] = dict(percent=percent, row=pair[key],
                                                 same_block=pair["same_block"])
            break
    return dict(planned=main, supplementary=extra)


def selected_keys(roles):
    return sorted(set(map(tuple, roles["planned"].values())) |
                  {tuple(x["row"]) for x in roles["supplementary"].values()})


def inspect_path(block, slot, seed, sample):
    q = block.queue
    name = MAPS[slot % 9//3]
    t, den = CLOCKS[slot % 3], reader.denominator(slot)
    require(sample["map"] == name and sample["seed"] == seed and sample["step"] == t
            and sample["denominator"] == den, "case identity")
    require(slot in q.pool and sample["choices"] == q.menus[slot] and
            Fraction(sample["p"]) == reader.ratio(q.scores["split"][slot]), "case M information")
    require(len(sample["profiles"]) == 129 and len(sample["frames"]) == 128, "case horizon")
    mm, _, rm, rr = sample["profiles"][-1]
    require(mm-rm == q.gap[slot] and mm-rr == block.delta[slot], "exact case outcome")
    path = block.paths.get(slot, (None, 0, None, 0, 0, 0))
    require(tuple([sample["first"]["action"], *sample["changes"]]) == path, "case path counts")
    offset = q.orders["weighted"].index(slot)
    score = q.scores["weighted"][slot]
    tie = [n+1 for n, i in enumerate(q.orders["weighted"]) if q.scores["weighted"][i] == score]
    return dict(block=q.number, slot=slot, eligible=len(q.pool), risk=score, rank=offset+1,
                equal_ranks=[min(tie), max(tie)], slots={str(k): len(q.selected("weighted", k)) for k in RATES},
                chosen={r: slot in q.selected(r) for r in q.orders}, target=slot in block.positive,
                trace=sample)


def rebuild(panels, selected, roles, progress=None):
    samples = {}
    for number, slot in selected_keys(roles):
        with batch() as guard:
            key = f"{number}/{slot}"
            name = MAPS[slot % 9//3]
            step = CLOCKS[slot % 3]
            seed = trained(selected, number)[slot//9]
            data = trace(boards()[slot % 9//3], name, seed, step, guard)
            samples[key] = inspect_path(panels.main[number], slot, seed, data)
        if progress:
            progress(key, guard.elapsed(), guard.peak)
    return samples


def run(*, export=False, progress=None):
    check_stop()
    with batch() as guard:
        _, design, signature = registered(train=True)
        panels = reader.load(guard)
        estimates = evidence.packet(ROOT / RESULTS)
        require(estimates["body"]["inputs"] == panels.identification, "wrong study")
        roles = roster(panels.main)
        require(roles["planned"] == estimates["body"]["examples"], "prespecified case criteria")
    if progress:
        progress("checked inputs", guard.elapsed(), guard.peak)
    items = rebuild(panels, design["chosen"], roles, progress)
    body = dict(schema=SCHEMA, registration=signature, estimates=estimates["sha256"],
                roster=roles, cases=items,
                frame=["source_slot", "insertion_step", "M_real", "R_real", "M_source", "R_source",
                       "M_model", "R_model"],
                state=["x", "y", "key", "open", "latch", "time_left", "status"],
                transition=["state_index", "action", "destination_index"],
                profile=["MM", "MR", "RM", "RR"])
    with batch():
        path = ROOT / FILE
        require(path.resolve() == path, "local case document")
        if export and not path.exists():
            write(path, evidence.envelope(body))
        require(evidence.packet(path)["sha256"] == digest(body), "case replay mismatch")
    return dict(roles=roles, cases=len(items), sha256=digest(body))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--export", action="store_true")
    args = cli.parse_args()
    print(canonical(run(export=args.export)))
