"""Crash an isolated development process inside a fork, recover, compare, and test STOP."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.write_runtime import Guard, Halt, batch, check_stop, compute, plan
from lab.storage import canonical, digest, read, write
from lab.write_fork import check
from lab.write_grid import job_for, run_map
from lab.write_records import engine_info, record_path, verify_record


def cases():
    return [job_for("main", 11, name) for name in ("short", "long")]


def interrupted_worker(job, p, guard):
    import os
    from lab import write_replay
    original = write_replay.paired_tick
    calls = 0

    def crash(*args, **kwargs):
        nonlocal calls
        pair = original(*args, **kwargs)
        calls += 1
        if calls == 157:
            print("uncommitted second cell at future step 157", flush=True)
            os._exit(86)  # Deliberately bypasses all normal cleanup.
        return pair

    write_replay.paired_tick = crash
    return run_map(job, p, guard)


def child(root):
    check(root.parent == (ROOT/".local").resolve() and root.name.startswith("write-check-"),
          "expected project test folder")
    p, sig = plan(), digest(engine_info())
    for job in cases():
        with batch() as guard:
            worker = run_map if job == cases()[0] else interrupted_worker
            compute(root/"interrupted", job, p, sig, guard, worker=worker)
    raise RuntimeError("child should have exited inside the second cell")


def test_stop(directory, p, sig):
    # This marker is only in the test fixture. The real marker is never created or removed.
    folder = directory/"test-stop"
    folder.mkdir()
    marker = folder/"STOP_REQUESTED"
    guard = Guard(folder)
    calls = 0

    def signal(job, plan, inner):
        def trip():
            nonlocal calls
            calls += 1
            if calls == 9:
                marker.touch(exist_ok=False)
            inner()
        return run_map(job, plan, trip)

    for run in range(2):
        check_stop()
        try:
            if run == 0:
                compute(folder, cases()[0], p, sig, guard, worker=signal)
            else:
                Guard(folder)
        except Halt as exc:
            check(str(exc) == "STOP_REQUESTED", "expected STOP_REQUESTED")
        else:
            raise AssertionError("test stop ignored")
    check(marker.exists() and not record_path(folder, cases()[0]).exists(), "partial record or lost stop")
    return dict(in_segment=True, before_batch=True, marker_preserved=True, polls=calls)


def recovery():
    check_stop()
    parent = ROOT/".local"
    parent.mkdir(exist_ok=True)
    check(parent.resolve() == parent, "redirected scratch directory")
    p, sig = plan(), digest(engine_info())
    with TemporaryDirectory(dir=parent, prefix="write-check-") as temporary:
        directory = Path(temporary)
        result = subprocess.run([sys.executable, "-B", __file__, "--child", temporary],
                                cwd=ROOT, capture_output=True, text=True, timeout=155)
        check_stop()
        check(result.returncode == 86 and "step 157" in result.stdout,
              f"crash not reached: {result.returncode} {result.stderr}")
        folder = directory/"interrupted"
        first, second = cases()
        target = record_path(folder, first)
        before = target.read_bytes()
        check(not record_path(folder, second).exists(), "partial result committed")
        serial = []
        for label, where in (("resumed", folder), ("continuous", directory/"continuous")):
            rows = []
            for job in cases():
                with batch() as guard:
                    row, reused = compute(where, job, p, sig, guard)
                rows.append({"science": row["science"], "reused": reused, "seconds": guard.elapsed(),
                             "peak_mib": guard.peak})
            serial.append((label, rows))
        verified = dict(serial)
        check(before == target.read_bytes(), "committed cell overwritten")
        check([v["reused"] for v in verified["resumed"]] == [True, False], "unexpected reuse")
        check(not any(v["reused"] for v in verified["continuous"]), "continuous run not fresh")
        hashes = [[r["science"] for r in rows] for _, rows in serial]
        check(hashes[0] == hashes[1], "crash/recovery differs")
        with batch():
            stop = test_stop(directory, p, sig)
            altered = read(target)
            altered["result"]["events"][0]["points"][0]["MM"] += .001
            try:
                verify_record(altered, sig, first, p)
            except ValueError as exc:
                check("science checksum" in str(exc), "wrong reason for rejection")
            else:
                raise AssertionError("undetected changed record")
        check_stop()
        return dict(exit_code=result.returncode, checkpoint=result.stdout.strip(), **verified,
                    unchanged_first=True, partial_second=False, rejected_corruption=True,
                    verified_science=digest(hashes[0]), stop=stop, engine=sig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        child(args.child.resolve())
    else:
        print(canonical(recovery()))
