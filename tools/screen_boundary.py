"""Adversarial tests at the historical M observation boundary. No prospective data.

Only the test harness reads historical outcomes. The isolated worker accepts the
same four-column projection under deletion, rotation and read traps.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from tools import screen_capture as capture
from tools import screen_development as history
from tools import screen_rank as rank
from tools.screen_dispatch import prepare, run_worker
from tools.screen_visible import observe, project, replay
from tools.write_reference import require, trajectory
from tools.write_runtime import batch


class Bounded:
    """An accessor that can only return observed transitions in one visible window."""

    def __init__(self, rows, step, length):
        self.rows = rows
        self.step, self.end = step, step+length

    def __len__(self):
        return self.end+1

    def __getitem__(self, when):
        if type(when) is not int or not self.step <= when <= self.end:
            raise AssertionError("attempt to read a nonvisible frame")
        r = self.rows[when]
        if when == self.step:
            return SimpleNamespace(n=when, real=r.real, model=r.model, source=r.source)
        return SimpleNamespace(real=r.real, model=r.model)


class Trap:
    """A controller-side row. Even testing a hidden value for truth raises."""

    def __init__(self, visible, hidden):
        self.row = {**visible, **hidden}

    def __getitem__(self, key):
        if key not in ("points", "choices"):
            raise AssertionError("read of a forbidden screening field")
        return self.row[key]


def hidden_records(panel):
    name = "replication-main" if panel == "022" else "write-display"
    obj = read(ROOT / f"config/{name}.json")
    require(digest(obj["body"]) == obj["sha256"], "old data checksum")
    body = obj["body"]
    result = {}
    for key, event in body["events"].items():
        if panel == "022":
            first = dict(zip(body["fields"]["first"], event["first"], strict=True))
            initial = dict(zip(body["fields"]["y"], event["y"][0], strict=True))
            target = dict(zip(body["fields"]["y"], event["y"][2], strict=True))
        else:
            first, initial, target = event["first"], event["points"][0], event["points"][2]
        extra = {f"first_{k}": v for k, v in first.items()}
        require(initial.get("h", 0) == 0, "historical index h=0")
        initial = {"h": 0, **initial, **extra}
        private = dict(seed=int(key.split("/")[1]), initial=initial,
                       RR=target["RR"], MR=target["MR"], action_R=event["decision"])
        result[key] = {**private, **extra}
    return result


def reconstruct(keys, reference, old, guard):
    """Three equivalent views of the same logged M. Deliberately break random fields."""
    rows = []
    graphs = dict(zip(history.MAPS, capture.boards(), strict=True))
    ticks = (*rank.CLOCKS, *(t+128 for t in rank.CLOCKS))
    for i, key in enumerate(keys):
        name, seed, step = key.split("/")
        step = int(step)
        g = graphs[name]
        if i % 3 == 0:
            before, records, _ = trajectory(g, int(seed), ticks, guard)
        actual, decisions, *_ = observe(g, before, records, step, [128], guard)
        mask = Bounded(records, step, 128)
        short = project(g, mask, step, 128)
        shuffled = list(records[:step+129])
        for t in range(step, step+129):
            other = records[2*step+128-t]
            shuffled[t] = replace(records[t], draws=other.draws, words=other.words,
                                  priority=None, best=None, options=None)
        require(short == project(g, shuffled, step, 128) == project(g, records, step, 128),
                "private proposal, draws or later M information entered a tape")
        check, menu, *_ = replay(before[step], short, [128], guard)
        require(check == actual and menu == decisions, "masked M changed replay")
        mm, rm = actual[128]
        history.verify_column(old, reference[key], mm, rm, g.denom)
        rows.append(dict(points=[[mm, rm]], choices=menu))
        if i % 3 == 2:
            del before, records, mask, shuffled
    return rows


def challenge(number, rows, private, guard):
    """Only check projections and scientific output. Wall time is never compared."""
    require(len(rows) == len(private) == rank.POSITIONS, "privacy test block size")
    modes = (rows, [{**r, **v} for r, v in zip(rows, private[1:]+private[:1], strict=True)],
             [Trap(r, v) for r, v in zip(rows, private, strict=True)])
    inputs, decisions = set(), set()
    for view in modes:
        guard()
        projected = capture.projected(dict(rows=view, horizons=[128]), 128)
        _, packet = prepare(number, projected, 128)
        inputs.add(digest(packet))
        decision, _ = run_worker(packet)
        decisions.add(digest(decision))
    require(len(inputs) == len(decisions) == 1, "hidden data changed a ranking")
    reference = rank.decide(packet)
    require(digest(reference) in decisions, "worker output disagreement")
    return dict(packet=inputs.pop(), decision=decisions.pop(),
                initial_with_first_action=sum(x["initial"]["first_action"] is not None for x in private))


def verify(panel, number=None, progress=None):
    with batch():
        checked = history.check()
        private = hidden_records(panel)
        labels = history.historical(panel)
        keys = history.names(panel)
    require(number is None or (type(number) is int and 0 <= number < len(keys)//rank.POSITIONS),
            "historical audit block")
    numbers = range(len(keys)//rank.POSITIONS) if number is None else [number]
    results = []
    for n in numbers:
        with batch() as guard:
            selected = keys[rank.POSITIONS*n:rank.POSITIONS*(n+1)]
            truth = [private[k] for k in selected]
            rows = reconstruct(selected, labels, panel, guard)
            for key, row in zip(selected, rows, strict=True):
                mm, rm = row["points"][0]
                require(mm-rm == checked["features"]["gap"].get(key, 0) and
                        row["choices"] == checked["features"]["choices"].get(key, []),
                        "published development features")
            block = challenge(20000+int(panel)*100+n, rows, truth, guard)
            results.append(block)
            guard(probe=True)
        if progress:
            progress(n, block, guard.elapsed(), guard.peak)
    return dict(panel=panel, blocks=len(results), positions=rank.POSITIONS*len(results),
                guarded_worker_runs=3*len(results), probes=digest(results),
                initial_with_first_action=sum(x["initial_with_first_action"] for x in results))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("panel", choices=tuple(history.PANELS))
    cli.add_argument("--block", type=int)
    args = cli.parse_args()
    print(canonical(verify(args.panel, args.block)))
