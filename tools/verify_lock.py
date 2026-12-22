"""Record or check the study design independently of optional reporting changes."""
from pathlib import Path
import argparse
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.runner import SCIENCE, manifest
from lab.storage import digest, read, write

PROFILES = ("study", "logged", "clockcheck")
LOCK = ROOT / "config/lock.json"


def snapshot():
    files = ["lab/" + s for s in SCIENCE]
    files += ["lab/analysis.py", "lab/evidence.py", "lab/replay.py",
              "lab/storage.py", "config/maps.json", "docs/protocol.md"]
    inputs = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in sorted(files)}
    validation = read(ROOT / "config/validation.json")
    configs = {}
    for name in PROFILES:
        config = read(ROOT / f"config/{name}.json")
        if config["seeds"] != list(range(101, 121)) or set(config["seeds"]) & set(validation["seeds"]):
            raise SystemExit("unexpected or overlapping seed set")
        for k in ("maps", "budget", "intervals", "threshold", "episodes", "eval_epsilon"):
            if validation[k] != config[k]:
                raise SystemExit(f"changed design: {k}")
        info = manifest(config)
        configs[name] = dict(parameters=digest(config), maps=info["map_hash"],
                             cells=len(config["maps"])*len(config["seeds"])*len(config["methods"]))
    return dict(inputs=inputs, profiles=configs)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    data = snapshot()
    if args.record:
        if LOCK.exists():
            raise SystemExit("lock already exists")
        write(LOCK, data, pretty=True)
    if read(LOCK) != data:
        raise SystemExit("science files, plan or configurations have changed")
    print("study lock OK", digest(data), {name: obj["cells"] for name, obj in data["profiles"].items()})
