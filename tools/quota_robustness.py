"""Rebuild the pre-observation 024 robustness supplement from portable evidence."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_robustness as diagnostic, quota_stats as stats
from lab.storage import canonical, digest
from lab.world import ROOT
from tools import quota_analyze as analyze, quota_evidence as evidence
from tools.check_quota_registration import load
from tools.quota_ready import LOCK_SIGNATURE
from tools.quota_store import commit, fingerprint
from tools.write_reference import require
from tools.write_runtime import batch

PLAN = "quota-robustness"
OUTPUT = "quota-diagnostics.json"


def specification():
    plan = load(PLAN)
    selections = plan["map_subsets"]
    law = plan["exact_resampling"]
    require(plan["schema"] == "quota-capacity-and-resampling/1"
            and plan["registration"] == LOCK_SIGNATURE and plan["budget_percent"] == 5
            and plan["ceilings"]["methods"] == list(diagnostic.CAPACITY)
            and selections["order"] == list(diagnostic.NAMES) and selections["masks"] == list(range(1, 8))
            and set(law["original"]) == set(stats.CONTRASTS)
            and len(law["original"]) == len(stats.CONTRASTS)
            and canonical(law["descriptive_only"]) == canonical(diagnostic.EXTRA), "robustness schedule")
    return plan


def reconcile(ceilings, complete, estimates, observed):
    stats5 = observed["statistics"]["panels"]["5"]
    main, cohort = stats5["comparisons"]["primary"], observed["statistics"]["cohort"]
    require(complete["mask"] == 7 and complete["seats"] == stats5["seats"]
            and complete["eligible"] == cohort["eligible"] and complete["targets"] == cohort["targets"]
            and complete["zero_budget_blocks"] == stats5["zero_budget_blocks"]
            and complete["zero_target_blocks"] == cohort["zero_target_blocks"]
            and all(main[k] == v for k, v in complete["transitions"].items()), "all-map reconciliation")
    for name, count in complete["hits"].items():
        require(stats5["rules"][name]["hits"] == count, "all-map hits")
    for name, record in ceilings.items():
        prior = observed["mechanism"]["ceilings"]["5"]["rules"][name]
        require(all(record["ceilings"][k] == prior[k] for k in ("block", "scene", "cell", "hits")),
                "capacity reconciliation")
    require(all(estimates["estimates"][k]["net"] == v for k, v in complete["net"].items()),
            "paired effects disagree")


def reconstruct(data, results, *, root=ROOT, progress=None):
    plan = specification()
    s, blocks = data.schedule, data.blocks
    stats.coverage(blocks, len(s.numbers), offset=s.offset)
    observed = results["body"]
    require(results["sha256"] == digest(observed) and observed["outcomes"] == data.outcomes["sha256"]
            and observed["experiment"] == s.experiment, "robustness inputs changed")
    with analyze.segment("ceilings", root, progress) as guard:
        ceilings = diagnostic.ceilings(blocks, guard)
    tables = []
    for mask in plan["map_subsets"]["masks"]:
        with analyze.segment("restrict", root, progress, mask, 7) as guard:
            tables.append(diagnostic.map_subset(blocks, mask, guard))
    with analyze.segment("exact counts", root, progress) as guard:
        registered = observed["statistics"]["bootstrap"]["estimates"]
        estimates = diagnostic.effects(blocks, registered, guard)
        reconcile(ceilings, tables[-1], estimates, observed)
    return evidence.signed(dict(schema="quota-diagnostics/1", plan=digest(plan), results=results["sha256"],
                                ceilings=ceilings, subsets=tables, resampling=estimates))


def run(*, create=False, progress=None, root=ROOT, schedule=None):
    require((root == ROOT) == (schedule is None), "use an isolated root for a fixture")
    directory = root/"config"
    paths = [directory/name for name in (*evidence.FILES.values(), *analyze.FILES.values())]
    paths += [directory/evidence.seal.filename(k) for k in evidence.seal.STAGES]
    stamps = {file: fingerprint(file) for file in paths}
    data = evidence.portable() if schedule is None else evidence.published(schedule, directory, root=root)
    results = analyze.read_outputs(directory)["results"]
    document = reconstruct(data, results, root=root, progress=progress)
    with batch(root) as guard:
        require(all(fingerprint(p) == original for p, original in stamps.items()), "changed input")
        guard()
        commit(directory/OUTPUT, document, create=create)
    return document


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true", help="create an absent diagnostics file")
    result = run(**vars(cli.parse_args()))
    print(canonical(dict(verified=result["sha256"], law=result["body"]["resampling"]["estimates"]["primary"])))
