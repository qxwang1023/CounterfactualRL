"""Audit rejection-sampling boundaries in the primary trajectory and swapped-anchor control."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read, write
from lab.write_grid import job_name, jobs_for
from lab.write_records import hashes, locked_plan, record_path, verify_record
from lab.write_view import event_key
from tools.check_write_reference import AUDIT, audit_record, identity
from tools.write_reference import Discrete, key_for, replay, require, trajectory
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time

LOCAL = ROOT/".local/write-words"
FILES = ("docs/write-pairing-audit.md", "tools/check_write_words.py")
CHECKS = ("behavior_menus","different_pool","different_size","early","overflow","unaligned")


def rank(n, words):
    """Which rank is accepted? Return also how many of the available words were used."""
    require(n in (1,2,3), "alternative menu width")
    divisor = (1 << 31) if n == 1 else (1 << 30)
    for i, v in enumerate(words, 1):
        k = v//divisor
        if k < n:
            return k, i
    return None, len(words)


class Observer:
    def __init__(self, graph, seed, name, t, horizons):
        self.graph, self.t, self.horizons = graph, t, horizons
        self.extra = Random(key_for(seed, f"paid-write|{name}|{t}|0|overflow"))
        self.metrics = Counter()
        self.first = dict.fromkeys(CHECKS)
        self.frames = {}

    def __call__(self, h, tables, streams):
        if h:
            m,r = streams
            require(m.n == r.n == self.t+h and m.draws == r.draws and m.slot == r.slot and
                    m.origin == r.origin and m.words == r.words, "mispaired random streams")
            require(m.origin == m.n-(m.n-1-m.slot)%2048 and 0 <= m.slot < min(2048,m.n),
                    "slot timestamp")
            self.metrics["ticks"] += 1
            for item in streams:
                eps = max(.04,.28/(1+(item.n-1)/2000))
                options = self.graph.options[item.real.src] if item.draws[0] < eps else item.best
                require(options == item.options and item.real.action == options[int(item.draws[1]*len(options))],
                        "behavior replay")
            a,b = (tuple(v for v in self.graph.options[item.source.src] if v != item.source.action)
                   for item in streams)
            i, used_a = rank(len(a),m.words)
            require(used_a == len(m.words) and i is not None and a[i] == m.model.action,
                    "M proposal boundary")
            j, used_b = rank(len(b),m.words)
            extended = 0
            while j is None:
                j, _ = rank(len(b),(self.extra.getrandbits(32),))
                extended += 1
            require(b[j] == r.model.action, "R used an incorrect word")
            self.metrics.update(m_words=used_a, r_words=used_b+extended, skipped=used_a-used_b,
                                extra=extended, **{f"width_{len(a)}_{len(b)}":1})
            require(self.metrics["m_words"]-self.metrics["r_words"] ==
                    self.metrics["skipped"]-self.metrics["extra"], "word conservation")
            for label,different in zip(CHECKS, (m.options != r.options, a != b, len(a) != len(b),
                      used_b < used_a, bool(extended), used_b+extended != used_a), strict=True):
                if different:
                    self.metrics[label] += 1
                    if self.first[label] is None:
                        self.first[label] = h
            if len(a) == len(b):
                require(i == j and used_a == used_b and not extended, "consumption under equal widths")
        if h in self.horizons:
            self.frames[str(h)] = dict(first=self.first.copy(), totals=dict(self.metrics))


def rebuild(job, p, lock, original, guard):
    seed, name = job["seed"], job["map"]
    grid = Discrete(read(ROOT/"config/maps.json")[name])
    pre,facts,anchor = trajectory(grid,seed,p["interventions"],guard)
    ref = audit_record(record_path(AUDIT,job),job,digest(identity(lock)))["result"]
    require(original["science"] == ref["original"] and anchor == original["result"]["anchor"],
            "wrong audit parent")
    rows = []
    consumed = 0
    for t, saved in zip(p["interventions"],original["result"]["events"],strict=True):
        guard()
        observer = Observer(grid, seed, name, t, p["horizons"])
        trial = replay(grid, name, seed, t, pre[t], facts, p["horizons"], guard, observe=observer)
        require(observer.metrics["extra"] == trial["extra"], "word consumption")
        consumed += trial["extra"]
        require(trial["t"] == t == saved["t"] and all(trial[k] == saved[k] for k in
                ("source","first","decision","bills","tapes","end_q")), "different primary continuation")
        rows.append(dict(t=t, horizons=observer.frames))
    require(consumed == ref["overflow_words"], "different integer audit overflow count")
    return dict(parent=original["science"], events=rows)


def load_inputs():
    p, lock = locked_plan()
    design = dict(study=lock["signature"], reference=digest(identity(lock)), sources=hashes(FILES))
    return p, lock, design


def summarize(rows, p):
    results = {}
    for h in p["horizons"]:
        counts, ticks, tails = Counter(), Counter(), {}
        for key, (sample, main, comparison) in rows.items():
            record = sample["horizons"][str(h)]
            first, totals = record["first"], Counter(record["totals"])
            ticks.update(totals)
            require(totals["ticks"] == h and totals["unaligned"] == totals["early"]+totals["overflow"]
                    and totals["unaligned"] <= totals["different_size"] <= totals["different_pool"]
                    and sum(v for k,v in totals.items() if k.startswith("width_")) == h, "word summary")
            point, = (r for r in main["points"] if r["h"] == h)
            gap = (point["MM"]+point["RM"]-point["MR"]-point["RR"])/2
            large = abs(gap) >= p["tail"]
            counts.update({name:int(value is not None) for name,value in first.items()})
            counts["nonzero"] += abs(gap) > p["tolerance"]
            counts["nonzero_unaligned"] += abs(gap) > p["tolerance"] and first["unaligned"] is not None
            counts["large"] += large
            if large:
                tails[key] = first
                counts["large_unaligned"] += first["unaligned"] is not None
            if comparison is not None:
                alt, = (r for r in comparison["points"] if r["h"] == h)
                counts["compared"] += 1
                if first["unaligned"] is None:
                    require(point == alt, "changed outcomes without any word consumption difference")
                    if h == max(p["horizons"]):
                        require(comparison["same_tapes"], "tape shift with no word shift")
                counts["different_grid"] += point != alt
                if h == max(p["horizons"]):
                    counts["changed_tapes"] += not comparison["same_tapes"]
        results[str(h)] = dict(positions=len(rows),counts=dict(counts),ticks=dict(ticks),large=tails)
    return results


def run(*, swapped=False, compact=False, verify=False):
    check_stop()
    p, lock, inputs = load_inputs()
    sig = digest(inputs)
    rows, hashes_seen = {}, []
    with batch():
        if verify:
            require(read(LOCAL/"manifest.json")==inputs,"incompatible word design")
        else:
            immutable(LOCAL/"manifest.json",inputs)
        if swapped:
            from tools.check_write_equal import load, load_cell, FOLDER
            _,_,other,other_sig = load()
    jobs = list(jobs_for(p,lock["design"]["selection"],"main"))
    seconds = longest = peak = 0.
    for number, job in enumerate(jobs,1):
        with batch() as guard:
            dest=record_path(LOCAL,job)
            base=verify_record(read(record_path(ROOT/"runs/012",job)),lock["signature"],job,p)
            if not verify and not dest.exists():
                started = utc_offset_time()
                result = rebuild(job,p,lock,base,guard)
                guard(probe=True)
                runtime = dict(started=started,seconds=guard.elapsed(),peak_mib=guard.peak)
                immutable(dest,dict(job=job,signature=sig,result=result,runtime=runtime,
                                    checksum=digest([sig,job,result,runtime])))
            saved = read(dest)
            result, runtime = saved["result"],saved["runtime"]
            require(saved["job"] == job and saved["signature"] == sig and
                    saved["checksum"] == digest([sig, job,result,runtime]) and
                    result["parent"] == base["science"],"wrong word identity")
            seconds += runtime["seconds"]
            longest = max(longest,runtime["seconds"])
            peak = max(peak,runtime["peak_mib"])
            extra = [None]*len(p["interventions"])
            if swapped and job["seed"] in other["training"]:
                extra = load_cell(record_path(FOLDER,job),job,other_sig,base)["result"]["events"]
            for audit,main,alt in zip(result["events"],base["result"]["events"],extra,strict=True):
                require(audit["t"] == main["t"] and (alt is None or main["t"] == alt["t"]),
                        "word position")
                key=event_key(job["map"],job["seed"],main["t"])
                require(key not in rows,"duplicated audit")
                rows[key] = audit,main,alt
            hashes_seen.append(digest(result))
        if not verify and number % 24 == 0:
            print(number,len(jobs),job_name(job),flush=True)
    with batch():
        require(len(rows) == len(jobs)*len(p["interventions"]),"incomplete word grid")
        summaries = summarize(rows,p)
        data = dict(post_hoc=True,signature=sig,jobs=len(jobs),records=digest(hashes_seen),
                    swapped=other_sig if swapped else None, horizons=summaries)
        path = LOCAL/("swapped.json" if swapped else "summary.json")
        expected = dict(result=data, sha256=digest(data))
        if verify:
            require(read(path) == expected,"word summary drift")
        else:
            immutable(path,expected)
    if compact:
        summaries = {k:v["counts"] for k,v in summaries.items()}
    check_stop()
    print(canonical(dict(summary=summaries,sha256=digest(data),seconds=seconds,longest=longest,peak=peak)))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compact",action="store_true")
    parser.add_argument("--swapped",action="store_true",help="require the 019 audit as well")
    parser.add_argument("--verify",action="store_true",help="use existing word records only")
    run(**vars(parser.parse_args()))
