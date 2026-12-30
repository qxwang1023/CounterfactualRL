"""Validate and account for 024 run directories. All writes require the project lock."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import re

from lab.storage import canonical, digest, read, write
from tools import quota_batch as unit
from tools import quota_seal as seal
from tools.write_reference import require

MANIFEST = "manifest.json"
FORMAT = "quota-run/1"


def regular(path):
    return (path.is_file() and not path.is_symlink() and path.resolve() == path
            and path.stat().st_nlink == 1)


def local_dir(path):
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink()
            and (not path.exists() or path.is_dir()), "invalid directory " + path.name)
    return path


def commit(path, content, *, create):
    """Never repair an existing manifest or gate in place."""
    local_dir(path.parent)
    if path.parent.exists():
        require(not any(orphan(p.name, (path.name,)) for p in path.parent.glob("."+path.name+".*.tmp")),
                "unresolved atomic fragment for " + path.name)
    if create and not path.exists():
        require(path.resolve() == path and not path.is_symlink(), "redirected " + path.name)
        write(path, content)
    require(regular(path) and path.read_bytes() == (canonical(content)+"\n").encode("utf-8"),
            "missing or different " + path.name)


def fingerprint(path):
    require(regular(path), "missing or redirected " + path.name)
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def orphan(name, expected):
    """Only the exact temporary names created by lab.storage.atomic."""
    return any(name.startswith("."+stem+".") and
               re.fullmatch(re.escape("."+stem+".")+r"[a-z0-9_]{8}\.tmp", name)
               for stem in expected)


class Ledger:
    def __init__(self, root, schedule, runs, raw_limit):
        self.root = local_dir(root)
        require(root.exists(), "create a study root first")
        self.runs = local_dir(root / "runs")
        self.config = local_dir(root / "config")
        self.schedule = schedule
        require(type(raw_limit) is int and 0 < raw_limit <= 58_000_000, "raw budget")
        self.limit = raw_limit
        expected = dict(zip(("pilot", *unit.PHASES), (f"{i:03d}" for i in range(43, 54)), strict=True))
        require(runs == expected, "run layout")
        self.directories = {k: self.runs/expected[k] for k in unit.PHASES}
        self.manifests, self.expected = {}, {}
        for phase in unit.PHASES:
            tasks = list(schedule.tasks(phase))
            names = frozenset(unit.filename(job) for job in tasks)
            require(len(tasks) == len(names), "duplicate receipt name")
            self.expected[phase] = names
            self.manifests[phase] = dict(schema=FORMAT, registration=schedule.registration,
                                         experiment=schedule.experiment, phase=phase, order=digest(tasks),
                                         count=len(names), gate=unit.GATE[phase])

    def folder(self, phase):
        return local_dir(self.directories[phase])

    def path(self, task):
        return unit.path_for(self.folder(task["phase"]), task)

    def inventory(self, phase, *, create=False, complete=False):
        directory = self.folder(phase)
        expected = self.expected[phase]
        manifest = directory / MANIFEST
        cells = local_dir(directory / "cells")
        present, size = set(), 0
        contents = {p.name for p in directory.iterdir()} if directory.exists() else set()
        require(contents <= {MANIFEST, "cells"}, "unexpected file in " + phase)
        require(not contents or manifest.exists(), "nonempty run without a manifest")
        # A process can stop after mkdir but before its first complete manifest.
        # Once an orphan has been quarantined this empty directory is reusable.
        if create or contents:
            commit(manifest, self.manifests[phase], create=create)
            size += manifest.stat().st_size
            if cells.exists():
                for path in cells.iterdir():
                    require(path.name in expected and regular(path),
                            "unrecognized or incomplete receipt in " + phase + ": " + path.name)
                    present.add(path.name)
                    size += path.stat().st_size
        if complete:
            require(expected == present and (manifest.exists() or not expected),
                    f"{phase}: {len(expected-present)} incomplete units")
        return dict(phase=phase, present=len(present), expected=len(expected),
                    missing=len(expected-present), bytes=size)

    def quarantine_dir(self):
        return local_dir(self.root / ".local" / "quota-incomplete" / self.schedule.experiment)

    def rejected_bytes(self):
        location = self.quarantine_dir()
        used = 0
        if location.exists():
            for path in location.iterdir():
                require(regular(path), "invalid quarantine entry")
                used += path.stat().st_size
        return used

    def isolate(self, target):
        """Move only incomplete atomic fragments. Preserve all named receipts."""
        if target in seal.STAGES:
            search = [(local_dir(self.config), (seal.filename(target),))]
        else:
            directory = self.folder(target)
            manifest = directory / MANIFEST
            cells = local_dir(directory/"cells")
            if manifest.exists():
                commit(manifest, self.manifests[target], create=False)
            else:
                require(not cells.exists() or not any(cells.iterdir()), "unidentified fragments")
            search = [(directory, (MANIFEST,)), (cells, self.expected[target])]
        moved = []
        store = self.quarantine_dir()
        for folder, valid in search:
            if folder.exists():
                for path in sorted(folder.iterdir()):
                    if not path.name.endswith(".tmp") or not orphan(path.name, valid):
                        continue
                    require(regular(path) and path.is_relative_to(self.root), "non-local temporary file")
                    data = sha256(path.read_bytes()).hexdigest()
                    destination = store / (target+"-"+data[:16]+"-"+path.name)
                    require(destination.resolve() == destination and destination.is_relative_to(self.root)
                            and not destination.exists(), "quarantine collision")
                    store.mkdir(parents=True, exist_ok=True)
                    path.rename(destination)
                    require(regular(destination) and sha256(destination.read_bytes()).hexdigest() == data,
                            "fragment transfer")
                    moved.append(dict(file=destination.name, bytes=destination.stat().st_size, sha256=data))
        return moved

    def remaining(self):
        used = self.rejected_bytes()
        for name in unit.PHASES:
            directory = self.folder(name)
            if directory.exists():
                for p in directory.iterdir():
                    if p.name == "cells":
                        local_dir(p)
                        for cell in p.iterdir():
                            require(cell.is_file() and not cell.is_symlink(), "foreign run object")
                            used += cell.stat().st_size
                    else:
                        require(p.is_file() and not p.is_symlink(), "foreign run file")
                        used += p.stat().st_size
        require(used <= self.limit, "raw budget exceeded")
        return self.limit-used

    def assert_absent_after(self, stage):
        """Refuse a first commitment if a dependent directory already exists."""
        last = unit.PHASES.index(unit.GATES[stage][-1])
        for phase in unit.PHASES[last+1:]:
            require(not self.folder(phase).exists(), "downstream data already present: " + phase)
        for name in seal.STAGES[seal.STAGES.index(stage)+1:]:
            require(not (self.config/seal.filename(name)).exists(), "downstream checkpoint " + name)
