"""Resume a registered audit, seal its prospective queues, or replay one clean block."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read, write
from tools import screen_batch as receipt
from tools import screen_seal as archive
from tools.screen_protocol import (PHASES, POST, PRE, SEAL, SUPPLEMENT, blocks, registered, trained)
from tools.write_reference import require
from tools.write_runtime import batch, check_stop, immutable


class Study:
    """Only a checked selection seal can supply identities for any outcome phase."""

    def __init__(self, root, plan, selection, signature):
        require(root.is_absolute() and root.resolve() == root, "invalid study root")
        seeds, secondary = selection["training"], selection["secondary_blocks"]
        require(len(seeds) > 0 and len(seeds) % 8 == 0 and len(set(seeds)) == len(seeds)
                and all(type(n) is int and 0 <= n < 2**32 for n in seeds), "invalid training units")
        require(len(set(secondary)) == len(secondary) and all(type(n) is int and
                0 <= n < len(seeds)//8 for n in secondary), "invalid secondary blocks")
        self.root, self.plan, self.selection = root, plan, selection
        self.signature = signature
        self.seal = self.entries = None
        self.numbers = {k: blocks(selection, k) for k in PHASES}

    def folder(self, phase):
        path = self.root / "runs" / self.plan["runs"][phase]
        require(path.resolve() == path, "invalid run directory")
        return path

    def key(self, phase, n, part=0):
        require(n in self.numbers[phase], "unregistered audit block")
        return receipt.job(phase, n, trained(self.selection, n), part)

    def inventory(self, phase, *, create=False, complete=False):
        folder = self.folder(phase)
        tasks = [self.key(phase, i, j) for i in self.numbers[phase] for j in receipt.parts(phase)]
        expected = {receipt.label(phase, t["number"], t["part"])+".json" for t in tasks}
        document = dict(schema=receipt.FORMAT, phase=phase, registration=self.signature,
                        order=digest(tasks), count=len(tasks), unit="block" if phase != "original"
                        else "quarter block, two whole seeds")
        path = folder/"manifest.json"
        require(path.resolve() == path, "non-local manifest")
        if create:
            require(phase in PRE or self.seal, "outcomes require sealed decisions")
            require(not folder.exists() or path.exists() or not any(folder.iterdir()),
                    "nonempty run without manifest")
            immutable(path, document)
        actual = set()
        if folder.exists():
            require(path.is_file() and digest(read(path)) == digest(document), "foreign run manifest")
            cells = folder/"cells"
            require(cells.resolve() == cells, "non-local cells")
            actual = {p.name for p in cells.glob("*.json")}
            require(not actual - expected, "unexpected audit receipt")
        if complete:
            require(actual == expected, f"{phase}: {len(expected-actual)} incomplete units")
        return dict(phase=phase, present=len(actual), expected=len(expected), missing=len(expected-actual))

    def free(self):
        used = sum(p.stat().st_size for k in self.plan["runs"] for p in self.folder(k).rglob("*.json"))
        return self.plan["resources"]["raw_bytes"] - used

    def connect(self, path=ROOT / SEAL):
        entries, seal = archive.published(self.selection, self.signature, path)
        require(self.seal is None or self.seal == seal, "changed queue seal")
        # No outcome can start with a valid-looking but incomplete global document.
        for i, entry in enumerate(entries):
            check_stop(self.root)
            for tag in entry["queues"]:
                archive.recover(i, entry, tag)
        self.entries, self.seal = entries, seal

    def visit(self, phase, n, part, guard, cache, *, verify, available=0):
        """Authenticate all upstream records. Never pass online evidence into a pre-lock operation."""
        token = (phase, n, part)
        if token in cache:
            return cache[token]
        guard()
        task = self.key(phase, n, part)
        sources = {k: self.visit(k, n, 0, guard, cache, verify=True)
                   for k in receipt.PARENTS[phase]}
        hashes = {k: v[1] for k, v in sources.items()}
        parents = {k: v[0] for k, v in sources.items()}
        binding = receipt.bindings(task, self.signature, hashes, self.seal if phase in POST else None)
        path = receipt.path_for(self.folder(phase), task)
        result = receipt.unit(path, binding, parents, guard, verify=verify, available=available)
        if phase in PRE and self.entries is not None:
            require(result[1] == self.entries[n]["receipts"][phase], "sealed input mismatch")
        cache[token] = result
        return result

    def committed_block(self, n, guard):
        phases = PRE if n in self.numbers["secondary_visible"] else PRE[:2]
        records = {}
        data = {k: self.visit(k, n, 0, guard, records, verify=True) for k in phases}
        identity = {k: record[1] for k, record in data.items()}
        extra = ((data["secondary_visible"][0], data["secondary_order"][0]) if len(data) == 4 else ())
        entry = archive.commit_block(data["visible"][0], data["order"][0], identity, *extra)
        for tag in entry["queues"]:
            archive.recover(n, entry, tag)
        return entry

    def seal_all(self, path=ROOT / SEAL, *, create=False, progress=None):
        """Do not write a first seal if a single R outcome directory already exists."""
        require(not create or path.is_relative_to(self.root), "seal outside study")
        with batch(self.root):
            for k in PRE:
                self.inventory(k, complete=True)
            if create and not path.exists():
                require(not any(self.folder(k).exists() for k in POST), "outcome directory before seal")
        entries = []
        for n in self.numbers["visible"]:
            with batch(self.root) as guard:
                entries.append(self.committed_block(n, guard))
            if progress:
                progress(n, len(entries))
        doc = archive.manifest(self.signature, entries)
        archive.check(doc, self.selection, self.signature)
        with batch(self.root):
            if create and not path.exists():
                require(not any(self.folder(k).exists() for k in POST), "pre-existing outcomes")
                require(path.resolve() == path and ".." not in path.parts, "unsafe seal destination")
                write(path, doc)
            require(path.is_file() and digest(read(path)) == digest(doc), "different public seal")
            self.connect(path)
        return self.seal

    def run(self, phase, *, verify=False, number=None, limit=None, progress=None):
        check_stop(self.root)
        if phase in POST:
            require(self.seal and self.entries, "prospective seal required before R")
        require(limit is None or (type(limit) is int and limit > 0 and not verify), "new unit limit")
        numbers = self.numbers[phase] if number is None else [number]
        require(all(n in self.numbers[phase] for n in numbers), "block outside scope")
        with batch(self.root):
            self.inventory(phase, create=not verify, complete=verify and number is None)
            left = self.free()
        start = perf_counter()
        added = reused = total_bytes = 0
        result = []
        for n in numbers:
            if limit is not None and added >= limit:
                break
            if phase in POST:
                # This also checks sealed feature and decision fingerprints on a
                # one-block cold replay that does not have all other raw files.
                with batch(self.root) as guard:
                    local = self.committed_block(n, guard)
                    require(digest(local) == digest(self.entries[n]), "global precommitment differs")
            for part in receipt.parts(phase):
                if limit is not None and added >= limit:
                    break
                check_stop(self.root)
                before = perf_counter()
                task = self.key(phase, n, part)
                path = receipt.path_for(self.folder(phase), task)
                with batch(self.root) as guard:
                    _, scientific, meter, fresh = self.visit(phase, n, part, guard, {},
                                                             verify=verify, available=left)
                    size = path.stat().st_size
                    guard(probe=True)
                total_bytes += size
                left -= size if fresh else 0
                added += int(fresh)
                reused += int(not fresh)
                result.append(scientific)
                if progress:
                    progress(dict(task=task, scientific=scientific, fresh=fresh, bytes=size,
                                  runtime=meter, elapsed=perf_counter()-before, peak_mib=guard.peak,
                                  seen=added+reused, new=added, reused=reused,
                                  expected=len(numbers)*len(receipt.parts(phase)), raw_left=left))
                check_stop(self.root)
        return dict(phase=phase, units=len(result), new=added, reused=reused, bytes=total_bytes,
                    seconds=perf_counter()-start, scientific=digest(result))


def open_study(root=ROOT, *, train=False):
    plan, design, signature = registered(train=train)
    return Study(root, plan, design["chosen"], signature)


def cold(number, root=ROOT):
    """Re-run every scheduled stage of a single block without retained raw receipts."""
    scratch = root / ".local"
    scratch.mkdir(exist_ok=True)
    require(scratch.resolve() == scratch, "non-local replay directory")
    with TemporaryDirectory(dir=scratch, prefix="audit-cold-") as temp:
        dest = Path(temp).resolve()
        require(dest.parent == scratch, "cold replay path")
        study = open_study(dest, train=True)
        results = {}
        for stage in PHASES:
            if stage in SUPPLEMENT and number not in study.numbers[stage]:
                continue
            if stage == "audit":
                study.connect()
            check_stop(root)
            status = study.run(stage, number=number)
            results[stage] = status["scientific"]
            print(canonical(status), flush=True)
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("status", "collect", "verify", "seal", "cold"))
    parser.add_argument("phase", nargs="?", choices=PHASES)
    parser.add_argument("--block", type=int, help="zero-based block in registered training order")
    parser.add_argument("--limit", type=int, help="at most this many new units")
    args = parser.parse_args()
    if (args.operation in ("collect", "verify")) != bool(args.phase):
        parser.error("only collect and verify need a phase")
    if args.block is not None and args.operation not in ("collect", "verify", "cold"):
        parser.error("--block is only for collection or replay")
    if args.limit is not None and args.operation != "collect":
        parser.error("--limit is only for collection")
    if args.operation == "cold" and args.block is None:
        parser.error("cold needs --block")
    check_stop()
    print(f"Python {sys.version.split()[0]} | serial CPU | local registered audit", flush=True)
    if args.operation == "cold":
        print(canonical(cold(args.block)))
        return
    study = open_study(train=args.operation == "collect")
    if args.operation == "status":
        with batch():
            print(canonical([study.inventory(k) for k in PHASES]))
    elif args.operation == "seal":
        print(study.seal_all(create=True))
    else:
        if args.phase in POST:
            study.connect()

        def report(status):
            if status["seen"] % 16 == 0 or status["seen"] == status["expected"]:
                print(f"{status['seen']}/{status['expected']} ({status['new']} new)", flush=True)

        summary = study.run(args.phase, verify=args.operation == "verify", number=args.block,
                            limit=args.limit, progress=report)
        print(canonical(summary))


if __name__ == "__main__":
    main()
