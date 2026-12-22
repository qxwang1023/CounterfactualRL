"""Verify or reconstruct the six source files fingerprinted by a saved run."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ("world.py", "learn.py", "design.py", "measure.py", "oracle.py", "runner.py")
SUPPORT = ("__init__.py", "storage.py", "resources.py", "analysis.py")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def recover(name: str, target: str, base: bytes, history: dict) -> bytes:
    """Apply zero-based [start, stop) line replacements in reverse order."""
    current = sha256(base).hexdigest()
    if target == current:
        return base
    edit = history.get(target)
    if not edit or edit["file"] != name or edit["base"] != current:
        raise ValueError(f"unknown historical input or modified base for {name}")
    lines = base.splitlines(keepends=True)
    limit = len(lines)
    for start, stop, replacement in reversed(edit["changes"]):
        if not 0 <= start <= stop <= limit:
            raise ValueError("out-of-bounds or overlapping line edits")
        lines[start:stop] = [replacement.encode("utf-8")]
        limit = start
    result = b"".join(lines)
    if sha256(result).hexdigest() != target:
        raise ValueError(f"bad historical source digest for {name}")
    return result


def sources(folder: Path) -> dict[str, bytes]:
    info = read(folder / "parameters.json")
    if set(info["code"]) != set(FILES):
        raise ValueError("unexpected list of code inputs")
    history = read(ROOT / "config/history.json")
    return {name: recover(name, info["code"][name], (ROOT / "lab" / name).read_bytes(), history)
            for name in FILES}


def materialize(folder: Path, target: Path):
    """Create a new directory only. Never patch the original experiment."""
    files = sources(folder)
    files.update({name: (ROOT / "lab" / name).read_bytes() for name in SUPPORT})
    target.mkdir(parents=True, exist_ok=False)
    (target / "lab").mkdir()
    for name, data in files.items():
        (target / "lab" / name).write_bytes(data)
    (target / "config").mkdir()
    (target / "config/maps.json").write_bytes((ROOT / "config/maps.json").read_bytes())
    (target / "parameters.json").write_bytes((folder / "parameters.json").read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", type=int, metavar="RUN", help="write the verified sources for inspection")
    number = parser.parse_args().restore
    if number is not None:
        if number < 1:
            parser.error("positive run number required")
        directory = ROOT / ".local" / "reproduce" / f"{number:03d}"
        materialize(ROOT / "runs" / directory.name, directory)
        print("restored", directory.relative_to(ROOT))
    else:
        records = sorted((ROOT / "runs").glob("[0-9]*/parameters.json"))
        if not records:
            parser.error("no saved runs")
        for record in records:
            print(record.parent.name, len(sources(record.parent)), "scientific files matched")
