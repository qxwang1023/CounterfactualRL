"""Reconstruct all dense frames for the four examples using the original environment."""
from __future__ import annotations

import argparse
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.learn import Learning, Trainer, observe
from lab.storage import canonical, digest, read
from lab.world import WON, boards, initial, step
from lab.write_fork import C1, copy_q, q_key
from lab.write_grid import jobs_for, prefix
from lab.write_records import hashes, record_path, verify_record
from lab.write_replay import CELLS, collect, diagnose, forecast, row_at, state_key, top
from lab.write_view import DISPLAY, envelope, event_key
from tools.check_write_time import FOLDER, load, load_cell
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable

OUT = ROOT/".local/write-windows"
FILES = ("docs/write-windows.md","tools/check_write_windows.py")
NEAR = (127,128,129)


class Exact:
    """Breadth-first states from the native step function, then reverse evaluation by layer."""
    def __init__(self, start):
        states = [start]
        index = {start:0}
        edges = []
        self.scale = 600**start.left
        for s in states:
            if s.ended:
                continue
            menu = observe(s).actions
            children = {}
            for a in menu:
                child = step(s,a).after
                require(child.left+1==s.left,"time-in-state")
                if child not in index:
                    index[child] = len(states)
                    states.append(child)
                children[a] = index[child]
            require(12%len(menu) == 0 and all(k>index[s] for k in children.values()),"invalid layer")
            edges.append((index[s],q_key(s),children))
        self.rules = edges[::-1]
        self.ends = [600**s.left if s.status==WON else 0 for s in states]

    def numerator(self,q):
        require(q.params.clock=="exact","wrong clock")
        future = self.ends.copy()
        for node,key,children in self.rules:
            row = q.rows.get(key)
            total = sum(future[i] for i in children.values())
            if row is None:
                future[node] = 600*total//len(children)
                continue
            high = max(row.values())
            best = [future[children[a]] for a,v in row.items() if v==high]
            require(588%len(best)==0 and len(row)==len(children),"preference support")
            future[node] = 12*total//len(children)+588*sum(best)//len(best)
        require(0<=future[0]<=self.scale,"success count")
        return future[0]


def charge(q, sample):
    s,a = sample.state,sample.action
    old = row_at(q,s)[a]
    best = top(q,s)
    v = None if sample.after.ended else max(row_at(q,sample.after).values())
    target = sample.reward+.97*(v or 0.)
    q.update(sample)
    new = row_at(q,s)[a]
    require(old+.45*(target-old)==new, "TD arithmetic")
    return dict(s=state_key(s),action=a,old=old,new=new,best_before=list(best),
                best_after=list(top(q,s)),target=target,reward=sample.reward,
                next_max=v,next=state_key(sample.after),update_number=q.updates)


def native(name,seed,t,p,saved,window):
    with batch() as guard:
        board = boards()[name]
        start = initial(board)
        graph = Exact(start)
        trainer = Trainer(board,seed,Learning(**p["learning"]),C1)
        pending = prefix(trainer,t,guard)
        source, left, right = collect(pending,name,seed,p["horizons"],guard)
        ordinary = diagnose(pending,source,left,right,p["horizons"],guard,backwards=True)
        require(all(ordinary[k]==saved[k] for k in
                ("t","source","first","decision","points","tapes","end_q","bills")), "original rollouts")
        target = {**{tag:left for tag in ("MM","RM")}, **{tag:right for tag in ("MR","RR")}}
        q = {k:copy_q((left if k[0]=="M" else right).tables[0]) for k in CELLS}
        require(window["action"]==saved["first"]["action"] and window["t"]==t,"action onset")
        labels = {*NEAR, window["action"]}
        examples = {(r["h"],r["stage"]):r for r in window["examples"]}
        seen = 0
        rows, export, delta = [], [], 0.
    for begin in range(0,513,32):
        with batch() as guard:
            for h in range(begin,min(begin+32,513)):
                for phase in (("real","model") if h else ("initial",)):
                    guard()
                    updates = {}
                    counts = []
                    for k in CELLS:
                        if h:
                            tick = target[k].ticks[h-1]
                            item = tick.real.sample if phase=="real" else tick.query.answer
                            updates[k] = charge(q[k],item)
                            require(q[k].updates == 2*(t+h)-(phase=="real"),"Q update number")
                        count = graph.numerator(q[k])
                        counts.append(count)
                        if h in labels:
                            floating = forecast(q[k],start,backwards=True)
                            delta = max(delta,abs(floating-count/graph.scale))
                    if (h,phase) in examples:
                        old = examples[h,phase]
                        require(counts == old["counts"] and set(old["updates"]) == set(updates),
                                "dense check")
                        for k,entry in old["updates"].items():
                            require(all(updates[k][f]==value for f,value in entry.items()),"saved Q change")
                        seen += 1
                    rows.append(counts)
                    if h in labels:
                        mm,mr,rm,rr = counts
                        export.append(dict(h=h,stage=phase,updates=updates,
                                           values={k:n/graph.scale for k,n in zip(CELLS,counts)},
                                           E=(mm+rm-mr-rr)/(2*graph.scale)))
    with batch():
        require(len(rows)==1025 and seen==len(examples) and digest(rows)==window["series_sha256"],
                "full series or stored frame")
        require(delta <= p["tolerance"] and
                all(digest(q[k].values())==saved["end_q"][k] for k in CELLS),"precision or final Q")
    return dict(key=event_key(name,seed,t),max_error=delta,frames=len(rows),matched=seen,
                sample=export,sha256=digest(rows))


def accounting(rows,known,focus,tol=1e-12):
    """Contributions to changes in the reported mean. Same divisor including the focus."""
    n = len(rows)
    require(focus in rows and all(len(a)==3 for a in rows.values()),"window coverage")
    levels = [fsum(abs(v[i]) for v in rows.values())/n for i in range(3)]
    require(all(abs(levels[i]-known[str(h)]["abs_E"])<=tol for i,h in enumerate(NEAR)),
            "reported means changed")
    out = {}
    for i in (1,2):
        delta = {k:abs(v[i])-abs(v[i-1]) for k,v in rows.items()}
        rest = fsum(v for k,v in delta.items() if k!=focus)/n
        contribution = delta[focus]/n
        change = levels[i]-levels[i-1]
        require(abs(contribution+rest-change)<=tol,"additive changes")
        out[str(NEAR[i])] = dict(change=change,focus=contribution,rest=rest,
                                  increase=sum(x>tol for x in delta.values()),
                                  decrease=sum(x < -tol for x in delta.values()),
                                  largest=max(sorted(delta),key=lambda k:abs(delta[k])))
    return dict(positions=n,focus=focus,mean=levels,step=out)


def run(verify):
    check_stop()
    with batch():
        p,lock,design,sig = load()
        data = envelope(ROOT/"config"/DISPLAY)["body"]
        require(data["signature"]==lock["signature"] and
                sorted(design["full"])==sorted(design["training"]),
                "need the full time series")
        selected = data["examples"]
        require(set(selected.values())==set(design["examples"]) and
                selected["largest"]=="short/610015/1500","wrong illustrations")
        info = read(FOLDER/"summary.json")
        require(digest(info["result"])==info["sha256"] and info["result"]["signature"]==sig,
                "dense summary")
        meta = dict(study=lock["signature"], time=info["sha256"], source=hashes(FILES),post_hoc=True)
        jobs = list(jobs_for(p,lock["design"]["selection"],"main"))
    values, ids, results = {}, [], {}
    for job in jobs:
        with batch():
            rec = load_cell(record_path(FOLDER,job),job,sig)["result"]
            ids.append(digest(rec))
            require([r["t"] for r in rec["events"]] == p["interventions"], "intervention order")
        for i,row in enumerate(rec["events"]):
            key = event_key(job["map"],job["seed"],row["t"])
            require(key not in values,"duplicate position")
            values[key] = row["neighborhood"]
            if key not in selected.values():
                continue
            with batch():
                reference = verify_record(read(record_path(ROOT/"runs/012",job)),lock["signature"],job,p)
                require(rec["original"]==reference["science"], "stale example")
                path = OUT/(key.replace("/","-")+".json")
            if not verify and not path.exists():
                body = native(job["map"],job["seed"],row["t"],p,reference["result"]["events"][i],row)
                with batch():
                    immutable(path,dict(result=body,checksum=digest([meta,body])))
            with batch():
                saved = read(path)
                body = saved["result"]
                require(saved["checksum"]==digest([meta,body]) and body["key"]==key and
                        body["sha256"]==row["series_sha256"],"wrong window receipt")
                results[key] = dict(sha256=digest(body),max_error=body["max_error"],frames=body["frames"])
    with batch():
        require(set(results)==set(selected.values()) and digest(ids)==info["result"]["cells"] and
                hashes(FILES)==meta["source"],"incomplete native verification")
        change = accounting(values,info["result"]["all"]["sensitivity"],selected["largest"])
        report = dict(meta=meta,cases=results,changes=change,cells=4*sum(v["frames"] for v in results.values()))
        expected = dict(result=report,sha256=digest(report))
        if not verify:
            immutable(OUT/"summary.json",expected)
        require(read(OUT/"summary.json")==expected,"window validation changed")
    check_stop()
    print(canonical(report))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify",action="store_true")
    run(cli.parse_args().verify)
