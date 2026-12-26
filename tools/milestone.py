"""Create or audit a numbered, reproducible source archive. Never overwrites a version."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import sys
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


def index(paths) -> dict:
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in paths}


def create(folder: Path, comment: str):
    existing = [int(p.name) for p in folder.parent.glob("*") if p.name.isdigit()]
    if int(folder.name) != max(existing, default=0) + 1:
        raise SystemExit("use the next unused number in versions/")
    files = listed()
    hashes = index(files)
    archive = io.BytesIO()
    with ZipFile(archive, "w") as z:
        for name in hashes:
            info = ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, (ROOT / name).read_bytes())
    payload = archive.getvalue()
    results = sorted((ROOT / "runs").glob("[0-9]*/**/*.json"))
    folder.mkdir(parents=True, exist_ok=False)
    atomic(folder / "source.zip", payload)
    for p in (ROOT / "config").glob("*.json"):
        atomic(folder / "config" / p.name, p.read_bytes())
    write(folder / "result-index.json", index(results), pretty=True)
    atomic(folder / "CHANGES.md", f"# {folder.name}\n\n{comment}\n")
    write(folder / "checksums.json", dict(archive=sha(payload), files=hashes,
          results=sha((folder / "result-index.json").read_bytes()),
          changes=sha((folder / "CHANGES.md").read_bytes())), pretty=True)


def require(condition, info):
    if not condition:
        raise SystemExit(f"verification failed: {info}")


def verify(folder: Path, restore: bool):
    manifest = read(folder / "checksums.json")
    source = folder / "source.zip"
    require(sha(source.read_bytes()) == manifest["archive"], source)
    for name, key in (("result-index.json", "results"), ("CHANGES.md", "changes")):
        require(sha((folder / name).read_bytes()) == manifest[key], name)
    results = read(folder / "result-index.json")
    for name, checksum in results.items():
        p = (ROOT / name).resolve()
        require(p.is_relative_to((ROOT / "runs").resolve()), name)
        require(p.is_file() and sha(p.read_bytes()) == checksum, name)
    out = ROOT / ".local" / "restore" / folder.name
    if restore:
        out.mkdir(parents=True, exist_ok=False)
    with ZipFile(source) as z:
        require(sorted(z.namelist()) == sorted(manifest["files"]), "archive entries")
        for name, checksum in manifest["files"].items():
            require(not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts
                    and "\\" not in name and ":" not in name, name)
            data = z.read(name)
            require(sha(data) == checksum, name)
            if name.startswith("config/"):
                require(sha((folder / name).read_bytes()) == checksum, name)
            if restore:
                atomic(out / name, data)
    if restore:
        print("restored", out.relative_to(ROOT))
    print(folder.name, len(manifest["files"]), "source files,", len(results),
          "result records,", manifest["archive"][:12], "OK")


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
    verify(target, args.command == "restore")
