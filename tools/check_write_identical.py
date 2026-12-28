"""Same-input acceptance on the complement of 019. No swapped M/R experiment."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.learn import Learning, Trainer
from lab.storage import canonical, digest, read, write
from lab.world import boards
from lab.write_fork import Arm, C1, check_trainer
from lab.write_grid import jobs_for, job_name, prefix
from lab.write_records import hashes, locked_plan, record_path, verify_record
from lab.write_replay import CELLS, run_event
from tools.check_write_equal import load as controls
from tools.write_reference import Discrete, Noise, alternate, fingerprint, origin, require, trajectory, RING
from tools.write_runtime import batch, check_stop, immutable, utc_offset_time

FOLDER = ROOT/".local/write-identical"
FILES = ("docs/write-acceptance.md","tools/check_write_identical.py","tools/write_reference.py")


def load():
    p, lock, spec, signature = controls()
    seeds = lock["design"]["selection"]["seeds"]
    rest = [s for s in seeds if s not in spec["training"]]
    require(len(rest)==32 and spec["training"]+rest==seeds,"expected complementary test")
    meta = dict(study=lock["signature"], other=signature, files=hashes(FILES), training=rest)
    return p,lock,meta,digest(meta)


def jobs(p,meta):
    return list(jobs_for(p,{"seeds":meta["training"]},"main"))


def native_r(graph, seed, t, table, facts, horizons, guard):
    """One learner. Skip no call. Advance its own three RNGs without a partner or overflow."""
    q = table.copy()
    rng = Noise(seed)
    history = [None]
    for n in range(1,t+1):
        if n%96==0:
            guard()
        recorded = facts[n]
        pair, slot = rng.pair(), rng.position(n)
        history.append(recorded.real)
        entry = history[origin(n,slot)]
        action,words = rng.choice.pick(alternate(graph,entry))
        require((pair,slot,entry,action,words)==(recorded.draws,recorded.slot,recorded.source,
                recorded.model.action,recorded.words),"single-arm prefix RNG")
    q.update(facts[t].source)
    state = graph.reset[facts[t].real.dst]
    tape = []
    success = {0:graph.success(q)}
    for offset in range(1,horizons[-1]+1):
        if offset%48==0:
            guard()
        n = t+offset
        a,_,_ = q.act(n,state,rng.pair())
        real = graph.rows[state][a]
        q.update(real)
        history.append(real)
        slot = rng.position(n)
        index = origin(n,slot)
        source = history[index]
        move,_ = rng.choice.pick(alternate(graph,source))
        model = graph.rows[source.src][move]
        q.update(model)
        require(q.writes==2*n,"single-arm count")
        tape.append([n,2*n-1,2*n,(n-1)%RING,graph.data(real),slot,index,
                     graph.data(source),graph.data(model)])
        if offset in horizons:
            success[offset] = graph.success(q)
        state = graph.reset[real.dst]
    return dict(tape=fingerprint(tape),q=q.fingerprint(),wins=success)


def audit_pair(item,side,p,ref,den):
    require(all(v is None for v in item["first"].values()) and item["decision"] is None,
            "same write diverged")
    require(set(item["tapes"].values())=={ref["tape"]} and
            set(item["end_q"].values())=={ref["q"]}, "different control trajectory")
    error = 0.
    for h,y,bill in zip(p["horizons"],item["points"],item["bills"],strict=True):
        n = item["t"]+h
        replayed = int(side=="R")
        expected = dict(real=n,charged=n,used=n-replayed,discarded=replayed,
                        replay_writes=replayed,updates=2*n)
        require(y["h"]==bill["h"]==h and bill["M"]==bill["R"]==expected, "control ledger")
        require(len({y[k] for k in CELLS})==1,"control outcome")
        error = max(error,abs(y["MM"]-ref["wins"][h]/den))
    require(error<=p["tolerance"] and (side!="M" or error==0),"control probability")
    return error


def compute(p,job,source,guard):
    seed,name = job["seed"],job["map"]
    graph = Discrete(read(ROOT/"config/maps.json")[name])
    pre, facts, anchor = trajectory(graph,seed,p["interventions"],guard)
    require(anchor==source["result"]["anchor"],"factual trajectory")
    trainer = Trainer(boards()[name],seed,Learning(**p["learning"]),C1)
    result = []
    for t,original in zip(p["interventions"],source["result"]["events"],strict=True):
        require(t==original["t"],"position")
        pending = prefix(trainer,t,guard)
        copy = Arm.copy_of(pending)
        r = native_r(graph,seed,t,pre[t],facts,p["horizons"],guard)
        m = dict(tape=original["tapes"]["M"],q=original["end_q"]["MM"],
                 wins={row["h"]:row["MM"] for row in original["points"]})
        receipt = dict(t=t,reset=pending.pending.sample.after.ended)
        for side,target,den in (("M",m,1),("R",r,graph.denom)):
            record = run_event(pending,name,seed,p["horizons"],guard,writes=(side,side),backwards=True)
            check_trainer(pending,copy)
            max_error = audit_pair(record,side,p,target,den)
            receipt[side] = dict(record=digest(record),native=digest(target),error=max_error)
        result.append(receipt)
    return dict(parent=source["science"],positions=result)


def collect(*, verify_only=False, progress=None):
    check_stop()
    p,lock,meta,sig = load()
    if not verify_only:
        locked_plan(training=True)
    schedule = jobs(p,meta)
    with batch():
        if not verify_only:
            immutable(FOLDER/"manifest.json",meta)
        require(read(FOLDER/"manifest.json")==meta,"different test identity")
    records = []
    longest = peak = maximum = 0.
    resets = 0
    for i,job in enumerate(schedule,1):
        with batch() as guard:
            raw = verify_record(read(record_path(ROOT/"runs/012",job)),lock["signature"],job,p)
            path = record_path(FOLDER,job)
            if not path.exists() and not verify_only:
                start = utc_offset_time()
                result = compute(p,job,raw,guard)
                guard(probe=True)
                cost = dict(started=start,seconds=guard.elapsed(),peak_mib=guard.peak)
                write(path,dict(job=job,signature=sig,result=result,runtime=cost,
                                checksum=digest([sig,job,result,cost])))
            saved = read(path)
            data,timing = saved["result"],saved["runtime"]
            require(saved["job"]==job and saved["signature"]==sig and data["parent"]==raw["science"]
                    and saved["checksum"]==digest([sig,job,data,timing]),"invalid control receipt")
            require([r["t"] for r in data["positions"]]==p["interventions"],"omission")
            records.append(digest(data))
            for unit in data["positions"]:
                require(unit["M"]["error"]==0 and unit["R"]["error"]<=p["tolerance"],"mismatch")
                maximum = max(maximum,unit["R"]["error"])
                resets += unit["reset"]
            longest,peak = max(longest,timing["seconds"]),max(peak,timing["peak_mib"])
        if progress:
            progress(job_name(job),i,len(schedule),saved)
        if i%6==0:
            print(i,len(schedule),job_name(job),timing["seconds"],flush=True)
    with batch():
        require({p.stem for p in (FOLDER/"cells").glob("*.json")}=={job_name(j) for j in schedule}
                and hashes(FILES)==meta["files"],"changed control set")
        events = len(schedule)*len(p["interventions"])
        data = dict(signature=sig,units=len(schedule),positions=events,same_controls=2*events,
                    resets=resets,tick_checks=2*events*max(p["horizons"]),records=digest(records),
                    r_integer_checks=events*len(p["horizons"]),max_error=maximum)
        summary = dict(result=data,sha256=digest(data))
        if not verify_only:
            immutable(FOLDER/"summary.json",summary)
        require(read(FOLDER/"summary.json")==summary,"different QA receipts")
    check_stop()
    print(canonical(dict(**data,longest=longest,peak_mib=peak)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("collect","verify"))
    collect(verify_only=cli.parse_args().action=="verify")
