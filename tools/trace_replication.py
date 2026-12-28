"""Trace one paid update or audit the full new cohort against public per-map digests."""
from __future__ import annotations

import argparse
from collections import Counter
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import (CELLS, address, checked, identify, pack, positions,
                                  read_panel, small_event)
from lab.replication_tables import distribution
from lab.storage import canonical, digest, read, write
from lab.write_records import hashes
from tools.check_write_words import Observer
from tools.replication_design import loaded
from tools.write_explain import Explain
from tools.write_reference import Discrete, replay, require, trajectory
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time

FOLDER = ROOT / "runs/027"
PUBLIC = ROOT / "config/replication-traces.json"
FILES = ("tools/trace_replication.py", "tools/write_reference.py", "tools/write_explain.py",
         "tools/check_write_words.py", "docs/replication-diagnostics.md")


def preparation():
    check_stop()
    _, p, sel, signature = loaded()
    base, proof = read_panel("main"), read_panel("reference")
    info = dict(schema="paid-write-trace/1", signature=signature,
                grid=digest(base), reference=digest(proof), files=hashes(FILES),
                h=p["primary"], scope="supplementary", seeds=sel["training"])
    return info, p, base, proof


def reconstruction(p, seed, name, anchor, events):
    """Reconstruct the complete original digest, including data omitted from the grid."""
    h = p["horizons"][-1]
    n = p["anchor_steps"]
    k = len(events)
    work = dict(anchor_real=n, anchor_sim=n, anchor_updates=2*n, snapshot_real=k,
                snapshot_updates=k, branch_real=2*k*h, branch_sim=2*k*(h+1),
                branch_updates=k*(4*h+2), branch_discarded=k, branch_replay_writes=k,
                self_replay_updates=4*k*h, cross_replay_updates=4*k*h,
                forward=4*k*len(p["horizons"]), backward=4*k*len(p["horizons"]))
    return dict(kind="main", map=name, seed=seed), dict(anchor=anchor, events=events, work=work)


def verify_event(detail, compact, proof, key, den, p):
    event = {k: detail[k] for k in ("t", "source", "first", "decision", "tapes", "end_q")}
    event["bills"] = [b for b in detail["bills"] if b["h"] in p["horizons"]]
    event["points"] = []
    for h, row in zip(p["horizons"], compact["y"], strict=True):
        counts = [detail["numerator"][h][letter] for letter in CELLS]
        if h == p["primary"]:
            require(counts == proof[key], "different exact primary cells")
        require(all(abs(n/den-y) <= p["tolerance"] for n, y in zip(counts, row, strict=True)),
                "probability mismatch")
        event["points"].append(dict(h=h, **dict(zip(CELLS, row, strict=True))))
    h = p["horizons"][-1]
    event["checks"] = dict(self_updates=4*h, crossed_updates=4*h, backward_cells=4*len(p["horizons"]))
    require(small_event(event) == compact, "wrong ticket or first divergence")
    return event


def explain(key, graph, before, facts, p, origin, proof, focus, guard):
    seed, name, t = identify(key)
    horizons = sorted({*p["horizons"], focus})
    words = Observer(graph, seed, name, t, horizons)
    diagnostic = Explain(graph, [focus], guard)

    def observe(h, tables, frames):
        words(h, tables, frames)
        if h <= focus:
            diagnostic(h, tables, frames)

    detail = replay(graph, name, seed, t, before[t], facts, horizons, guard, observe=observe)
    require(words.metrics["extra"] == detail["extra"], "overflow consumption")
    event = verify_event(detail, origin[key], proof, key, graph.denom, p)
    obs, = diagnostic.rows
    states, hybrid = obs["states"], obs["hybrid"]
    check_cells = detail["numerator"][focus]
    require(all(hybrid["y"][a] == check_cells[a] for a in CELLS), "diagnostic outcome")
    unit = 4*graph.denom
    mm, mr, rm, rr = (check_cells[k] for k in CELLS)
    require(2*(mm+rm-mr-rr) == states["total"] == hybrid["real"]+hybrid["model"],
            "signed components do not add up")
    source = event["source"]["original"][0]
    top = states["top"]
    action = event["first"]["action"]
    early = words.frames[str(focus)]
    result = dict(key=key, focus=focus, unit=unit, online=4*(mm-rr),
                  error=states["total"], real=hybrid["real"], model=hybrid["model"],
                  interaction=hybrid["interaction"], state_count=states["count"],
                  absolute=states["absolute"], first_action=action if action and action <= focus else None,
                  real_changes=obs["real_differences"], model_changes=obs["model_differences"],
                  source_changes=obs["sampled_source_differences"],
                  first_width=early["first"]["different_size"], first_unaligned=early["first"]["unaligned"],
                  word_counts=early["totals"], full_words=words.frames["512"]["totals"],
                  leading=top[0] if top else None, ticket=source,
                  leading_is_source=bool(top and top[0]["state"] == source),
                  leading_is_start=bool(top and top[0]["state"] == list(graph.states[0])))
    more = dict(first=event["first"], decision=event["decision"], source=event["source"],
                cells=check_cells, top=top, hybrid=hybrid["y"], words=words.frames,
                trajectory_hashes=event["tapes"], terminal_q_hashes=event["end_q"])
    return event, result, more


def derive(p, grid, proof, seed, name, guard, *, target=None, h=128):
    graph = Discrete(read(ROOT / "config/maps.json")[name])
    before, facts, anchor = trajectory(graph, seed, p["interventions"], guard)
    analysis, events = {}, []
    additional = None
    for t in p["interventions"]:
        guard()
        key = address(name, seed, t)
        focus = h if target == key else p["primary"]
        event, result, details = explain(key, graph, before, facts, p, grid["events"], proof["events"],
                                        focus, guard)
        events.append(event)
        analysis[key] = result
        if target == key:
            additional = details
    job, reconstructed = reconstruction(p, seed, name, anchor, events)
    original = grid["units"][f"main-{seed}-{name}"]
    require(original == digest([grid["signature"], job, reconstructed]), "reconstructed original receipt")
    return dict(original=original, entries=analysis), additional


def describe(rows):
    def subset(predicate):
        return sum(bool(predicate(row)) for row in rows)

    def average(key):
        return fsum(abs(r[key])/r["unit"] for r in rows)/len(rows) if rows else None

    return dict(n=len(rows), no_model_change=subset(lambda r: not r["model_changes"]),
                no_source_change=subset(lambda r: not r["source_changes"]),
                no_consumption_change=subset(lambda r: r["first_unaligned"] is None),
                model_smaller=subset(lambda r: abs(r["model"]) < abs(r["real"])),
                opposite_components=subset(lambda r: r["model"]*r["real"] < 0),
                abs_E=average("error"), abs_real=average("real"), abs_model=average("model"),
                abs_interaction=average("interaction"),
                at_source=subset(lambda r: r["leading_is_source"]),
                at_start=subset(lambda r: r["leading_is_start"]),
                terms=distribution(r["state_count"] for r in rows),
                concentration=distribution(abs(r["leading"]["term"])/r["absolute"] for r in rows
                                           if r["absolute"]),
                action=distribution(r["first_action"] for r in rows if r["first_action"] is not None))


def summarize(info, results, p, units):
    ordered = [results[k] for k in positions(p, info["seeds"])]
    high = [v for v in ordered if 20*abs(v["error"]) >= v["unit"]]
    missing = [v for v in ordered if 20*abs(v["online"]) >= v["unit"] and
               100*abs(v["online"]-v["error"]) < v["unit"]]
    matched = [v for v in ordered if v["first_action"] is not None]
    clocks = {}
    for label in ("word_counts", "full_words"):
        total = Counter()
        for row in ordered:
            total.update(row[label])
        require(total["m_words"] + total["extra"] == total["r_words"] + total["skipped"],
                "random-word ledger")
        clocks[label] = dict(total)
    keys = checked(ROOT / "config/replication-summary.json")["current"]["examples"]
    return dict(info=info, units=digest(units), all=describe(ordered), high=describe(high),
                missed=describe(missing), split=describe(matched), words=clocks,
                examples={k: results[k] for k in keys.values() if k})


def collect(create=False, *, progress=None):
    info, p, grid, proof = preparation()
    signature = digest(info)
    results, units = {}, []
    todo = [(s, m) for s in info["seeds"] for m in p["maps"]]
    with batch():
        if not FOLDER.exists():
            immutable(FOLDER / "manifest.json", dict(design=info, signature=signature))
        require(read(FOLDER / "manifest.json") == dict(design=info, signature=signature), "trace scope")
        expected = {f"{s}-{m}.json" for s, m in todo}
        require({x.name for x in (FOLDER / "cells").glob("*.json")} <= expected, "unplanned trace")
    for i, (s, m) in enumerate(todo, 1):
        with batch() as guard:
            dest = FOLDER / "cells" / f"{s}-{m}.json"
            if not dest.exists():
                started = utc_offset_time()
                result, _ = derive(p, grid, proof, s, m, guard)
                guard(probe=True)
                runtime = dict(at=started, seconds=guard.elapsed(), peak_mib=guard.peak)
                write(dest, dict(body=result, runtime=runtime, sha256=digest([signature, result, runtime])))
            saved = read(dest)
            data = saved["body"]
            require(saved["sha256"] == digest([signature, data, saved["runtime"]]), "trace checksum")
            require(data["original"] == grid["units"][f"main-{s}-{m}"] and
                    set(data["entries"]) == {address(m, s, t) for t in p["interventions"]}, "trace order")
            units.append(digest(data))
            results.update(data["entries"])
        if progress:
            progress(i, len(todo), dest.name, saved["runtime"])
    with batch():
        summary = summarize(info, results, p, units)
        if create and not PUBLIC.exists():
            write(PUBLIC, pack(summary))
        require(checked(PUBLIC) == summary, "trace summary")
    return summary


def inspect(key, h=128):
    info, p, grid, proof = preparation()
    require(key in grid["events"] and 0 <= h <= 512, "unknown intervention or step")
    seed, name, _ = identify(key)
    with batch() as guard:
        data, extra = derive(p, grid, proof, seed, name, guard, target=key, h=h)
    return dict(signature=info["signature"], original=data["original"],
                audit=data["entries"][key], detail=extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", help="map/seed/intervention")
    mode.add_argument("--all", action="store_true", help="reconstruct or verify every map in runs/027")
    parser.add_argument("--h", type=int, default=128, help="one case only, from 0 through 512")
    parser.add_argument("--json", action="store_true", help="include full case diagnostics")
    parser.add_argument("--create", action="store_true", help="save the missing supplemental summary")
    args = parser.parse_args()
    if args.case:
        if args.create:
            parser.error("--create requires --all")
        out = inspect(args.case, args.h)
        if args.json:
            print(canonical(out))
            return
        a = out["audit"]
        print(a["key"], "h =", a["focus"], "| map digest verified", out["original"])
        print("First action divergence through h:", a["first_action"])
        for label in ("online", "error", "real", "model", "interaction"):
            print(f"{label:12} {100*a[label]/a['unit']:+.6f} pp")
        if a["leading"]:
            best = a["leading"]
            print("Leading state:", best["state"], f"{100*best['term']/a['unit']:+.6f} pp")
            print("Greedy action sets:", best["best"])
    else:
        if args.h != 128:
            parser.error("the complete supplemental grid uses h=128")
        def report(i, total, name, runtime):
            if i % 50 == 0 or i == total:
                print(f"{i}/{total} {name} {runtime['seconds']:.2f}s", flush=True)
        totals = collect(args.create, progress=report)
        print(canonical({k: totals[k] for k in ("all", "high", "missed", "words")}))


if __name__ == "__main__":
    main()
