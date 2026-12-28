"""Re-evaluate split diagnostics by actually deleting each future ID, one at a time."""
from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.storage import digest, canonical, read
from lab.write_records import hashes
from tools.write_reference import require
from tools.write_runtime import check_stop, batch, immutable
from tools.write_stress import FOLDER, load, read_block, decode, block_id, SIZE

FILES = ("tools/check_write_split_audit.py","tools/write_stress.py")
STORE = ROOT/".local/write-split"


def signed(direction, value):
    return value if direction > 0 else (-value if direction < 0 else 0)


def delete_each(rows, den, *, reverse):
    """Compute 2D - (F_M+F_R), then apply signs of independent sets of IDs."""
    n = len(rows)
    require(n > 1 and n % 2 == 0, "even positions")
    gap = []
    for row in rows:
        mm,rm = row[0],row[2]
        mr,rr = (row[4],row[5]) if reverse else (row[1],row[3])
        gap.append(2*(mm-rr)-(mm-rm)-(mr-rr))
    unit = n*2*den
    own = sum(gap)
    odd_even = loo = removed = reversed_sign = neutral = 0
    for i,x in enumerate(gap):
        sample = gap[:i]+gap[i+1:]
        other = sum(sample)
        half = sum(gap[1-i%2::2])
        loo += signed(other,x)
        odd_even += signed(half,x)
        if own*other < 0:
            reversed_sign += 1
        if other == 0 and x:
            neutral += 1
        if signed(other,x) != signed(own,x):
            removed += 1
    raw = sum(abs(x) for x in gap)
    require(abs(loo) <= raw and abs(odd_even) <= raw, "split score scale")
    detail = dict(direction_changes=reversed_sign, nonzero_held_with_tie=neutral,
                  different_score=removed, signed=own/unit, mean_abs=raw/unit, leave=loo/unit,
                  odd_even=odd_even/unit, positive=sum(x>0 for x in gap), negative=sum(x<0 for x in gap))
    return dict(abs_E=Fraction(raw,unit), abs_mean_E=Fraction(abs(own),unit),
                odd_even=Fraction(odd_even,unit), leave_one=Fraction(loo,unit)), detail


def report(rows, original):
    n = len(rows)
    require(n == 576 and len({name.split("/")[1] for name in rows}) == 64, "incomplete grid")
    means = {k:float(sum(r[k] for r,d in rows.values())/n) for k in original}
    require(all(abs(v-original[k]["mean"]) < 1e-12 for k,v in means.items()),"split values")
    ordered = sorted(rows,key=lambda name:(rows[name][0]["leave_one"],name))
    low = ordered[0]
    values = [r["leave_one"] for r,d in rows.values()]
    neg = sum(x for x in values if x<0)
    pos = sum(x for x in values if x>0)
    require(float((neg+pos)/n) == means["leave_one"], "total contributions")
    return dict(means=means, negatives=sum(v<0 for v in values), positives=sum(v>0 for v in values),
                negative_total=float(neg/n),positive_total=float(pos/n),
                low=low, lowest=rows[low][1], low_contribution=float(rows[low][0]["leave_one"]/n),
                lowest_five=float(sum(rows[k][0]["leave_one"] for k in ordered[:5])/n),
                reversed_ids=sum(d["direction_changes"] for r,d in rows.values()),
                tied_ids=sum(d["nonzero_held_with_tie"] for r,d in rows.values()),
                differing_positions=sum(d["different_score"]>0 for r,d in rows.values()))


def run(verify):
    check_stop()
    with batch() as guard:
        p,lock,spec,sig = load()
        src = read(STORE/"summary.json")
        baseline = src["result"]
        require(baseline["census"] == sig and digest(baseline) == src["sha256"] and
                hashes(baseline["sources"]) == baseline["sources"],"source identity")
        n = spec["repeats"]
        require(n == 128 and spec["horizons"] == [16,128,512],"study")
        units = {k:600**v["limit"] for k,v in read(ROOT/"config/maps.json").items()}
        stats = {(h,side):{} for h in baseline["groups"] for side in ("primary","reverse")}
        ids = []
        code = hashes(FILES)
    for seed in spec["training"]:
        with batch() as guard:
            for name in p["maps"]:
                den = units[name]
                grid = defaultdict(list)
                for first in range(1,n+1,SIZE):
                    guard()
                    path = FOLDER/"cells"/(block_id(seed,name,first)+".json")
                    item = read_block(path,sig,seed,name,first)
                    block = decode(item["result"])
                    ids.append(item["result"]["integer_sha256"])
                    require(block["denominator"] == den,"board budget")
                    for ev in block["events"]:
                        for h,data in ev["rows"].items():
                            target = grid[h,ev["t"]]
                            require(len(target) == first-1 and len(data) == SIZE,"sequence")
                            target.extend(data)
                for (h,t),rows in grid.items():
                    guard()
                    key = f"{name}/{seed}/{t}"
                    require(len(rows) == n and t in p["interventions"],"position")
                    for side in ("primary","reverse"):
                        stats[h,side][key] = delete_each(rows,den,reverse=side=="reverse")
    with batch() as guard:
        require(digest(ids) == baseline["cells"] and code == hashes(FILES),"different inputs")
        groups = {}
        for (h,side),data in stats.items():
            guard()
            groups.setdefault(h,{})[side] = report(data,baseline["groups"][h][side])
        res = dict(groups=groups,source=src["sha256"],files=code,held_out=len(stats)*576*n)
        doc = dict(result=res,sha256=digest(res))
        path = STORE/"deletion.json"
        if not verify:
            immutable(path,doc)
        require(read(path)==doc,"deletion audit changed")
    check_stop()
    print(canonical(dict(sha256=doc["sha256"],held_out=res["held_out"],primary512=groups["512"]["primary"],
                         primary128=groups["128"]["primary"])))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify",action="store_true")
    run(cli.parse_args().verify)
