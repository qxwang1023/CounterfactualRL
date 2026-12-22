"""Small, deterministic UTF-8 records. Temporary files live next to their target."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile


def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = data.encode("utf-8") if isinstance(data, str) else data
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="." + path.name + ".",
                                     suffix=".tmp", delete=False) as file:
        tmp = Path(file.name)
        try:
            file.write(payload)
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            file.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write(path: Path, obj, *, pretty: bool = False) -> None:
    text = (json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2)
            if pretty else canonical(obj))
    atomic(path, text + "\n")
