"""Print metrics from immutable result files without touching any training stream."""
import argparse
import os
for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.analysis import text_summary

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", type=int)
    parser.add_argument("--partial", action="store_true", help="for a balanced subset only")
    args = parser.parse_args()
    text_summary(ROOT / "runs" / f"{args.number:03d}", args.partial)
