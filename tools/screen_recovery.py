"""Exercise an actual interrupted filesystem commit, a retained STOP and cold recovery.

All experiments use only the disjoint eight-seed recovery panel. This executable
never writes a training record or a stop flag to the project run tree.
"""
from __future__ import annotations

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.runner import one_writer
from lab.storage import canonical, digest
from tools import screen_capture
from tools.screen_protocol import PHASES, POST, PRE, expand, pilot_identity, plan_data
from tools.screen_study import Study
from tools.write_reference import require
from tools.write_runtime import Halt, check_stop

EXIT = 91
BEFORE = "order-0000.json"
AFTER = "original-0000-1.json"


def sandbox(root):
    base = ROOT / ".local"
    require(root.is_absolute() and root.resolve() == root and base.resolve() == base and
            root.is_relative_to(base) and root != base and ".." not in root.parts, "recovery directory")
    return root


def panel(root):
    plan = plan_data()
    seeds = expand(plan["selection"]["recovery"])
    chosen = dict(training=seeds, secondary_blocks=[0])
    code = [sha256((ROOT / "tools" / f"screen_{k}.py").read_bytes()).hexdigest()
            for k in ("study", "seal", "recovery")]
    return Study(sandbox(root), plan, chosen, digest(["recovery", chosen, pilot_identity(), code]))


def inspect_files(study):
    rows = {p.relative_to(study.root).as_posix(): [p.stat().st_mtime_ns, sha256(p.read_bytes()).hexdigest()]
            for p in study.root.rglob("*.json")}
    return rows


def child(root, checkpoint):
    """Exit between fsync of a complete receipt and atomic replacement."""
    study = panel(root)
    seal = root / "queues.json"
    replace = os.replace

    def stop_before_replace(temp, destination):
        if Path(destination).name == checkpoint:
            require(Path(temp).is_file() and not Path(destination).exists(), "late replacement")
            os._exit(EXIT)
        return replace(temp, destination)

    def report(event):
        print(canonical(event), flush=True)

    with patch.object(os, "replace", stop_before_replace):
        for phase in PRE:
            study.run(phase, progress=report)
        study.seal_all(seal, create=True)
        for phase in POST:
            study.run(phase, progress=report)
    raise AssertionError("interruption missed its target")


def interrupt(study, name, progress):
    check_stop()
    args = [sys.executable, "-B", "-u", str(Path(__file__).resolve()), "--child", name,
            "--scratch", str(study.root)]
    with subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, encoding="utf-8") as process:
        for line in process.stdout:
            event = json.loads(line)
            if progress:
                progress("interrupted", event)
        status = process.wait()
    check_stop()
    require(status == EXIT, "fault injection failed")
    require(not list(study.root.rglob(name)) and len(list(study.root.rglob("."+name+".*.tmp"))) == 1,
            "interrupted receipt became visible")
    with one_writer(study.root / "runs"):
        pass
    return dict(exit=status, interrupted=name, visible=0, orphan_temp=1, lock_released=True)


def exercise_stop(root):
    """Inject only in the sandbox. The root marker is never created or removed."""
    study = panel(root)
    marker = root / "STOP_REQUESTED"
    check_stop()
    with one_writer(root / "runs"):
        try:
            with one_writer(root / "runs"):
                raise AssertionError("second writer acquired the lock")
        except RuntimeError as exc:
            require("another experiment" in str(exc), "lock exception")

    def stop_on_first_map(graph, seed, timepoints, guard):
        marker.write_text("recovery test\n", encoding="utf-8")
        guard()
        raise AssertionError("guard failed to halt")

    for _ in range(2):
        with patch.object(screen_capture, "trajectory", stop_on_first_map):
            try:
                study.run("visible")
            except Halt as exc:
                require(str(exc) == "STOP_REQUESTED" and marker.is_file(), "stop identity")
            else:
                raise AssertionError("marker ignored")
        check_stop()
        require(not list(root.glob("runs/*/cells/*.json")), "a stopped receipt leaked")
    return dict(interrupted=True, restart_blocked=True, retained=marker.exists(), second_writer_blocked=True)


def finish(study, progress, label):
    def report(event):
        if progress:
            progress(label, event)

    results = {}
    for phase in PHASES:
        if phase == "audit":
            study.seal_all(study.root / "queues.json", create=True)
        results[phase] = study.run(phase, progress=report)
    for phase in PHASES:
        checked = study.run(phase, verify=True)
        item = results[phase]
        require(checked["scientific"] == item["scientific"] and
                checked["reused"] == item["units"], "verification changed on disk")
    return dict(seal=study.seal, scientific={k: x["scientific"] for k, x in results.items()},
                units=sum(x["units"] for x in results.values()), reused=sum(x["reused"] for x in results.values()))


def suite(destination, progress=None):
    check_stop()
    sandbox(destination).mkdir(parents=True, exist_ok=False)
    stopped = exercise_stop(destination / "stopped")
    replay = panel(destination / "resume")
    faults = []
    prior = {}

    def stable():
        files = inspect_files(replay)
        require(all(files[k] == pair for k, pair in prior.items()), "a committed unit was rewritten")
        return files

    for checkpoint in (BEFORE, AFTER):
        faults.append(interrupt(replay, checkpoint, progress))
        prior = stable()
    resumed = finish(replay, progress, "resume")
    stable()
    control = finish(panel(destination / "continuous"), progress, "continuous")
    require(resumed["seal"] == control["seal"] and resumed["scientific"] == control["scientific"]
            and control["reused"] == 0 < resumed["reused"] < resumed["units"] == control["units"],
            "continuous and resumed science disagree")
    return dict(signature=replay.signature, stop=stopped, interruptions=faults, preserved=len(prior),
                resumed=resumed, continuous=control, identical=True)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--child", choices=(BEFORE, AFTER), help="internal crash target")
    cli.add_argument("--scratch", type=Path, help="child sandbox only")
    args = cli.parse_args()
    if bool(args.child) != bool(args.scratch):
        cli.error("child and scratch options must be specified together")
    if args.child:
        child(sandbox(args.scratch), args.child)
        return
    base = ROOT / ".local"
    base.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=base, prefix="audit-resume-") as scratch:
        print(canonical(suite(Path(scratch).resolve() / "test")))


if __name__ == "__main__":
    main()
