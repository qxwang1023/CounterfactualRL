"""Arithmetic sensitivity on the original tapes, using exact rational Q updates."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from math import fsum
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.runner import remaining
from lab.storage import canonical, digest, read, write
from lab.write_grid import job_for, job_name, jobs_for
from lab.write_records import hashes, locked_plan, record_path, verify_record
from tools.check_write_reference import AUDIT, audit_record, identity
from tools.write_reference import Discrete, ORDER, Table, require, replay, trajectory
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time
from tools.write_time_engine import forward

FOLDER = ROOT/"runs/020"
SOURCES = ("tools/check_write_precision.py","tools/write_time_engine.py","docs/write-precision.md")
CENTS = {-.01:-1, .99:99, -1.01:-101}
ZERO = Fraction()


class Rational:
    """Tuples are immutable, so different tables can share unchanged rows."""
    def __init__(self,graph):
        self.graph = graph
        self.values = {}

    def copy(self):
        other = Rational(self.graph)
        other.values = self.values.copy()
        return other

    def best_indices(self,s):
        if s not in self.values:
            return tuple(range(len(self.graph.options[s])))
        row = self.values[s]
        high = max(row)
        return tuple(i for i,v in enumerate(row) if v == high)

    def best(self,s):
        return tuple(self.graph.options[s][i] for i in self.best_indices(s))

    def update(self,edge):
        graph = self.graph
        s = edge.src
        actions = graph.options[s]
        i = actions.index(edge.action)
        row = self.values.get(s,(ZERO,)*len(actions))
        v = max(self.values.get(edge.dst,(ZERO,))) if graph.is_live[edge.dst] else ZERO
        before = row[i]
        # 11/20*Q + 9/20*(r + 97/100*V). Assemble one exact fraction per update.
        a,b = before.as_integer_ratio()
        c,d = v.as_integer_ratio()
        new_value = Fraction(1100*a*d+9*b*(CENTS[edge.reward]*d+97*c),2000*b*d)
        self.values[s] = (*row[:i], new_value, *row[i+1:])
        return i,new_value


class Contrast:
    def __init__(self, shadow, baseline):
        self.shadow = shadow
        self.baseline = baseline
        self.writes = self.greedy = self.actions = self.changed = 0
        self.delta = 0.
        self.bits = 0
        self.first_greedy = self.first_action = None

    def decision(self,record):
        s = record.real.src
        g = self.shadow.graph
        self.actions += 1
        require(record.best == self.baseline.best(s),"floating greedy set changed")
        explore = record.draws[0] < max(.04,.28/(1+(record.n-1)/2000))
        actual_menu = g.options[s] if explore else record.best
        require(actual_menu==record.options and
                actual_menu[int(record.draws[1]*len(actual_menu))]==record.real.action,
                "floating decision changed")
        menu = g.options[s] if explore else self.shadow.best(s)
        proposed = menu[int(record.draws[1]*len(menu))]
        if proposed != record.real.action:
            self.changed += 1
            if self.first_action is None:
                self.first_action = dict(n=record.n,state=list(g.states[s]),baseline=record.real.action,
                                         exact=proposed,options=list(menu),original=list(actual_menu))

    def update(self,n,stage,edge):
        i,v = self.shadow.update(edge)
        self.baseline.update(edge)
        self.writes += 1
        self.delta = max(self.delta,abs(float(v)-self.baseline.values[edge.src][i]))
        self.bits = max(self.bits,v.denominator.bit_length())
        if self.shadow.best_indices(edge.src) != self.baseline.best_indices(edge.src):
            self.greedy += 1
            if self.first_greedy is None:
                self.first_greedy = dict(n=n,stage=stage,state=list(self.shadow.graph.states[edge.src]),
                                         action=edge.action,baseline=list(self.baseline.best(edge.src)),
                                         exact=list(self.shadow.best(edge.src)))

    def report(self):
        return dict(writes=self.writes,greedy=self.greedy,decisions=self.actions,changed=self.changed,
                    largest_rounded_difference=self.delta,max_denominator_bits=self.bits,
                    first_greedy=self.first_greedy,first_action=self.first_action)


class FourTables:
    def __init__(self,graph,t,records,prefix,horizons):
        self.graph,self.t,self.horizons = graph,t,horizons
        self.prefix_ok = prefix[2]
        self.cells,self.points = {},[]
        for key in ORDER:
            pair = Contrast(prefix[0].copy(),prefix[1].copy())
            entry = records[t].model if key[0]=="M" else records[t].source
            pair.update(t,"intervention",entry)
            self.cells[key] = pair

    def __call__(self,h,tables,streams):
        if h:
            for key,pair in self.cells.items():
                record = streams[int(key[1]=="R")]
                if key[0] == key[1]:
                    pair.decision(record)
                pair.update(record.n,"real",record.real)
                pair.update(record.n,"model",record.model)
                for s in (record.real.src,record.model.src):
                    require(pair.baseline.values[s] == tables[key].values[s],"baseline TD mismatch")
        if h in self.horizons:
            y = []
            for key,pair in self.cells.items():
                require(pair.baseline.values == tables[key].values and
                        pair.baseline.writes == tables[key].writes, "float checkpoint")
                count = self.graph.success(pair.shadow)
                require(forward(self.graph,pair.shadow)==count, "fractional policy probability")
                y.append(count)
            ok = self.prefix_ok and all(not x.changed for x in self.cells.values())
            self.points.append(dict(h=h,rational=y,compatible=ok))

    def report(self,ordinary):
        for row in self.points:
            y = ordinary["numerator"][row["h"]]
            row["baseline"] = [y[k] for k in ORDER]
        return dict(t=self.t,prefix_ok=self.prefix_ok,points=self.points,
                    tables={k:q.report() for k,q in self.cells.items()})


def audit(graph,job,p,guard, *, parent=None,reference=None):
    seed,name = job["seed"],job["map"]
    before,records,anchor = trajectory(graph,seed,p["interventions"],guard)
    factual = Contrast(Rational(graph),Table(graph))
    prefixes = {}
    for r in records[1:]:
        if r.n % 48 == 0:
            guard()
        factual.decision(r)
        factual.update(r.n,"real",r.real)
        if r.n in before:
            require(factual.baseline.values == before[r.n].values, "changed intervention prefix")
            prefixes[r.n] = factual.shadow.copy(),factual.baseline.copy(),not factual.changed
        factual.update(r.n,"model",r.model)
    require(factual.baseline.fingerprint()==anchor["q"] and factual.writes==12000 and
            factual.actions==6000, "complete anchor")
    if parent is not None:
        require(anchor==parent["result"]["anchor"] and reference["original"]==parent["science"] and
                reference["denominator"] == graph.denom, "archived trajectory")
    events = []
    for i,t in enumerate(p["interventions"]):
        guard()
        observer = FourTables(graph,t,records,prefixes[t],p["horizons"])
        base = replay(graph,name,seed,t,before[t],records,p["horizons"],guard,observe=observer)
        event = observer.report(base)
        if parent is not None:
            raw = parent["result"]["events"][i]
            require(all(raw[k]==base[k] for k in ("source","decision","first","tapes","bills","end_q")),
                    "unmatched primary records")
            counts = [[x["h"],*x["baseline"]] for x in event["points"]]
            require(reference["exact"][i] == dict(t=t,rows=counts),"integer checkpoint drift")
        events.append(event)
    return dict(denominator=graph.denom,anchor=factual.report(),events=events,
                source=parent["science"] if parent else None)


def stamp(lock):
    return dict(files=hashes(SOURCES),study=lock["signature"],reference=digest(identity(lock)))


def bench():
    p,lock=locked_plan()
    setup=stamp(lock)
    maps=read(ROOT/"config/maps.json")
    for seed in p["timing"]:
        for name in p["maps"]:
            with batch() as guard:
                path=FOLDER/"timing"/f"{seed}-{name}.json"
                if not path.exists():
                    result=audit(Discrete(maps[name]),job_for("main",seed,name),p,guard)
                    guard(probe=True)
                    immutable(path,dict(setup=setup,seconds=guard.elapsed(),peak=guard.peak,
                                        bytes=len(canonical(result).encode())+2048))
                receipt=read(path)
                require(receipt["setup"]==setup and 0 < receipt["seconds"] < 150 and
                        receipt["peak"]<850,"arithmetic timing record")
            print(seed,name,receipt["seconds"],"s",receipt["peak"],"MiB",flush=True)


def select(available):
    p,lock=locked_plan()
    setup=stamp(lock)
    with batch() as guard:
        require(0 < available <= p["limits"]["added_bytes"] and not (FOLDER/"manifest.json").exists(),
                "available space or already selected")
        costs=[]
        for seed in p["timing"]:
            rows=[read(FOLDER/"timing"/f"{seed}-{name}.json") for name in p["maps"]]
            require(all(item["setup"]==setup and 0<item["seconds"]<150 and item["peak"]<850
                        for item in rows),"changed timing")
            costs.append({k:sum(item[k] for item in rows) for k in ("seconds","bytes")})
        limits=dict(bytes=.75*available,seconds=.75*remaining(ROOT,600))
        for n in (64,32,16,8,4):
            seeds=lock["design"]["selection"]["seeds"][:n]
            forecast={k:n*max(item[k] for item in costs)+pad
                      for k,pad in (("seconds",120),("bytes",1_000_000))}
            if len(seeds)==n and all(forecast[k] <= limits[k] for k in limits):
                d=dict(schema="paid-write-rational/1",post_hoc=True,frozen=utc_offset_time(),
                       setup=setup,training=seeds,forecast=forecast,limits=limits)
                guard()
                immutable(FOLDER/"manifest.json",dict(design=d,signature=digest(d)))
                print(canonical(dict(n=n,forecast=forecast,limits=limits)))
                return
        raise ValueError("insufficient reserve for rational audit")


def load():
    p,lock=locked_plan()
    spec=read(FOLDER/"manifest.json")
    d=spec["design"]
    require(digest(d)==spec["signature"] and d["setup"]==stamp(lock) and
            d["training"]==lock["design"]["selection"]["seeds"][:len(d["training"])],
            "precision specification")
    return p,lock,d,spec["signature"]


def jobs(p,d):
    return list(jobs_for(p,{"seeds":d["training"]},"main"))


def load_cell(path,job,sig,original):
    s=read(path)
    require(s["job"]==job and s["signature"]==sig and
            s["result"]["source"]==original["science"] and
            s["checksum"]==digest([sig,job,s["result"],s["runtime"]]),"precision record")
    return s


def effect(y,unit):
    mm,mr,rm,rr=y
    d = 2*(mm-rr)
    f = mm+mr-rm-rr
    e = d-f
    sign = lambda a: 0 if abs(a)*10**12 <= unit else (1 if a > 0 else -1)*(2 if 100*abs(a)>=unit else 1)
    return dict(gap=e,large=20*abs(e)>=unit,zero=sign(e)==0,direction=[sign(a) for a in (d,f,e)],
                opposite=d*f<0 and min(abs(d),abs(f))*100>=unit)


def summarize(rows,p):
    def table(cases):
        return dict(tables=len(cases),writes=sum(r["writes"] for r in cases),
                    decisions=sum(r["decisions"] for r in cases),different_greedy_rows=sum(r["greedy"] for r in cases),
                    changed_choices=sum(r["changed"] for r in cases),
                    tables_with_different_rows=sum(r["greedy"]>0 for r in cases),
                    tables_with_other_choices=sum(r["changed"]>0 for r in cases),
                    max_rounded_difference=max(r["largest_rounded_difference"] for r in cases),
                    max_denominator_bits=max(r["max_denominator_bits"] for r in cases))
    anchors=[r["anchor"] for _,r in rows]
    forks=[v for _,r in rows for e in r["events"] for v in e["tables"].values()]
    out={}
    for step,h in enumerate(p["horizons"]):
        flags=Counter()
        baseline,rational,change=[],[],[]
        largest=0.
        witness=None
        for job,r in rows:
            den=r["denominator"]
            for event in r["events"]:
                saved=event["points"][step]
                require(saved["h"]==h,"precision step")
                y,z=saved["baseline"],saved["rational"]
                x1,x2=effect(y,2*den),effect(z,2*den)
                diff=[abs(a-b)/den for a,b in zip(y,z,strict=True)]
                flags["positions"]+=1
                flags["compatible"]+=saved["compatible"]
                flags["changed_positions"]+=y!=z
                flags["changed_cells"]+=sum(a!=b for a,b in zip(y,z))
                flags["changed_compatible"]+=saved["compatible"] and y!=z
                for k in ("large","zero","direction","opposite"):
                    flags["changed_"+k]+=x1[k]!=x2[k]
                if max(diff)>largest:
                    largest=max(diff)
                    witness=dict(seed=job["seed"],map=job["map"],t=event["t"],cell=ORDER[diff.index(largest)],
                                 choices_compatible=saved["compatible"])
                baseline.append(abs(x1["gap"])/(2*den))
                rational.append(abs(x2["gap"])/(2*den))
                change.append(abs(x1["gap"]-x2["gap"])/(2*den))
        require(len(baseline)==3*len(rows),"unbalanced rational audit")
        out[str(h)]=dict(**flags,max_probability_difference=largest,witness=witness,
                       original_mean_abs_E=fsum(baseline)/len(baseline),
                       rational_mean_abs_E=fsum(rational)/len(rational),
                       mean_absolute_change=fsum(change)/len(change))
    factual=table(anchors)
    branches=table(forks)
    n=len(rows)*len(p["interventions"])
    require(factual["writes"]==12000*len(rows) and factual["decisions"]==6000*len(rows) and
            branches["writes"]==n*4*(1+2*max(p["horizons"])) and
            branches["decisions"]==n*2*max(p["horizons"]),"rational work count")
    return dict(anchors=factual,shadow=branches,intervention_writes=n*4,horizons=out)


def collect(*,verify_only=False,progress=None):
    p,lock,d,sig=load()
    tasks=jobs(p,d)
    rows,ids=[],[]
    seconds=peak=longest=0.
    maps=read(ROOT/"config/maps.json")
    for i,job in enumerate(tasks,1):
        with batch() as guard:
            original=verify_record(read(record_path(ROOT/"runs/012",job)),lock["signature"],job,p)
            target=record_path(FOLDER,job)
            if not target.exists() and not verify_only:
                start=utc_offset_time()
                ref=audit_record(record_path(AUDIT,job),job,d["setup"]["reference"])["result"]
                result=audit(Discrete(maps[job["map"]]),job,p,guard,parent=original,reference=ref)
                guard(probe=True)
                cost=dict(started=start,seconds=guard.elapsed(),peak_mib=guard.peak)
                write(target,dict(job=job,signature=sig,result=result,runtime=cost,
                                  checksum=digest([sig,job,result,cost])))
            s=load_cell(target,job,sig,original)
            ids.append(digest(s["result"]))
            rows.append((job,s["result"]))
            seconds+=s["runtime"]["seconds"]
            peak=max(peak,s["runtime"]["peak_mib"])
            longest=max(longest,s["runtime"]["seconds"])
        if progress:
            progress(job_name(job),i,len(tasks),s)
        if i % 8 == 0 or i <= 2:
            print(i,len(tasks),job_name(job),s["runtime"]["seconds"],flush=True)
    with batch() as guard:
        require({x.stem for x in (FOLDER/"cells").glob("*.json")}=={job_name(j) for j in tasks},
                "wrong precision grid")
        out=dict(signature=sig,units=len(rows),seeds=len(d["training"]),cells=digest(ids),
                 post_hoc=True,**summarize(rows,p))
        dest=FOLDER/"summary.json"
        doc=dict(result=out,sha256=digest(out))
        if not verify_only:
            immutable(dest,doc)
        require(read(dest)==doc,"precision analysis changed")
        guard(probe=True)
    print(canonical(dict(h128=out["horizons"]["128"],anchors=out["anchors"],shadow=out["shadow"],
                         units=len(rows),seconds=seconds,peak=peak,longest=longest)))
    check_stop()


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    actions=cli.add_subparsers(dest="action",required=True)
    actions.add_parser("bench")
    choice=actions.add_parser("select")
    choice.add_argument("--available-bytes",required=True,type=int)
    actions.add_parser("collect")
    actions.add_parser("verify")
    args=cli.parse_args()
    check_stop()
    if args.action=="bench":
        bench()
    elif args.action=="select":
        select(args.available_bytes)
    else:
        collect(verify_only=args.action=="verify")
    check_stop()
