"""Define the public project tree independently of a local session and new runs."""
from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path, PurePosixPath
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab.storage import canonical, digest, read
from tools.milestone import ROOT, TOP_FILES, listed

PROFILES = ("smoke", "validation", "depth", "order", "pooling", "tail", "shared",
            "study", "logged", "clockcheck")
FIGURES = {key + ext for key in ("fork", "decision", "curves", "effects", "drift", "seeds", "replication", "screen")
           for ext in (".svg", ".en.svg")}
PAGES = ("index.html", "manual.html", "branch.html", "drift.html", "write.html", "replication.html", "screen.html")
REPORTS = set(PAGES) | FIGURES | {
    "audit.json", "demo.json", "drift.json", "failure.json", "intervention.json",
    "learned-error.json", "learned-win.json", "summary.json", "metrics.csv",
    "curves.csv", "endpoint-probabilities.csv",
}


def public_names() -> set[str]:
    names = set(TOP_FILES)
    for path in listed():
        relative = path.relative_to(ROOT)
        if not any(part.startswith(".") for part in relative.parts):
            names.add(relative.as_posix())
    names.update(f"report/{name}" for name in REPORTS)
    for i, profile in enumerate(PROFILES, 1):
        cfg = read(ROOT / "config" / f"{profile}.json")
        prefix = f"runs/{i:03d}"
        names.add(f"{prefix}/parameters.json")
        for layout, seed, method in product(cfg["maps"], cfg["seeds"], cfg["methods"]):
            names.add(f"{prefix}/cells/{layout}-{seed}-{method}.json")
    return names


def record_group(hashes: dict[str, str]) -> dict:
    """Hash the canonical map of POSIX file names to raw SHA-256 digests."""
    return dict(files=len(hashes), sha256=digest(hashes))


def check_group(number: str, hashes: dict[str, str], expected: dict):
    if record_group(hashes) != expected:
        raise ValueError(f"Raw files for runs/{number} differ from config/records.json. "
                         "Check file names, bytes and LF line endings.")


def inspect_files(root: Path, names, records: dict) -> dict:
    """Verify bytes in a checkout or an unpacked project, independent of Git and .local."""
    base = root.resolve(strict=True)
    manifest, seen, total = {}, set(), 0
    groups = {f"{i:03d}": {} for i in range(1, len(PROFILES)+1)}
    if set(records) != set(groups):
        raise ValueError("Incomplete or unexpected published run identifiers.")
    for name in sorted(names):
        if (base / "STOP_REQUESTED").exists():
            raise SystemExit("Distribution check stopped by STOP_REQUESTED.")
        rel = PurePosixPath(name)
        if (not rel.parts or rel.is_absolute() or ".." in rel.parts or str(rel) != name
                or ":" in name or "\\" in name or name.casefold() in seen):
            raise ValueError(f"Ambiguous inventory path: {name!r}")
        seen.add(name.casefold())
        if name not in TOP_FILES:
            head = rel.parts[0]
            if (head not in {"lab", "config", "docs", "tests", "tools", "web", "report", "runs"}
                    or any(p.startswith(".") for p in rel.parts)):
                raise ValueError(f"Outside the public inventory: {name!r}")
            if head == "runs" and (len(rel.parts) < 3 or rel.parts[1] not in groups):
                raise ValueError(f"Non-public run: {name!r}")
            if head == "report" and (len(rel.parts) != 2 or rel.name not in REPORTS):
                raise ValueError(f"Unexpected report: {name!r}")
        path = base / name
        if not path.is_file() or path.resolve() != path or path.is_symlink():
            raise ValueError(f"Missing or indirect file: {name}")
        payload = path.read_bytes()
        total += len(payload)
        manifest[name] = sha256(payload).hexdigest()
        if rel.parts[0] == "runs":
            groups[rel.parts[1]][name] = manifest[name]
    for number, group in groups.items():
        check_group(number, group, records[number])
    return dict(schema="counterfactualrl-files/1", bytes=total, **record_group(manifest),
                groups=len(groups), entries=manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify files and report the tree digest (default)")
    mode.add_argument("--manifest", action="store_true", help="emit verified per-file SHA-256 values as JSON")
    args = parser.parse_args()
    try:
        result = inspect_files(ROOT, public_names(), read(ROOT/"config/records.json"))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if not args.manifest:
        result.pop("entries")
    print(canonical(result))


if __name__ == "__main__":
    main()
