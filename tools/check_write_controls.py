"""Read-only controls for the paid-write study, starting from original study cells."""
from __future__ import annotations

import os
for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"

from fractions import Fraction
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.design import Method
from lab.learn import Learning, QTable, Trainer, key, observe
from lab.probability import continuation, terminal_mass
from lab.resources import peak_mib
from lab.runner import job_path, jobs, manifest, one_writer, remaining, verify_record
from lab.storage import canonical, digest, read
from lab.world import WON, Board, initial
from tools.check_pairs import references


def require(test, message):
    if not test:
        raise ValueError(message)


def budget_pair(info, get_result, guard):
    """Integrate exact rational intervals against the actual charged axis."""
    cfg = info["config"]
    external = references()["all/C1-B1"]
    result = {}
    for axis, replay in (("real", "B1"), ("total", "B1T")):
        costs = {}
        differences = []
        for i, seed in enumerate(cfg["seeds"]):
            per_map = []
            for layout in cfg["maps"]:
                guard()
                areas = []
                for method in ("C1", replay):
                    r = get_result(layout, seed, method)
                    curve = [r["points"][index] for index in r["views"][axis]]
                    area = Fraction()
                    previous_tick = prev_wins = 0
                    for index, p in enumerate(curve):
                        n = p["real"]
                        sim = n if method == "C1" else 0
                        reused = {"C1": 0, "B1": n, "B1T": n//2}[method]
                        tick = n + (sim if axis == "total" else 0)
                        require(tick == index * 600 and p["episodes"] == 32, "checkpoint")
                        require([p["simulated"], p["replayed"], p["updates"]] ==
                                [sim, reused, n + sim + reused], "training costs")
                        area += Fraction((p["wins"] + prev_wins) * (tick - previous_tick),
                                         2 * p["episodes"] * cfg["budget"])
                        previous_tick, prev_wins = tick, p["wins"]
                    require(previous_tick == 12000, "incomplete axis")
                    costs[method] = dict(real=n, simulated=sim, replayed=reused,
                                         updates=p["updates"])
                    areas.append(area)
                per_map.append(areas[0] - areas[1])
            d = sum(per_map) / len(per_map)
            ref = external["points"][i]
            require(ref["seed"] == seed and abs(float(d)-ref[axis]["gap"]) <= 1e-14,
                    "CSV does not match the raw seed pair")
            differences.append(d)
        mean = sum(differences) / len(differences)
        require(round(float(mean), 6) == {"real": .027891, "total": -.118581}[axis],
                "wrong historical contrast")
        result[axis] = dict(mean=float(mean), fraction=str(mean), end=costs,
                            seeds=len(differences), by_seed=list(map(float, differences)))
    return result


def historical_update(info, get_result, guard):
    """Observe the actual call inside tick, including the pre-increment real counter."""
    cfg = info["config"]
    board = Board.from_dict(info["maps"]["long"])
    start = initial(board)
    baseline = get_result("long", 106, "B2T")
    trainer = Trainer(board, 106, Learning(**cfg["learning"]), Method.parse("B2T"))
    tol = 1e-12
    evidence = {}

    class ObserveOne(QTable):
        def capture(self, sample):
            policy = self.freeze()
            k = key(observe(sample.state), "exact")
            row = self.rows[k]
            mass = terminal_mass(start, policy, cfg["eval_epsilon"])
            back = continuation(policy, cfg["eval_epsilon"])(start)
            require(abs(mass[WON]-back) <= tol, "forward and reverse integration")
            return dict(q=dict(row), greedy=list(policy.preferences[k]),
                        chance=mass[WON], backward=back, q_hash=digest(self.values()))

        def update(self, sample):
            if self.updates != 19983:
                return super().update(sample)
            require(trainer.real == 11990 and trainer.replays == 7993 and trainer.sim == 0
                    and trainer.s == sample.state, "unexpected tick at historical update")
            evidence.update(real=trainer.real+1, update=self.updates+1, kind="real",
                            state=sample.state.data(), action=sample.action, before=self.capture(sample))
            td = super().update(sample)
            evidence.update(td=td, after=self.capture(sample))
            return td

    trainer.q = ObserveOne(trainer.params)
    for i in range(12000):
        if i % 64 == 0:
            guard()
        trainer.tick()
    require(digest(trainer.q.values()) == baseline["q_hash"] and
            trainer.q.freeze().data() == baseline["policy"], "end table")
    end = baseline["points"][-1]
    for name, val in trainer.counts().items():
        require(val == end[name], f"terminal {name}")
    evidence.update(remaining_real=trainer.real-evidence["real"], end=trainer.counts(),
                    end_hash=baseline["q_hash"])
    saved = read(ROOT / "report/drift.json")
    sample, = [r for r in saved["row_updates"] if r["update"] == evidence["update"]]
    require((sample["source"], sample["real"], sample["action"]) ==
            (evidence["kind"], evidence["real"], evidence["action"]), "update identity")
    for tag, shown in (("before", 73.90), ("after", .38)):
        actual = evidence[tag]
        require(actual["q"] == sample[tag] and abs(actual["chance"]-sample["p_"+tag]) <= tol,
                "saved row or probability differs")
        require(round(100*actual["chance"], 2) == shown, "wrong reported value")
    return evidence


def run(guard):
    folder = ROOT / "runs/008"
    info = read(folder / "parameters.json")
    require(info == manifest(read(ROOT / "config/study.json")), "original study signature")
    index = {(j["map"], j["seed"], j["method"]): j for j in jobs(info)}

    def get_result(layout, seed, method):
        job = index[layout, seed, method]
        data = read(job_path(folder, job))
        verify_record(data, job)
        return data["result"]

    guard()
    result = dict(study=info["signature"], curves=budget_pair(info, get_result, guard),
                  update=historical_update(info, get_result, guard))
    guard()
    return result


if __name__ == "__main__":
    start = perf_counter()
    stop = start + min(150, remaining(ROOT, 3))

    def guard():
        if (ROOT / "STOP_REQUESTED").exists() or perf_counter() >= stop:
            raise SystemExit("STOP_REQUESTED or controls time limit")

    guard()
    with one_writer(ROOT / "runs"):
        result = run(guard)
        print(canonical(dict(result=result, sha256=digest(result),
                             peak_mib=peak_mib(), seconds=perf_counter()-start)))
