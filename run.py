"""Entry point. Invoke with python run.py --help from the project directory."""
import os
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_key] = "1"

import argparse
import sys

from lab.world import ROOT
from lab.storage import write


def demo():
    from lab.oracle import Oracle
    from lab.replay import branch, cases, critical
    for example in cases():
        trace = example["trace"]
        oracle = Oracle(trace.last.board)
        t, alt = example["t"], example["alt"]
        same, plan = branch(trace, t, alt, oracle)
        print(f"manual {example['id']:<7} t={t} {trace.actions[t-1]} -> {alt}  "
              f"original={trace.outcome} suffix={same.outcome} plan={plan.outcome} "
              f"critical={critical(trace, oracle)}")
    out = ROOT / "report" / "demo.json"
    write(out, cases()[0]["trace"].export(), pretty=True)
    print("saved report/demo.json")


def main():
    parser = argparse.ArgumentParser(description="CounterfactualRL")
    parser.add_argument("command", choices=("demo",))
    args = parser.parse_args()
    print(f"Python {sys.version.split()[0]} {sys.executable} | local deterministic | CPU threads=1")
    if args.command == "demo":
        demo()


if __name__ == "__main__":
    main()
