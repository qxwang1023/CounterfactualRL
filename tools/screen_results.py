"""Recompute audit results from portable evidence. Private training files are unnecessary."""
from __future__ import annotations

from argparse import ArgumentParser
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.screen_stats import bootstrap, decision
from lab.storage import canonical, digest, write
from tools import screen_evidence as evidence
from tools import screen_read as reader
from tools import screen_summary as report
from tools.screen_protocol import plan_data
from tools.screen_rank import RATES, RULES
from tools.write_reference import require
from tools.write_runtime import batch, check_stop

RESULTS = "config/screen-results.json"
SCHEMA = "paid-write-estimates/1"


def reconcile(body):
    point = body["primary"]
    strata, ties = body["strata"], body["cutoff"]["rules"]
    count = point["audits"]
    for key, field in (("eligible", "pool"), ("targets", "targets"), ("audits", "selected"),
                       ("hits", "hits"), ("missed", "missed")):
        require(point[key] == sum(s[field] for s in strata), "inconsistent allocation totals")
    def term(name):
        return sum((Fraction(s["terms_exact"][name]) for s in strata), Fraction())
    def gain(name):
        return point["hits"]-Fraction(point["controls"][name]["expected_or_observed"])
    require(gain("uniform") == term("total") == term("scene")+term("support")+term("ranking")
            and gain("same_stratum") == term("support")+term("ranking")
            and gain("same_support") == term("ranking"), "paired decomposition")
    require(ties["random"]["exact"] == point["controls"]["uniform"]["expected_or_observed"],
            "uniform expectation via tie arithmetic")
    for name, item in ties.items():
        hits = point["hits"] if name == report.MAIN else point["controls"][name]["hits"]
        require(item["actual"] == hits and item["minimum"] <= hits <= item["maximum"],
                "boundary tie discovery range")
    bills = body["verification"]["bills"]
    require(all(bills[k]["branches"] == count for k in RULES), "unbalanced R executions")
    require(bills["sentinel"]["branches"] == body["zones"]["counts"]["sentinels"],
            "sentinel branches")
    require(body["zones"]["counts"]["targets"] == point["targets"] and
            body["curve"]["100"]["hits"] == point["targets"] and
            body["curve"]["100"]["audits"] == point["eligible"] and
            body["curve"]["0"]["audits"] == 0, "budget endpoints")
    require(all(a["hits"] <= b["hits"] and a["audits"] <= b["audits"]
                for a, b in zip([body["curve"][str(k)] for k in RATES],
                                [body["curve"][str(k)] for k in RATES[1:]])), "non-nested queues")


def interval(blocks, rate, options, guard, *, detail=False):
    cells = [report.cell(b, rate, detail=detail) for b in blocks]
    result = bootstrap(cells, seed=options["seed"], draws=options["draws"],
                       cheap=report.CHEAP if detail else (), guard=guard)
    return result if detail else result["additional_per100"]["uniform"]


def derive(panels, options, *, secondary_intervals=True, verified=True, progress=None):
    """Intermediates are bounded by stage. Each bootstrap restarts the same paired stream."""
    @contextmanager
    def stage(name):
        with batch() as guard:
            yield guard
        if progress:
            progress(name, guard.elapsed(), guard.peak)

    main = panels.main
    with stage("point-estimates"):
        curve = {str(rate): report.estimate(main, rate) for rate in RATES}
        subs = {k: report.estimate(v, 10) for k, v in panels.diagnostic.items()}
        result = dict(schema=SCHEMA, inputs=panels.identification, primary=curve["10"], curve=curve,
                      strata=report.allocation(main), cutoff=report.tie_report(main),
                      concentration=report.concentration(main), zones=report.zones(main),
                      divergence=report.path_groups(main), examples=report.example_indices(main),
                      verification=panels.counts, costs=report.costs(panels), diagnostics=subs,
                      changes=report.coupling(panels.diagnostic))
        reconcile(result)
    with stage("paired-primary") as guard:
        intervals = interval(main, 10, options, guard, detail=True)
        result["intervals"] = intervals
        result["decision"] = decision(curve["10"], intervals, verified=verified)
    if secondary_intervals:
        limits = {"10": intervals["additional_per100"]["uniform"]}
        for rate in RATES:
            if rate == 10:
                continue
            with stage(f"budget-{rate}") as guard:
                limits[str(rate)] = interval(main, rate, options, guard)
        alternative = {}
        for tag, units in panels.diagnostic.items():
            with stage(f"diagnostic-{tag}") as guard:
                alternative[tag] = interval(units, 10, options, guard)
        result["descriptive_intervals"] = dict(budget=limits, diagnostic=alternative)
    return result


def validate(doc, recalculated, *, full):
    published = doc["body"]
    require(doc["sha256"] == digest(published), "public result checksum")
    if full:
        require(digest(published) == digest(recalculated), "estimates or intervals changed")
        return
    extra = published["descriptive_intervals"]
    require(set(extra) == {"budget", "diagnostic"} and
            set(extra["budget"]) == set(published["curve"]) and
            set(extra["diagnostic"]) == set(published["diagnostics"]) and
            extra["budget"]["10"] == published["intervals"]["additional_per100"]["uniform"],
            "secondary interval coverage")
    require(digest({k: v for k, v in published.items() if k != "descriptive_intervals"})
            == digest(recalculated), "point estimates or primary interval changed")


def verify(*, export=False, full=False, progress=None):
    p = plan_data()
    require(tuple(p["development"]["cheap_comparators"]) == report.CHEAP, "comparison set")
    with batch() as guard:
        panels = reader.load(guard)
    if progress:
        progress("read-seals", guard.elapsed(), guard.peak)
    full = full or export
    result = derive(panels, p["bootstrap"], secondary_intervals=full, progress=progress)
    with batch():
        path = ROOT / RESULTS
        require(path.resolve() == path, "public summary location")
        if export and not path.exists():
            write(path, evidence.envelope(result))
        doc = evidence.packet(path)
        validate(doc, result, full=full)
        point = result["primary"]
        return dict(sha256=doc["sha256"], audited=point["audits"], hits=point["hits"],
                    targets=point["targets"], decision=result["decision"],
                    additional=point["controls"]["uniform"]["additional_per100"],
                    interval=result["intervals"]["additional_per100"]["uniform"],
                    full_secondary_intervals=full)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="write a missing public summary once")
    parser.add_argument("--full", action="store_true", help="recompute all descriptive intervals as well")
    args = parser.parse_args()
    check_stop()
    def status(name, elapsed, peak):
        print(f"{name}: {elapsed:.3f} s, peak {peak:.1f} MiB", flush=True)
    print(canonical(verify(export=args.export, full=args.full, progress=status)))


if __name__ == "__main__":
    main()
