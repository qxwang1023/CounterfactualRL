"""Recover the first action split on the M tape and count compatible behavior draws."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read, write
from lab.write_grid import job_name, jobs_for
from lab.write_records import hashes, locked_plan, record_path
from tools.check_write_reference import AUDIT, audit_record, identity, read_original
from tools.write_reference import Discrete, fingerprint, require, trajectory
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time

LOCAL = ROOT/".local/write-match"
SOURCES = ("docs/write-match.md", "tools/check_write_match.py")
N = 1 << 53
ROLES = ("main", "reverse")
CHAIN = ("greedy", "at_decision", "possible", "action", "nonzero", "large")


@lru_cache(maxsize=24)
def edges(width, size=N):
    """Boundary for each possible result of int(random()*width). Include actual rounding."""
    require(width in range(1, 5) and size >= width, "choice dimensions")
    cuts = [0]
    for k in range(1, width):
        start, end = 0, size
        while start < end:
            mid = (start+end)//2
            if int((mid/size)*width) < k:
                start = mid+1
            else:
                end = mid
        cuts.append(start)
    cuts.append(size)
    return tuple(cuts)


def interval(menu, action, size):
    if action not in menu:
        return 0, 0
    index = menu.index(action)
    cuts = edges(len(menu), size)
    return cuts[index], cuts[index+1]


def multiplicity(legal, m, r, observed, epsilon, reverse=False, *, size=N):
    """Joint match count and conditioning count. Draws are independent finite uniforms."""
    require(observed in legal and m and r and 0 < epsilon <= 1, "conditioned choice")
    if reverse and r != m:
        r = r[::-1]
    a, b = epsilon.as_integer_ratio()
    explore = (size*a+b-1)//b
    j, k = interval(legal, observed, size)
    x, y = interval(m, observed, size)
    u, v = interval(r, observed, size)
    both = explore*(k-j)+(size-explore)*max(0, min(y,v)-max(x,u))
    total = explore*(k-j)+(size-explore)*(y-x)
    require(0 < both <= total <= size**2, "compatible counts")
    return both, total


def bounds(split, mm, rm):
    """Envelope over independent compatible reassignments. Does not constrain one path."""
    a = (mm+rm)/2
    fixed = mm-rm
    return dict(mean_abs_E_upper=float(split*max(a, 1-a)),
                mean_D_lower=float(fixed-split*(1-rm)), mean_D_upper=float(fixed+split*rm))


def receipt(role, h, first, online, survival, column, numbers, den):
    """Compare onsets on the fixed record against those originally observed online."""
    for flag in ("greedy", "at_decision", "action"):
        actual = online["first"][flag]
        require(first[flag] == (actual if actual is not None and actual <= h else None),
                f"{role} h{h} {flag}")
    mm, mr, rm, rr = numbers
    require(column == (mm, rm), "independent M column")
    split = 1-survival
    seen = first["action"] is not None
    e = mm+rm-mr-rr
    require(seen or (mm == mr and rm == rr), "different data without an action split")
    flags = dict(greedy=first["greedy"] is not None, at_decision=first["at_decision"] is not None,
                 possible=bool(split), action=seen, nonzero=abs(e)*10**12 > 2*den,
                 large=abs(e)*20 >= 2*den)
    require(all(flags[a] or not flags[b] for a,b in zip(CHAIN, CHAIN[1:])), "non-nested conditions")
    require(bool(split) == (first["possible"] is not None), "first compatible split")
    return dict(first=first.copy(), flags=flags, split=float(split), match=float(survival),
                **bounds(split, Fraction(mm,den), Fraction(rm,den)))


def trace(grid, t, before, facts, events, exact, guard):
    """Q_MM and Q_RM are the only two rows needed until the first different action."""
    m, r = before.copy(), before.copy()
    m.update(facts[t].model)
    r.update(facts[t].source)
    src = facts[t].source.src
    g0 = 0 if m.best(src) != r.best(src) else None
    first = {k: dict(greedy=g0, at_decision=None, possible=None, action=None) for k in ROLES}
    survival = {k: Fraction(1) for k in ROLES}
    output = {k: {} for k in ROLES}
    tape = []
    for h in range(max(exact["main"])+1):
        if h % 64 == 0:
            guard()
        if h:
            n = t+h
            row = facts[n]
            s = row.real.src
            a = row.real.action
            chosen, left, options = m.act(n, s, row.draws)
            right = r.best(s)
            require((chosen, left, options) == (a, row.best, row.options), "M policy mismatch")
            if left != right:
                eps = max(.04, .28/(1+(n-1)/2000))
                for role in ROLES:
                    if h > max(exact[role]):
                        continue
                    f = first[role]
                    if f["at_decision"] is None:
                        f["at_decision"] = h
                    reverse = role == "reverse"
                    both, total = multiplicity(grid.options[s], left, right, a, eps, reverse)
                    if both < total:
                        if f["possible"] is None:
                            f["possible"] = h
                        survival[role] *= Fraction(both,total)
                    other, _, _ = r.act(n, s, row.draws, options if reverse else None)
                    if other != a and f["action"] is None:
                        require(both < total, "draw outside counted set")
                        f["action"] = h
            tape.append(row.packed(grid))
            for sample in (row.real, row.model):
                m.update(sample)
                r.update(sample)
                if first["main"]["greedy"] is None and m.best(sample.src) != r.best(sample.src):
                    for k in ROLES:
                        if h <= max(exact[k]):
                            first[k]["greedy"] = h
        if h in exact["main"]:
            column = grid.success(m), grid.success(r)
            for role in ROLES:
                if h not in exact[role]:
                    continue
                saved = events[role]
                output[role][str(h)] = receipt(role,h,first[role],saved,survival[role],
                                               column,exact[role][h],grid.denom)
                if h == max(exact[role]):
                    require(fingerprint(tape) == saved["tapes"]["M"] and
                            m.fingerprint() == saved["end_q"]["MM"] and
                            r.fingerprint() == saved["end_q"]["RM"], "ordered tape or final Q")
    return dict(t=t, **output)


def compute(job, grid, p, originals, refs, guard):
    before, facts, anchor = trajectory(grid, job["seed"], p["interventions"], guard)
    require(anchor == originals["main"]["result"]["anchor"], "different full C1 path")
    out = []
    for i, t in enumerate(p["interventions"]):
        events = {k: originals[k]["result"]["events"][i] for k in ROLES}
        targets = {k: refs[k]["result"]["exact"][i] for k in ROLES}
        exact = {k:{h:tuple(y) for h,*y in targets[k]["rows"]} for k in ROLES}
        for k in ROLES:
            require(t == targets[k]["t"] == events[k]["t"] and
                    list(exact[k]) == (p["horizons"] if k == "main" else [0,p["primary"]]),
                    "missing checkpoint")
        out.append(trace(grid,t,before[t],facts,events,exact,guard))
    return out


def summarize(data, p, count):
    out = {}
    for k in ROLES:
        out[k] = {}
        for h in (p["horizons"] if k == "main" else [0,p["primary"]]):
            rows = {pos: ev[k][str(h)] for pos,ev in data.items()}
            require(len(rows) == count, "missing match position")
            flags = Counter()
            for v in rows.values():
                flags.update(v["flags"])
                require(abs(v["split"]+v["match"]-1) <= p["tolerance"], "match probability")
            means = {field:fsum(v[field] for v in rows.values())/count for field in
                     ("split","mean_abs_E_upper","mean_D_lower","mean_D_upper")}
            out[k][str(h)] = dict(positions=count, counts=dict(flags), mean=means,
                large_cases={pos:r for pos,r in rows.items() if r["flags"]["large"]})
    return out


def run(verify):
    check_stop()
    p, lock = locked_plan()
    jobs = list(jobs_for(p, lock["design"]["selection"], "main"))
    meta = dict(study=lock["signature"], reference=fingerprint(identity(lock)), files=hashes(SOURCES))
    manifest = LOCAL/"manifest.json"
    grids = {k:Discrete(v) for k,v in read(ROOT/"config/maps.json").items()}
    with batch():
        if not verify:
            immutable(manifest, meta)
        require(read(manifest) == meta, "source mismatch")
    records, rows = [], {}
    longest = peak = 0.
    for job in jobs:
        with batch() as guard:
            originals, refs = {}, {}
            for role in ROLES:
                target = dict(job, role=role)
                originals[role] = read_original(target, lock)
                refs[role] = audit_record(record_path(AUDIT,target), target, meta["reference"])
                require(refs[role]["result"]["original"] == originals[role]["science"], "parent")
            parent = digest([meta, job, *(refs[k]["result"] for k in ROLES)])
            path = LOCAL/"cells"/(job_name(job)+".json")
            if not path.is_file() and not verify:
                start = utc_offset_time()
                result = compute(job, grids[job["map"]], p, originals, refs, guard)
                guard(probe=True)
                runtime = dict(started=start,seconds=guard.elapsed(),peak_mib=guard.peak)
                write(path, dict(job=job,parent=parent,result=result,runtime=runtime,
                                 checksum=digest([parent,result,runtime])))
            saved = read(path)
            result, timing = saved["result"], saved["runtime"]
            require(saved["job"] == job and saved["parent"] == parent and
                    saved["checksum"] == digest([parent,result,timing]) and
                    [v["t"] for v in result] == p["interventions"], "bad match receipt")
            longest, peak = max(longest,timing["seconds"]), max(peak,timing["peak_mib"])
            for record in result:
                key = f"{job['map']}/{job['seed']}/{record['t']}"
                require(key not in rows, "duplicate event")
                rows[key] = record
            records.append(digest([parent,result]))
    with batch() as guard:
        require(hashes(SOURCES) == meta["files"] and
                {f.stem for f in (LOCAL/"cells").glob("*.json")} == {job_name(j) for j in jobs},
                "incomplete match study")
        groups = summarize(rows,p,len(jobs)*3)
        doc = dict(post_hoc=True, design=meta, cells=digest(records), jobs=len(jobs), groups=groups)
        expected = dict(result=doc, sha256=digest(doc))
        summary = LOCAL/"summary.json"
        if not verify:
            immutable(summary,expected)
        require(read(summary) == expected, "different match data")
        guard(probe=True)
    check_stop()
    print(canonical(dict(signature=expected["sha256"],peak_mib=peak,longest=longest,
                         counts={k:{h:r["counts"] for h,r in x.items()} for k,x in groups.items()},
                         h128={k:rows["128"]["mean"] for k,rows in groups.items()})))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify",action="store_true")
    run(cli.parse_args().verify)
