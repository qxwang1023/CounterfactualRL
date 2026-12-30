"""Exercise STOP, termination before atomic replace and restart outside the study sample."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[key] = "1"

from lab.runner import one_writer
from lab.storage import canonical, digest, read, write
from lab.world import ROOT
from tools import quota_batch as unit
from tools import quota_ready as ready
from tools import quota_seal as seal
from tools.quota_store import Ledger, local_dir, orphan, regular
from tools.quota_study import Study
from tools.write_reference import require
from tools.write_runtime import Halt, check_stop

EXIT_AT_REPLACE = 47
TEST_BYTES = 2_000_000


def scoped(path):
    base = local_dir(ROOT/".local")
    local_dir(path)
    require(path != base and path.is_relative_to(base) and len(path.relative_to(base).parts) >= 2,
            "use a private recovery workspace")
    return path


def create(path, plan, schedule):
    scoped(path)
    path.mkdir(parents=True, exist_ok=False)
    return Study(Ledger(path, schedule, plan["runs"], TEST_BYTES))


def target(study, phase):
    return study.ledger.path(next(study.schedule.tasks(phase)))


def token(study):
    return dict(role="atomic-recovery-test", experiment=study.schedule.experiment,
                destination=target(study, "rank").name)


def interrupt_child(root):
    """A single-purpose child exits after fsync but before publishing its own rank file."""
    scoped(root)
    check_stop(root)
    plan, schedule = ready.fixture("recovery", train=True)
    run = Study(Ledger(root, schedule, plan["runs"], TEST_BYTES))
    stamp = root/"recovery-test.json"
    require(root.name == "resumed" and regular(stamp) and read(stamp) == token(run)
            and not run.ledger.folder("rank").exists(), "invalid interruption fixture")
    where = target(run, "rank")
    rename = os.replace

    def interrupted(source, destination):
        if Path(destination) == where:
            temp = Path(source)
            require(regular(temp) and temp.parent == where.parent and orphan(temp.name, (where.name,))
                    and not where.exists(), "unexpected atomic target")
            # Only this disposable process exits. Its parent is waiting for it.
            os._exit(EXIT_AT_REPLACE)
        return rename(source, destination)

    with patch.object(os, "replace", interrupted):
        run.run("rank")
    raise RuntimeError("atomic interruption was not reached")


def signal(study, phase):
    """Only create a marker in the owned test root."""
    root = scoped(study.root)
    check_stop()
    flag = root/"STOP_REQUESTED"
    value = canonical([token(study), phase]).encode("ascii")
    with flag.open("xb") as f:
        f.write(value)
    return value


def stopped(call):
    try:
        call()
    except Halt as exc:
        require(str(exc) == "STOP_REQUESTED", "unexpected halt reason")
        return
    raise AssertionError("STOP was ignored")


def preserve(study, phase, marker):
    """Keep the exact synthetic marker. Never touch a live project's stop request."""
    check_stop()
    root = scoped(study.root)
    flag = root/"STOP_REQUESTED"
    require(root.name == "resumed" and regular(flag) and marker == flag.read_bytes()
            and marker == canonical([token(study), phase]).encode("ascii"), "foreign STOP marker")
    destination = local_dir(root/"signals"/phase) / "STOP_REQUESTED"
    require(not destination.exists(), "duplicate signal")
    destination.parent.mkdir(parents=True, exist_ok=False)
    flag.rename(destination)
    require(destination.read_bytes() == marker, "lost test signal")


def refused(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("invalid input was accepted")


def checkpoint(role, run):
    report = run.inventory(complete=True)
    science = {}
    for phase in unit.PHASES:
        tested = run.run(phase, verify=True)
        require(tested["new"] == 0 and tested["units"] == tested["expected"], "incomplete verification")
        science[phase] = tested["scientific"]
    result = dict(role=role, experiment=run.schedule.experiment,
                  units={row["phase"]: row["present"] for row in report["phases"]},
                  seals={key: run.chain.signature(key) for key in seal.STAGES}, science=science)
    ready.verify_fixture(role, result)
    return result


def continuous(root, role, plan, schedule, progress=None):
    test = create(root, plan, schedule)
    for phase in unit.PHASES:
        run = test.run(phase, progress=progress)
        require(run["new"] == run["expected"], "unexpected cache hit")
        for name in seal.STAGES:
            if unit.GATES[name][-1] == phase:
                test.seal(name, create=True, progress=progress)
    return checkpoint(role, test)


def resume_after_atomic(test, progress=None):
    root = test.root
    write(root/"recovery-test.json", token(test))
    cmd = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(Path(__file__).resolve()),
           "--interrupt-child", str(root)]
    result = subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=120,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    check_stop(root)
    if result.returncode != EXIT_AT_REPLACE:
        raise RuntimeError("expected a pre-replace interruption, got " + str(result.returncode)
                           + ": " + result.stderr.decode("utf-8", errors="replace")[-700:])
    rank_path = target(test, "rank")
    require(not rank_path.exists(), "partial rank committed")
    other = Study(test.ledger)
    refused(lambda: other.run("rank"))
    refused(lambda: other.run("audit"))
    require(not other.ledger.folder("audit").exists(), "premature audit")
    moved = other.isolate("rank")
    require(len(moved) == 1 and moved[0]["bytes"] > 0 and
            other.ledger.rejected_bytes() == moved[0]["bytes"], "missing abandoned fragment")
    fragment = other.ledger.quarantine_dir()/moved[0]["file"]
    trial = other.run("rank", progress=progress)
    require(trial["new"] == 1 and trial["reused"] == 0, "fragment treated as durable")
    saved = read(rank_path)
    _, pending, _ = unit.read_unit(fragment, saved["body"]["binding"])
    require(saved["body"]["science"] == pending, "interrupted calculation changed the order")
    other.seal("queues", create=True, progress=progress)
    return other


def interrupted(root, plan, schedule, progress=None):
    test = create(root, plan, schedule)
    events, flags = [], []

    def after_visible(data):
        if progress:
            progress(data)
        if data["event"] == "unit":
            flags.append(signal(test, "committed"))

    stopped(lambda: test.run("visible", progress=after_visible))
    stopped(lambda: test.run("prefix"))
    path = target(test, "visible")
    earlier = path.read_bytes()
    require(not test.ledger.folder("prefix").exists(), "started after STOP")
    preserve(test, "committed", flags.pop())
    test = Study(test.ledger)
    require(test.run("visible", progress=progress)["reused"] == 1
            and path.read_bytes() == earlier, "durable observation was overwritten")
    events.append("stopped_after_visible")
    for phase in ("prefix", "assign"):
        test.run(phase, progress=progress)
    test.seal("seats", create=True, progress=progress)
    test = resume_after_atomic(test, progress)
    events.extend(["terminated_before_replace", "fragment_isolated"])

    from tools import quota_online
    actual = quota_online.audit_one

    def during_audit(*args):
        actual(*args)
        flags.append(signal(test, "audit"))
        check_stop(test.root)
        raise AssertionError("expected STOP")

    with patch.object(quota_online, "audit_one", during_audit):
        stopped(lambda: test.run("audit", progress=progress))
    stopped(lambda: test.run("census"))
    require(not target(test, "audit").exists() and not test.ledger.folder("census").exists(),
            "unfinished paid set accepted")
    preserve(test, "audit", flags.pop())
    events.append("stopped_during_audit")
    test = Study(test.ledger)
    require(test.run("audit", progress=progress)["new"] == 1, "uncommitted audit reused")
    test.seal("paid", create=True, progress=progress)
    for phase in ("census", "flat"):
        test.run(phase, progress=progress)
    half = test.run("original", limit=4, progress=progress)
    test = Study(test.ledger)
    rest = test.run("original", progress=progress)
    require(half["new"] == rest["new"] == rest["reused"] == 4, "original unit restart")
    events.append("four_original_units_resumed")
    for phase in ("screen", "price"):
        test.run(phase, progress=progress)
    return checkpoint("recovery", test), events


def exercise(root, role, *, progress=None):
    """Use a new directory for each exercise, preserving prior evidence."""
    check_stop(root)
    plan, schedule = ready.fixture(role, train=True)
    baseline = continuous(root/"continuous", role, plan, schedule, progress)
    if role != "recovery":
        return baseline
    resumed, events = interrupted(root/"resumed", plan, schedule, progress)
    require(canonical(baseline) == canonical(resumed), "scientific results changed after recovery")
    return dict(continuous=baseline, resumed=resumed, events=events)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--role", choices=tuple(ready.OFFSETS), default="recovery")
    cli.add_argument("--interrupt-child", type=Path, help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.interrupt_child:
        interrupt_child(args.interrupt_child)
        return
    check_stop()
    parent = local_dir(ROOT/".local")
    parent.mkdir(exist_ok=True)
    with one_writer(ROOT/"runs"), TemporaryDirectory(dir=parent, prefix="quota-recovery-") as folder:
        result = exercise(Path(folder).resolve(), args.role)
    print(digest(result), canonical(result))


if __name__ == "__main__":
    main()
