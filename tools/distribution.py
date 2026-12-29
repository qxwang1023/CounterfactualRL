"""Define the public project tree independently of a local session and new runs."""
from __future__ import annotations

from itertools import product

from lab.storage import digest, read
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
