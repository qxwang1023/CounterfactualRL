"""Descriptive wall-time sensitivity with a common continuation clock.

The registered comparison always uses the original K in each block. These
hypothetical extra seats are priced from measured component times and scored
from the census. No extra paid continuation is run or added to that comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.screen_stats import expect
from lab.storage import canonical
from tools import screen_evidence as evidence
from tools import screen_read as reader
from tools import screen_summary as report
from tools.screen_results import RESULTS
from tools.write_reference import require
from tools.write_runtime import batch


@dataclass(frozen=True)
class Reserve:
    """Outcomes in the fixed order of the inexpensive, weighted support flag."""
    labels: tuple[int, ...]
    seats: int
    primary: int

    def __post_init__(self):
        require(all(type(x) is int and x in (0, 1) for x in self.labels)
                and type(self.seats) is int and 0 <= self.seats <= len(self.labels)
                and type(self.primary) is int and 0 <= self.primary <= min(sum(self.labels), self.seats)
                and sum(self.labels)-self.primary <= len(self.labels)-self.seats,
                "inconsistent extension block")


def continued(rows):
    """One additional cheap seat per nonempty queue in increasing block order."""
    for j in range(max((len(x.labels)-x.seats for x in rows), default=0)):
        for row in rows:
            i = row.seats+j
            if i < len(row.labels):
                yield row.labels[i]


def uniform_extension(initial, targets, available, extra):
    """Condition on the initial block samples, then average over those samples."""
    require(all(type(v) is int for v in (targets, available, extra))
            and 0 <= extra <= available and targets >= 0 and 0 <= initial <= targets
            and targets-initial <= available, "invalid extension")
    if not available:
        return Fraction(initial)
    return initial + (targets-initial)*Fraction(extra, available)


def needed(initial, targets, available, primary):
    """First integer number of extra uniform seats needed to match primary hits in mean."""
    if not targets:
        return None
    if initial >= primary:
        return 0
    require(primary <= targets and 0 < targets-initial <= available, "unreachable hit count")
    return ceil((primary-initial)*available/(targets-initial))


def sensitivity(rows, clocks):
    n = sum(len(u.labels) for u in rows)
    k = sum(u.seats for u in rows)
    t = sum(sum(u.labels) for u in rows)
    a = sum(u.primary for u in rows)
    b = sum((expect(u.seats, sum(u.labels), len(u.labels)) for u in rows), Fraction())
    flag = sum(sum(u.labels[:u.seats]) for u in rows)
    remaining = n-k
    threshold = needed(b, t, remaining, a)
    summary = dict(eligible=n, targets=t, slots=k, primary=a, exact_uniform=str(b),
                   flag=flag, unused=remaining, uniform_extra_to_match=threshold, scenarios={})
    if not k:
        return summary
    timing = {key: Fraction(str(clocks[key])) for key in ("uniform_seconds", "menus", "weighted",
                                                          "flagged", "all_queues")}
    require(all(x >= 0 for x in timing.values()) and timing["uniform_seconds"] > 0
            and timing["all_queues"] >= max(timing["weighted"], timing["flagged"]), "ranking clocks")
    common = timing["uniform_seconds"]/k
    summary["common_ms"] = float(1000*common)
    for key in ("weighted", "all_queues"):
        saved = timing["menus"]+timing[key]
        extra = min(remaining, saved//common)
        alternative = uniform_extension(b, t, remaining, extra)
        summary["scenarios"][key] = dict(extra_seconds=float(saved), extra_slots=extra,
            slots=k+extra, expected_hits=float(alternative), exact=str(alternative),
            surplus_hits=float(a-alternative),
            break_even_ms=float(1000*saved/threshold) if threshold else None)
    difference = timing["weighted"]-timing["flagged"]
    extra = min(remaining, max(0, difference//common))
    sequence = list(continued(rows))
    require(len(sequence) == remaining and flag+sum(sequence) == t, "changed cheap order")
    extended = flag+sum(sequence[:extra])
    summary["scenarios"]["weighted_flag"] = dict(
        net_seconds=float(difference), extra_slots=extra, slots=k+extra,
        hits=extended, surplus_hits=a-extended)
    return summary


def derive(blocks, clocks):
    billed = clocks["paid"]
    params = dict(uniform_seconds=billed["random"]["seconds"], menus=clocks["menu_extraction"],
                  weighted=clocks["weighted_count_and_order"], flagged=clocks["support_and_order"],
                  all_queues=clocks["queue_inclusive"])
    rows = []
    for number, b in enumerate(blocks):
        q = b.queue
        order = q.orders["weighted_flag"]
        require(q.number == number and sorted(order) == list(q.pool), "alternate block allocation")
        ranked = q.selected("weighted")
        require(tuple(q.selected("weighted_flag")) == order[:len(ranked)], "different cheap slots")
        rows.append(Reserve(tuple(int(i in b.positive) for i in order), len(ranked),
                            len(b.positive.intersection(ranked))))
    result = sensitivity(rows, params)
    require(all(billed[name]["n"] == result["slots"] for name in ("weighted", "random", "weighted_flag")),
            "unequal measured continuation counts")
    return result


def verify(guard):
    panels = reader.load(guard)
    data = evidence.packet(ROOT / RESULTS)["body"]
    costs = report.costs(panels)
    require(panels.identification == data["inputs"] and costs == data["costs"], "changed clocks")
    result = derive(panels.main, costs)
    point = data["primary"]
    require(result["eligible"] == point["eligible"] and result["targets"] == point["targets"]
            and result["primary"] == point["hits"] and result["slots"] == point["audits"]
            and result["exact_uniform"] == point["controls"]["uniform"]["expected_or_observed"]
            and result["flag"] == point["controls"]["weighted_flag"]["hits"], "main allocation changed")
    return result


if __name__ == "__main__":
    with batch() as guard:
        print(canonical(verify(guard)))
