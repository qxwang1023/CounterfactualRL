"""Collect or verify the locked 024 study one atomic receipt at a time."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[key] = "1"

from lab.storage import canonical, digest
from lab.world import ROOT
from tools import check_quota_queues as witness
from tools import quota_batch as unit
from tools import quota_blind as blind
from tools import quota_seal as seal
from tools.quota_store import Ledger, MANIFEST, commit, fingerprint, local_dir
from tools.write_reference import require
from tools.write_runtime import batch, check_stop


def work(task, parents, guard):
    """Keep the roster identities outside the two decision interfaces."""
    phase = task["phase"]
    if phase == "assign":
        return blind.issue(task["number"], parents["visible"], guard)
    if phase == "rank":
        return blind.issue(task["number"], parents["visible"], guard, assignment=parents["assign"])
    return unit.compute(task, parents, guard)


class Study:
    def __init__(self, ledger, *, reference=None, single=None):
        self.ledger = ledger
        self.root = ledger.root
        self.schedule = ledger.schedule
        self.chain = seal.Chain(self.schedule)
        self.directory = ledger.config if reference is None else local_dir(reference)
        self.single = single
        self.stamps = {}
        self.certified = set()
        require((reference is None) == (single is None), "cold block and published checkpoints required")
        if single is not None:
            self.schedule.index(single)
            require(self.directory != ledger.config and self.root != ROOT, "cold isolation")
        if self.root == ROOT:
            require(self.schedule.offset == 0, "no test data in the registered folders")

    @property
    def numbers(self):
        return self.schedule.numbers if self.single is None else (self.single,)

    def inventory(self, *, complete=False):
        with batch(self.root) as guard:
            status = []
            for phase in unit.PHASES:
                guard()
                status.append(self.ledger.inventory(phase, complete=complete))
            return dict(phases=status, raw_limit=self.ledger.limit, raw_left=self.ledger.remaining(),
                        rejected_bytes=self.ledger.rejected_bytes())

    def isolate(self, target):
        require(self.single is None, "cannot modify the reference checkpoint directory")
        with batch(self.root):
            return self.ledger.isolate(target)

    def _stability(self):
        for path, stamp in self.stamps.items():
            require(fingerprint(path) == stamp, "checkpoint replaced during execution: " + path.name)

    def _available(self, phase):
        """Require all predecessor files before starting the next phase."""
        self.ledger.inventory(phase, complete=self.single is None)
        if self.single is not None and self.single in self.schedule.blocks(phase):
            for part in unit.parts(phase):
                path = self.ledger.path(self.schedule.task(phase, self.single, part))
                require(path.is_file(), "missing single-block predecessor " + path.name)

    def _inspect(self, stage, docs, guard):
        s = self.schedule
        return witness.replay(docs, stage, s.registration, s.experiment, s.training, s.offset,
                              guard=guard)

    def _binding(self, task, records):
        phase = task["phase"]
        parents = {p: records[p][1] for p in unit.PARENTS[phase]}
        prior = unit.GATE[phase]
        signature = self.chain.signature(prior) if prior else None
        return unit.binding(task, self.schedule.experiment, parents, signature)

    def _compare(self, through, n, guard):
        """Authenticate local bytes even when checking against a published seal."""
        records = {}
        for stage in seal.STAGES[:seal.STAGES.index(through)+1]:
            for phase in unit.GATES[stage]:
                guard()
                task = self.schedule.task(phase, n)
                bound = self._binding(task, records)
                rec = unit.read_unit(self.ledger.path(task), bound)
                self.chain.check_receipt(phase, n, rec[1])
                if phase in ("visible", "prefix"):
                    unit.validate(task, rec[0], {p: records[p][0] for p in unit.PARENTS[phase]}, guard)
                records[phase] = rec
            entry = seal.from_raw(n, stage, records)
            require(canonical(entry) == canonical(self.chain.entry(stage, n)), "unmatched local " + stage)

    def connect(self, through, *, progress=None):
        """Rebuild every public entry before first use, then check the corresponding raw files."""
        require(through in seal.STAGES, "unknown checkpoint")
        self._stability()
        levels = seal.STAGES[:seal.STAGES.index(through)+1]
        new = {}
        with batch(self.root) as guard:
            for stage in levels:
                path = self.directory / seal.filename(stage)
                new[path] = fingerprint(path)
                for phase in unit.GATES[stage]:
                    guard()
                    self._available(phase)
        with batch(self.root) as guard:
            self.chain.load(self.directory, through, guard)
        if through not in self.certified:
            with batch(self.root) as guard:
                self._inspect(through, self.chain.seals, guard)
        # A valid public file does not imply its local antecedents survived
        # a later interruption. Re-read each before a new phase can start.
        total = len(self.numbers)
        for start in range(0, total, 32):
            with batch(self.root) as guard:
                for n in self.numbers[start:start+32]:
                    self._compare(through, n, guard)
                if progress:
                    progress(dict(event="connect", phase=through, seen=min(total, start+32),
                                  expected=total, elapsed=guard.elapsed()))
        self.stamps.update(new)
        self._stability()
        self.certified.update(levels)

    def _visit(self, task, records, guard, *, create=False, remaining=0):
        """Validate the dependency chain of exactly one block, even on a cache hit."""
        phase, n = task["phase"], task["number"]
        if phase in records:
            return records[phase]
        guard()
        for parent in unit.PARENTS[phase]:
            self._visit(self.schedule.task(parent, n), records, guard)
        parents = {p: records[p][0] for p in unit.PARENTS[phase]}
        target = self.ledger.path(task)
        result = unit.unit(target, self._binding(task, records), parents, guard,
                           verify=not create, available=remaining, worker=work)
        self.chain.check_receipt(phase, n, result[1])
        records[phase] = result
        return result

    def _start(self, phase, verify, number):
        """Do not create any folder if the phase has no right to run."""
        self._stability()
        self.ledger.inventory(phase, complete=verify and number is None)
        future = next((tag for tag, group in unit.GATES.items() if phase in group), None)
        if not verify and self.single is None:
            for earlier in unit.PHASES[:unit.PHASES.index(phase)]:
                self._available(earlier)
            if future:
                path = self.directory / seal.filename(future)
                if path.exists():
                    # A published run may only be read again at the original location.
                    self._available(phase)
                    verify = True
                else:
                    self.ledger.assert_absent_after(future)
        left = self.ledger.remaining()
        if not verify:
            folder = self.ledger.folder(phase)
            if not (folder/MANIFEST).exists():
                left -= len(canonical(self.ledger.manifests[phase]).encode("utf-8"))+1
                require(left > 0, "manifest exceeds storage allowance")
            self.ledger.inventory(phase, create=True)
        return verify, left

    def run(self, phase, *, verify=False, number=None, limit=None, progress=None):
        check_stop(self.root)
        require(phase in unit.PHASES and type(verify) is bool, "invalid phase")
        require(limit is None or (not verify and type(limit) is int and limit > 0), "new unit limit")
        if self.single is not None:
            require(number in (None, self.single), "cold block changed")
            number = self.single
        if number is not None:
            self.schedule.task(phase, number)
        numbers = self.schedule.blocks(phase) if number is None else (number,)
        if unit.GATE[phase]:
            self.connect(unit.GATE[phase], progress=progress)
        with batch(self.root):
            verify, left = self._start(phase, verify, number)
        start = perf_counter()
        fresh = hits = total_bytes = 0
        checksums = []
        expected = len(numbers)*len(unit.parts(phase))
        for n in numbers:
            for part in unit.parts(phase):
                if limit is not None and fresh == limit:
                    break
                check_stop(self.root)
                task = self.schedule.task(phase, n, part)
                with batch(self.root) as guard:
                    self._stability()
                    _, signature, meter, new = self._visit(task, {}, guard, create=not verify,
                                                           remaining=left)
                    size = self.ledger.path(task).stat().st_size
                    total_bytes += size
                    left -= size if new else 0
                    fresh += int(new)
                    hits += int(not new)
                    checksums.append(signature)
                    guard(probe=True)
                    if progress:
                        progress(dict(event="unit", phase=phase, task=task, scientific=signature,
                                      fresh=new, bytes=size, runtime=meter, elapsed=guard.elapsed(),
                                      peak_mib=guard.peak, seen=fresh+hits, new=fresh, reused=hits,
                                      expected=expected, raw_left=left))
            if limit is not None and fresh == limit:
                break
        check_stop(self.root)
        with batch(self.root):
            self._stability()
            require(self.ledger.remaining() == left, "unexpected change to raw usage")
        return dict(phase=phase, units=len(checksums), new=fresh, reused=hits, bytes=total_bytes,
                    expected=expected, seconds=perf_counter()-start, scientific=digest(checksums))

    def seal(self, stage, *, create=False, progress=None):
        require(stage in seal.STAGES and self.single is None, "only a full run can create seals")
        previous = seal.STAGES.index(stage)
        if previous:
            self.connect(seal.STAGES[previous-1], progress=progress)
        path = self.directory / seal.filename(stage)
        with batch(self.root):
            if create and not path.exists():
                self.ledger.assert_absent_after(stage)
            for phase in unit.GATES[stage]:
                self._available(phase)
        entries = []
        total = len(self.numbers)
        for start in range(0, total, 16):
            with batch(self.root) as guard:
                self._stability()
                for n in self.numbers[start:start+16]:
                    records = {}
                    for phase in unit.GATES[stage]:
                        self._visit(self.schedule.task(phase, n), records, guard)
                    entries.append(seal.from_raw(n, stage, records))
                if progress:
                    progress(dict(event="seal", phase=stage, seen=len(entries), expected=total,
                                  elapsed=guard.elapsed()))
        with batch(self.root) as guard:
            doc = seal.document(self.schedule, stage, self.chain.previous(stage), entries)
            candidate = seal.Chain(self.schedule)
            candidate.seals.update({p: self.chain.seals[p] for p in seal.STAGES[:previous]})
            candidate.accept(stage, doc, guard)
        with batch(self.root) as guard:
            self._inspect(stage, candidate.seals, guard)
            guard()
            self._stability()
            if create and not path.exists():
                self.ledger.assert_absent_after(stage)
            commit(path, doc, create=create)
            stamp = fingerprint(path)
        self.stamps[path] = stamp
        self.chain.seals[stage] = doc
        self.certified.add(stage)
        return doc["sha256"]


def open_study(root=ROOT, *, train=False, single=None):
    from tools.quota_ready import registered
    p, design, cohort, experiment = registered(train=train)
    picked = design["chosen"]
    schedule = seal.Schedule.cohort(cohort, experiment, picked)
    ledger = Ledger(root, schedule, p["runs"], picked["raw_limit"])
    return Study(ledger, reference=None if single is None else ROOT/"config", single=single)


def cold(number, *, progress=None):
    """Rerun one registered block in temporary storage, checking all published gates."""
    check_stop()
    place = local_dir(ROOT/".local")
    place.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=place, prefix="quota-cold-") as tmp:
        root = Path(tmp).resolve()
        require(root.parent == place, "temporary replay location")
        study = open_study(root, train=True, single=number)
        records = {}
        for phase in unit.PHASES:
            if number in study.schedule.blocks(phase):
                summary = study.run(phase, progress=progress)
                records[phase] = summary["scientific"]
        return records


def report(item):
    if item["seen"] == item["expected"] or item["seen"] % 64 == 0:
        print(f'{item["event"]} {item["phase"]} {item["seen"]}/{item["expected"]}', flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("status", "collect", "verify", "seal", "check", "cold", "isolate"))
    cli.add_argument("stage", nargs="?", choices=(*unit.PHASES, *seal.STAGES))
    cli.add_argument("--block", type=int)
    cli.add_argument("--limit", type=int, help="maximum number of new units")
    cli.add_argument("--scratch", type=Path, help="isolated reconstruction directory under .local")
    args = cli.parse_args()
    op, stage = args.operation, args.stage
    if (op in ("collect", "verify") and stage not in unit.PHASES or
            op in ("seal", "check") and stage not in seal.STAGES or
            op == "isolate" and not stage or op in ("status", "cold") and stage is not None):
        cli.error("choose a phase for collection and a checkpoint for sealing")
    if (op == "cold" and args.block is None or args.block is not None and op not in ("collect", "verify", "cold")
            or args.limit is not None and op != "collect" or args.scratch and op == "cold"):
        cli.error("incompatible option")
    check_stop()
    if op == "cold":
        print(canonical(cold(args.block, progress=report)))
        return
    root = ROOT
    if args.scratch:
        folder = local_dir(ROOT/".local")
        root = args.scratch.absolute()
        require(root.is_relative_to(folder) and root != folder and root.resolve() == root,
                "use a new directory within .local")
        if op == "collect":
            local_dir(root).mkdir(parents=True, exist_ok=True)
    study = open_study(root, train=op == "collect")
    if op == "status":
        result = study.inventory()
    elif op == "isolate":
        result = study.isolate(stage)
    elif op in ("check", "seal"):
        result = study.seal(stage, create=op == "seal", progress=report)
    else:
        result = study.run(stage, verify=op == "verify", number=args.block, limit=args.limit, progress=report)
    print(canonical(result))


if __name__ == "__main__":
    main()
