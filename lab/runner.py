"""Sequential, resumable runs. A result file is the commit point for a small batch."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import hashlib
import math
import os
from pathlib import Path
import sys
import time

from .design import Method
from .learn import Learning
from .measure import run_cell
from .resources import peak_mib
from .storage import atomic, digest, read, write
from .world import ROOT, VERSION, boards

SCHEMA = 1
SCIENCE = ("world.py", "learn.py", "design.py", "measure.py", "oracle.py", "runner.py")


class OutOfTime(Exception):
    """Abandon this single uncommitted cell. Committed records are immutable."""


def local_time():
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def read_session(root: Path):
    path = root / "STATE.json"
    if path.is_file():
        session = read(path)
        if session.get("phase") in ("active", "acceptance"):
            return session
    return None


def remaining(root: Path, minutes: float) -> float:
    if not math.isfinite(minutes) or minutes <= 0:
        raise ValueError("--minutes must be finite and positive")
    session = read_session(root)
    if session is None:
        return minutes * 60
    deadline = datetime.fromisoformat(session["deadline"])
    if deadline.tzinfo is None:
        raise ValueError("session deadline requires a time zone")
    if session["phase"] == "active" and session.get("acceptance_at"):
        deadline = min(deadline, datetime.fromisoformat(session["acceptance_at"]))
    return min(minutes * 60, deadline.timestamp() - time.time())


def checkpoint(root: Path, folder: Path, config: dict, completed: int, total: int, cell: str):
    """Only a live work session receives handover notes. Fresh clones need no log."""
    info = read_session(root)
    if info is None:
        return
    command = f"python run.py experiment --profile {config['name']} --minutes 20 --resume"
    stamp = local_time()
    info.update(updated=stamp, resume=command, last_batch=dict(run=folder.name,
                completed=completed, total=total, cell=cell, at=stamp))
    write(root / "STATE.json", info, pretty=True)
    night = root / "NIGHT.md"
    if night.is_file():
        rows = [s for s in night.read_text(encoding="utf-8").splitlines()
                if not s.startswith("> 批次检查点")]
        rows.insert(2, f"> 批次检查点 {stamp} · runs/{folder.name} · {completed}/{total}"
                    f" · {cell}。继续运行 `{command}`。")
        atomic(night, "\n".join(rows) + "\n")


@contextmanager
def one_writer(parent: Path):
    parent.mkdir(parents=True, exist_ok=True)
    with (parent / ".batch.lock").open("a+b") as fd:
        if fd.tell() == 0:
            fd.write(b"0")
            fd.flush()
        fd.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise RuntimeError("another experiment already holds this project lock") from e
        yield  # Closing the descriptor also releases the lock after an exception.


def validate(config: dict):
    for field in ("seeds", "maps", "methods"):
        seq = config[field]
        if not isinstance(seq, list) or not seq or len(seq) != len(set(seq)):
            raise ValueError(f"empty or duplicate {field}")
    if any(type(n) is not int or not 0 <= n < 2**32 for n in config["seeds"]):
        raise ValueError("invalid training seed")
    for field in ("budget", "intervals", "episodes"):
        if type(config[field]) is not int or config[field] < 1:
            raise ValueError(f"invalid {field}")
    if not (0 <= config["eval_epsilon"] <= 1 and 0 < config["threshold"] <= 1):
        raise ValueError("invalid evaluation constants")
    Learning(**config["learning"])
    if config.get("shared") and config["methods"][0] != "A":
        raise ValueError("shared-input studies must collect A first")
    for method in config["methods"]:
        Method.parse(method).schedule(config["budget"], config["intervals"])


def manifest(config: dict) -> dict:
    validate(config)
    selected = boards()
    maps = {k: selected[k].data() for k in config["maps"]}
    code = {file: hashlib.sha256((ROOT / "lab" / file).read_bytes()).hexdigest()
            for file in SCIENCE}
    data = dict(schema=SCHEMA, environment=VERSION, python=list(sys.version_info[:2]),
                config=config, maps=maps, map_hash=digest(maps), code=code)
    return dict(**data, signature=digest(data))


def jobs(info: dict):
    cfg = info["config"]
    for name in cfg["maps"]:
        for seed in cfg["seeds"]:
            for method in cfg["methods"]:
                job = dict(map=name, seed=seed, method=method)
                job["id"] = digest([info["signature"], name, seed, method])
                yield job


def job_path(folder: Path, job: dict) -> Path:
    return folder / "cells" / "{map}-{seed}-{method}.json".format(**job)


def verify_record(obj: dict, job: dict):
    if (obj["job"] != job or obj["result"]["method"] != job["method"]
            or obj["result"]["seed"] != job["seed"]
            or digest([obj["job"], obj["result"], obj["seconds"]]) != obj["checksum"]):
        raise ValueError("wrong or corrupt result record")


def select_folder(parent: Path, info: dict, resume: bool):
    folders = sorted(p for p in parent.iterdir() if p.is_dir() and p.name.isdigit())
    for folder in reversed(folders):
        path = folder / "parameters.json"
        if path.is_file() and read(path) == info:
            if not resume:
                raise ValueError(f"matching run {folder.name} exists; use --resume")
            return folder
    number = max((int(p.name) for p in folders), default=0) + 1
    folder = parent / f"{number:03d}"
    folder.mkdir()
    write(folder / "parameters.json", info, pretty=True)
    return folder


def execute(config: dict, minutes: float, resume=False, *, root: Path = ROOT,
            max_batches: int | None = None, quiet=False) -> dict:
    start = time.perf_counter()
    stop = start + remaining(root, minutes)
    if max_batches is not None and max_batches < 1:
        raise ValueError("positive --max-batches required")
    if (root / "STOP_REQUESTED").exists() or stop - start <= 0.05:
        return dict(reason="STOP_REQUESTED" if (root / "STOP_REQUESTED").exists() else "time", new=0)
    info = manifest(config)
    layouts = boards()
    tasks = list(jobs(info))
    collectors = {(j["map"], j["seed"]): j for j in tasks if j["method"] == "A"}
    with one_writer(root / "runs"):
        folder = select_folder(root / "runs", info, resume)
        new = skipped = 0
        reason = "complete"
        if not quiet:
            print(f"runs/{folder.name}  {len(tasks)} cells  signature={info['signature'][:12]}", flush=True)
        for job in tasks:
            if (root / "STOP_REQUESTED").exists():
                reason = "STOP_REQUESTED"
                break
            if time.perf_counter() + 0.05 >= stop:
                reason = "time"
                break
            path = job_path(folder, job)
            if path.is_file():
                verify_record(read(path), job)
                skipped += 1
                continue
            if max_batches is not None and new >= max_batches:
                reason = "batch limit"
                break
            cell_deadline = min(stop - 0.05, time.perf_counter() + 165)

            def guard():
                if time.perf_counter() >= cell_deadline:
                    raise OutOfTime

            try:
                behavior = None
                if config.get("shared") and job["method"] != "A":
                    control = collectors[job["map"], job["seed"]]
                    source = read(job_path(folder, control))
                    verify_record(source, control)
                    behavior = source["result"]["behavior"]
                tick = time.perf_counter()
                output = run_cell(layouts[job["map"]], job["seed"], config, job["method"],
                                  guard=guard, behavior=behavior)
                elapsed = time.perf_counter() - tick
                seconds = output.pop("seconds")
                seconds["cell"] = elapsed
                record = dict(job=job, result=output, seconds=seconds,
                              checksum=digest([job, output, seconds]))
                guard()
                write(path, record)
            except OutOfTime:
                reason = "time"
                break
            new += 1
            checkpoint(root, folder, config, new + skipped, len(tasks), path.stem)
            if new <= 2 or new % 25 == 0 or skipped + new == len(tasks):
                memory = peak_mib()
                if not quiet:
                    print(f"{new+skipped}/{len(tasks)}  {path.stem}  {elapsed:.3f}s  "
                          f"peak MiB={memory}", flush=True)
                if memory is not None and memory > 850:
                    reason = "memory"
                    break
        return dict(run=folder.name, reason=reason, new=new, reused=skipped,
                    total=len(tasks), seconds=round(time.perf_counter()-start, 3))
