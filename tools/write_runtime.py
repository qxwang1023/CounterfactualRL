"""Serial, cooperative batch boundaries for the local paid-write study."""
from __future__ import annotations

import os
for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from shutil import disk_usage
from time import perf_counter

from lab.resources import peak_mib
from lab.runner import one_writer, remaining
from lab.storage import digest, read, write
from lab.world import ROOT
from lab.write_grid import run_map
from lab.write_records import record_path, verify_record, verify_result


class Halt(RuntimeError):
    """The caller must leave the last committed unit intact and stop."""


def check_stop(root=ROOT):
    if (root/"STOP_REQUESTED").exists() or (root != ROOT and (ROOT/"STOP_REQUESTED").exists()):
        raise Halt("STOP_REQUESTED")


class Guard:
    """Poll the flag at each segment. Probe memory at least at entry and exit."""
    def __init__(self, root=ROOT, seconds=150, *, clock=perf_counter):
        self.clock, self.root = clock, root
        check_stop(root)
        self.start = clock()
        self.until = self.start + min(seconds, 150, remaining(root, 3), remaining(ROOT, 3))
        self.next_probe = self.start
        self.peak = 0
        self(probe=True)

    def __call__(self, *, probe=False):
        check_stop(self.root)
        now = self.clock()
        if now >= self.until:
            raise Halt("time limit")
        if probe or now >= self.next_probe:
            self.peak = max(self.peak, peak_mib() or 0)
            if self.peak >= 850:
                raise Halt("memory threshold")
            self.next_probe = now + 1

    def elapsed(self):
        return self.clock() - self.start


@contextmanager
def batch(root=ROOT, *, seconds=150):
    guard = Guard(root, seconds)
    with one_writer(root/"runs"):
        guard()
        try:
            yield guard
        finally:
            guard(probe=True)


def plan():
    return read(ROOT/"config/write-plan.json")


def utc_offset_time():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def immutable(path, payload):
    """Call only inside the project writer lock."""
    if path.exists():
        if digest(read(path)) != digest(payload):
            raise ValueError(f"refusing to replace {path.name}")
    else:
        write(path, payload, pretty=True)


def compute(folder, job, p, signature, guard, *, worker=run_map):
    """A cell becomes resumable only after complete validation and atomic replace."""
    guard()
    target = record_path(folder, job)
    if target.is_file():
        old = verify_record(read(target), signature, job, p)
        guard()
        return old, True
    if disk_usage(guard.root).free < p["limits"]["added_bytes"]:
        raise Halt("insufficient free space for the reserved project budget")
    started = utc_offset_time()
    data = worker(job, p, guard)
    verify_result(job, data, p)
    science = digest([signature, job, data])
    guard(probe=True)
    runtime = dict(started=started, seconds=guard.elapsed(), peak_mib=guard.peak)
    record = dict(signature=signature, job=job, result=data, science=science,
                  runtime=runtime, checksum=digest([science, runtime]))
    guard()
    write(target, record)
    verify_record(read(target), signature, job, p)
    guard(probe=True)
    return record, False
