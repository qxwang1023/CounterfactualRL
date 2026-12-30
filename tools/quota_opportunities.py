"""Explain the 5% ranking contrasts at their realized quotas and match the work to timings."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_opportunities as cells, quota_stats as stats
from lab.storage import canonical, digest
from lab.world import ROOT
from tools import quota_analyze as analyze, quota_evidence as evidence
from tools.check_quota_registration import load
from tools.quota_ready import LOCK_SIGNATURE
from tools.quota_store import commit, fingerprint
from tools.write_reference import require
from tools.write_runtime import batch

PLAN = "quota-opportunity-plan"
OUTPUT = "quota-opportunities.json"


def specification():
    spec = load(PLAN)
    require(spec["schema"] == "quota-fixed-opportunities/1" and spec["registration"] == LOCK_SIGNATURE
            and spec["budget_percent"] == 5 and canonical(spec["pairs"]) == canonical(cells.PAIRS)
            and tuple(spec["within"]["classes"]) == cells.CLASSES
            and canonical(spec["time"]["comparisons"]) == canonical(cells.COMPARISONS)
            and tuple(spec["time"]["groups"]) == cells.GROUPS, "fixed-quota specification")
    return spec


def reconcile(all_blocks, by_time, records, outputs):
    results, timing = (outputs[name]["body"] for name in ("results", "timing"))
    table = results["statistics"]["panels"]["5"]
    constraints = results["mechanism"]["ceilings"]["5"]["rules"]
    expected = results["ties"]["5"]["rules"]
    for name, (before, after) in cells.PAIRS.items():
        total = all_blocks[name]["total"]
        require(all_blocks[name]["seats"] == table["seats"]
                and all(total[key] == table["rules"][rule]["hits"]
                        for key, rule in (("flag_hits", before), ("p_hits", after)))
                and total["expected_p"] == expected[after]["expected"]
                and total["ceiling"] == constraints[before]["cell"] == constraints[after]["cell"],
                "fixed quotas disagree with the registered panel")
        if name == "quota":
            require(total["expected_flag"] == expected[before]["expected"], "quota lottery changed")
    matched = timing["accounting"]["matched"]
    for before, after in cells.COMPARISONS:
        profile = by_time[before.split("_")[0]]
        pair = records[after]["all"]
        require(pair["seats"] == profile["seats"] == matched["seats"]
                and records[after]["partial_cell"]["blocks"] == profile["partial_blocks"]
                and pair["methods"][after]["precise"] == profile["total"]["precise"],
                "timing panel changed")
        for key in (before, after):
            prior = matched["results"][key]
            observed = pair["methods"][key]
            require(observed["hits"] == prior["hits"] and observed["total_ns"] == prior["end_to_end"]
                    and observed["paid_ns"] == prior["paid"] and observed["common_ns"] == matched["common"]
                    and all(observed[k] == v for k, v in prior["work"].items()), "different matched accounting")


def reconstruct(data, outputs, *, root=ROOT, progress=None):
    spec, s = specification(), data.schedule
    stats.coverage(data.blocks, len(s.numbers), offset=s.offset)
    results, timing = outputs["results"], outputs["timing"]
    require(results["sha256"] == digest(results["body"]) == timing["body"]["results"]
            and timing["sha256"] == digest(timing["body"])
            and timing["body"]["costs"] == data.costs["sha256"]
            and results["body"]["outcomes"] == data.outcomes["sha256"]
            and results["body"]["experiment"] == s.experiment, "opportunity evidence")
    indexes = [s.index(n) for n in s.timed]
    timed, rows = ([sequence[i] for i in indexes] for sequence in (data.blocks, data.records))
    all_blocks, subset, work = {}, {}, {}
    for name in cells.PAIRS:
        with analyze.segment("opportunities_"+name, root, progress) as guard:
            all_blocks[name], measured = cells.explain(data.blocks, name, guard)
            subset[name], work[name] = cells.explain(timed, name, guard)
            require(work[name] == {n: measured[n] for n in s.timed}, "partial work mismatch")
    with analyze.segment("opportunity_timing", root, progress) as guard:
        clocks = cells.implementation(timed, rows, work, guard)
        reconcile(all_blocks, subset, clocks, outputs)
    return evidence.signed(dict(schema="quota-opportunities/1", plan=digest(spec), results=results["sha256"],
                                timing=timing["sha256"], full=all_blocks, timed=subset, cost=clocks))


def run(*, create=False, progress=None, root=ROOT, schedule=None):
    require((root == ROOT) == (schedule is None), "isolated fixture only")
    directory = root/"config"
    paths = [directory/name for name in (*evidence.FILES.values(), *analyze.FILES.values())]
    paths.extend(directory/evidence.seal.filename(k) for k in evidence.seal.STAGES)
    stamp = {p: fingerprint(p) for p in paths}
    data = evidence.portable() if schedule is None else evidence.published(schedule, directory, root=root)
    result = reconstruct(data, analyze.read_outputs(directory), root=root, progress=progress)
    with batch(root) as guard:
        require(all(fingerprint(p) == original for p, original in stamp.items()), "changed opportunities input")
        guard()
        commit(directory/OUTPUT, result, create=create)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true", help="create an absent supplementary table")
    result = run(**vars(cli.parse_args()))
    print(canonical(dict(verified=result["sha256"],
                         full={k: v["total"] for k, v in result["body"]["full"].items()})))
