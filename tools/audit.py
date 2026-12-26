"""Independent arithmetic and frozen-policy audit of all completed held-out profiles."""
from __future__ import annotations

import os
for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"

import argparse
from collections import Counter
import hashlib
from math import fsum, isclose
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.analysis import parameters, require, summarize_cell
from lab.evidence import policy_at
from lab.measure import uniforms
from lab.oracle import Oracle
from lab.probability import terminal_mass
from lab.publication import locate, save_table
from lab.resources import peak_mib
from lab.runner import job_path, jobs, one_writer, verify_record
from lab.storage import canonical, digest, read, write
from lab.world import JAM, WON, Board, initial, legal, step
from tools.audit_batches import ReplayBatches


def check_endpoint(board, graph, record, cfg, axis, draws):
    policy = policy_at(record, axis)
    p = record["points"][record["views"][axis][-1]]
    observed = Counter()
    for episode in draws:
        s = initial(board)
        lost = False
        for u, z in episode:
            choices = legal(s)
            # Independent evaluation path using serialized argmax sets directly.
            t = {"pooled": -1, "exact": s.left, "tail4": min(s.left,5)}[policy.clock]
            top = policy.preferences.get((s.pose,t), choices)
            which = choices if u < cfg["eval_epsilon"] else top
            action = which[int(z * len(which))]
            require(action in choices, "policy selected an illegal action")
            after = step(s,action).after
            observed["evaluation_steps"] += 1
            if not lost:
                observed["at_risk"] += 1
                dist = graph.distance(after)
                if dist is None or dist > after.left:
                    observed["critical"] += 1
                    observed["wrong_key"] += bool(after.pose.latch and after.pose.latch != board.target)
                    require(any(a != action and graph.feasible(step(s,a).after) for a in choices),
                            "lost feasibility with no alternative")
                    lost = True
            s = after
            if s.ended:
                break
        require(s.ended and (s.status == WON) != lost, "endpoint reachability mismatch")
        observed["wins" if s.status == WON else "jams" if s.status == JAM else "timeouts"] += 1
    for key in ("evaluation_steps","at_risk","critical","wrong_key","wins","jams","timeouts"):
        require(p[key] == observed[key], f"{key}: {p[key]} differs from {observed[key]}")
    return observed["evaluation_steps"]


def checked_area(record, axis, cfg, summary):
    # Equally spaced checkpoints allow an independent weighted-sum formulation.
    curve = [record["points"][i] for i in record["views"][axis]]
    wins = [q["wins"] for q in curve]
    auc = (wins[0] + 2*sum(wins[1:-1]) + wins[-1]) / (2*cfg["intervals"]*cfg["episodes"])
    require(isclose(auc, summary["auc"], abs_tol=1e-13), "normalized area differs")
    first = min((i*cfg["budget"]//cfg["intervals"] for i,w in enumerate(wins)
                 if w >= cfg["episodes"]*cfg["threshold"]), default=None)
    require(first == summary["first"], "first attainment differs")
    for p in curve:
        require(p["train_wins"] <= p["train_episodes"] <= p["real"], "real episode count")
        require(p["sim_wins"] <= p["sim_terminals"] <= p["branch_starts"] <= p["simulated"],
                "simulated fragment count")
        if record["method"].startswith(("M", "R")):
            require(p["real"] <= p["branch_starts"] <= p["real"]+p["sim_terminals"],
                    "incorrect fragment restarts")
        else:
            require(p["branch_starts"] == p["simulated"], "one-step branch count")


def audit_profile(folder: Path, batches: ReplayBatches, baseline: dict, probabilities: list):
    info = parameters(folder)
    cfg = info["config"]
    maps = {k: Board.from_dict(v) for k,v in info["maps"].items()}
    solvers = {name: Oracle(board) for name,board in maps.items()}
    tally = Counter()
    comparison = Counter()
    errors = []
    working = hashlib.sha256()
    costs, times = [], []
    data_hashes = {}
    allowed_jobs = list(jobs(info))
    require({p.name for p in (folder/"cells").glob("*.json")} ==
            {job_path(folder,j).name for j in allowed_jobs}, "extra or missing record")
    for j in allowed_jobs:
        batches.guard()
        name, seed = j["map"], j["seed"]
        board = maps[name]
        raw = read(job_path(folder,j))
        verify_record(raw,j)
        r = raw["result"]
        working.update(canonical((j, r)).encode("utf-8"))
        graph = solvers[name]
        require(graph.expanded == r["nodes"], "search count differs")
        if cfg["name"] == "study" and j["method"] == "A":
            baseline[name,seed] = r["q_hash"]
        if cfg.get("shared"):
            if j["method"] == "A":
                require(baseline[name,seed] == r["q_hash"], "A baseline changed in logged check")
                data_hashes[name,seed] = digest(r["behavior"])
            require(data_hashes[name,seed] == r["behavior_hash"], "not the same input tape")
        durations = raw["seconds"]
        times.append(durations["cell"])
        require(0 <= durations["cell"] < 180, "long training cell")
        require(all(t >= 0 for t in durations["evaluation"]) and
                durations["training"] == sorted(durations["training"]), "bad wall timings")
        require(durations["cell"]+1e-6 >= durations["training"][-1]+fsum(durations["evaluation"])+
                durations["search"], "timing decomposition error")
        tally["cells"] += 1
        tally["expansions"] += r["nodes"]
        tally["scored_checkpoints"] += len(r["points"])
        tally["evaluation_steps"] += sum(p["evaluation_steps"] for p in r["points"])
        for stat in ("real","simulated","replayed","updates"):
            tally[stat] += r["points"][-1][stat]
        checked = set()
        draws = uniforms(seed,cfg["episodes"],board.limit)
        for row in summarize_cell(raw,cfg):
            tally["curves"] += 1
            axis = row["axis"]
            checked_area(r,axis,cfg,row)
            cost = row["real"]
            if cost in checked:
                continue
            checked.add(cost)
            tally["endpoints"] += 1
            tally["episodes_replayed"] += cfg["episodes"]

            def replay():
                steps = check_endpoint(board, graph, r, cfg, axis, draws)
                return steps, terminal_mass(initial(board), policy_at(r, axis), cfg["eval_epsilon"])

            point = r["points"][r["views"][axis][-1]]
            steps, masses = batches.endpoint(info["signature"], raw["checksum"], axis,
                                            point["evaluation_steps"], replay)
            tally["steps_replayed"] += steps
            probability = masses[WON]
            observed = row["rate"]
            hit, over = observed >= cfg["threshold"], probability >= cfg["threshold"]
            comparison["sample_only"] += hit and not over
            comparison["probability_only"] += over and not hit
            comparison["both"] += hit and over
            comparison["neither"] += not hit and not over
            errors.append(abs(observed - probability))
            axes = [a for a, v in r["views"].items() if r["points"][v[-1]]["real"] == cost]
            probabilities.append(dict(run=folder.name, profile=cfg["name"], map=name, seed=seed,
                raw_method=r["method"], axes="+".join(sorted(axes)), real=cost, sim=row["sim"],
                sampled=observed, **masses))
        costs.append(durations["training"][-1])
        batches.finish_cell()
    return dict(profile=cfg["name"], run=folder.name, signature=info["signature"],
                scientific_digest=working.hexdigest(), counts=dict(tally),
                cell_s=round(fsum(times),6), max_cell_s=round(max(times),6), train_s=round(fsum(costs),6),
                post_study=dict(threshold=cfg["threshold"], **comparison,
                    mean_absolute_error=fsum(errors)/len(errors), max_absolute_error=max(errors)))


def collect(batches):
    baseline = {}
    results = []
    probabilities = []
    for profile in ("study","logged","clockcheck"):
        batches.guard()
        folder = locate(profile)
        if folder is None:
            if profile == "study":
                raise SystemExit("no complete study")
            print(profile,"not present")
            continue
        result = audit_profile(folder, batches, baseline, probabilities)
        results.append(result)
        print(canonical(result),flush=True)
    return results, probabilities


def main(target=ROOT / "report", *, resume=False):
    batches = ReplayBatches(ROOT, rebuild=target != ROOT / "report", resume=resume)
    batches.guard()
    with one_writer(batches.path.parent):
        try:
            results, probabilities = collect(batches)
            batches.guard()
        except (KeyboardInterrupt, SystemExit):
            batches.save()
            raise
        save_table(target / "endpoint-probabilities.csv", probabilities)
        write(target / "audit.json", dict(profiles=results), pretty=True)
        batches.save(finished=True)
    print("verified", len(results), "profiles, peak MiB", peak_mib(),
          f"endpoints reused={batches.reused} recomputed={batches.computed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true",
                        help="reuse verified local endpoint work from an interrupted audit")
    try:
        main(resume=parser.parse_args().resume)
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
