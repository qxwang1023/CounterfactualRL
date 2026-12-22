"""Reduce verified checkpoint counts. Never train or search when summarizing a run."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import fmean, median, stdev

from .design import Method
from .runner import job_path, jobs, verify_record
from .storage import digest, read

AXES = ("real", "total")


def require(check, what):
    if not check:
        raise ValueError(what)


def parameters(folder: Path):
    info = read(folder / "parameters.json")
    require(digest({k: v for k, v in info.items() if k != "signature"}) == info["signature"],
            "parameter signature mismatch")
    require(digest(info["maps"]) == info["map_hash"], "map digest mismatch")
    return info


def trapezoids(xs, ys) -> float:
    require(len(xs) == len(ys) and len(xs) >= 2 and xs[0] == 0
            and all(a < b for a, b in zip(xs, xs[1:])), "invalid abscissa")
    return sum((ys[i] + ys[i+1]) * (b-a) * 0.5
               for i, (a, b) in enumerate(zip(xs, xs[1:]))) / xs[-1]


def summarize_cell(record: dict, cfg: dict):
    job, r, times = record["job"], record["result"], record["seconds"]
    method = Method.parse(job["method"])
    ticks, views = method.schedule(cfg["budget"], cfg["intervals"])
    points = r["points"]
    require(views == r["views"] and [p["real"] for p in points] == ticks, "bad checkpoint indices")
    require(len(times["training"]) == len(points) == len(times["evaluation"]), "missing times")
    for p in points:
        require(p["wins"] + p["jams"] + p["timeouts"] == p["episodes"] == cfg["episodes"],
                "episode accounting mismatch")
        require(p["critical"] == p["episodes"] - p["wins"] and
                0 <= p["wrong_key"] <= p["critical"] <= p["at_risk"] <= p["evaluation_steps"],
                "inconsistent feasibility counts")
        extra = method.extra(p["real"])
        require(p["updates"] == p["real"] + extra and
                p["simulated"] == (extra if method.model else 0) and
                p["replayed"] == (0 if method.model else extra), "update accounting mismatch")
    for axis, indices in views.items():
        curve = [points[i] for i in indices]
        xs = [p["real"] + (p["simulated"] if axis == "total" else 0) for p in curve]
        require(xs == [cfg["budget"]*i // cfg["intervals"] for i in range(cfg["intervals"]+1)],
                "evaluation cost mismatch")
        ys = [p["wins"]/p["episodes"] for p in curve]
        p = curve[-1]
        first = next((x for x, y in zip(xs, ys) if y >= cfg["threshold"]), None)
        train = times["training"][indices[-1]]
        ev = sum(times["evaluation"][i] for i in indices)
        yield dict(axis=axis, method=method.label, raw_method=r["method"], seed=job["seed"],
                   map=job["map"], curve=ys, rate=ys[-1], auc=trapezoids(xs, ys), first=first,
                   error=p["critical"]/p["at_risk"] if p["at_risk"] else None,
                   critical=p["critical"], at_risk=p["at_risk"], wrong_key=p["wrong_key"],
                   real=p["real"], sim=p["simulated"], replay=p["replayed"], updates=p["updates"],
                   trained=p["train_episodes"], train_wins=p["train_wins"], nodes=r["nodes"],
                   eval_steps=sum(a["evaluation_steps"] for a in curve),
                   training_s=train, evaluation_s=ev, search_s=times["search"],
                   measured_s=train+ev+times["search"])


def load_run(folder: Path, *, partial=False):
    info = parameters(folder)
    rows, missing = [], []
    logs = {}
    for job in jobs(info):
        path = job_path(folder, job)
        if not path.is_file():
            missing.append(path.name)
            continue
        record = read(path)
        verify_record(record, job)
        if info["config"].get("shared"):
            r = record["result"]
            last = r["points"][-1]
            key = job["map"], job["seed"]
            observed = r["behavior_hash"], last["train_wins"], last["train_episodes"]
            if job["method"] == "A":
                require(digest(r["behavior"]) == r["behavior_hash"], "behavior digest mismatch")
                logs[key] = observed
            require(logs.get(key) == observed, "real data or episode boundaries differ")
        rows.extend(summarize_cell(record, info["config"]))
    if missing and not partial:
        raise ValueError(f"{len(missing)} incomplete cells; first missing: {missing[0]}")
    return info, rows


def group(rows, *keys) -> dict:
    by = defaultdict(list)
    for row in rows:
        by[tuple(row[k] for k in keys)].append(row)
    return dict(by)


def seed_averages(rows, key: str) -> dict[int, float]:
    by = group(rows, "seed")
    sets = [{item["map"] for item in vals} for vals in by.values()]
    require(sets and all(s == sets[0] for s in sets) and len(sets[0])*len(sets) == len(rows),
            "unbalanced or repeated seed/map cells")
    return {seed: fmean(r[key] for r in vals) for (seed,), vals in by.items()}


def summary(rows) -> dict:
    """All columns are per map-seed unless a count is explicitly a sum."""
    observed = [r["first"] for r in rows if r["first"] is not None]
    out = dict(n=len(rows), reached=len(observed), median_first=median(observed) if observed else None)
    for field in ("rate", "auc", "error"):
        vals = seed_averages(rows, field)
        out["seeds"] = len(vals)
        out[field] = fmean(vals.values())
        out[field+"_sd"] = stdev(vals.values()) if len(vals) > 1 else None
    for field in ("real", "sim", "replay", "updates", "nodes", "eval_steps", "training_s",
                  "evaluation_s", "search_s", "measured_s", "train_wins", "wrong_key", "critical"):
        out[field] = fmean(r[field] for r in rows)
    out["curve"] = [fmean(v) for v in zip(*(r["curve"] for r in rows), strict=True)]
    return out


def paired(left, right, key="auc", repeats=5000) -> dict:
    a, b = seed_averages(left, key), seed_averages(right, key)
    require({(r["seed"], r["map"]) for r in left} == {(r["seed"], r["map"]) for r in right},
            "paired comparison requires matching maps and seeds")
    diffs = [a[s]-b[s] for s in sorted(a)]
    rng = Random(9017)
    estimates = sorted(fmean(rng.choices(diffs, k=len(diffs))) for _ in range(repeats))
    return dict(mean=fmean(diffs), low=estimates[int(repeats*0.025)],
                high=estimates[int(repeats*0.975)-1], n=len(diffs),
                positive=sum(v > 0 for v in diffs), negative=sum(v < 0 for v in diffs))


def extremes(left, right):
    """Largest paired drops first. Never discard a censored or failed run."""
    ix = {(r["map"], r["seed"]): r for r in right}
    require(len(ix) == len(left) == len(right), "unbalanced controls")
    pairs = [(a, ix[a["map"], a["seed"]]) for a in left]
    return sorted(pairs, key=lambda pair: (pair[0]["auc"] - pair[1]["auc"], pair[0]["map"],
                                           pair[0]["seed"]))


def text_summary(folder: Path, partial=False):
    info, rows = load_run(folder, partial=partial)
    cfg = info["config"]
    print(f"{folder.name} {cfg['name']}  {len(rows)} budget-specific curves")
    for axis in AXES:
        print(f"\n{axis}   method   n   success    auc    hit   median     error   "
              "short/mid/long AUC    train(s)")
        by = group([r for r in rows if r["axis"] == axis], "method")
        for (name,), values in by.items():
            stats = summary(values)
            aucs = [fmean(r["auc"] for r in group_rows)
                    for group_rows in group(values, "map").values()]
            med = stats["median_first"]
            print(f"         {name:<4}   {stats['n']:3d}   {stats['rate']:.3f}    {stats['auc']:.3f}"
                  f"   {stats['reached']:3d}   {med if med is not None else '-':>6}   "
                  f"{stats['error']:7.4f}   " + " ".join(f"{a:.3f}" for a in aucs)
                  + f"   {stats['training_s']:.3f}")
        for a, b in (("B1", "A"), ("C1", "B1"), ("D1", "C1"), ("C1", "A"), ("M4", "C4")):
            if (a,) not in by or (b,) not in by:
                continue
            left, right = by[a,], by[b,]
            delta = paired(left, right)
            x, y = extremes(left, right)[0]
            print(f"{a} - {b}  dAUC {delta['mean']:+.4f}  "
                  f"[{delta['low']:+.4f}, {delta['high']:+.4f}]  "
                  f"worst {x['map']} seed {x['seed']}: {x['auc'] - y['auc']:+.4f}")
