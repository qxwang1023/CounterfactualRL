"""Check every unmodified C1 checkpoint against the split tick and run 002."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import batch, check_stop, plan
from lab.learn import Learning, Trainer
from lab.measure import evaluate, uniforms
from lab.runner import verify_record
from lab.storage import canonical, digest, read
from lab.world import boards
from lab.write_fork import Arm, C1, check, check_trainer, future_streams, paired_tick
from lab.write_grid import prefix
from lab.write_replay import run_event


def check_one(name, seed, guard):
    base = ROOT/"runs/002"
    record = read(base/f"cells/{name}-{seed}-C1.json")
    info = read(base/"parameters.json")
    ident = digest([info["signature"], name, seed, "C1"])
    verify_record(record, dict(map=name, seed=seed, method="C1", id=ident))
    raw = record["result"]
    config = info["config"]
    board = boards()[name]
    check(config["learning"] == plan()["learning"] and board.data() == info["maps"][name],
          "development design changed")
    draws = uniforms(seed, config["episodes"], board.limit)
    native = Trainer(board, seed, Learning(**config["learning"]), C1)
    left, right = Arm.copy_of(native), Arm.copy_of(native)
    spill = future_streams(left, right, seed, name, 0, 0)
    ticks, views = C1.schedule(config["budget"], config["intervals"])
    check(raw["views"] == views, "development views")
    fingerprints = []
    for n, saved in zip(ticks, raw["points"], strict=True):
        guard()
        while native.real < n:
            if native.real % 64 == 0:
                guard()
            action = native.tick()
            a, b = paired_tick(left, right, spill)
            check(a == b and a.real.sample.action == action, "different training sample")
            check(native.s == left.s == right.s, "environment not reproduced")
        check_trainer(native, left)
        check_trainer(native, right)
        frozen = left.q.freeze()
        measured = evaluate(board, frozen, config["eval_epsilon"], draws, None)
        for key, value in {**left.counts(), **measured}.items():
            if key in saved:
                check(value == saved[key], f"run 002 {n} {key}")
        fingerprints.append([n, digest(left.q.values()), digest(frozen.data())])
    check(fingerprints[-1][1] == raw["q_hash"] and frozen.data() == raw["policy"],
          "run 002 final Q or preference mismatch")
    return dict(layout=name, seed=seed, checkpoints=len(ticks),
                states=digest(fingerprints), original_end_q=raw["q_hash"],
                exact_6000=next(h for n, h, _ in fingerprints if n == 6000),
                real=n, checked_updates=2*n, compared_to="002")


def identities(name, seed, t, guard):
    """At every tick require exact equality for M/M and R/R negative controls."""
    p = plan()
    trainer = Trainer(boards()[name], seed, Learning(**p["learning"]), C1)
    pending = prefix(trainer, t, guard)
    saved = Arm.copy_of(pending)
    fingerprints = {}
    for letter in "MR":
        record = run_event(pending, name, seed, p["horizons"], guard, backwards=True,
                           writes=(letter, letter))
        check_trainer(pending, saved)
        check(record["tapes"]["M"] == record["tapes"]["R"], "identical-write tape")
        check(len(set(record["end_q"].values())) == 1, "identical-write end Q")
        fingerprints[letter] = digest(record)
    return dict(layout=name, seed=seed, t=t, ticks=p["horizons"][-1],
                checksums=fingerprints, pending_terminal=bool(pending.pending.sample.after.ended))


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--seed", type=int, choices=plan()["development"])
    args.add_argument("--map", choices=plan()["maps"])
    args.add_argument("--identical", action="store_true",
                      help="run both same-write controls at every position")
    parsed = args.parse_args()
    for seed in ([parsed.seed] if parsed.seed else plan()["development"]):
        for name in ([parsed.map] if parsed.map else plan()["maps"]):
            for t in (plan()["interventions"] if parsed.identical else [None]):
                with batch() as guard:
                    result = identities(name, seed, t, guard) if t else check_one(name, seed, guard)
                check_stop()
                print(canonical(dict(result=result, seconds=guard.elapsed(), peak_mib=guard.peak)), flush=True)


if __name__ == "__main__":
    main()
