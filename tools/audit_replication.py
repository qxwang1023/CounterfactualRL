"""Independent reader for the paid-write replication. Python standard library only.

The default input is the distributable compact evidence. --raw also checks the
original map receipts and the local CSV. No imports from the training or report
packages. All primary contrasts and bootstrap sums use integer numerators.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict
import csv
from fractions import Fraction
from hashlib import sha256
from itertools import groupby, product
import json
from math import isfinite
from pathlib import Path
from random import Random
from time import perf_counter
import zlib

ROOT = Path(__file__).resolve().parents[1]
TIMES = (1500, 3000, 4500)
H = (0, 16, 128, 512)
MAPS = ("short", "medium", "long")
COLUMNS = ("MM", "MR", "RM", "RR")
ESTIMATES = ("D", "FM", "FR", "F", "E", "abs_EM", "abs_ER", "abs_E")


def demand(value, reason):
    if not value:
        raise ValueError(reason)


def guard():
    if (ROOT / "STOP_REQUESTED").exists():
        raise SystemExit("STOP_REQUESTED")


def raw_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def hash_object(obj):
    payload = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()


def public(label, signature):
    guard()
    doc = raw_json(ROOT / "config" / f"replication-{label}.json")
    demand(hash_object(doc["body"]) == doc["sha256"], f"invalid checksum for {label}")
    demand(doc["body"]["signature"] == signature, f"{label} uses a different study")
    return doc["body"]


def close(x, y):
    demand(isfinite(x) and isfinite(y) and abs(x-y) <= 1e-12, f"numbers disagree: {x} and {y}")


def ratios(row):
    """Signed contrasts in units of 1/(2 * map denominator)."""
    a, b, c, d = row
    online, lock_m, lock_r = 2*(a-d), 2*(a-c), 2*(b-d)
    pair = a+b-c-d
    error = a+c-b-d
    demand(online == pair+error and 2*pair == lock_m+lock_r, "algebra")
    return (online, lock_m, lock_r, pair, error, abs(2*(c-d)), abs(2*(a-b)), abs(error))


def classify(d, f, unit, table):
    """Accumulate a disjoint grid without dividing at the threshold."""
    online, fixed = 100*abs(d) >= unit, 100*abs(f) >= unit
    table["total"] += 1
    table["online"] += online
    table["fixed"] += fixed
    if online and fixed:
        table["eligible"] += 1
        table["reversal" if d*f < 0 else "same"] += 1
    elif not online and not fixed:
        table["neither"] += 1
    elif fixed:
        table["false_alarm"] += 1
    else:
        table["miss"] += 1
    if abs(d)*20 >= unit:
        table["online_tail"] += 1
        table["missed_tail"] += not fixed
        table["zero_tail"] += abs(f)*10**12 <= unit


def bounds(xs, scale):
    """Exact interpolation for type-7 quantiles at 1/40 and 39/40."""
    demand(xs and scale > 0, "empty distribution or invalid denominator")
    if len(xs) == 1:
        return [xs[0] / scale] * 2
    xs.sort()
    result = []
    for q in (1, 39):
        left, part = divmod(q*(len(xs)-1), 40)
        result.append(((40-part)*xs[left] + part*xs[left+1]) / (40*scale))
    return result


def rank_window(n):
    """Simultaneous Monte Carlo brackets for the 2.5% and 97.5% endpoints.

    Use P[Bin(n, 1/40) < L] <= 1/80 and P[Bin(n, 1/40) >= U] <= 1/80.
    Mirror the ranks for the other endpoint. All four tail probabilities
    together are at most 1/20. Ties at a quantile make this conservative.
    """
    total = 40**n
    weight = 39**n
    cumulative = 0
    left = 0
    for k in range(n+1):
        if 80*cumulative <= total:
            left = k
        if 80*(total-cumulative) <= total:
            demand(1 <= left <= k <= n, "too few draws to bracket the quantile")
            return [(left,k), (n+1-k,n+1-left)]
        cumulative += weight
        weight = weight*(n-k)//(39*(k+1))
    raise ValueError("too few draws to bracket the quantile")


def bootstrap(seed_totals, unit, *, precision=None):
    """Each index retrieves all nine positions at once, over all metrics."""
    rnd = Random(27122026)
    n = len(seed_totals)
    draws = [[] for _ in ESTIMATES]
    for i in range(20000):
        if i % 100 == 0:
            guard()
        sample = [seed_totals[rnd.randrange(n)] for _ in range(n)]
        for column, target in zip(zip(*sample), draws, strict=True):
            target.append(sum(column))
    limits = {k: bounds(sample, 9*n*unit) for k, sample in zip(ESTIMATES, draws, strict=True)}
    if precision is not None:
        values = draws[ESTIMATES.index("abs_E")]  # already sorted in bounds
        ranks = rank_window(len(values))
        precision.update(draws=len(values), ranks=ranks,
                         brackets=[[values[i-1]/(9*n*unit) for i in pair] for pair in ranks])
    return limits


def primary(grid, proof, seeds, denoms, reported, full=True):
    """Reconstruct all signed means, case counts, seed influence and interval endpoints."""
    n = len(seeds)
    maxden = max(denoms.values())
    unit = 2*maxden
    top = (-1, None)
    seed_totals, seed_tails = [], []
    tail_error = 0
    counts, tables = Counter(), defaultdict(Counter)
    panels = defaultdict(list)
    seen = set()
    for s in seeds:
        guard()
        totals = [0]*len(ESTIMATES)
        tails = 0
        for name, t in product(MAPS, TIMES):
            key = f"{name}/{s}/{t}"
            seen.add(key)
            row = proof[key]
            den = denoms[name]
            demand(len(row) == 4 and all(type(v) is int and 0 <= v <= den for v in row), key)
            for exact, saved in zip(row, grid[key]["y"][2], strict=True):
                close(exact / den, saved)
            scaled = [x * (maxden // den) for x in row]
            stats = ratios(scaled)
            for j, v in enumerate(stats):
                totals[j] += v
            d, fm, fr, f, e = stats[:5]
            if abs(e) > top[0]:
                top = (abs(e), key)
            for group in (f"{name}/{t}", f"all/{t}", f"{name}/all"):
                panels[group].append(abs(e))
            counts["n"] += 1
            counts["strict_zero"] += e == 0
            counts["zero"] += abs(e)*10**12 <= unit
            counts["both_zero_tail"] += abs(d)*20 >= unit and max(abs(fm), abs(fr))*10**12 <= unit
            tails += abs(e)*20 >= unit
            if abs(e)*20 >= unit:
                tail_error += abs(e)
            for letter, locked in (("FM", fm), ("FR", fr), ("F", f)):
                classify(d, locked, unit, tables[letter])
        counts["tail"] += tails
        seed_tails.append(tails)
        seed_totals.append(totals)
    demand(seen == set(grid) == set(proof) and len(seen) == 9*n, "cohort set")
    total = [sum(metric) for metric in zip(*seed_totals)]
    means = {k: v / (9*n*unit) for k, v in zip(ESTIMATES, total, strict=True)}
    main = reported["current"]["tables"]["128"]
    row = main["overall"]
    for k, estimate in means.items():
        close(estimate, row["mean"][k])
    for k in ("n", "zero", "both_zero_tail", "tail"):
        demand(counts[k] == row[k], f"count {k}")
    demand(sum(x > 0 for x in seed_tails) == main["tail_seeds"] and
           max(seed_tails) == main["max_tail_per_seed"], "tail concentration")
    demand(counts["strict_zero"] == reported["exact"]["strict_zero"], "exact zero")
    for letter, table in tables.items():
        expected = row["screening"][letter]
        demand(all(table[k] == v for k, v in expected.items()), "screening "+letter)
    for group, observations in panels.items():
        expected = main["panels"][group]
        close(sum(observations) / (len(observations)*unit), expected["mean"]["abs_E"])
        demand(sum(20*x >= unit for x in observations) == expected["tail"], "panel "+group)
    contributions = [v[-1] for v in seed_totals]
    highest = contributions.index(max(contributions))
    influence = main["influence"]
    demand(influence["seed"] == seeds[highest], "top training seed")
    if total[-1]:
        close(max(contributions) / total[-1], influence["share"])
    else:
        demand(influence["share"] is None, "zero total cannot have a share")
    leave = [(total[-1]-x) / (9*(n-1)*unit) for x in contributions]
    close(min(leave), influence["limits"][0])
    close(max(leave), influence["limits"][1])
    demand(top[1] == reported["current"]["examples"]["largest"], "maximum error case")
    result = dict(seeds=n, counts=dict(counts), means=means, largest=top[1],
                  largest_pp=100*top[0]/unit, top_seed=seeds[highest],
                  share=influence["share"], leave_one=[min(leave), max(leave)],
                  large_share=tail_error/total[-1] if total[-1] else None,
                  largest_share=top[0]/total[-1] if total[-1] else None,
                  highest_seeds={str(k):sum(sorted(contributions,reverse=True)[:k])/total[-1]
                                 for k in (1,5,10,25,50) if k <= n and total[-1]})
    if full:
        precision = {}
        limits = bootstrap(seed_totals, unit, precision=precision)
        for k, pair in limits.items():
            demand(main["intervals"][k]["defined"] == 20000, "bootstrap coverage")
            for x, y in zip(pair, main["intervals"][k]["ci"], strict=True):
                close(x, y)
        a, b = limits["abs_E"]
        decision = "above" if a > .01 else "below" if b < .01 else "uncertain"
        demand(main["decision"] == decision, "incorrect practical decision")
        result.update(intervals=limits, decision=decision, endpoint_precision=precision)
    return result


def trajectory(encoded, denominator):
    """Decode one path independently of the reference graph and plot builder."""
    size = (denominator.bit_length()+7)//8
    expected = size * 4 * 513
    inflater = zlib.decompressobj()
    data = inflater.decompress(base64.b64decode(encoded, validate=True), expected+1)
    demand(inflater.eof and not inflater.unused_data and len(data) == expected, "trajectory length")
    values = [int.from_bytes(data[j:j+size], "big") for j in range(0, len(data), size)]
    demand(max(values) <= denominator, "probability above one")
    return [values[j:j+4] for j in range(0, len(values), 4)]


def timing_draws(counts, unit, draws):
    """Use one triple per training seed. Retain exact capture ratios through sorting."""
    demand(len(counts) > 1 and draws > 0 and unit > 0, "timing draws")
    for ever, caught, loss in counts:
        demand(0 <= caught <= ever <= 9 and 0 <= loss <= 9 * unit, "timing seed totals")
    rng = Random(27122026)
    n = len(counts)
    output = dict(ever=[], caught=[], missed=[], loss=[], capture=[])
    for i in range(draws):
        if i % 200 == 0:
            guard()
        hits = any_high = gap = 0
        for _ in range(n):
            high, found, lost = counts[rng.randrange(n)]
            any_high += high
            hits += found
            gap += lost
        output["ever"].append(any_high)
        output["caught"].append(hits)
        output["missed"].append(any_high - hits)
        output["loss"].append(gap)
        if any_high:
            output["capture"].append(Fraction(hits, any_high))
    for name, values in output.items():
        scale = {"capture": 1, "loss": 9*n*unit}.get(name, 9*n)
        pair = [float(v) for v in bounds(values, scale)] if values else None
        output[name] = dict(defined=len(values), ci=pair)
    return output


def temporal(data, grid, proof, subset, denoms, expected, profile=None, *, draws=0):
    keys = [f"{m}/{s}/{t}" for s, m, t in product(sorted(subset), MAPS, TIMES)]
    demand(len(keys) == len(set(keys)) and set(keys) == set(data), "dense subset")
    totals = Counter()
    duration, lost = [], []
    denomin = max(denoms.values())
    seed_totals = {s: [0, 0, 0] for s in sorted(subset)}
    open_spells = []
    masks, first_hits, singles, any_hits = Counter(),Counter(),Counter(),Counter()
    missed_before = [0,0,0]
    curve = Counter()
    for j, key in enumerate(keys):
        if not j % 16:
            guard()
        event = data[key]
        den = denoms[key.split("/")[0]]
        rows = trajectory(event["whole"], den)
        demand(hash_object(rows) == event["sha256"] and rows[128] == proof[key], "path "+key)
        for h, y in zip(H, grid[key]["y"], strict=True):
            for x, val in zip(rows[h], y, strict=True):
                close(x/den, val)
        differences = [abs((a-b)+(c-d)) for a, b, c, d in rows]
        demand(differences[0] == 0, "time origin")
        sparse = max(differences[h] for h in H)
        peak = max(differences)
        high = [v*10 >= den for v in differences]
        hit = sparse*10 >= den
        demand(denomin % den == 0, "incommensurate map probabilities")
        cluster = seed_totals[int(key.split("/")[1])]
        cluster[0] += any(high)
        cluster[1] += hit
        cluster[2] += (peak-sparse) * (denomin // den)
        totals["n"] += 1
        totals["ever"] += any(high)
        totals["caught"] += hit
        totals["missed"] += any(high) and not hit
        totals["censored"] += high[-1]
        totals["steps_above"] += sum(high)
        if any(high):
            mask = 4*high[127]+2*high[128]+high[129]
            masks[mask] += 1
            found = [j for j in H if high[j]]
            if found:
                any_hits.update(found)
                first_hits[found[0]] += 1
                if len(found) == 1:
                    singles[found[0]] += 1
            else:
                first = high.index(True)
                missed_before[int(first>16)+int(first>128)] += 1
            onset = high.index(True)
            zeroes = [j for j,v in enumerate(differences) if j>onset and v*10**12 <= 2*den]
            if zeroes:
                totals["zero_after_high"] += 1
                totals["back_after_zero"] += any(high[zeroes[0]+1:])
        lost.append((peak-sparse)/(2*den))
        curve.update(h for h, large in enumerate(high) if large)
        bouts = 0
        for large, run in groupby(range(513), key=high.__getitem__):
            if large:
                steps = set(run)
                duration.append(len(steps))
                if 512 in steps:
                    open_spells.append(len(steps))
                found = bool(steps.intersection(H))
                totals["spells_caught" if found else "spells_missed"] += 1
                bouts += 1
        totals["multi"] += bouts > 1
    for k in ("n", "ever", "caught", "missed", "censored", "steps_above",
              "spells_caught", "spells_missed", "multi"):
        demand(totals[k] == expected["overall"][k], "dense total "+k)
    if duration:
        close(sum(duration)/len(duration), expected["overall"]["duration"]["mean"])
        close(totals["caught"]/totals["ever"], expected["overall"]["capture"])
    for when, row in expected["overall"]["duration_bounds"].items():
        known = sum(t>=int(when) for t in duration)
        possible = known + sum(t<int(when) for t in open_spells)
        demand(row==dict(known=known,possible=possible,n=len(duration)),"duration bounds")
    if profile is not None:
        demand(profile["first_missed"]==missed_before and
               profile["returned_to_zero"]==totals["zero_after_high"] and
               profile["recurred_after_zero"]==totals["back_after_zero"], "miss or recovery clocks")
        demand(profile["around"]=={format(i,"03b"):masks[i] for i in range(8)}, "127/128/129")
        for h in H:
            demand(profile["checks"][str(h)]==dict(total=any_hits[h],first=first_hits[h],only=singles[h]),
                   "sparse attribution")
    close(sum(lost)/len(lost), expected["overall"]["loss"]["mean"])
    demand([curve[h] for h in range(513)] == [r["high"] for r in expected["steps"]],
           "time profile")
    result = dict(totals)
    if draws:
        limits = timing_draws(list(seed_totals.values()), 2*denomin, draws)
        demand(limits.keys() == expected["intervals"].keys(), "timing interval fields")
        for name, row in limits.items():
            report = expected["intervals"][name]
            demand(row["defined"] == report["defined"], "timing interval coverage")
            if row["defined"]:
                for a, b in zip(row["ci"], report["ci"], strict=True):
                    close(a, b)
            else:
                demand(report["ci"] is None, "undefined timing interval")
        result["intervals"] = limits
    return result


def compare_anchor(grid, data, seeds, report):
    """Recover the effect of changing the random anchor without swapping MM and RR."""
    keys = [f"{m}/{s}/{t}" for s,m,t in product(seeds,MAPS,TIMES)]
    demand(set(keys) == set(data) and report["n"] == len(keys), "anchor identity")
    different = sum(not data[k]["same_tapes"] for k in keys)
    demand(different == report["changed_tapes"], "tape changes")
    for i,h in enumerate(H):
        counts = Counter()
        for key in keys:
            a, b = grid[key]["y"], data[key]["y"]
            demand(a[0] == b[0], "anchor changed origin")
            online, other = a[i][0]-a[i][3], b[i][0]-b[i][3]
            x, y = [((u-v)+(w-z))/2 for u,v,w,z in (a[i],b[i])]
            counts.update(primary=abs(x), switched=abs(y), path_shift=abs(x-y), signed_delta=y-x,
                          delta=abs(y)-abs(x), changed=int(abs(x-y)>1e-12),
                          gained=int(abs(x)<.05<=abs(y)),lost=int(abs(y)<.05<=abs(x)),
                          online_flip=int(online*other < 0 and min(abs(online),abs(other)) >= .01))
        wanted = report["tables"][str(h)]
        for k,v in counts.items():
            if k in ("primary","switched","path_shift","signed_delta","delta"):
                close(v/len(keys),wanted[k])
            else:
                demand(v == wanted[k], "anchor "+k)
    return dict(n=len(keys),changed_tapes=different)


def assignment_limits(samples, unit):
    """Audit via distances across scalar cuts and neighbourhood deficiencies.

    This calculation neither sorts pairs by cost nor constructs a matching.
    """
    n = len(samples)
    a = [r[0]+r[2] for r in samples]
    b = [r[1]+r[3] for r in samples]
    knots = sorted(set(a+b))
    low = high = 0
    for start,stop in zip(knots,knots[1:]):
        m = sum(x<=start for x in a)
        k = sum(y<=start for y in b)
        low += (stop-start)*abs(m-k)
        high += (stop-start)*min(m+k,2*n-m-k)

    def unmatched(hit):
        sets = [sum(1<<i for i,v in enumerate(b) if (abs(w-v)*20>=unit)==hit) for w in a]
        masks = [0]
        for members in sets:
            masks += [prior | members for prior in masks]
        return max(j.bit_count()-neighbours.bit_count() for j,neighbours in enumerate(masks))

    return low,high,unmatched(False),n-unmatched(True)


def compare_futures(data, seeds, denoms, report):
    """Re-pair the K columns at each intervention. Only off-diagonal pairs use different IDs."""
    keys = [f"{m}/{s}/{t}" for s,m,t in product(seeds,MAPS,TIMES)]
    demand(set(keys) == set(data) and report["n"] == len(keys), "future sample")
    counts, totals, paired = Counter(), Counter(), Counter()
    for key in keys:
        row = data[key]
        samples = row["rows"]
        n = len(samples)
        demand(row["first"] == 9001 and n == 8 and len(row["actions"]) == n, "future IDs")
        den = denoms[key.split("/")[0]]
        unit = 2*den
        gaps, alternate = [], []
        for pair, action in zip(samples, row["actions"], strict=True):
            demand(all(type(v) is int and 0 <= v <= den for v in pair),"redraw range")
            a,b,c,d,k,l = pair
            x, y = (a-b)+(c-d), (a-k)+(c-l)
            for v,j in zip((x,y), action, strict=True):
                demand((j is not None and 1 <= j <= 128) or (j is None and v == 0),
                       "redraw action")
            left, right = 20*abs(x)>=unit, 20*abs(y)>=unit
            counts.update(change=int(abs(x-y)*10**12>unit), both=int(left and right),
                          one=int(left != right), large=int(left), reverse_large=int(right),
                          flipped=int((a-d)*(a-l)<0 and min(abs(a-d),abs(a-l))*100>=den))
            gaps.append(x)
            alternate.append(y)
        off = [(a[0]-b[1])+(a[2]-b[3]) for j,a in enumerate(samples)
               for i,b in enumerate(samples) if i!=j]
        demand(len(off)==n*(n-1) and sum(off)==(n-1)*sum(gaps), "pairing identity")
        low,high,minimum,maximum = assignment_limits(samples,unit)
        demand(low <= sum(map(abs,gaps)) <= high and low*(n-1) <= sum(map(abs,off)) <= high*(n-1),
               "finite permutation bounds")
        paired.update(min_tail=minimum, max_tail=maximum, variable_abs=int(low<high),
                      variable_tail=int(minimum<maximum))
        totals.update(min_abs=low/(n*unit),max_abs=high/(n*unit),min_tail=minimum/n,max_tail=maximum/n,
                      variable_abs=int(low<high),variable_tail=int(minimum<maximum))
        totals.update(E=sum(gaps)/(n*unit), abs_mean_E=abs(sum(gaps))/(n*unit),
                      abs_E=sum(map(abs,gaps))/(n*unit), reverse_signed=sum(alternate)/(n*unit),
                      reverse=sum(map(abs,alternate))/(n*unit), unpaired=sum(map(abs,off))/(len(off)*unit),
                      large_unpaired=sum(20*abs(x)>=unit for x in off)/len(off))
    demand(dict(counts) == report["counts"] and report["matched"] == len(keys)*8, "redraw totals")
    demand(dict(paired) == report["pairing"], "permutation extrema")
    for k,v in totals.items():
        close(v/len(keys),report["means"][k])
    return dict(n=len(keys),matched=len(keys)*8,counts=dict(counts),pairing=dict(paired))


def unpack_redraw(data, den):
    """Read the original little-endian six-column blocks without using the experiment decoder."""
    result = data["compact"]
    demand(result["denominator"]==den and result["count"]==8,"future scale")
    width = (den.bit_length()+7)//8
    size = width*6*8
    events = []
    for e in result["events"]:
        demand(set(e["rows"]) == {"128"}, "redraw horizon")
        inflater = zlib.decompressobj()
        raw = inflater.decompress(base64.b64decode(e["rows"]["128"],validate=True),size+1)
        demand(inflater.eof and not inflater.unused_data and len(raw)==size,"future byte length")
        flat = [int.from_bytes(raw[i:i+width],"little") for i in range(0,size,width)]
        table = [flat[i:i+6] for i in range(0,len(flat),6)]
        events.append(dict(e,rows={"128":table}))
    full = dict(result,events=events)
    demand(hash_object(full)==data["integer_sha256"],"redraw integer identity")
    return full


def check_supplements(panels, sel, sig, den):
    checked = Counter()
    for kind,number in (("dense","024"),("anchor","025"),("future","026")):
        panel = panels[kind]
        for seed,m in product(sel[kind],MAPS):
            guard()
            task = dict(kind=kind,seed=seed,map=m)
            prefix = kind
            suffix = ""
            if kind=="dense" and seed in sel["exhaustive"]:
                task["exhaustive"] = True
                prefix = "exhaustive"
            if kind=="future":
                task["first"] = 9001
                suffix = "-9001"
            label = f"{prefix}-{seed}-{m}{suffix}"
            saved = raw_json(ROOT/f"runs/{number}/cells/{label}.json")
            data = saved["data"]
            demand(saved["signature"]==sig and saved["task"]==task,"auxiliary task")
            demand(hash_object([sig,task,data])==saved["science"] and
                   hash_object([saved["science"], saved["runtime"]])==saved["checksum"],"auxiliary receipt")
            source = raw_json(ROOT/f"runs/022/cells/main-{seed}-{m}.json")["data"]
            if kind=="dense":
                ref = raw_json(ROOT/f"runs/023/cells/reference-{seed}-{m}.json")["data"]
                demand(hash_object(ref)==data["reference"] and data["denominator"]==den[m],"dense parent")
                events = data["paths"]
                stable = dict(data,paths=[{k:v for k,v in e.items() if k!="whole"} for e in events])
            elif kind=="future":
                stable = unpack_redraw(data,den[m])
                events = stable["events"]
                demand(stable["anchor"]==source["anchor"],"unchanged factual prefix")
            else:
                demand(data["source"]==hash_object(source),"anchor parent")
                stable = data
                events = data["events"]
            demand(hash_object([sig,task,stable])==panel["units"][label], "stable unit identity")
            for t,r,original in zip(TIMES,events,source["events"],strict=True):
                demand(r["t"]==t==original["t"],"auxiliary clock")
                public_row = panel["events"][f"{m}/{seed}/{t}"]
                if kind=="dense":
                    demand(all(r[k]==public_row[k] for k in ("state","sha256","half_and_whole")) and
                           hash_object(trajectory(r["whole"],den[m]))==r["sha256"], "dense detail")
                    demand(r["forward_cells"]==(4100 if task.get("exhaustive") else 16),
                           "forward coverage")
                else:
                    demand(r["source"]==hash_object(original["source"]),"same physical query")
                    if kind=="future":
                        demand(public_row==dict(first=9001,rows=r["rows"]["128"],actions=r["actions"]),
                               "future detail")
                    else:
                        demand(set(r["same"])=={"M","R"} and r["points"][0]==original["points"][0],
                               "identical-write controls")
                        values = [[point[k] for k in COLUMNS] for point in r["points"]]
                        demand(values==public_row["y"] and r["same_tapes"]==public_row["same_tapes"],
                               "anchor detail")
            checked[kind] += 1
        demand(checked[kind]==len(panel["units"]),"extra units")
    return dict(checked)


def first_columns(event, observation):
    source = event["source"]
    before = source["before"]
    original, proposed = source["original"][1], source["proposed"][1]
    q = [before[original], source["R"][original], before[proposed], source["M"][proposed]]
    for side, action in (("before", None), ("M", proposed), ("R", original)):
        table = source[side]
        demand(table.keys() == before.keys() and
               all(table[k] == v for k, v in before.items() if k != action), "unchanged Q entries")
        best = max(table.values())
        q.append(sorted(k for k, v in table.items() if v == best))
    demand(q == observation["q"], "first Q columns")
    step = event["first"]["action"]
    decision = event["decision"]
    demand((step is None) == (decision is None), "decision onset")
    expected = None
    if step is not None:
        state = decision["state"]
        demand(decision["h"] == step and decision["real"] == event["t"] + step and
               decision["M"] != decision["R"], "decision clock")
        expected = [*state[:2], state[-2], decision["M"], decision["R"]]
    demand(expected == observation["decision"], "first decision columns")


def check_csv_row(row, event, first):
    """Check every displayed column independently of the writer and its file digest."""
    h = int(row["h"])
    y = [float(row[k]) for k in COLUMNS]
    demand(y == event["y"][H.index(h)], "CSV probability")
    a, b, c, d = y
    online, lock_m, lock_r = a-d, a-c, b-d
    fixed, error = ((a-c)+(b-d))/2, ((a-b)+(c-d))/2
    metrics = dict(D=online, FM=lock_m, FR=lock_r, F=fixed, E=error, EM=c-d, ER=a-b,
                   abs_EM=abs(c-d), abs_ER=abs(a-b), abs_E=abs(error))
    fields = ["seed", "map", "t", "h", *COLUMNS, *metrics, "large", "screen",
              "screen_M", "screen_R", *("first_"+k for k in first)]
    demand(list(row) == fields, "CSV columns")
    for key, value in metrics.items():
        close(float(row[key]), value)
    demand(row["large"] == str(int(abs(online-fixed) >= .05)), "CSV large-error flag")
    for key, value in (("screen",fixed), ("screen_M",lock_m), ("screen_R",lock_r)):
        if abs(online) < .01:
            label = "neither" if abs(value) < .01 else "false_alarm"
        elif abs(value) < .01:
            label = "miss"
        else:
            label = "same" if (value > 0) == (online > 0) else "reversal"
        demand(row[key] == label, "CSV screen category")
    for key, t in zip(first, event["first"], strict=True):
        demand(row["first_"+key] == ("" if t is None else str(t)), "CSV onset")


def check_originals(grid, exact, signature, seeds, p, csv_hash, reference_units):
    """Additional local checks on uncompressed receipts, independent of extraction code."""
    keys = set()
    maps = raw_json(ROOT / "config/maps.json")
    for seed, name in product(seeds, MAPS):
        guard()
        record = raw_json(ROOT / f"runs/022/cells/main-{seed}-{name}.json")
        task = dict(kind="main", seed=seed, map=name)
        data = record["data"]
        demand(record["signature"] == signature and record["task"] == task, "foreign unit")
        demand(record["science"] == hash_object([signature, task, data]), "main science")
        demand(record["checksum"] == hash_object([record["science"], record["runtime"]]), "cost")
        other = raw_json(ROOT / f"runs/023/cells/reference-{seed}-{name}.json")
        ref = other["data"]
        demand(other["task"] == dict(task, kind="reference") and ref["original"] == hash_object(data),
               "reference parent")
        demand(other["signature"] == signature and
               other["science"] == hash_object([signature, other["task"], ref]), "reference science")
        demand(other["checksum"] == hash_object([other["science"], other["runtime"]]), "reference cost")
        demand(record["science"] == p["units"][f"main-{seed}-{name}"], "original map digest")
        demand(other["science"] == reference_units[f"reference-{seed}-{name}"], "reference map digest")
        demand(ref["denominator"] == 600**maps[name]["limit"], "reference denominator")
        start, = [(row.index("S"), y) for y, row in enumerate(maps[name]["grid"]) if "S" in row]
        for t, e, audit in zip(TIMES, data["events"], ref["exact"], strict=True):
            key = f"{name}/{seed}/{t}"
            demand(e["t"] == audit["t"] == t, "intervention order")
            demand(audit["rows"][2][1:] == exact[key], "primary integer count")
            source = e["source"]
            slot = source["slot"]
            demand(0 <= slot < min(t, 2048) and source["inserted"] ==
                   slot+1+2048*((t-1-slot)//2048), "physical cache")
            demand(source["original"][0] == source["proposed"][0] and
                   source["original"][1] != source["proposed"][1], "query")
            end = source["real"][-1]
            reset = end[-1] != "live"
            resume = [*start, "", False, "", maps[name]["limit"], "live"] if reset else end
            demand(source["reset"] == reset and source["resume"] == resume, "episode settlement")
            ticket = [slot, source["inserted"], *source["original"][0][:-1],
                      source["original"][1], source["proposed"][1], reset]
            demand(ticket == grid[key]["ticket"], "ticket extraction")
            first_columns(e, grid[key])
            for role, item in (("M", "proposed"), ("R", "original")):
                _, action, reward, after = source[item]
                boot = source["bootstrap"][role]
                demand((boot is None) == (after[-1] != "live"), "bootstrap mask")
                val = source["before"][action]
                demand(source[role][action] == val + .45*((reward+.97*(boot or 0.))-val),
                       "first update")
            demand(e["checks"] == dict(self_updates=2048, crossed_updates=2048, backward_cells=16),
                   "self replay and backward coverage")
            demand([e["first"][k] for k in p["fields"]["first"]] == grid[key]["first"],
                   "onset columns")
            for h, bill, point, values, counts in zip(H, e["bills"], e["points"], grid[key]["y"],
                                                     audit["rows"], strict=True):
                demand(h == bill["h"] == point["h"] == counts[0], "horizon")
                for k, v, num in zip(COLUMNS, values, counts[1:], strict=True):
                    demand(point[k] == v, "table extraction")
                    close(v, num/ref["denominator"])
                for side in "MR":
                    paid, skipped = t+h, int(side == "R")
                    demand(bill[side] == dict(real=paid, charged=paid, used=paid-skipped,
                                              discarded=skipped, replay_writes=skipped, updates=2*paid),
                           "charge reconciliation")
                keys.add((seed, name, t, h))
    path = ROOT / "runs/022/analysis/main.csv"
    demand(sha256(path.read_bytes()).hexdigest() == csv_hash, "CSV identity")
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        demand(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames), "CSV header")
        for i, row in enumerate(reader):
            if i % 512 == 0:
                guard()
            s, m, t, h = int(row["seed"]), row["map"], int(row["t"]), int(row["h"])
            demand((s,m,t,h) in keys, "unexpected or repeated CSV position")
            keys.remove((s, m, t, h))
            check_csv_row(row, grid[f"{m}/{s}/{t}"], p["fields"]["first"])
    demand(not keys, "incomplete CSV grid")
    return dict(units=len(seeds)*3, csv_rows=len(seeds)*36)


def audit(*, full=True, local=False):
    guard()
    lock = raw_json(ROOT / "config/replication-lock.json")
    design, sig = lock["design"], lock["signature"]
    demand(hash_object(design) == sig, "design digest")
    for name, expected in design["inputs"].items():
        path = (ROOT / name).resolve()
        demand(path.is_relative_to(ROOT) and sha256(path.read_bytes()).hexdigest() == expected,
               "scientific input "+name)
    sel = design["selected"]
    seeds = sel["training"]
    demand(seeds == list(range(7310001, 7310513)) and not set(seeds) & set(design["history"]["training"]),
           "training IDs")
    order = sorted(seeds, key=lambda n: sha256(("dense-022|"+str(n)).encode()).hexdigest())
    for part, n in (("dense", 256), ("exhaustive", 4), ("anchor", 64), ("future", 32)):
        demand(sel[part] == order[:n], "outcome-blind selection "+part)
    demand(sel["trials"] == 8, "conditional repeats")
    den = {m: 600**limit for m, limit in zip(MAPS, (16, 20, 25), strict=True)}
    summary = public("summary", sig)
    main = public("main", sig)
    ref = public("reference", sig)
    for label, panel in (("main", main), ("reference", ref)):
        demand(summary["panels"][label] == hash_object(panel), "grid identity")
    grid, exact = main["events"], ref["events"]
    result = primary(grid, exact, seeds, den, summary, full=full)
    dense = public("dense", sig)
    demand(summary["panels"]["dense"] == hash_object(dense), "timeline identity")
    result["dense"] = temporal(dense["events"], grid, exact, sel["dense"], den, summary["dense"],
                               summary["schedules"]["profile"], draws=20000 if full else 0)
    anchor = public("anchor",sig)
    future = public("future",sig)
    demand(summary["panels"]["anchor"]==hash_object(anchor) and
           summary["panels"]["future"]==hash_object(future), "paired supplement digest")
    result["anchor"] = compare_anchor(grid,anchor["events"],sel["anchor"],summary["anchor"])
    result["future"] = compare_futures(future["events"],sel["future"],den,summary["future"])
    result["screening"] = summary["current"]["tables"]["128"]["overall"]["screening"]["F"]
    if local:
        result["raw"] = check_originals(grid, exact, sig, seeds, main, summary["primary_csv"], ref["units"])
        roles = dict(anchor=anchor,future=future,dense=dense)
        result["raw"]["secondary"] = check_supplements(roles,sel,sig,den)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="also read local runs 022 through 026 and CSV")
    parser.add_argument("--quick", action="store_true", help="omit the 20,000 resamples")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    started = perf_counter()
    report = audit(full=not args.quick, local=args.raw)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    print("Local raw files and public evidence" if args.raw else "Public compact evidence only")
    print(f"{report['seeds']} seeds | {report['counts']['n']} positions | h = 128 | percentage points")
    for k, v in report["means"].items():
        ci = ""
        if not args.quick:
            lo, hi = report["intervals"][k]
            ci = f"  [{lo*100:.6f}, {hi*100:.6f}]"
        print(f"{k:7} {100*v:10.6f}{ci}")
    if args.quick:
        print("Intervals skipped.")
    else:
        print("1 pp threshold:", report["decision"])
        for endpoint, pair in zip(("lower", "upper"), report["endpoint_precision"]["brackets"]):
            print(f"Monte Carlo bracket for the {endpoint} endpoint: [{100*pair[0]:.6f}, {100*pair[1]:.6f}]")
    s, d = report["screening"], report["dense"]
    print(f"Large gaps: {report['counts']['tail']}. Misses: {s['miss']}/{s['online']} online >= 1 pp.")
    print(f"Peak at h=128: {report['largest']} ({report['largest_pp']:.5f} pp)")
    print(f"Dense: {d['ever']}/{d['n']} ever reached 5 pp. Four checks missed {d['missed']} of them.")
    if args.raw:
        print("Raw:", report["raw"])
    print(f"Independent checks passed in {perf_counter()-started:.2f}s.")


if __name__ == "__main__":
    main()
