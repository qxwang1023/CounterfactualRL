"""Recreate preselected 024 misses and their selected witnesses with the original learner.

Only post-census use is allowed. All nine positions of each involved training
seed are evaluated. A selected witness may itself be a target. No substitutions
are allowed when a registered example class is empty.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_mechanism as mechanism
from lab import quota_stats as stats
from lab.learn import Learning, Trainer
from lab.storage import canonical, digest, read
from lab.world import ROOT, boards, initial
from lab.write_fork import C1, copy_q
from lab.write_grid import prefix
from lab.write_replay import CELLS, collect, diagnose, frame_data
from tools import quota_analyze as analysis
from tools import quota_evidence as evidence
from tools import screen_original as original
from tools.quota_store import commit
from tools.write_reference import require
from tools.write_runtime import Guard, batch

OUTPUT = "quota-extremes.json"
CASES = ("quota", "ordering", "largest_primary", "largest_control")
TIMES = (0, 1, 8, 16, 32, 64, 96, 128)
FIELDS = ("t", "source", "first", "decision", "tapes", "end_q", "bills")


def shortlist(blocks, cases):
    """Deduplicate training reruns, never the panels that selected them."""
    by_number = {b.number: b for b in blocks}
    require(set(cases) == set(CASES) and canonical(mechanism.examples(blocks)) == canonical(cases),
            "changed extreme-case rule")
    tasks = defaultdict(set)
    links = {}
    for key in CASES:
        x = cases[key]
        if x is None:
            links[key] = None
            continue
        n, i, method = x["number"], x["slot"], x["rule"]
        b = by_number[n]
        require(i in b.targets and i not in b.selected(method), "selected example was not missed")
        tasks[n, i//9].add(i)
        other = x["witness"]["slot"] if x["witness"] is not None else None
        if other is not None:
            require(other in b.selected(method), "witness was not selected")
            tasks[n, other//9].add(other)
        links[key] = dict(number=n, rule=method, missed=i, selected=other,
            selected_target=None if other is None else other in b.targets,
            direct_swap_net=None if other is None else 1-int(other in b.targets),
            same_cell=None if other is None else b.codes[other] == b.codes[i],
            next_in_scene=x["next_in_scene"] == i, additional_scene_seats=x["scene_extra_needed"])
    return links, {pair: sorted(tasks[pair]) for pair in sorted(tasks)}


def trace_path(paths):
    """Training resets go back to the start, including on the last lag."""
    apart = real = model = source = 0
    meeting = first = None
    for lag, (m, r) in enumerate(zip(*paths, strict=True), 1):
        a, b = m.real.sample, r.real.sample
        if first is None and a.action != b.action:
            first = lag
        real += a != b
        model += m.query.answer != r.query.answer
        source += m.query.entry.sample != r.query.entry.sample
        next_m, next_r = (initial(v.after.board) if v.after.ended else v.after for v in (a, b))
        if next_m != next_r:
            apart += 1
        elif apart and meeting is None:
            meeting = lag
    return first, [apart, meeting, real, model, source]


def timeline(board, m, r, mark, guard):
    """Descriptive snapshots. Only h=128 enters screening and inference."""
    moments = set(TIMES)
    if mark is not None:
        moments.update([mark-1, mark, min(mark+1, 128)])
    start = initial(board)
    grid = {k: copy_q((m if k[0] == "M" else r).tables[0]) for k in CELLS}
    path = []
    for h in range(129):
        if h:
            for code in CELLS:
                frame = (m if code[1] == "M" else r).ticks[h-1]
                grid[code].update(frame.real.sample)
                grid[code].update(frame.query.answer)
        if h in moments:
            guard()
            row = [original.forward_integer(start, grid[k]) for k in CELLS]
            if mark is None or h < mark:
                require(row[0] == row[1] and row[2] == row[3], "difference before split")
            path.append([h, *row])
    return path, {k: digest(v.values()) for k, v in grid.items()}


def trace(seed, slot, row, path, guard):
    """Rerun one original training trajectory to obtain both complete post-write tapes."""
    name = mechanism.NAMES[(slot % 9)//3]
    t = mechanism.STEPS[slot % 3]
    board = boards()[name]
    learner = Learning(**read(ROOT/"config/study.json")["learning"])
    trainer = Trainer(board, seed, learner, C1)
    pending = prefix(trainer, t, guard)
    steps = [0, 128]
    source, m, r = collect(pending, name, seed, steps, guard, anchor=trainer)
    event = diagnose(pending, source, m, r, steps, guard, backwards=True)
    proof = digest([event[k] for k in FIELDS])
    require(proof == row["proof"], "original trajectory proof")
    first, detail = trace_path((m.ticks, r.ticks))
    require(first == row["first"] == event["first"]["action"]
            and canonical(detail) == canonical(path), "path mismatch")
    snapshots, hashes = timeline(board, m, r, first, guard)
    require(snapshots[-1][1:] == row["values"] and hashes == event["end_q"], "frozen table mismatch")
    frames = {key: [frame_data(tick) for tick in arm.ticks] for key, arm in (("M", m), ("R", r))}
    require(all(len(seq) == 128 and digest(seq) == event["tapes"][key] for key, seq in frames.items()),
            "incomplete tape")
    return dict(slot=slot, map=name, step=t, denominator=600**board.limit, trajectory=proof,
                event={k: event[k] for k in FIELDS}, frames=frames, timeline=snapshots)


def check_seed(data, number, index, rebuilt):
    """Use the previously sealed M projection, paid observations and final census."""
    entry = data.chain.entry("seats", number)
    observed = {r[0]: r for r in data.chain.entry("paid", number)["observations"]}
    menus = dict(entry["inputs"]["choices"])
    block = data.blocks[data.schedule.index(number)]
    outcomes = data.outcomes["body"]["blocks"][data.schedule.index(number)]
    event = {s[0]: s for s in outcomes["splits"]}
    require(len(rebuilt["rows"]) == 9 and len(rebuilt["anchors"]) == 3, "all nine interventions")
    paths = {}
    for j, row in enumerate(rebuilt["rows"]):
        slot = index*9+j
        mm, mr, rm, rr = row["values"]
        require(row["choices"] == menus.get(slot, []) and mm-rm == block.gap[slot]
                and mm-rr == block.online[slot] and row["max_error"] <= 1e-12,
                "case differs from the published table")
        if slot in event:
            info = event[slot]
            require(info[1] == row["first"] and info[3] == row["resets"][1]
                    and [mm, mr] == info[-2:], "case split or endpoints")
            paths[slot] = info[4:9]
        else:
            require(row["first"] is None and mm == mr and rm == rr, "case before any split")
            paths[slot] = [0, None, 0, 0, 0]
        if slot in observed:
            _, charged_m, charged_r, first, _, resets, _ = observed[slot]
            require([mm, rr, row["first"], row["resets"][1]] == [charged_m, charged_r, first, resets],
                    "paid example")
    return paths


def compare_raw(study, number, index, rebuilt, guard):
    records = {}
    study._visit(study.schedule.task("flat", number), records, guard)
    references = []
    for tag in ("visible", "census"):
        stored = records[tag][0]
        references.append(dict(anchors=stored["anchors"][3*index:3*index+3],
                               rows=stored["rows"][9*index:9*index+9]))
    checked = original.verify(rebuilt, *references)
    if number in study.schedule.original:
        actual = study._visit(study.schedule.task("original", number, index), records, guard)[0]
        require(canonical(actual) == canonical(checked), "original evidence differs from case study")


def one(data, number, index, slots, guard, study=None):
    s = data.schedule
    seed = s.training[8*s.index(number)+index]
    rebuilt, _ = original.rebuild([seed], guard)
    paths = check_seed(data, number, index, rebuilt)
    if study is not None:
        compare_raw(study, number, index, rebuilt, guard)
    reviewed = [trace(seed, i, rebuilt["rows"][i % 9], paths[i], guard) for i in slots]
    # Binary64 errors are tolerance checks only. They do not enter the case digest.
    results = [{k: item[k] for k in ("values", "first", "proof", "column", "resets")}
               for item in rebuilt["rows"]]
    return dict(number=number, index=index, anchors=rebuilt["anchors"], positions=results, traces=reviewed)


def reconstruct(data, results, *, study=None, root=ROOT, progress=None):
    require(results["sha256"] == digest(results["body"])
            and results["body"]["outcomes"] == data.outcomes["sha256"]
            and results["body"]["experiment"] == data.schedule.experiment, "case inputs")
    cases = results["body"]["mechanism"]["cases"]
    links, tasks = shortlist(data.blocks, cases)
    if study is not None:
        require(study.schedule == data.schedule and study.root == root, "unrelated study")
        study.connect("paid")
    seeds = []
    for (n, index), slots in tasks.items():
        guard = Guard(root)
        if study is not None:
            with batch(root) as guard:
                seeds.append(one(data, n, index, slots, guard, study))
        else:
            seeds.append(one(data, n, index, slots, guard))
        guard(probe=True)
        if progress:
            progress(dict(phase="examples", seen=len(seeds), expected=len(tasks),
                          elapsed=guard.elapsed(), peak_mib=guard.peak))
    return evidence.signed(dict(schema="quota-extremes/1", results=results["sha256"], cases=links,
                                cells=list(CELLS), seeds=seeds))


def run(*, raw=False, create=False):
    require(raw or not create, "case publication requires a raw comparison")
    data = evidence.portable()
    result = analysis.read_outputs(ROOT/"config")["results"]
    study = None
    if raw:
        from tools.quota_study import open_study
        study = open_study(train=True)
    proof = reconstruct(data, result, study=study)
    target = ROOT/"config"/OUTPUT
    if create:
        with batch():
            commit(target, proof, create=True)
    require(canonical(proof) == canonical(evidence.load_checked(target)), "case records changed")
    return proof


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true", help="also match complete private learner receipts")
    cli.add_argument("--create", action="store_true", help="publish new examples only under --raw")
    args = cli.parse_args()
    if args.create and not args.raw:
        cli.error("--create requires --raw")
    proof = run(**vars(args))
    rows = proof["body"]["seeds"]
    print(canonical(dict(signature=proof["sha256"], seeds=len(rows), positions=9*len(rows),
                         traces=sum(len(v["traces"]) for v in rows), cases=proof["body"]["cases"])))


if __name__ == "__main__":
    main()
