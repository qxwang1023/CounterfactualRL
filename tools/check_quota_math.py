"""024 secondary reader. Run with python -I -S, with no lab or site packages.

The default uses published sources only. --raw also checks the local private
records. --quick validates all paired uncertainty but skips generating the
two sets of conditional permutations, checking their summaries instead.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __package__:
    from . import check_quota_bills as bills, check_quota_facts as facts
    from . import check_quota_intervals as intervals, check_quota_limits as limits
    from . import check_quota_raw as raw, check_quota_shuffle as shuffle, check_quota_tickets as tickets
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_bills as bills
    import check_quota_facts as facts
    import check_quota_intervals as intervals
    import check_quota_limits as limits
    import check_quota_raw as raw
    import check_quota_shuffle as shuffle
    import check_quota_tickets as tickets


def configuration():
    p = facts.reg.load("quota-plan")
    b, d, m, primary = (p[k] for k in ("block", "bootstrap", "mechanism", "primary"))
    facts.check(b["seeds"] == 8 and b["positions_per_seed"] == 9 and b["percent"] == [2, 5, 10]
                and not b["transfer"] and not b["replacement"]
                and b["primary_percent"] == primary["percent"] == 5
                and primary["rule"] == facts.NEW and primary["control"] == facts.OLD
                and d["seed"] == intervals.SEED and d["draws"] == intervals.DRAWS
                and d["probabilities"] == [0.025, 0.975], "registration versus interval engine")
    facts.same(p["rules"], facts.RULES, "registration methods")
    facts.same(m["order"], facts.FOUR, "four cells")
    for j in range(4):
        basis = [int(i == j) for i in range(4)]
        column = intervals.net(*basis)
        primary_weight = column.pop("primary")
        facts.same(primary_weight, basis[3]-basis[0], "primary weight")
        facts.same({name: v[j] for name, v in m["contrasts"].items()}, column, "contrast matrix")
    measure = p["measurement"]
    facts.same(measure["timed"], bills.TIMED, "timed rules")
    facts.same(measure["comparators"], bills.CONTROLS, "budget controls")
    facts.same(measure["price_sensitivity"], [0.5, 1, 2], "R multipliers")
    for typ, start in shuffle.SERIES.items():
        cfg = p["diagnostics"]["reshuffle"]
        facts.same(cfg[typ+"_label"], "quota-"+typ+"-024", "reshuffle label")
        facts.same(cfg[typ+"_trials"], [start, start+shuffle.COUNT-1], "reshuffle range")


def audit(directory, roster, *, raw_root=None, quick=False, progress=None):
    configuration()
    ds = facts.read(directory, roster)
    checks = {}

    def checked(phase, value):
        checks[phase] = value
        if progress:
            progress(dict(phase=phase, seen=1, expected=1))

    checked("payments", ds.payments)
    if raw_root is not None:
        checked("receipts", raw.verify(ds, raw_root, progress=progress))
    checked("paid_costs", bills.verify(ds))
    checked("mechanisms", limits.verify(ds))
    checked("tickets", tickets.verify(ds))
    paired = intervals.verify(ds)
    checked("paired_totals", paired["resampling"])
    checked("conditional_redraws", shuffle.verify(ds, quick=quick, progress=progress))
    return dict(scope="with raw" if raw_root is not None else "portable",
                results=ds.docs["results"]["sha256"], timing=ds.docs["timing"]["sha256"],
                blocks=len(roster.numbers), seeds=len(roster.training),
                direct_draws=paired["draws"], primary=paired["estimates"]["primary"], checks=checks)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true", help="require local receipts and compare their raw data")
    cli.add_argument("--quick", action="store_true", help="check already published conditional redraw rows")
    opts = cli.parse_args()
    outcome = audit(facts.ROOT/"config", facts.registered(), quick=opts.quick,
                    raw_root=facts.ROOT if opts.raw else None)
    facts.check(not any(name == "lab" or name.startswith("lab.") for name in sys.modules),
                "unexpected dependency on producer")
    print(json.dumps(outcome, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
