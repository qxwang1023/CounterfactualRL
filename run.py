"""Entry point. Invoke with python run.py --help from the project directory."""
import os
for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_key] = "1"

import argparse
import sys

from lab.world import ROOT
from lab.storage import write


def demo(target=ROOT / "report"):
    from lab.oracle import Oracle
    from lab.publication import make_manual, page
    from lab.replay import branch, cases, critical
    from lab.storage import atomic
    for example in cases():
        trace = example["trace"]
        oracle = Oracle(trace.last.board)
        t, alt = example["t"], example["alt"]
        same, plan = branch(trace, t, alt, oracle)
        print(f"manual {example['id']:<7} t={t} {trace.actions[t-1]} -> {alt}  "
              f"original={trace.outcome} suffix={same.outcome} plan={plan.outcome} "
              f"critical={critical(trace, oracle)}")
    write(target / "demo.json", cases()[0]["trace"].export(), pretty=True)
    atomic(target / "manual.html", page(make_manual()))
    print(f"saved {target.name}/demo.json and {target.name}/manual.html")


def main():
    parser = argparse.ArgumentParser(description="CounterfactualRL")
    parser.add_argument("command", choices=("demo", "smoke", "experiment", "report"))
    parser.add_argument("--profile", choices=("smoke", "validation", "depth", "order", "pooling", "tail",
                                               "shared", "study", "logged", "clockcheck"),
                        default="study")
    parser.add_argument("--minutes", type=float, default=20)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-batches", type=int)
    args = parser.parse_args()
    print(f"Python {sys.version.split()[0]} {sys.executable} | local deterministic | CPU threads=1")
    if args.command == "demo":
        demo()
    elif args.command == "smoke":
        from lab.smoke import check
        check()
    elif args.command == "report":
        from lab.publication import build
        from lab.resources import peak_mib
        build()
        print(f"report peak MiB={peak_mib()}")
    elif args.command == "experiment":
        from lab.runner import execute
        from lab.storage import read
        config = read(ROOT / "config" / f"{args.profile}.json")
        try:
            print(execute(config, args.minutes, args.resume, max_batches=args.max_batches))
        except KeyboardInterrupt:
            print("interrupted; restart with --resume", file=sys.stderr)
            return 130
        except (ValueError, RuntimeError) as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
