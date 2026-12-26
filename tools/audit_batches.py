"""Bounded audit batches. Only the two expensive endpoint calculations can be reused."""
from __future__ import annotations

import hashlib
from math import fsum, isclose
from pathlib import Path
import sys
from time import perf_counter

from lab.runner import remaining
from lab.storage import digest, read, write
from lab.world import JAM, OUT, WON

ROOT = Path(__file__).resolve().parents[1]
BATCH_SIZE = 100
LIMIT_SECONDS = 165
COLUMNS = (WON, JAM, OUT)


def identity():
    sources = [*sorted((ROOT / "lab").glob("*.py")), ROOT / "tools/audit.py", Path(__file__)]
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    return digest([1, sys.implementation.name, sys.version, sys.platform, hashes])


class ReplayBatches:
    """Always reread and validate original records, including on explicit resume."""

    def __init__(self, root: Path, *, rebuild: bool, resume: bool):
        self.root = root
        name = "rebuild.json" if rebuild else "report.json"
        self.path = root / ".local" / "audit" / name
        if self.path.resolve() != self.path:
            raise ValueError("Expected an audit checkpoint inside the project.")
        self.code = identity()
        self.entries = {}
        self.reused = self.computed = self.cells = 0
        self.deadline = None
        if resume and self.path.exists():
            self._load()

    def _load(self):
        try:
            data = read(self.path)
            entries = data["entries"]
            if (not isinstance(entries, dict)
                    or data["checksum"] != digest([data["code"], entries])):
                raise ValueError("bad checksum")
            if data["code"] == self.code:
                self.entries = entries
            else:
                print("Audit code or interpreter changed. Replaying all endpoints.")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid audit checkpoint. Run again without --resume.") from exc

    def save(self, *, finished=False):
        # Drop completed work after publication. Full verification never reads these files.
        entries = {} if finished else self.entries
        write(self.path, dict(code=self.code, entries=entries, checksum=digest([self.code, entries])))

    def guard(self):
        if (self.root / "STOP_REQUESTED").exists():
            raise SystemExit("Audit stopped by STOP_REQUESTED. No partial report published.")
        if self.deadline is None:
            self.deadline = perf_counter() + min(LIMIT_SECONDS, remaining(self.root, 3))
        if perf_counter() >= self.deadline:
            raise SystemExit("Audit batch out of time. No partial report published. Retry with --resume.")

    def finish_cell(self):
        self.cells += 1
        self.guard()
        if self.cells % BATCH_SIZE == 0:
            self.save()
            self.deadline = None
            print(f"Audit: {self.cells} records, {self.reused} endpoints reused, "
                  f"{self.computed} recomputed", flush=True)

    def endpoint(self, signature, checksum, axis, expected_steps, compute):
        key = digest([signature, checksum, axis])
        if key in self.entries:
            entry = self.entries[key]
            self.reused += 1
        else:
            steps, mass = compute()
            entry = [steps, *(mass[k] for k in COLUMNS)]
            self.computed += 1
        if (not isinstance(entry, list) or len(entry) != 4 or type(entry[0]) is not int
                or entry[0] != expected_steps
                or not all(type(p) in (int, float) and 0 <= p <= 1 for p in entry[1:])
                or not isclose(fsum(entry[1:]), 1, rel_tol=0, abs_tol=1e-12)):
            raise ValueError("Invalid endpoint result. Run again without --resume.")
        self.entries[key] = entry
        return entry[0], dict(zip(COLUMNS, entry[1:]))
