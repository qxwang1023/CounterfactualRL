"""Fast numerical checks with a fixed, independently scored two-seed baseline."""
from time import perf_counter
from .measure import run_baseline
from .storage import read
from .world import ROOT, boards


def check():
    config = read(ROOT / "config" / "smoke.json")
    board = boards()["short"]
    stamp = perf_counter()
    for seed in config["seeds"]:
        result = run_baseline(board, seed, config)
        points = result["points"]
        rates = [p["wins"]/p["episodes"] for p in points]
        print(f"A short seed={seed}  wins={rates}  training={result['seconds']['training'][-1]:.3f}s  "
              f"eval={sum(result['seconds']['evaluation']):.3f}s  search={result['nodes']} nodes")
        if (points[-1]["updates"] != config["budget"]
                or points[0]["wins"] != {11: 0, 23: 1}[seed]
                or rates[-1] < config["threshold"]
                or any(p["critical"] + p["wins"] != p["episodes"] for p in points)):
            raise AssertionError("baseline count mismatch")
    print(f"smoke OK  {perf_counter() - stamp:.3f}s")
