"""Post hoc, exact accounting of single-tape errors and seed influence in the 016 grid."""
from __future__ import annotations

import argparse
import binascii
from collections import Counter, defaultdict
from pathlib import Path
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.storage import canonical, digest, read, write
from lab.write_records import hashes
from lab.write_view import event_key, payload, measure
from tools.write_reference import require
from tools.write_runtime import batch, check_stop
from tools.write_stress import FOLDER, SIZE, load

SOURCES = ("docs/write-conditioning.md","tools/check_write_conditioning.py")
DEST = FOLDER/"analysis/conditioning.json"
ARMS = ("primary","reverse")
METRICS = ("D","FM","FR","F","E","abs_E","abs_EM","abs_ER","cancel","abs_mean_E")
FLAGS = ("large","opposite","zero_E","positive_D","negative_D","missM","missR","missF",
         "hidden","hidden_large","any_single_large","material_cancel","action")
CHECK = ("D","F","E","abs_E","abs_mean_E","large","opposite","zero_E","positive_D","negative_D","action")


def unpack(blob, denominator, count):
    """Independent decoder. Each row stores six unsigned little-endian numerators."""
    width = 1
    while 256**width <= denominator:
        width += 1
    length = width*6*count
    decoder = zlib.decompressobj()
    block = decoder.decompress(binascii.a2b_base64(blob,strict_mode=True), length+1)
    require(len(block) == length and decoder.eof and not decoder.unused_data,"compressed data")
    values = []
    for offset in range(0,length,width):
        # Read numerators without the production decoder or its int.from_bytes.
        total = 0
        for byte in reversed(block[offset:offset+width]):
            total = 256*total+byte
        require(0 <= total <= denominator,"unpacked probability")
        values.append(total)
    return [values[i:i+6] for i in range(0,len(values),6)]


def read_unit(seed,name,first,signature,den,p,expected):
    path = FOLDER/"cells"/f"{seed}-{name}-{first:03d}.json"
    s = read(path)
    require(s["signature"] == signature and
            digest([signature,s["result"],s["runtime"]]) == s["checksum"],"raw unit identity")
    block = s["result"]["compact"]
    require((block["seed"],block["map"],block["first"],block["count"],block["denominator"]) ==
            (seed,name,first,SIZE,den),"conditional identity")
    require([e["t"] for e in block["events"]] == p["interventions"],"ordered positions")
    for e in block["events"]:
        key = event_key(name,seed,e["t"])
        require(e["source"] == digest(expected[key]["source"]) and len(e["actions"]) == SIZE,
                "source identity")
        require(set(e["rows"]) == set(map(str,p["horizons"][1:])),"missing horizon")
        e["rows"] = {k:unpack(v,den,SIZE) for k,v in e["rows"].items()}
    sha = digest(block)
    require(sha == s["result"]["integer_sha256"],"decompression digest")
    return block["events"],sha


def position(values, actions, unit):
    """Use twice the largest board denominator as a common integer unit."""
    sums = dict.fromkeys(METRICS+FLAGS,0)
    abs_errors, tails = [], []
    for (mm,mr,rm,rr),split in zip(values,actions,strict=True):
        d, fm, fr = 2*(mm-rr), 2*(mm-rm), 2*(mr-rr)
        em, er = 2*(rm-rr), 2*(mm-mr)
        f, e = (fm+fr)//2, (em+er)//2
        cancel = (abs(em)+abs(er))//2-abs(e)
        require(e == d-f and cancel == (min(abs(em),abs(er)) if em*er < 0 else 0),"error identity")
        for k,v in zip(METRICS[:-1],(d,fm,fr,f,e,abs(e),abs(em),abs(er),cancel),strict=True):
            sums[k] += v
        big = abs(e)*20 >= unit
        hidden = max(abs(fm),abs(fr))*10**12 <= unit and abs(d)*100 >= unit
        flags = (big, min(abs(d),abs(f))*100 >= unit and d*f < 0, abs(e)*10**12 <= unit,
                 d*100 >= unit, d*100 <= -unit, abs(fm)*100 < unit <= abs(d)*100,
                 abs(fr)*100 < unit <= abs(d)*100, abs(f)*100 < unit <= abs(d)*100, hidden,
                 hidden and abs(d)*20 >= unit, max(abs(em),abs(er))*20 >= unit, cancel*100 >= unit,split)
        for k,v in zip(FLAGS,flags,strict=True):
            sums[k] += int(v)
        abs_errors.append(abs(e))
        tails.append(big)
    sums["abs_mean_E"] = abs(sums["E"])
    require(sums["abs_mean_E"] <= sums["abs_E"], "order of absolute values")
    return sums,abs_errors,tails


def estimates(rows,n,unit):
    require(n > 0,"empty average")
    return {k:rows[k]/(n*unit if k in METRICS else n) for k in METRICS+FLAGS}


def distribution(values):
    """Type 7 empirical quantiles of the descriptive grid estimates."""
    ordered = sorted(values)
    def q(percent):
        left,rem = divmod((len(values)-1)*percent,100)
        return ordered[left] if not rem else (ordered[left]*(100-rem)+ordered[left+1]*rem)/100
    return {str(p):q(p) for p in (0,5,25,50,75,95,100)}


def influence(totals, scale, focal):
    largest = min(totals,key=lambda k:(-totals[k],k))
    total = sum(totals.values())
    n = len(totals)
    def describe(s):
        return dict(seed=s,mean=totals[s]/scale,rank=1+sum(v>totals[s] for v in totals.values()),
                    share=totals[s]/total if total else None,
                    without=(total-totals[s])/(scale*(n-1)))
    return dict(focal=describe(focal),largest=describe(largest),
                leave_one_range=[(total-max(totals.values()))/(scale*(n-1)),
                                 (total-min(totals.values()))/(scale*(n-1))])


class Grid:
    def __init__(self,seeds,planned,h,K,unit,top):
        self.seeds,self.planned,self.top = seeds,planned,top
        self.k,self.h,self.unit = K,h,unit
        self.by_seed = defaultdict(Counter)
        self.by_map = defaultdict(Counter)
        self.abs_sums = {s:[0]*K for s in seeds}
        self.tails = [0]*K
        self.origins = set()
        self.examples = {}

    def add(self, seed, name, key, rows, times, checker, original):
        sums,errors,tails = position(rows,times,self.unit)
        require(len(errors) == self.k and key not in self.origins, "wrong repetition coverage")
        self.origins.add(key)
        means = estimates(sums,self.k,self.unit)
        require(all(abs(means[k]-checker[k]) <= 1e-12 for k in CHECK),
                "conditional mismatch "+key)
        self.by_seed[seed].update(sums)
        self.by_map[name].update(sums)
        for i,e in enumerate(errors):
            self.abs_sums[seed][i] += e
            self.tails[i] += tails[i]
        if seed == self.top:
            self.examples[key] = dict(factual=measure(original),conditional=means)
        return tails

    def result(self):
        require(len(self.origins) == 9*len(self.seeds) and len(self.examples) == 9,"incomplete seed grid")
        amount = {seed:sum(row) for seed,row in self.abs_sums.items()}
        require(all(s == self.by_seed[k]["abs_E"] for k,s in amount.items()),"different ordering")
        draws,leaders,shares,exceeds = [],Counter(),[],0
        for i in range(self.k):
            values = {s:v[i] for s,v in self.abs_sums.items()}
            stats = influence(values,9*self.unit,self.top)
            total,scale = sum(values.values()),len(self.origins)*self.unit
            draws.append(total/scale)
            exceeds += total*100 > scale
            if total:
                leaders[stats["largest"]["seed"]] += 1
                shares.append(stats["focal"]["share"])
        def summary(selected):
            data = Counter()
            for s in selected:
                data.update(self.by_seed[s])
            n = len(selected)*9*self.k
            return dict(n=n,mean=estimates(data,n,self.unit),counts={k:data[k] for k in FLAGS})
        overall = summary(self.seeds)
        require(sum(self.tails) == overall["counts"]["large"], "incorrect tail grid")
        return dict(all=overall,planned=summary(self.planned),
                    extension=summary([s for s in self.seeds if s not in self.planned]),
                    maps={k:estimates(v,len(self.seeds)*3*self.k,self.unit) for k,v in self.by_map.items()},
                    seed_influence=influence(amount,9*self.k*self.unit,self.top),
                    seeds={str(s):estimates(self.by_seed[s],9*self.k,self.unit) for s in self.seeds},
                    focal_positions=self.examples,
                    labels=dict(paths=self.k,mean_abs_E=distribution(draws),above_line=exceeds,
                        large_count=distribution(self.tails),focal_leads=leaders[self.top],
                        undefined=self.k-len(shares),focal_share=distribution(shares) if shares else None,
                        most_often_largest=[list(pair) for pair in
                                            sorted(leaders.items(),key=lambda x:(-x[1],x[0]))[:5]]))


def summary(path):
    body = read(path)
    require(body["sha256"] == digest(body["result"]),"stale summary")
    return body["result"]


def run(verify):
    check_stop()
    with batch() as guard:
        p,lock,d,sig = load()
        view = payload()
        seeds,horizons,n = d["training"],d["horizons"],d["repeats"]
        require(p["primary"] == 128 and n == 128 and horizons == [16,128,512],"unexpected design")
        prior = summary(ROOT/"runs/014/analysis/future.json")
        earlier = {h:summary(FOLDER/"analysis"/f"h{h}.json") for h in horizons}
        top = view["groups"]["128"]["all"]["largest"]["seed"]
        require(top == 610015 and all(z["signature"] == sig for z in earlier.values()), "wrong design")
        planned = seeds[::p["secondary"]["replicate_stride"]]
        units = {m:600**view["maps"][m]["limit"] for m in p["maps"]}
        denom = max(units.values())
        grids = {(h,side):Grid(seeds,planned,h,n,2*denom,top) for h in horizons for side in ARMS}
        transitions = {h:Counter() for h in horizons}
        ids = []
        code = hashes(SOURCES)
    for seed in seeds:
        for name in p["maps"]:
            with batch() as guard:
                series, actions = defaultdict(list),defaultdict(list)
                for first in range(1,n+1,SIZE):
                    guard()
                    events,sha = read_unit(seed,name,first,sig,units[name],p,view["events"])
                    ids.append(sha)
                    for event in events:
                        t = event["t"]
                        require(len(actions[t]) == first-1,"trial order")
                        actions[t].extend(event["actions"])
                        for label, samples in event["rows"].items():
                            series[t,int(label)].extend(samples)
                scale = denom//units[name]
                for (t,h),values in series.items():
                    guard()
                    key = event_key(name,seed,t)
                    src = view["events"][key]
                    point, = (pt for pt in src["points"] if pt["h"] == h)
                    tail = []
                    for i,(arm,columns) in enumerate(zip(ARMS,((0,1,2,3),(0,4,2,5)))):
                        rows = [[r[j]*scale for j in columns] for r in values]
                        times = [a[i] is not None and a[i] <= h for a in actions[t]]
                        reference = earlier[h]["positions"][key][arm]
                        tail.append(grids[h,arm].add(seed,name,key,rows,times,reference,point))
                    for x,y in zip(*tail,strict=True):
                        transitions[h][("both" if y else "primary_only") if x else
                                        ("reverse_only" if y else "neither")] += 1
    with batch() as guard:
        require(hashes(SOURCES)==code and all(digest(ids)==z["cells"] for z in earlier.values()),
                "conditioning audit revision")
        groups = {}
        for h in horizons:
            guard()
            g = {k:grids[h,k].result() for k in ARMS}
            for arm in ARMS:
                x = g[arm]["all"]["mean"]
                known = earlier[h]["estimates"][arm]["mean"]
                require(all(abs(known[k]-x[k]) <= 1e-12 for k in CHECK),"wrong complete sample")
                if h == p["primary"] and arm == "primary":
                    subset = prior["estimates"]["mean"]
                    require(all(abs(g[arm]["planned"]["mean"][k]-subset[k]) <= 1e-12 for k in CHECK),
                            "planned subset drift")
                require(transitions[h][arm+"_only"]+transitions[h]["both"]==g[arm]["all"]["counts"]["large"],
                        "incorrect transition count")
            require(g["primary"]["all"]["mean"]["FM"] == g["reverse"]["all"]["mean"]["FM"],
                    "fixed M effect differs between couplings")
            groups[str(h)] = dict(**g,tail_overlap=dict(transitions[h]))
        result = dict(post_hoc=True, signature=sig, sources=code, records=digest(ids), groups=groups,
                      h0_shared=True, positions=9*len(seeds), n=n, focal=top)
        envelope = dict(result=result,sha256=digest(result))
        if not DEST.exists() and not verify:
            write(DEST,envelope)
        require(read(DEST)==envelope,"different conditioning summary")
        guard(probe=True)
    check_stop()
    h = groups["128"]
    print(canonical(dict(signature=envelope["sha256"],peak=guard.peak,
                         h128=h["primary"]["all"],influence=h["primary"]["seed_influence"],
                         labels=h["primary"]["labels"],overlap=h["tail_overlap"])))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify",action="store_true")
    run(cli.parse_args().verify)
