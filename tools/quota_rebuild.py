"""Finish a separate complete 024 rerun without touching the published files."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab.storage import canonical
from lab.world import ROOT
from tools import quota_analyze as analyze
from tools import quota_evidence as evidence
from tools import quota_extremes as extremes
from tools import quota_opportunities as opportunities
from tools import quota_robustness as robustness
from tools.quota_store import commit, local_dir
from tools.quota_study import open_study
from tools.write_reference import require
from tools.write_runtime import batch


def isolated(path):
    """Accept only an existing study below the project-local scratch area."""
    base = local_dir(ROOT/".local")
    here = local_dir(path.absolute())
    require(here != base and here.is_relative_to(base) and here.is_dir()
            and local_dir(here/"config").is_dir() and local_dir(here/"runs").is_dir(),
            "give an existing complete scratch run with its own config and runs directories")
    return here


def compare(reference, actual):
    """Raw seconds and derived price curves are machine-specific, even for identical seats."""
    require(reference["results"]["sha256"] == actual["results"]["sha256"]
            and canonical(reference["results"]) == canonical(actual["results"]),
            "scientific results changed on replication")
    original = reference["timing"]
    rerun = actual["timing"]
    for item in (original, rerun):
        require(item["body"]["results"] == actual["results"]["sha256"], "timing from another study")
    return dict(results=actual["results"]["sha256"], original_timing=original["sha256"],
                replicated_timing=rerun["sha256"], same_clock_table=original["sha256"] == rerun["sha256"])


def finish(study, reference, *, create, progress=None):
    folder, schedule = study.root, study.schedule
    require(folder != ROOT and folder/"config" != reference and study.directory == folder/"config",
            "separate measurement directory required")
    published = analyze.read_outputs(reference)
    prior = evidence.load_checked(reference/extremes.OUTPUT)
    require(prior["body"]["results"] == published["results"]["sha256"], "stale examples")
    rec = evidence.reconstruct(study, create=create, progress=progress)
    require(rec.outcomes["sha256"] == published["results"]["body"]["outcomes"],
            "independent cohort or projection differs")
    actual = analyze.run(root=folder, schedule=schedule, create=create, progress=progress)
    comparison = compare(published, actual)
    additional = robustness.reconstruct(rec, actual["results"], root=folder, progress=progress)
    require(canonical(additional) == canonical(evidence.load_checked(reference/robustness.OUTPUT)),
            "different supplementary results")
    work = opportunities.reconstruct(rec, actual, root=folder, progress=progress)
    offered = evidence.load_checked(reference/opportunities.OUTPUT)["body"]
    require(offered["timing"] == published["timing"]["sha256"]
            and all(canonical(offered[k]) == canonical(work["body"][k])
                    for k in ("schema", "plan", "results", "full", "timed")), "changed opportunities")
    trajectories = extremes.reconstruct(rec, actual["results"], study=study, root=folder, progress=progress)
    require(canonical(trajectories) == canonical(prior), "different example reconstructions")
    with batch(folder):
        commit(study.directory/robustness.OUTPUT, additional, create=create)
        commit(study.directory/opportunities.OUTPUT, work, create=create)
        commit(study.directory/extremes.OUTPUT, trajectories, create=create)
    return dict(**comparison, examples=trajectories["sha256"], blocks=len(rec.blocks),
                outcomes=rec.outcomes["sha256"], diagnostics=additional["sha256"],
                opportunities=work["sha256"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scratch", type=Path, required=True, help="completed isolated run under .local")
    cli.add_argument("--create", action="store_true", help="derive missing tables in the scratch copy only")
    args = cli.parse_args()
    study = open_study(isolated(args.scratch))
    print(canonical(finish(study, ROOT/"config", create=args.create)))


if __name__ == "__main__":
    main()
