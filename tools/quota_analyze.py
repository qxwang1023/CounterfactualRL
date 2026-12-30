"""Recompute the registered 024 study from complete, portable projections."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_lottery as lottery
from lab import quota_mechanism as mechanism
from lab import quota_prices as prices
from lab import quota_sensitivity as sensitivity
from lab import quota_stats as stats
from lab.storage import canonical, digest
from lab.world import ROOT
from tools import quota_evidence as evidence
from tools import quota_rank as rank
from tools.quota_store import commit, fingerprint
from tools.write_reference import require
from tools.write_runtime import Guard, batch

FILES = {"results": "quota-results.json", "timing": "quota-timing.json"}
ORDER = tuple(FILES)


@contextmanager
def segment(phase, root, progress, seen=1, expected=1):
    """Use a separate resource guard for each independently repeatable calculation."""
    guard = Guard(root)
    yield guard
    guard(probe=True)
    if progress:
        progress(dict(event="analysis", phase=phase, seen=seen, expected=expected,
                      elapsed=guard.elapsed(), peak_mib=guard.peak))


def counts(data):
    """All 13 methods executed at K. Overlap is factored only in the public table."""
    rows = data.outcomes["body"]["blocks"]
    payments = data.chain.seals["paid"]["body"]["blocks"]
    seats = sum(b.seats() for b in data.blocks)
    total = sum(row["purchases"] for row in payments)
    unique = sum(len(row["observations"]) for row in payments)
    frequencies = Counter()
    for b, row in zip(data.blocks, payments, strict=True):
        actual = Counter(i for rule in stats.RULES for i in b.selected(rule))
        require(set(actual) == {item[0] for item in row["observations"]}, "unobserved paid position")
        frequencies.update(actual.values())
    require(total == seats*len(stats.RULES) == sum(k*v for k, v in frequencies.items())
            and unique == sum(frequencies.values()), "payment counts")
    originals = [item for row in rows for item in row["original"]]
    cost_count = sum(len(b.pool) for b in data.blocks if b.number in data.schedule.timed)
    splits = [(b, event) for b, row in zip(data.blocks, rows, strict=True) for event in row["splits"]]
    require(sum(event[0] in b.targets for b, event in splits) == sum(len(b.targets) for b in data.blocks),
            "target without an action split")
    return dict(rules=len(stats.RULES), seats_per_rule=seats, purchases=total,
                unique=unique, repeated=total-unique,
                multiplicity={str(k): frequencies[k] for k in range(1, 1+len(stats.RULES))},
                census_positions=72*len(rows), flat_positions=72*len(rows),
                split_actions=len(splits), split_eligible=sum(e[0] in b.pool for b, e in splits),
                overflow_words=sum(e[2] for _, e in splits),
                rejoined=sum(e[5] is not None for _, e in splits),
                priced=cost_count, original_seeds=len(originals),
                original_positions=sum(v["positions"] for v in originals),
                original_max_error=max((v["max_error"] for v in originals), default=None))


def redraws(blocks, *, root=ROOT, progress=None, replay=None):
    with segment("redraw_control", root, progress):
        engine = sensitivity.Ranker(blocks, rank.FLAG_WEIGHT[rank.CONTROL], rank.BASE, rank.SLOPE)
        engine.verify(blocks)
        facts = sensitivity.outcome_vector(blocks)
    result = {}
    for kind, trials in sensitivity.TRIALS.items():
        rows = []
        if replay is None:
            for j in range(0, len(trials), 64):
                window = trials[j:j+64]
                with segment(kind, root, progress, j+len(window), len(trials)) as guard:
                    for t in window:
                        rows.append(sensitivity.trial_totals(engine, kind, t, facts, guard))
        else:
            rows = replay[kind]["rows"]
        result[kind] = sensitivity.summarize(kind, rows)
        if replay is not None:
            require(canonical(result[kind]) == canonical(replay[kind]), "redraw summary changed")
    return result


def reconcile(statistics, ceilings, ties, hits, costs, shuffles):
    primary = statistics["panels"]["5"]
    require(hits["seats_per_rule"] == primary["seats"]
            and hits["priced"] == costs["phases"]["pricing"]["positions"],
            "inconsistent actual counts")
    sample = statistics["cohort"]
    require(hits["census_positions"] == hits["flat_positions"] == sample["positions"]
            and sample["targets"] <= hits["split_eligible"] <= sample["flagged"], "coverage")
    for r, observed in statistics["panels"].items():
        capacity = ceilings["ceilings"][r]
        for name in stats.RULES:
            row, draw = capacity["rules"][name], ties[r]["rules"][name]
            require(row["seats"] == observed["seats"] and
                    row["hits"] == draw["observed"] == observed["rules"][name]["hits"],
                    "conflicting rule counts")
        require(observed["comparisons"]["primary"]["net"] == capacity["primary_gain"]["total"],
                "mechanism identity")
    require(all(v[1] == primary["seats"] for v in shuffles["ticket"]["rows"]),
            "changed budgets after ticket shuffle")
    support = ties["5"]["shared_primary"]["support"]
    require(all(support[0] <= v[5]-v[2] <= support[1] for v in shuffles["ticket"]["rows"]),
            "ticket trial outside conditional support")


def calculate(data, *, root=ROOT, progress=None, replay=None):
    """An optional quick check trusts only the 1,024 published conditional trial rows.

    All point estimates and all primary paired draws always use the census.
    Creation must use the full calculation.
    """
    s = data.schedule
    blocks = data.blocks
    with segment("bootstrap", root, progress) as guard:
        statistics = stats.report(blocks, len(s.numbers), offset=s.offset, guard=guard)
        audits = counts(data)
    with segment("mechanism", root, progress) as guard:
        diagnostics = mechanism.report(blocks, guard)
    ties = {}
    for pct in stats.RATES:
        with segment("ties_"+str(pct), root, progress) as guard:
            ties[str(pct)] = lottery.report(blocks, rank.FLAG_WEIGHT, pct, guard)
    with segment("prices", root, progress) as guard:
        costs = prices.report(blocks, data.records, s.timed, s.original, guard)
    draws = redraws(blocks, root=root, progress=progress, replay=replay)
    with segment("reconcile", root, progress):
        reconcile(statistics, diagnostics, ties, audits, costs, draws)
        results = evidence.signed(dict(schema="quota-results/1", registration=s.registration,
            experiment=s.experiment, outcomes=data.outcomes["sha256"], statistics=statistics,
            audits=audits, mechanism=diagnostics, ties=ties, redraws=draws))
        timing = evidence.signed(dict(schema="quota-timing/1", results=results["sha256"],
                                      costs=data.costs["sha256"], accounting=costs))
    return dict(results=results, timing=timing)


def read_outputs(directory):
    result = {k: evidence.load_checked(directory/v) for k, v in FILES.items()}
    for key, doc in result.items():
        require(set(doc) == {"body", "sha256"} and doc["body"]["schema"] == "quota-"+key+"/1"
                and digest(doc["body"]) == doc["sha256"], "analysis checksum " + key)
    require(result["timing"]["body"]["results"] == result["results"]["sha256"], "timing detached")
    return result


def run(*, root=ROOT, create=False, quick=False, progress=None, schedule=None):
    """Use only registered evidence in the repository. Fixtures are isolated."""
    require((root == ROOT) == (schedule is None), "use a designated root for fixtures")
    require(not (create and quick), "quick checks cannot publish")
    directory = root/"config"
    sources = [*(directory/evidence.seal.filename(k) for k in evidence.seal.STAGES),
               *(directory/v for v in evidence.FILES.values())]
    stamps = {path: fingerprint(path) for path in sources}
    if create:
        require((directory/FILES["results"]).exists() or not (directory/FILES["timing"]).exists(),
                "timing file without earlier result")
    data = evidence.portable() if schedule is None else evidence.published(schedule, directory, root=root)
    if not create:
        outputs = read_outputs(directory)
        require(outputs["results"]["body"]["outcomes"] == data.outcomes["sha256"]
                and outputs["timing"]["body"]["costs"] == data.costs["sha256"], "stale analysis")
    previous = outputs["results"]["body"]["redraws"] if quick else None
    current = calculate(data, root=root, progress=progress, replay=previous)
    if create:
        with batch(root) as guard:
            require(all(fingerprint(k) == v for k, v in stamps.items()), "evidence replaced during analysis")
            for name in ORDER:
                guard()
                commit(directory/FILES[name], current[name], create=True)
        outputs = read_outputs(directory)
    require(all(fingerprint(k) == v for k, v in stamps.items()), "evidence changed")
    require(canonical(current) == canonical(outputs), "analysis differs")
    return current


def summarize(output):
    table = output["results"]["body"]["statistics"]
    comparison = table["panels"]["5"]["comparisons"]["primary"]
    return dict(signatures={name: v["sha256"] for name, v in output.items()},
                cohort=table["cohort"], seats=table["panels"]["5"]["seats"],
                primary=table["bootstrap"]["estimates"]["primary"], paired=comparison)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--create", action="store_true", help="publish completely rebuilt results")
    mode.add_argument("--quick", action="store_true", help="reuse only the already saved conditional redraw rows")
    args = cli.parse_args()
    result = run(**vars(args))
    print(canonical(dict(reused_redraws=args.quick, **summarize(result))))


if __name__ == "__main__":
    main()
