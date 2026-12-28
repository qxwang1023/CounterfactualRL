"""Create or audit a numbered, reproducible source archive. Never overwrites a version."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import io
from pathlib import Path, PurePosixPath
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import atomic, read, write  # noqa: E402

SOURCE_DIRS = ("lab", "tests", "tools", "config", "web", "docs")
TOP_FILES = ("run.py", "README.md", "README.zh-CN.md", "CHANGELOG.md", "LICENSE",
             "CITATION.cff", "CONTRIBUTING.md", ".gitattributes", ".gitignore",
             ".github/ISSUE_TEMPLATE/bug_report.md", ".github/pull_request_template.md",
             ".github/workflows/verify.yml")
SUFFIXES = {".py", ".json", ".css", ".js", ".html", ".md", ".svg", ".mjs"}


def listed():
    selected = [ROOT / p for p in TOP_FILES if (ROOT / p).is_file()]
    for name in SOURCE_DIRS:
        selected.extend(p for p in (ROOT / name).rglob("*")
                        if p.is_file() and p.suffix in SUFFIXES and not p.is_symlink())
    return sorted(selected)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition, info):
    if not condition:
        raise SystemExit(f"verification failed: {info}")


def checkpoint():
    if (ROOT / "STOP_REQUESTED").exists():
        raise SystemExit("STOP_REQUESTED")


def batches(items, label, size=64):
    """Bound the work between stop checks even for large historical indexes."""
    rows = list(items)
    last = perf_counter()
    peak = 0.
    for start in range(0, len(rows), size):
        checkpoint()
        before = perf_counter()
        group = rows[start:start+size]
        yield from group
        after = perf_counter()
        peak = max(peak, after-before)
        if after-last >= 20 or (len(rows) > 1024 and start+len(group) == len(rows)):
            print(f"{label} {start+len(group)}/{len(rows)}, longest block {peak:.2f}s", flush=True)
            last = after
    checkpoint()


def index(paths) -> dict:
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in batches(paths, "Index")}


@contextmanager
def pending(target):
    """Publish a fully checked directory by a single rename on the same volume."""
    checkpoint()
    require(target.resolve() == target and not target.exists(), target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{target.name}-", dir=target.parent) as temp:
        staging = Path(temp) / target.name
        require(staging.resolve() == staging and staging.parent.parent == target.parent, staging)
        staging.mkdir()
        yield staging
        checkpoint()
        require(not target.exists() and target.resolve() == target, target)
        require(staging.resolve() == staging and staging.parent.parent == target.parent, staging)
        staging.rename(target)


def create(folder: Path, comment: str):
    checkpoint()
    existing = [int(p.name) for p in folder.parent.glob("*") if p.name.isdigit()]
    if int(folder.name) != max(existing, default=0) + 1:
        raise SystemExit("use the next unused number in versions/")
    with pending(folder) as staging:
        hashes = {}
        archive = io.BytesIO()
        with ZipFile(archive, "w") as z:
            for p in batches(listed(), "Source"):
                name = p.relative_to(ROOT).as_posix()
                data = p.read_bytes()
                hashes[name] = sha(data)
                info = ZipInfo(name, (2020, 1, 1, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                z.writestr(info, data)
                if name.startswith("config/"):
                    atomic(staging / name, data)
        payload = archive.getvalue()
        atomic(staging / "source.zip", payload)
        results = sorted((ROOT / "runs").glob("[0-9]*/**/*.json"))
        write(staging / "result-index.json", index(results), pretty=True)
        atomic(staging / "CHANGES.md", f"# {folder.name}\n\n{comment}\n")
        write(staging / "checksums.json", dict(archive=sha(payload), files=hashes,
              results=sha((staging / "result-index.json").read_bytes()),
              changes=sha((staging / "CHANGES.md").read_bytes())), pretty=True)
        summary = inspect(staging)
        require(index(listed()) == hashes, "source changed during archiving")
        require(sorted((ROOT / "runs").glob("[0-9]*/**/*.json")) == results, "result list changed")
    print(summary)


def inspect(folder: Path, out=None):
    checkpoint()
    manifest = read(folder / "checksums.json")
    source = folder / "source.zip"
    require(sha(source.read_bytes()) == manifest["archive"], source)
    for name, key in (("result-index.json", "results"), ("CHANGES.md", "changes")):
        require(sha((folder / name).read_bytes()) == manifest[key], name)
    results = read(folder / "result-index.json")
    runs = (ROOT / "runs").resolve()
    for name, checksum in batches(results.items(), "Results"):
        p = (ROOT / name).resolve()
        require(p.is_relative_to(runs), name)
        require(p.is_file() and sha(p.read_bytes()) == checksum, name)
    with ZipFile(source) as z:
        require(sorted(z.namelist()) == sorted(manifest["files"]), "archive entries")
        for name, checksum in batches(manifest["files"].items(), "Archive"):
            require(not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts
                    and "\\" not in name and ":" not in name, name)
            data = z.read(name)
            require(sha(data) == checksum, name)
            if name.startswith("config/"):
                require(sha((folder / name).read_bytes()) == checksum, name)
            if out is not None:
                atomic(out / name, data)
                require(sha((out / name).read_bytes()) == checksum, name)
    return (f"{folder.name} {len(manifest['files'])} source files, {len(results)} "
            f"result records, {manifest['archive'][:12]} OK")


def verify(folder: Path, restore: bool):
    if not restore:
        print(inspect(folder))
        return
    out = ROOT / ".local" / "restore" / folder.name
    with pending(out) as staging:
        summary = inspect(folder, staging)
    print("restored", out.relative_to(ROOT))
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("create", "verify", "restore"))
    parser.add_argument("version", type=int)
    parser.add_argument("--note")
    args = parser.parse_args()
    if args.version < 1 or (args.command == "create" and not args.note):
        parser.error("positive version required; use --note when creating")
    target = ROOT / "versions" / f"{args.version:03d}"
    if args.command == "create":
        create(target, args.note)
    else:
        verify(target, args.command == "restore")
