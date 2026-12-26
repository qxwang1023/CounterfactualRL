"""Regenerate every distributed report in scratch space and compare exact bytes."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import read


def require_interpreter(expected, actual):
    if tuple(expected) != tuple(actual[:2]):
        version = ".".join(map(str, expected))
        raise ValueError(f"Replaying the training checkpoint needs Python {version}. "
                         "Run python tools/verify.py without --full to check the saved results.")


def preflight():
    parameters = ROOT / "runs/008/parameters.json"
    if not parameters.is_file():
        raise ValueError("Missing runs/008. Use a full project checkout or the full project ZIP.")
    require_interpreter(read(parameters)["python"], sys.version_info)


def compare_reports(supplied: Path, rebuilt: Path) -> int:
    def files(directory):
        return {p.relative_to(directory) for p in directory.rglob("*") if p.is_file()}

    expected, generated = files(supplied), files(rebuilt)
    if not expected:
        raise ValueError("The supplied report directory is empty.")
    errors = []
    for path in sorted(expected | generated):
        if path not in expected:
            errors.append(f"missing from distribution: {path}")
        elif path not in generated:
            errors.append(f"not regenerated: {path}")
        elif (supplied / path).read_bytes() != (rebuilt / path).read_bytes():
            errors.append(f"changed: {path}")
    if errors:
        raise ValueError("Rebuild mismatch: " + ", ".join(errors))
    return len(expected)


def main(*, resume=False):
    preflight()
    from run import demo
    from lab.publication import build
    from tools import audit, drift

    scratch = ROOT / ".local"
    scratch.mkdir(exist_ok=True)
    if scratch.resolve() != scratch:
        raise ValueError("Expected a local scratch directory inside this project.")
    with TemporaryDirectory(dir=scratch, prefix="rebuild-") as temporary:
        destination = Path(temporary).resolve()
        if destination.parent != scratch:
            raise ValueError("Unexpected rebuild destination.")
        for task in (demo, build, audit.main, drift.main):
            if (ROOT / "STOP_REQUESTED").exists():
                raise SystemExit("Rebuild interrupted by STOP_REQUESTED.")
            print(f"Rebuilding with {task.__module__}.{task.__name__}", flush=True)
            if task is audit.main:
                task(target=destination, resume=resume)
            else:
                task(target=destination)
        count = compare_reports(ROOT / "report", destination)
    print(f"Rebuilt {count} files, byte-for-byte match. Supplied files left in place.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true",
                        help="reuse local endpoint work from an interrupted rebuild")
    try:
        main(resume=parser.parse_args().resume)
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
