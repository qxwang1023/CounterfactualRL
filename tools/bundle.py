"""Check a clean local Git tree or build two offline ZIP files. Never contacts a remote."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import zlib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import atomic, canonical, digest
from tools.distribution import PAGES, public_names

ROOT_BYTES = (str(ROOT).encode("utf-8"), ROOT.as_posix().encode("utf-8"))


def git(*args):
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1", GIT_NO_LAZY_FETCH="1")
    return subprocess.run(["git", "-c", "core.preloadIndex=false", "-c", "index.threads=1", *args],
                          cwd=ROOT, stdout=subprocess.PIPE, check=True, env=env).stdout


def validate_tree(modes: dict[str, str], expected: set[str]):
    extra, missing = modes.keys() - expected, expected - modes.keys()
    if extra or missing:
        raise ValueError(f"Check the public inventory. unexpected={sorted(extra)[:5]}, missing={sorted(missing)[:5]}")
    seen = set()
    for name, mode in modes.items():
        path = PurePosixPath(name)
        if (path.is_absolute() or ".." in path.parts or not path.parts or str(path) != name
                or "\\" in name or ":" in name or name.casefold() in seen):
            raise ValueError(f"Ambiguous or unsafe archive path: {name!r}")
        if mode not in {"100644", "100755"}:
            raise ValueError(f"Only regular files are allowed: {name}")
        seen.add(name.casefold())


# Heuristics for common accidental inclusions. Never print a matching line.
PRIVATE = re.compile(
    rb"(?i)(?:[a-z]:[/\\]+(?:users|document)[/\\]|/(?:home|users)/[^/\s]+/|"
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{50,}|"
    rb"AKIA[A-Z0-9]{16}|sk-[a-z0-9_-]{32,})"
)


def verified_counts(name, data):
    """Disambiguate mixed-case substrings of compressed integer series, never free text."""
    if name not in {"config/replication-dense.json", "config/replication-illustrations.json"}:
        return False
    from tools.replication_engine import decode_path
    try:
        document = json.loads(data)
        if (canonical(document)+"\n").encode("utf8") != data:
            return False
        body = document["body"]
        if digest(body) != document["sha256"]:
            return False
        for key, row in body["events"].items():
            value = row["whole"].encode("ascii")
            matches = list(PRIVATE.finditer(value))
            if not matches:
                continue
            for match in matches:
                # An upper-case key ID, any other signal, or an isolated match still blocks.
                if (not re.fullmatch(rb"(?i)AKIA[A-Z0-9]{16}", match[0])
                        or match[0].isupper() or match.start() == 0 or match.end() == len(value)):
                    return False
            limit = {"short": 16, "medium": 20, "long": 25}[key.split("/")[0]]
            counts = decode_path(value, 600**limit)
            if digest(counts) != row["sha256"]:
                return False
            row["whole"] = row["sha256"]
        # Inspect every remaining byte, including free text next to a verified series.
        return not PRIVATE.search(canonical(document).encode("utf8"))
    except (KeyError, TypeError, ValueError, AttributeError, zlib.error):
        return False


def check_content(name, data):
    if (b"\x00" in data or any(p in data for p in ROOT_BYTES)
            or PRIVATE.search(data) and not verified_counts(name, data)):
        raise ValueError(f"Review {name} for binary data, private paths or credentials.")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Expected UTF-8 text in {name}") from exc


def snapshot():
    """Read only regular tracked files. Match raw bytes to HEAD, including line endings."""
    if Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() != ROOT:
        raise ValueError("Packaging requires the project's own Git checkout. For a ZIP use tools/verify.py.")
    commit = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    modes, objects = {}, {}
    for entry in git("ls-tree", "--full-tree", "-r", "-z", commit).split(b"\x00"):
        if not entry:
            continue
        info, raw = entry.split(b"\t", 1)
        name = raw.decode("utf-8")
        mode, kind, oid = info.decode("ascii").split()
        modes[name] = mode if kind == "blob" else kind
        objects[name] = oid
    validate_tree(modes, public_names())
    git("diff", "--quiet", "--no-ext-diff", commit, "--")
    files = {}
    for name, oid in objects.items():
        if (ROOT / "STOP_REQUESTED").exists():
            raise SystemExit("Bundle check stopped by STOP_REQUESTED.")
        path = ROOT / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Expected a local regular file: {name}")
        data = path.read_bytes()
        # Git hashes a type-and-size header followed by the raw blob.
        algorithm = {40: "sha1", 64: "sha256"}[len(oid)]
        h = hashlib.new(algorithm, usedforsecurity=False)
        h.update(f"blob {len(data)}\0".encode("ascii"))
        h.update(data)
        if h.hexdigest() != oid:
            raise ValueError(f"Bytes differ from the commit: {name}. Check LF line endings.")
        check_content(name, data)
        files[name] = data
    print(f"Checked {len(files):,} tracked files from {commit[:12]} ({sum(map(len, files.values())):,} bytes).")
    return files


def offline(files):
    result = {name: files["report/" + name] for name in PAGES}
    result["LICENSE"] = files["LICENSE"]
    result["README.txt"] = (
        "CounterfactualRL\n\n"
        "Extract this folder. Open index.html directly in your browser. No server needed.\n"
        "Select a numbered action to change the fork. The timeline changes the viewing time.\n"
        "Use 重置 to reset, 播放 to play and 一键离线自检 to check the controls.\n\n"
        "解压后双击 index.html，无需启动服务。点击原动作带上的步号可改变分叉点，"
        "拖动时间轴可查看前后状态。\n\n"
        "index.html   Full lab and results / 完整实验室与学习结果\n"
        "branch.html  Learned decision at step 7 / 训练得出的第 7 步失败案例\n"
        "manual.html  Three hand-authored cases / 三个手工样例\n"
        "drift.html   Two training checkpoints / 同一策略的两个训练时刻\n"
        "write.html   One update, four outcomes / 一次更新的四格对照（中英文）\n"
        "replication.html   New and earlier samples, errors across time / 新旧样本、误差与时间轴（中英文）\n"
        "screen.html   Choose audit seats, then reveal online effects / 先看抽查名单，再揭示线上差距（中英文）\n"
    ).encode("utf-8")
    return result


def archive(label: str, files: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with ZipFile(stream, "w") as z:
        for name in sorted(files):
            if (ROOT / "STOP_REQUESTED").exists():
                raise SystemExit("Packaging stopped by STOP_REQUESTED.")
            entry = ZipInfo(f"{label}/{name}", date_time=(2020, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = ZIP_DEFLATED
            z.writestr(entry, files[name])
    with ZipFile(stream) as z:
        expected = [f"{label}/{name}" for name in sorted(files)]
        if z.namelist() != expected or any(z.read(f"{label}/{k}") != v for k, v in files.items()):
            raise ValueError(f"ZIP verification failed for {label}")
    return stream.getvalue()


def write_archives(folder: Path, files: dict[str, bytes]):
    if folder.exists():
        raise FileExistsError(f"Output already exists: {folder.name}")
    if folder.resolve() != folder:
        raise ValueError("Expected a local output folder.")
    base = f"CounterfactualRL-{folder.name}"
    outputs = {label+".zip": archive(label, contents)
               for label, contents in ((base, files), (base+"-offline", offline(files)))}
    folder.mkdir(parents=True, exist_ok=False)
    lines = []
    for filename, payload in outputs.items():
        atomic(folder / filename, payload)
        actual = hashlib.sha256((folder / filename).read_bytes()).hexdigest()
        if actual != hashlib.sha256(payload).hexdigest():
            raise ValueError(f"File failed readback: {filename}")
        lines.append(f"{actual}  {filename}\n")
        print(f"{filename}  {len(payload):,} bytes  {actual}")
    atomic(folder / "SHA256SUMS", "".join(lines))
    print(f"Local files in .local/dist/{folder.name}/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="only verify the Git checkout")
    parser.add_argument("number", type=int, nargs="?", help="positive local release number")
    args = parser.parse_args()
    if args.check == (args.number is not None) or (args.number is not None and args.number < 1):
        parser.error("use --check or a positive release number")
    if (ROOT / "STOP_REQUESTED").exists():
        raise SystemExit("Bundle check stopped by STOP_REQUESTED.")
    try:
        files = snapshot()
        if not args.check:
            write_archives(ROOT / ".local" / "dist" / f"{args.number:03d}", files)
    except subprocess.CalledProcessError:
        parser.error("Use a clean local Git checkout. For a downloaded ZIP, run python tools/verify.py.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
