"""Reconstruct alternate anchors and redraws from their public per-map checksums.

This supplemental verifier uses the integer transition graph and factual
prefixes, but reimplements both-arm sampling, physical cache replacement and
post-write replay without the collector's pairing helpers.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import CELLS, MARKS, address, read_panel
from lab.storage import canonical, digest, read
from tools.replication_design import label, loaded, schedule
from tools.trace_replication import reconstruction, verify_event
from tools.write_reference import Discrete, RING, key_for, replay, require, trajectory
from tools.write_runtime import batch, check_stop


def ranks(size, other, native, overflow):
    """Record a complete native call. Then read its finite word list from the beginning."""
    require(1 <= min(size,other) <= max(size,other) <= 3, "alternate menu size")
    words = []
    i = size
    while i >= size:
        words.append(native.getrandbits(32))
        i = words[-1] >> (32-size.bit_length())
    for word in words:
        j = word >> (32-other.bit_length())
        if j < other:
            return i,j
    j = other
    while j >= other:
        j = overflow.getrandbits(32) >> (32-other.bit_length())
    return i,j


def streams(seed, name, t, trial, records):
    """Check each pre-intervention word when recovering the native RNG boundary."""
    prefix = f"paid-write|{name}|{t}|{trial}|"
    behavior, source, native = [Random(key_for(seed,(prefix if trial else "")+k))
                                for k in ("behavior","source","alternative")]
    if not trial:
        for n, frame in enumerate(records[1:t+1],1):
            require(frame.draws == (behavior.random(),behavior.random()) and
                    frame.slot == source.randrange(min(n,RING)), "prefix draws or slot")
            require(tuple(native.getrandbits(32) for _ in frame.words) == frame.words, "prefix words")
    return behavior,source,native,Random(key_for(seed,prefix+"overflow"))


def initial(q, g, ticket, before):
    for cell, learner in q.items():
        learner.update(ticket.model if cell[0]=="M" else ticket.source)
    s = ticket.source.src
    resume = g.reset[ticket.real.dst]
    return dict(slot=ticket.slot, inserted=ticket.origin, real=g.data(ticket.real),
                reset=not g.is_live[ticket.real.dst], resume=list(g.states[resume]),
                original=g.data(ticket.source), proposed=g.data(ticket.model),
                bootstrap=dict(M=before.maximum(ticket.model), R=before.maximum(ticket.source)),
                before=before.row(s), M=q["MM"].row(s), R=q["RR"].row(s))


def histories(records, t):
    """Explicitly fill physical circular slots, including the pending real experience."""
    ring = [None]*RING
    for n in range(max(1,t-RING+1),t+1):
        ring[(n-1)%RING] = (n,records[n].real)
    paid = records[t]
    require(ring[paid.slot] == (paid.origin,paid.source), "ticket does not match ring")
    return ring[:],ring[:]


def charge(n, write):
    lost = int(write == "R")
    return dict(real=n,charged=n,used=n-lost,discarded=lost,replay_writes=lost,updates=2*n)


def run(g, prefix, facts, job, t, horizons, guard, *, trial=0, reverse=False):
    """M/R label order is fixed. R determines the word count for the switched anchor only."""
    require((trial or not reverse) and job["kind"] in ("anchor","future"), "pairing request")
    switched = job["kind"] == "anchor"
    require(switched == (not trial), "anchor and redraw IDs")
    q = {cell:prefix.copy() for cell in CELLS}
    mm,rr = q["MM"],q["RR"]
    ticket = facts[t]
    source = initial(q,g,ticket,prefix)
    states = [g.reset[ticket.real.dst]]*2
    rings = histories(facts,t)
    behavior, memory, native, overflow = streams(job["seed"],job["map"],t,trial,facts)
    first = dict.fromkeys(MARKS)
    if mm.best(ticket.source.src) != rr.best(ticket.source.src):
        first["greedy"] = 0
    tapes = [[],[]]
    counts = {}
    decision = None

    def apply(transitions):
        for key, table in q.items():
            table.update(transitions[int(key[1]=="R")])
        if switched and first["greedy"] is None and any(
                mm.best(edge.src) != rr.best(edge.src) for edge in transitions):
            first["greedy"] = h

    if 0 in horizons:
        counts[0] = [g.success(q[k]) for k in CELLS]
    for h in range(1,max(horizons)+1):
        if h%32 == 1:
            guard()
        n = t+h
        explore = behavior.random() < max(.04,.28/(1+(n-1)/2000))
        draw = behavior.random()
        best = [table.best(s) for table,s in zip((mm,rr),states,strict=True)]
        menus = [g.options[s] if explore else choices for s,choices in zip(states,best,strict=True)]
        a,b = (int(len(menu)*draw) for menu in menus)
        if reverse and menus[0] != menus[1]:
            b = len(menus[1])-1-b
        actions = (menus[0][a],menus[1][b])
        real = [g.rows[s][x] for s,x in zip(states,actions,strict=True)]
        # Save online residuals for the two insertion priorities before updating.
        priorities = []
        if switched:
            for edge,table in zip(real,(mm,rr),strict=True):
                maximum = table.maximum(edge)
                target = edge.reward if maximum is None else edge.reward+.97*maximum
                priorities.append(abs(target-table.row(edge.src)[edge.action]))
        apply(real)
        physical = (n-1)%RING
        for ring,item in zip(rings,real,strict=True):
            ring[physical] = (n,item)
        slot = memory.randrange(min(n,RING))
        inserted = n-((n-1-slot)%RING)
        require(all(r[slot][0]==inserted for r in rings), "cache replacement clock")
        sampled = [r[slot][1] for r in rings]
        options = [tuple(c for c in g.rows[m.src] if c!=m.action) for m in sampled]
        if switched:
            j,i = ranks(len(options[1]),len(options[0]),native,overflow)
        else:
            i,j = ranks(len(options[0]),len(options[1]),native,overflow)
            if reverse and options[0] != options[1]:
                j = len(options[1])-1-j
        model = [g.rows[m.src][choices[index]]
                 for m,choices,index in zip(sampled,options,(i,j),strict=True)]
        apply(model)
        require(all(learner.writes == 2*n for learner in q.values()), "update clock")
        if actions[0]!=actions[1] and first["action"] is None:
            require(states[0] == states[1], "different states before action split")
            first["action"] = h
            decision = dict(h=h,real=n,state=list(g.states[states[0]]),M=actions[0],R=actions[1],
                            best_M=list(best[0]),best_R=list(best[1]))
        if switched:
            for k in range(2):
                tapes[k].append([n,2*n-1,2*n,physical,g.data(real[k]),slot,inserted,
                                 g.data(sampled[k]),g.data(model[k])])
            status = [g.states[x.dst][-1] for x in real]
            markers = dict(visit=states[0]!=states[1], at_decision=states[0]==states[1] and best[0]!=best[1],
                           buffer=real[0]!=real[1], entry=real[0]!=real[1] or priorities[0]!=priorities[1],
                           source=sampled[0]!=sampled[1], model=model[0]!=model[1],
                           end=(status[0]=="live")!=(status[1]=="live"),status=status[0]!=status[1])
            for k,on in markers.items():
                if on and first[k] is None:
                    first[k] = h
        states = [x.dst if g.is_live[x.dst] else 0 for x in real]
        if h in horizons:
            counts[h] = [g.success(q[k]) for k in CELLS]
    result = dict(t=t,source=source,first=first,decision=decision)
    if switched:
        result.update(tapes={k:digest(tape) for k,tape in zip("MR",tapes,strict=True)},
                      end_q={k:table.fingerprint() for k,table in q.items()},
                      bills=[dict(h=k,M=charge(t+k,"M"),R=charge(t+k,"R")) for k in horizons],
                      checks=dict(self_updates=4*max(horizons),crossed_updates=4*max(horizons),
                                  backward_cells=4*len(horizons)))
    return result,counts


def duplicate(event, side):
    """The full same-write digest is determined by the corresponding native path."""
    e = event
    src = e["source"]
    return dict(t=e["t"],source=dict(src,M=src[side],R=src[side]),first=dict.fromkeys(MARKS),decision=None,
                tapes=dict.fromkeys("MR",e["tapes"][side]),end_q=dict.fromkeys(CELLS,e["end_q"][side*2]),
                points=[dict(h=y["h"],**dict.fromkeys(CELLS,y[side*2])) for y in e["points"]],
                bills=[dict(h=b["h"],M=b[side],R=b[side]) for b in e["bills"]],checks=e["checks"])


def rebuild(job, p, panels, guard):
    """Regenerate the original map fingerprint, including the two equal-write checksums."""
    name,seed = job["map"],job["seed"]
    switched = job["kind"]=="anchor"
    g = Discrete(read(ROOT/"config/maps.json")[name])
    before, facts, anchor = trajectory(g,seed,p["interventions"],guard)
    entries, original = [],[]
    observations = panels[job["kind"]]["events"]
    horizons = p["horizons"]
    for t in p["interventions"]:
        key = address(name,seed,t)
        candidate = observations[key]
        if switched:
            detail = replay(g,name,seed,t,before[t],facts,horizons,guard)
            ref = verify_event(detail,panels["main"]["events"][key],panels["reference"]["events"],key,g.denom,p)
            original.append(ref)
            alt,counts = run(g,before[t],facts,job,t,horizons,guard)
            require(alt["source"] == ref["source"] and [alt["first"][k] for k in MARKS]==candidate["first"],
                    "changed source or first divergence")
            alt["points"] = []
            for h,y in zip(horizons,candidate["y"],strict=True):
                require(all(abs(v/g.denom-x)<=p["tolerance"] for v,x in zip(counts[h],y,strict=True)),
                        "switched probability")
                alt["points"].append(dict(h=h,**dict(zip(CELLS,y,strict=True))))
            same = {side:digest(duplicate(e,side)) for side,e in (("M",ref),("R",alt))}
            shared = ref["tapes"]==alt["tapes"]
            require(shared == candidate["same_tapes"], "changed pairing label")
            entries.append(dict(t=t,terminal=ref["source"]["reset"],same=same,source=digest(alt["source"]),
                                alternate=digest(alt),same_tapes=shared,first=alt["first"],points=alt["points"]))
        else:
            values,splits,sources = [],[],set()
            h = p["primary"]
            for trial in range(job["first"],job["first"]+8):
                (a,x),(b,y) = (run(g,before[t],facts,job,t,[h],guard,trial=trial,reverse=rev)
                               for rev in (False,True))
                sources.update([digest(a["source"]),digest(b["source"])])
                require(x[h][::2]==y[h][::2], "M column changed")
                values.append([*x[h],y[h][1],y[h][3]])
                splits.append([a["first"]["action"],b["first"]["action"]])
            require(len(sources)==1 and candidate==dict(first=job["first"],rows=values,actions=splits),
                    "redraw identity, probabilities or splits")
            entries.append(dict(t=t,source=sources.pop(),actions=splits,rows={str(h):values}))
    if switched:
        tag,raw = reconstruction(p,seed,name,anchor,original)
        main = panels["main"]
        require(digest([main["signature"],tag,raw])==main["units"][label(tag)], "reference map digest")
        return dict(events=entries,source=digest(raw))
    return dict(seed=seed,map=name,first=job["first"],count=8,anchor=anchor,denominator=g.denom,
                overlap=False,events=entries)


def verify(kind, seed=None, *, progress=None):
    check_stop()
    spec,p,selected,sig = loaded()
    todo = [j for j in schedule(spec,selected,kind) if seed is None or j["seed"]==seed]
    require(todo and kind in ("anchor","future"), "unscheduled map")
    panels = {k:read_panel(k) for k in (("main","reference",kind) if kind=="anchor" else (kind,))}
    scores = []
    for i,job in enumerate(todo,1):
        with batch() as guard:
            expected = panels[kind]["units"][label(job)]
            payload = rebuild(job,p,panels,guard)
            actual = digest([sig,job,payload])
            require(actual == expected, "pairing map digest "+label(job))
            scores.append(actual)
            guard(probe=True)
            runtime = dict(seconds=guard.elapsed(),peak_mib=guard.peak)
        if progress:
            progress(i,len(todo),label(job),runtime)
    return dict(kind=kind,maps=len(scores),positions=3*len(scores),
                evaluated_probabilities=len(scores)*(48 if kind=="anchor" else 192),
                published_probabilities=len(scores)*(48 if kind=="anchor" else 144),
                same_write_digests=len(scores)*6 if kind=="anchor" else 0,serial_digest=digest(scores))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=["anchor","future"])
    parser.add_argument("--seed",type=int)
    args = parser.parse_args()

    def show(i,n,key,clock):
        if i==n or i==1 or i%24==0:
            print(f"{i}/{n} {key} {clock['seconds']:.2f}s",flush=True)

    print(canonical(verify(args.kind,args.seed,progress=show)))
