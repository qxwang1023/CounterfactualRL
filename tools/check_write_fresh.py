"""Fix the observed lock contrast once, then compare with 128 independently labelled futures."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read
from lab.write_grid import job_for
from lab.write_records import hashes, record_path
from lab.write_view import DISPLAY, envelope
from tools.check_write_conditioning import read_unit, summary
from tools.check_write_estimates import bootstrap, sample_indices
from tools.check_write_reference import AUDIT, audit_record, identity, read_original
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable
from tools.write_stress import FOLDER, SIZE, load

SOURCES = ("docs/write-fresh.md", "tools/check_write_fresh.py", "tools/check_write_conditioning.py",
           "tools/check_write_estimates.py")
OUT = ROOT/".local/write-fresh/summary.json"
ROLES = ("main", "reverse")
FIXED = ("FM", "FR", "F", "D", "zero")
LOSSES = ("original", "fresh", "mean")
COUNTS = ("material", "eligible", "opposite", "miss", "large")


def fixed(row):
    mm, mr, rm, rr = row
    return dict(FM=2*(mm-rm), FR=2*(mr-rr), F=mm+mr-rm-rr, D=2*(mm-rr), zero=0)


def losses(original, x, trials, unit):
    n = len(trials)
    require(n >= 2 and max(abs(x),abs(original),max(map(abs,trials))) <= unit, "effect scale")
    errors = [abs(d-x) for d in trials]
    material = sum(abs(d)*100 >= unit for d in trials)
    eligible = material if abs(x)*100 >= unit else 0
    opposite = sum(d*x < 0 and abs(d)*100 >= unit for d in trials) if eligible else 0
    ans = dict(original=n*abs(original-x), fresh=sum(errors), mean=abs(sum(trials)-n*x),
               material=material, eligible=eligible, opposite=opposite, miss=material-eligible,
               large=sum(20*e >= unit for e in errors))
    require(ans["mean"] <= ans["fresh"] and opposite <= eligible, "loss accounting")
    return ans


def group(values, draws, seeds, n, unit, guard):
    positions = len(seeds)*9
    qty = positions*n
    scale = qty*unit
    result = {}
    memory = {}
    def report(numbers):
        values = tuple(numbers)
        if values not in memory:
            memory[values] = dict(mean=sum(values)/scale, ci95=bootstrap(values,draws,scale,guard))
        return memory[values]
    for key in FIXED:
        guard()
        tables = [values[s,key] for s in seeds]
        require(all(r["positions"] == 9 for r in tables), "unequal training seed weight")
        counts = {name:sum(r[name] for r in tables) for name in COUNTS}
        result[key] = dict(counts=counts, **{j:report([r[j] for r in tables]) for j in LOSSES})
        for ref in ("D","zero"):
            if ref != key:
                result[key]["minus_"+ref] = {
                    j:report([values[s,key][j]-values[s,ref][j] for s in seeds])
                    for j in ("fresh","mean")}
    require(result["D"]["original"]["mean"] == 0, "own effect control")
    require(len({r["counts"]["material"] for r in result.values()}) == 1, "changing outcome")
    return dict(seeds=len(seeds), positions=positions, trials=qty, comparisons=result)


def run(verify=False):
    check_stop()
    with batch() as guard:
        p,lock,spec,sig = load()
        snapshot = envelope(ROOT/"config"/DISPLAY)
        display = snapshot["body"]
        require(display["signature"] == lock["signature"], "wrong view")
        seeds = spec["training"]
        samples = dict(all=seeds, planned=seeds[::p["secondary"]["replicate_stride"]])
        n,h = spec["repeats"],p["primary"]
        require((n,h,len(seeds),len(samples["planned"])) == (128,128,64,16), "coverage")
        earlier = summary(FOLDER/"analysis/h128.json")
        ref = digest(identity(lock))
        meta = dict(study=lock["signature"], reference=ref, future=sig, sources=hashes(SOURCES),
                    display=snapshot["sha256"], h=h, trials=n)
        denominators = {k:600**display["maps"][k]["limit"] for k in p["maps"]}
        unit = 2*max(denominators.values())
        by_seed = {k:defaultdict(Counter) for k in ROLES}
        identities, parents = [], []
    for seed in seeds:
        for name in p["maps"]:
            with batch() as guard:
                den = denominators[name]
                factor = unit//(2*den)
                fitted = {}
                for role in ROLES:
                    job = job_for(role,seed,name)
                    original = read_original(job,lock)
                    data = audit_record(record_path(AUDIT,job),job,ref)["result"]
                    require(data["denominator"] == den and original["science"] == data["original"],
                            "different first sample")
                    parents.append(digest(data))
                    for e in data["exact"]:
                        y, = (r[1:] for r in e["rows"] if r[0] == h)
                        fitted[role,e["t"]] = fixed([k*factor for k in y])
                targets = defaultdict(list)
                for start in range(1,n+1,SIZE):
                    guard()
                    entries,sha = read_unit(seed,name,start,sig,den,p,display["events"])
                    identities.append(sha)
                    for e in entries:
                        a,b = (targets[k,e["t"]] for k in ROLES)
                        require(len(a)==len(b)==start-1,"path order")
                        for mm,_,_,rr,_,other in e["rows"][str(h)]:
                            a.append(2*factor*(mm-rr))
                            b.append(2*factor*(mm-other))
                for t in p["interventions"]:
                    require(fitted["main",t]["FM"] == fitted["reverse",t]["FM"], "M lock changed")
                    for role,side in zip(ROLES,("primary","reverse")):
                        frozen = fitted[role,t]
                        observed = targets[role,t]
                        require(len(observed) == n, "missing paired future")
                        recorded = earlier["positions"][f"{name}/{seed}/{t}"][side]
                        require(abs(sum(observed)/(unit*n)-recorded["D"]) < p["tolerance"],
                                "fresh D on wrong scale")
                        for x in FIXED:
                            r = losses(frozen["D"],frozen[x],observed,unit)
                            by_seed[role][seed,x].update(r,positions=1)
    require(digest(identities) == earlier["cells"] and earlier["signature"] == sig, "path identity")
    out = {role:{} for role in ROLES}
    for label,chosen in samples.items():
        with batch() as guard:
            draws = sample_indices(p,chosen,guard)
        for role in ROLES:
            with batch() as guard:
                out[role][label] = group(by_seed[role],draws,chosen,n,unit,guard)
    with batch() as guard:
        primary = out["main"]["all"]["comparisons"]
        known = summary(ROOT/"runs/012/analysis/main.json")["stats"]["groups"][str(h)]["all"]
        for x,y in (("F","abs_E"),("FM","abs_EM"),("FR","abs_ER"),("zero","abs_D")):
            audit = primary[x]["original"]
            require(abs(audit["mean"]-known["mean"][y]) < p["tolerance"] and
                    all(abs(a-b) <= p["tolerance"] for a,b in zip(audit["ci95"],known["ci95"][y],
                                                                 strict=True)), "original:"+x)
        require(hashes(SOURCES) == meta["sources"], "analysis changed")
        summary_doc = dict(post_hoc=True, meta=meta, original=digest(parents),
                           continuations=digest(identities), groups=out)
        receipt = dict(result=summary_doc, sha256=digest(summary_doc))
        if not verify:
            immutable(OUT,receipt)
        require(read(OUT)==receipt, "different fresh transfer data")
        guard(probe=True)
    check_stop()
    print(canonical(dict(signature=receipt["sha256"],main={k:{j:v[j]["mean"] for j in LOSSES}
                                                           for k,v in primary.items()})))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify",action="store_true")
    run(cli.parse_args().verify)
