"""Use the 024 JavaScript learner on the already published 023 cohort.

No new seeds. Recreate all nine positions per seed and verify the historical M,
paid audit (including the zero-support sentinel), census, and replica records.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import monotonic

if __package__:
    from . import check_quota_mirror as m, check_screen_math as old
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_mirror as m
    import check_screen_math as old

f = m.f
PARENTS = {"visible": (), "audit": ("order",), "census": ("visible", "audit"),
           "replica": ("visible", "census")}
OLD = "f97479625d82da803505c541579959305be7688e22b3fceedf11945f964f9dc3"


def corpus():
    lock = f.reg.load("screen-lock")
    queues, outcomes = (f.reg.load("screen-"+v) for v in ("queues", "outcomes"))
    f.check(f.key(lock["design"]) == lock["signature"] == OLD, "023 registration")
    for item in (queues, outcomes):
        f.check(f.key(item["body"]) == item["sha256"] and item["body"]["registration"] == OLD
                and len(item["body"]["blocks"]) == 512, "023 evidence")
    f.same(queues["sha256"], outcomes["body"]["seal"], "023 seal")
    seeds = lock["design"]["chosen"]["training"]
    f.check(len(seeds) == len(set(seeds)) == 4096, "023 sources")
    return seeds, queues, outcomes


def block(data, n, call):
    guard = f.Watch("023 JavaScript verification")
    f.check(type(n) is int and 0 <= n < 512, "023 block")
    seeds, queues, outcomes = data
    group = seeds[n*8:n*8+8]
    values, _ = m.simulate(call, group, {}, guard)
    entry = queues["body"]["blocks"][n]
    archive = outcomes["body"]["blocks"][n]
    census, visible = values["census"]["rows"], values["visible"]["rows"]
    gaps, choices, full, splits = [], [], [], []
    for i, x in enumerate(census):
        mm, mr, rm, rr = x["values"]
        if mm != rm:
            gaps.append([i, mm-rm])
        if visible[i]["choices"]:
            choices.append([i, visible[i]["choices"]])
        if mm != rr:
            full.append([i, mm-rr])
        if x["first"] is not None:
            splits.append([i, x["first"], *values["flat"]["paths"][i]])
        else:
            f.check(mm == mr and rm == rr, "023 identical behavior")
    sparse = dict(gaps={"128": gaps}, choices=choices)
    f.same(sparse, entry["inputs"], "023 M projection")
    f.same(full, archive["difference"], "023 MM-RR")
    f.same(splits, archive["separated"], "023 divergence and reunion")
    rebuilt = old.reconstruct(n, sparse)
    f.same(rebuilt.commitment, entry["queues"]["128"], "023 lottery")
    picks = {rule: order[:len(rebuilt.eligible)//10] for rule, order in rebuilt.orders.items()}
    f.same(picks, entry["selected"], "023 paid seats")
    picks["sentinel"] = [i for i in rebuilt.orders["random"] if not rebuilt.support[i]][:1]
    answers = [[i, row["values"][3], row["first"], row["extra"], row["resets"], row["q"]]
               for i, row in enumerate(census)]
    values["audit"] = {k: [answers[i] for i in seats] for k, seats in picks.items()}
    values["replica"] = values["flat"]
    ids = {**entry["receipts"], **{k: x[0] for k, x in archive["science"].items()}}
    evidence = {}
    for stage, parents in PARENTS.items():
        task = dict(phase=stage, number=n, seeds=group, part=0)
        binding = dict(schema="audit-block/1", task=task, registration=OLD, parents={k: ids[k] for k in parents},
                       seal=None if stage == "visible" else queues["sha256"])
        evidence[stage] = f.key([binding, values[stage]])
        f.same(evidence[stage], ids[stage], "023 "+stage+" block "+str(n))
    guard()
    positives = {i for i in rebuilt.eligible if abs(census[i]["values"][0]-census[i]["values"][3])*20 >=
                 f.denominator(i)}
    return dict(number=n, scientific=evidence, candidates=len(rebuilt.eligible), targets=len(positives),
                seats=len(picks["weighted"]), weighted=len(positives.intersection(picks["weighted"])),
                history_flag=len(positives.intersection(picks["history_flag"])), sentinels=len(picks["sentinel"]))


def summary(results):
    f.same([r["number"] for r in results], list(range(512)), "023 complete cohort")
    fields = ["candidates", "targets", "seats", "weighted", "history_flag", "sentinels"]
    counts = {k: sum(r[k] for r in results) for k in fields}
    f.same([counts[k] for k in fields[:-1]], [36608, 406, 3573, 390, 392], "023 development baseline")
    return dict(blocks=len(results), seeds=8*len(results), positions=72*len(results),
                endpoints=288*len(results), counts=counts, ordered=f.key(results))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--block", type=int, default=0, help="one 023 block (default 0)")
    group.add_argument("--all", action="store_true", help="all 512 blocks, sequentially")
    args = cli.parse_args()
    data, reports = corpus(), []
    start = monotonic()
    with m.worker() as call:
        for n in (range(512) if args.all else [args.block]):
            reports.append(block(data, n, call))
            if len(reports) % 32 == 0:
                print("023 blocks", len(reports), "seconds", round(monotonic()-start, 1), file=sys.stderr, flush=True)
    f.check(not any(k == "lab" or k.startswith("lab.") for k in sys.modules), "023 learner import")
    print(f.reg.encode(summary(reports) if args.all else reports[0]).decode())


if __name__ == "__main__":
    main()
