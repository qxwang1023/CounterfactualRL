"""Render the paid-write comparison solely from a checked offline data extract.

This module deliberately has no dependency on the environment, learner, study
driver, or NumPy. A restored source archive can regenerate the entire view.
"""
from __future__ import annotations

from itertools import product
from math import fsum, isfinite
from pathlib import Path

from .storage import atomic, canonical, digest, read

ROOT = Path(__file__).resolve().parents[1]
DISPLAY = "write-display.json"
REPETITIONS = "write-repeats.json"
EVIDENCE = "write-evidence.json"
SCHEMA = "paid-write-view/1"
CELLS = ("MM", "MR", "RM", "RR")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def measure(y):
    mm, mr, rm, rr = (y[cell] for cell in CELLS)
    require(all(type(v) in (float, int) and isfinite(v) and 0 <= v <= 1
                for v in (mm, mr, rm, rr)), "bad display probability")
    d, fm, fr = mm-rr, mm-rm, mr-rr
    f = (fm+fr)/2
    return dict(D=d, FM=fm, FR=fr, F=f, E=d-f, abs_E=abs(d-f),
                abs_EM=abs(d-fm), abs_ER=abs(d-fr))


def check_counts(rows, population, plan):
    """Each record in the threshold table must be consistent with the four raw cells."""
    cutoff, tol = plan["material"], plan["tolerance"]
    for metric in ("D", "FM", "FR", "F", "E"):
        values = [row[metric] for row in rows]
        counts = dict(positive=sum(v >= cutoff for v in values),
                      negative=sum(v <= -cutoff for v in values),
                      zero=sum(abs(v) <= tol for v in values),
                      small=sum(tol < abs(v) < cutoff for v in values))
        require(counts == population["signs"][metric], "direction counts differ")
    for metric, suffix in (("FM","_M"), ("FR","_R"), ("F","")):
        joint = [(row["D"],row[metric]) for row in rows
                 if min(abs(row["D"]), abs(row[metric])) >= cutoff]
        require(len(joint) == population["counts"]["eligible"+suffix] and
                sum(a*b < 0 for a,b in joint) == population["counts"]["opposite"+suffix],
                "joint directions differ")


def event_key(name, seed, t):
    return f"{name}/{seed}/{t}"


def check_display(data, plan, lock, maps):
    """Check the full balanced grid, ledger and plotted estimates without raw runs."""
    require(data["schema"] == SCHEMA and data["signature"] == lock["signature"] ==
            digest(lock["design"]), "display lock mismatch")
    require(data["maps"] == maps and data["plan"] == {k: plan[k] for k in data["plan"]},
            "inconsistent map or experiment settings")
    seeds = lock["design"]["selection"]["seeds"]
    require(data["seeds"] == seeds, "inconsistent training seeds")
    keys = [event_key(*args) for args in product(plan["maps"], seeds, plan["interventions"])]
    require(set(keys) == set(data["events"]) and all(key in keys for key in data["examples"].values()),
            "display coverage differs from study")
    measures = {h: [] for h in plan["horizons"]}
    for key in keys:
        event = data["events"][key]
        t = int(key.rsplit("/", 1)[1])
        first = event["first"]
        require(first["action"] == first["buffer"] and
                all(x is None or (type(x) is int and int(k != "greedy") <= x <= max(measures))
                    for k, x in first.items()), "invalid first divergence")
        require((first["action"] is None and event["decision"] is None) or
                (event["decision"] is not None and first["action"] == event["decision"]["h"]),
                "invalid first action")
        src = event["source"]
        for side, sample in (("M", "proposed"), ("R", "original")):
            a = src[sample][1]
            before, boot = src["before"], src["bootstrap"][side]
            target = src[sample][2] + plan["learning"]["gamma"] * (boot or 0.)
            after = dict(before)
            after[a] += plan["learning"]["alpha"]*(target-before[a])
            require(after == src[side], "first Q update differs from extracted record")
        for h, y, bill in zip(measures, event["points"], event["bills"], strict=True):
            require(h == y["h"] == bill["h"], "incorrect horizon label")
            for side in ("M", "R"):
                n, r = t+h, int(side == "R")
                require(bill[side] == dict(real=n, charged=n, discarded=r, used=n-r,
                                           replay_writes=r, updates=2*n), "wrong bill")
            if first["action"] is None or first["action"] > h:
                require(y["MM"] == y["MR"] and y["RM"] == y["RR"], "different locked columns")
            measures[h].append(measure(y))
    for h, rows in measures.items():
        for name in ("all", *plan["maps"]):
            chosen = [row for key, row in zip(keys, rows)
                      if name == "all" or key.startswith(name+"/")]
            stats = data["groups"][str(h)][name]
            require(stats["n"] == len(seeds) and stats["events"] == len(chosen), "missing group")
            check_counts(chosen, stats, plan)
            for k in chosen[0]:
                mean = fsum(row[k] for row in chosen)/len(chosen)
                require(abs(mean-stats["mean"][k]) <= plan["tolerance"], "display mean differs")
            require(stats["counts"]["large"] == sum(row["abs_E"] >= plan["tail"] for row in chosen)
                    and stats["counts"]["zero_E"] ==
                    sum(row["abs_E"] <= plan["tolerance"] for row in chosen), "display counts differ")
    return data


def envelope(path):
    stored = read(path)
    require(stored["sha256"] == digest(stored["body"]), f"invalid {path.name} checksum")
    return stored


def check_supplements(data, extra, evidence):
    """Check the joins without a learner or any files outside config/."""
    h = data["plan"]["primary"]
    tol = data["plan"]["tolerance"]
    planned = set(extra["plannedSeeds"])
    for subset, group in ((True,evidence["planned"]), (False,evidence["census"][str(h)]["primary"])):
        rows = [r for key, r in extra["positions"].items()
                if not subset or int(key.split("/")[1]) in planned]
        if subset:
            require(group["events"] == len(rows) and group["seeds"] == len(planned),
                    "incorrect planned subgroup")
        for name in ("D", "F", "E", "abs_E", "abs_mean_E"):
            avg = fsum(r[name] for r in rows)/len(rows)
            require(abs(avg-group["mean"][name]) <= tol, "different repeated-path estimate")
    reverse = fsum(r["reverse_abs_E"] for r in extra["positions"].values())/len(extra["positions"])
    require(abs(reverse-evidence["census"][str(h)]["reverse"]["mean"]["abs_E"]) <= tol,
            "different repeated-path pairing")
    for key, r in evidence["time"]["positions"].items():
        points = {y["h"]:y for y in data["events"][key]["points"]}
        gap = measure(points[h])["E"]
        require(len(r["neighborhood"]) == 3 and abs(gap-r["neighborhood"][1]) <= tol,
                "temporal alignment")
        span = r["primary_spell"]
        require((span is not None) == (abs(gap) >= data["plan"]["tail"]) and
                (span is None or 1 <= span[0] <= h <= span[1] <= max(points)),
                "wrong large-gap interval")
        require(("points" in r) == ("nextWrites" in r) == (key in data["examples"].values()),
                "wrong detail coverage")
        if "points" in r:
            examples = {i:v for i, *v in r["points"]}
            require(key in data["examples"].values() and set(points) <= set(examples),
                    "wrong example timeline")
            for step, y in points.items():
                require(all(abs(v-y[k]) <= tol for v,k in zip(examples[step],CELLS,strict=True)),
                        "timeline point disagrees with the main grid")
            number = int(key.split("/")[2])+h+1
            frames = r["nextWrites"]
            require([v["stage"] for v in frames]==["real","model"], "update order")
            for i,frame in enumerate(frames):
                require(frame["h"]==h+1 and abs(measure(frame["values"])["E"]-frame["E"])<=tol
                        and set(frame["updates"])==set(CELLS),"inconsistent step detail")
                for k in CELLS:
                    write = frame["updates"][k]
                    goal = write["reward"]+data["plan"]["learning"]["gamma"]*(write["next_max"] or 0.)
                    new = write["old"]+data["plan"]["learning"]["alpha"]*(goal-write["old"])
                    require(write["update_number"]==2*number-1+i and abs(goal-write["target"])<=tol
                            and abs(new-write["new"])<=tol,"update receipt")
            require(all(abs(v-frames[1]["values"][k])<=tol for k,v in
                        zip(CELLS,examples[h+1],strict=True)), "step detail and dense readout differ")
    n = evidence["conditional"]["n"]
    for key,r in evidence["conditional"]["positions"].items():
        values = r["means"]
        counts = r["counts"]
        require(n >= extra["n"] and all(0 <= v <= n and type(v) is int for v in counts.values())
                and sum(counts[k] for k in ("positive_D","negative_D","small_D","zero_D")) == n,
                "conditional count mismatch")
        require(abs(values["D"]-values["F"]-values["E"]) <= tol and
                abs(abs(values["E"])-values["abs_mean_E"]) <= tol and
                0 <= values["abs_mean_E"] <= values["abs_E"] <= 1,
                "conditional contrast mismatch")
        check_paired_means(r, extra["positions"][key]["D"], extra["n"], n, tol)


def check_paired_means(record, original, old_n, n, tol):
    """Keep the first and additional future IDs disjoint. Their union counts each ID once."""
    groups, blocks = record["paired_D"], record["blocks"]
    first, added, all_ids = (groups[k] for k in ("first", "added", "all"))
    require((first["n"],added["n"],all_ids["n"]) == (old_n,n-old_n,n)
            and blocks["size"] == old_n and blocks["size"]*blocks["n"] == n-old_n
            and 0 <= blocks["opposite"] <= blocks["n"], "future ID ranges")
    require(abs(first["primary"]["mean"]-original) <= tol and
            abs(all_ids["primary"]["mean"]-record["means"]["D"]) <= tol and
            abs(all_ids["primary"]["se"]-record["se"]["D"]) <= tol, "conditional D mismatch")
    for item in groups.values():
        a,b,d = (item[k] for k in ("primary","reverse","delta"))
        require(0 <= item["equal"] <= item["n"] and min(a["se"],b["se"],d["se"]) >= 0 and
                abs(b["mean"]-a["mean"]-d["mean"]) <= tol and
                abs(a["se"]**2+b["se"]**2-2*item["covariance_means"]-d["se"]**2) <= tol,
                "paired contrast or covariance")
    for role in ("primary","reverse","delta"):
        average = all_ids[role]["mean"]
        combined = fsum(g["n"]*g[role]["mean"] for g in (first,added))/n
        # Recover the variance of the combined mean from the disjoint groups.
        combined_var = fsum(g["n"]*((g["n"]-1)*g[role]["se"]**2+(g[role]["mean"]-average)**2)
                            for g in (first,added))/(n*(n-1))
        require(abs(combined-average) <= tol and abs(combined_var-all_ids[role]["se"]**2) <= tol,
                "future groups do not reconstruct the joint estimate")


def payload(root=ROOT):
    base = root/"config"
    snapshot = envelope(base/DISPLAY)
    data = check_display(snapshot["body"], read(base/"write-plan.json"),
                         read(base/"write-lock.json"), read(base/"maps.json"))
    extra = None
    if (base/REPETITIONS).is_file():
        repeated = envelope(base/REPETITIONS)
        extra = repeated["body"]
        require(extra["parent"] == snapshot["sha256"] and
                set(extra["positions"]) == set(data["events"]), "repeated future coverage")
        extra = dict(extra, sha256=repeated["sha256"])
        require(extra["h"] == data["plan"]["primary"] and
                extra["plannedSeeds"] == data["seeds"][::data["plan"]["secondary"]["replicate_stride"]],
                "different future plan")
        for position in extra["positions"].values():
            require(all(type(position[k]) is int and 0 <= position[k] <= extra["n"]
                        for k in ("positive","negative","large")) and
                    position["positive"]+position["negative"] <= extra["n"] and
                    0 <= position["abs_mean_E"] <= position["abs_E"] <= 1 and
                    abs(abs(position["E"])-position["abs_mean_E"]) <= data["plan"]["tolerance"] and
                    abs(position["D"]-position["F"]-position["E"]) <= data["plan"]["tolerance"],
                    "inconsistent repeated example")
    evidence = None
    if (base/EVIDENCE).is_file():
        saved = envelope(base/EVIDENCE)
        evidence = saved["body"]
        require(extra is not None and evidence["repeats"] == extra["sha256"] and
                evidence["parent"] == snapshot["sha256"] and
                set(evidence["time"]["positions"]) == set(data["events"]) and
                set(evidence["conditional"]["positions"]) == set(data["examples"].values()),
                "secondary illustration coverage")
        check_supplements(data,extra,evidence)
        evidence = dict(evidence, sha256=saved["sha256"])
    return dict(data, sha256=snapshot["sha256"], repeats=extra, evidence=evidence)


def page(data, root=ROOT):
    def asset(filename):
        return (root/"web"/filename).read_text(encoding="utf-8")

    safe = canonical(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (asset("write.html").replace("@@STYLE@@", asset("write.css"))
            .replace("@@CODE@@", asset("write.js")).replace("@@DATA@@", safe))


def build(root=ROOT, *, target=None):
    output = (target if target is not None else root/"report")/"write.html"
    atomic(output, page(payload(root), root))
    return output
