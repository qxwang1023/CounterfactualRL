"""Trace 024 gates from a full local Git clone, without fetching or writing.

This check uses ancestry and file bytes. Commit dates are not a trusted
timestamp. Run the numerical checks separately. No private run is opened.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = "acd1d2de8f2d5ba8085d2cf54077f1ed64c387d9"
REGISTRATION = "6a21117b517bd992ffe2feeef20b3e10d114b3ad"
STAGES = ("ready", "seats", "queues", "paid", "outcomes", "published")
GATES = (("ready",), ("seats",), ("queues", "reader-lock"), ("paid",),
         ("outcomes", "costs"), ("results", "timing", "diagnostics", "opportunities", "extremes"))
HEX = re.compile(r"[a-f0-9]{40}")


def require(ok, why):
    if not ok:
        raise ValueError("quota history: "+why)


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def sha(value):
    return sha256(encode(value)).hexdigest()


def filename(key):
    return "config/quota-"+key+".json"


def checkpoint():
    if (ROOT/"STOP_REQUESTED").exists():
        raise SystemExit("STOP_REQUESTED")


def git(*args):
    checkpoint()
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    result = subprocess.run(["git", "--no-replace-objects", "-c", "core.preloadIndex=false",
                             "-c", "index.threads=1", *args], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False)
    require(result.returncode == 0, "a full local Git clone containing the 023 baseline is required")
    return result.stdout


def validated(name, raw):
    doc = json.loads(raw)
    require(raw == encode(doc)+b"\n", "noncanonical record "+name)
    if name == "lock":
        require(set(doc) == {"design", "signature"} and sha(doc["design"]) == doc["signature"],
                "registration digest")
        return doc["design"], doc["signature"]
    require(set(doc) == {"body", "sha256"} and sha(doc["body"]) == doc["sha256"]
            and doc["body"]["schema"] == "quota-"+name+"/1", "payload "+name)
    return doc["body"], doc["sha256"]


def tree(revision, wanted):
    require(HEX.fullmatch(revision), "invalid tree identifier")
    records = git("ls-tree", "-r", "--full-tree", "-z", revision, "--",
                  "config", "lab", "tools", "tests", "web", "docs")
    result = {}
    for item in records.split(b"\0"):
        if not item:
            continue
        info, path = item.split(b"\t", 1)
        name = path.decode("utf-8")
        if name in wanted:
            mode, kind, oid = info.decode("ascii").split()
            require(mode in ("100644", "100755") and kind == "blob" and HEX.fullmatch(oid),
                    "unexpected file type "+name)
            result[name] = oid
    return result


def ancestry(raw, base, tip):
    """Map each baseline descendant to its known ancestors, excluding itself."""
    out = {base: set()}
    for row in raw.splitlines():
        current, *parents = row.split()
        require(current not in out and all(HEX.fullmatch(k) for k in (current, *parents)),
                "invalid or duplicated object name")
        seen = set()
        for k in parents:
            if k in out:
                seen.update(out[k])
                seen.add(k)
        require(base in seen, "unordered ancestry")
        out[current] = seen
    require(tip in out and out[tip] == set(out)-{tip}, "tip does not include all gated history")
    return out


def later(nodes, earlier, current, *, allow_same=False):
    require(earlier in nodes and current in nodes, "missing checkpoint")
    require(earlier in nodes[current] or (allow_same and earlier == current), "checkpoint ordering")


def first(nodes, trees, name):
    """Reject a rewritten record, a gap or multiple unrelated introductions."""
    versions = {rev: t[name] for rev, t in trees.items() if name in t}
    require(versions, "missing "+name)
    rev = next(iter(versions))
    require(set(versions) == {k for k, ancestors in nodes.items() if k == rev or rev in ancestors},
            "missing or unrelated introduction of "+name)
    require(len(set(versions.values())) == 1, "record changed "+name)
    return rev


def unchanged(nodes, trees, source, inputs):
    """Validate each digest at the pinned source and every descendant by object identity."""
    require(source in nodes and inputs, "incomplete source history")
    for name, expected in inputs.items():
        oid = trees[source].get(name)
        require(oid and all(trees[k].get(name) == oid for k, v in nodes.items() if source in v),
                "source changed "+name)
        require(sha256(git("cat-file", "blob", oid)).hexdigest() == expected, "input bytes "+name)


def chain(loaded, identifiers):
    design, ready = loaded["lock"], loaded["ready"]
    require(design["provenance"]["baseline"] == BASE and ready["registration_revision"] == REGISTRATION
            and ready["registration"] == identifiers["lock"], "baseline or registration")
    previous = None
    for k in ("seats", "queues", "paid", "outcomes", "costs"):
        if k not in loaded:
            break
        item = loaded[k]
        require(item["experiment"] == identifiers["ready"] and item["registration"] == identifiers["lock"]
                and item["previous"] == previous, "link to previous record "+k)
        require(len(item["blocks"])*8 == len(design["chosen"]["training"]), "cohort "+k)
        previous = identifiers[k]
    if "reader-lock" in loaded:
        require(all(loaded["reader-lock"][k] == identifiers[k] for k in ("seats", "queues"))
                and loaded["reader-lock"]["experiment"] == identifiers["ready"]
                and loaded["reader-lock"]["registration"] == identifiers["lock"], "reader gates")
    if "results" in loaded:
        require(loaded["results"]["outcomes"] == identifiers["outcomes"] and
                loaded["results"]["registration"] == identifiers["lock"] and
                loaded["results"]["experiment"] == identifiers["ready"] and
                loaded["timing"]["costs"] == identifiers["costs"] and
                loaded["opportunities"]["timing"] == identifiers["timing"], "outcome and cost links")
        for item in ("timing", "extremes", "diagnostics", "opportunities"):
            require(loaded[item]["results"] == identifiers["results"], "derived result link "+item)


def chronology(nodes, published, sources):
    require(published["lock"] == REGISTRATION, "first registration")
    previous = BASE
    for k in ("pilot", "registration_source", "lock", "tested_source", "ready", "seats", "queues",
              "reader-lock", "paid", "outcomes", "costs"):
        if k not in published and k not in sources:
            break
        revision = sources[k] if k in sources else published[k]
        later(nodes, previous, revision, allow_same=k in ("reader-lock", "costs"))
        previous = revision
    if "results" in published:
        later(nodes, published["outcomes"], published["results"], allow_same=True)
        later(nodes, published["costs"], published["timing"], allow_same=True)
        later(nodes, published["timing"], published["opportunities"], allow_same=True)
        for k in ("timing", "extremes", "diagnostics", "opportunities"):
            later(nodes, published["results"], published[k], allow_same=True)


def verify(through="published"):
    require(Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() == ROOT,
            "wrong Git root")
    require(git("rev-parse", "--is-shallow-repository").strip() == b"false", "full Git history required")
    tip = git("rev-parse", "--verify", "HEAD").strip().decode("ascii")
    require(HEX.fullmatch(tip), "tip")
    sequence = git("rev-list", "--ancestry-path", "--parents", "--topo-order", "--reverse",
                   BASE+".."+tip).decode("ascii")
    nodes = ancestry(sequence, BASE, tip)
    labels = ["lock"]+[k for group in GATES[:STAGES.index(through)+1] for k in group]
    loaded, identifiers = {}, {}
    for key in labels:
        loaded[key], identifiers[key] = validated(key, git("show", tip+":"+filename(key)))
    chain(loaded, identifiers)
    d, r = loaded["lock"], loaded["ready"]
    sources = dict(pilot=d["provenance"]["pilot"], registration_source=d["provenance"]["source"],
                   tested_source=r["source"])
    parts = (d["pilot"]["inputs"], d["inputs"], r["files"])
    wanted = set.union(*(set(v) for v in parts))
    trees = {revision: tree(revision, wanted | {filename(k) for k in labels}) for revision in nodes}
    published = {k: first(nodes, trees, filename(k)) for k in labels}
    chronology(nodes, published, sources)
    for rev, hashes in zip(sources.values(), parts, strict=True):
        unchanged(nodes, trees, rev, hashes)
    require(git("rev-parse", "--verify", "HEAD").strip().decode() == tip, "moving HEAD")
    return dict(through=through, head=tip, baseline=BASE, committed_inputs=len(wanted),
                descendants=len(nodes)-1, sources=sources, introduced=published, fingerprints=identifiers)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--through", choices=STAGES, default="published", help="last record to inspect")
    try:
        print(encode(verify(cli.parse_args().through)).decode("utf-8"))
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
