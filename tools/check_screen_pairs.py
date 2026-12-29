"""Compare two post-split reversals at the same prospective admission decisions."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
from math import isfinite
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.screen_stats import expect
from lab.storage import canonical
from tools import screen_evidence as evidence
from tools import screen_pairs as paired
from tools import screen_read as reader
from tools.screen_capture import valid_hash
from tools.screen_seal import published
from tools.write_reference import require
from tools.write_runtime import batch


def common_column(denominator, margins):
    """All paired differences must admit the same MM in [0, 1]."""
    lower, upper = 0, denominator
    for x in margins:
        require(type(x) is int, "integer margin")
        # If x = MM - other, then x <= MM <= x + denominator.
        lower, upper = max(lower, x), min(upper, x+denominator)
    require(lower <= upper, "incompatible differences for one factual column")
    return lower, upper


def comparison(a, b, changes):
    """Keep crossings, opposite signs and changed experiences distinct."""
    q = a.queue
    require(b.queue is q and a.first == b.first and a.first is not None, "decision or first split changed")
    pool, selected = set(q.pool), set(q.selected("weighted"))
    require(selected <= pool and len(selected) == len(pool)//10, "inequivalent budget")
    new, lost = b.positive-a.positive, a.positive-b.positive
    revised = {i for i, *_ in changes}
    different = {i for i in reader.SLOTS if a.delta[i] != b.delta[i]}
    require(different <= revised and (new | lost) <= different, "unexplained reversal change")
    counts = Counter(positions=72, first_splits=sum(h is not None for h in a.first),
                     changed_paths=len(revised), changed_real_paths=sum(row[4] > 0 for row in changes),
                     changed_model_paths=sum(row[5] > 0 for row in changes),
                     real_steps=sum(row[4] for row in changes), model_steps=sum(row[5] for row in changes),
                     different=len(different), eligible=len(pool), changed_in_pool=len(pool & revised),
                     different_in_pool=len(pool & different), same_targets=len(a.positive & b.positive),
                     losses=len(lost), gains=len(new), lost_hits=len(lost & selected), new_hits=len(new & selected),
                     reversed_sign=sum(a.delta[i]*b.delta[i] < 0 for i in pool),
                     blocks=1, audits=len(selected))
    cases = []
    for i in pool & different:
        den = reader.denominator(i)
        size = Fraction(abs(a.delta[i]-b.delta[i]), den)
        cases.append((size, q.number, i, a.delta[i], b.delta[i], i in selected))
    uniform = {}
    for tag, part in (("reverse", a), ("greedy_only", b)):
        counts[tag+"_targets"] = len(part.positive)
        counts[tag+"_hits"] = len(part.positive & selected)
        uniform[tag] = expect(len(selected), len(part.positive), len(pool))
    return counts, uniform, cases


def variant(number, entry, truth, changed):
    q = reader.decode_queue(number, entry, "reverse")
    rows = truth["secondary"]
    paired.check_changes(changed, truth, 0, 72)
    first = [None]*72
    prior = -1
    for i, native, inverse, fresh in rows["first"]:
        require(type(i) is int and prior < i < 72 and any((native, inverse, fresh))
                and reader.check_lag(inverse, 128) and reader.check_lag(native, 512)
                and reader.check_lag(fresh, 128), "split information")
        first[i] = inverse
        prior = i
    a = reader.attach(q, reader.margins(rows["reverse"]), first=tuple(first))
    other = list(a.delta)
    for i, alternative, *_ in changed:
        other[i] = alternative
    b = reader.attach(q, tuple(other), first=tuple(first))
    native = reader.margins(truth["difference"])
    independent, placebo, fresh = (reader.margins(rows[k]) for k in ("independent", "placebo", "fresh"))
    for i in reader.SLOTS:
        require(independent[i] == placebo[i]+fresh[i], "independent pair factorization")
        common_column(reader.denominator(i), (q.gap[i], native[i], a.delta[i], b.delta[i],
                                               independent[i], placebo[i]))
    return a, b


def report(counts, expected, cases):
    total, k = counts["eligible"], counts["audits"]
    require(counts["reverse_targets"] == counts["same_targets"]+counts["losses"]
            and counts["greedy_only_targets"] == counts["same_targets"]+counts["gains"]
            and counts["greedy_only_hits"]-counts["reverse_hits"] == counts["new_hits"]-counts["lost_hits"]
            and counts["changed_paths"] <= counts["first_splits"]
            and k <= total and counts["different_in_pool"] == len(cases), "reversal totals")
    result = dict(counts=dict(counts), largest_in_pool=None)
    for tag in ("reverse", "greedy_only"):
        targets, hits, ref = counts[tag+"_targets"], counts[tag+"_hits"], expected[tag]
        require(0 <= hits <= min(k, targets) and 0 <= ref <= min(k, targets), "impossible trial coverage")
        result[tag] = dict(targets=targets, hits=hits, missed=targets-hits,
                           coverage=hits/targets if targets else None,
                           exact_uniform=str(ref), uniform=float(ref),
                           additional_per100=float(100*(hits-ref)/k) if k else None)
    if cases:
        size, n, i, old, new, audited = min(cases, key=lambda v: (-v[0], v[1], v[2]))
        den = reader.denominator(i)
        result["largest_in_pool"] = dict(block=n, slot=i, reverse_pp=100*old/den,
                                         greedy_only_pp=100*new/den, difference_pp=float(100*size),
                                         selected=audited)
    return result


def verify(guard):
    _, sample, signature, plan, jobs = paired.configuration()
    entries, seal = published(sample, signature)
    truth = evidence.packet(ROOT/evidence.OUTCOMES)
    proof = evidence.packet(ROOT/paired.RESULT)
    body, census = proof["body"], truth["body"]
    require(census["registration"] == signature and census["seal"] == seal
            and len(census["blocks"]) == len(entries) == 512, "factual and online evidence mismatch")
    require(set(body) == {"schema", "registration", "blocks", "inputs", "costs"} and
            body["registration"] == plan and body["schema"] == "audit-pair-reconstruction-results/1"
            and body["inputs"] == dict(base=signature, seal=seal, outcomes=truth["sha256"])
            and set(body["blocks"]) == set(map(str, sample["secondary_blocks"])), "reversal study identity")
    meter = body["costs"]
    require(meter["batches"] == len(jobs) == 256 and 0 < meter["bytes"] <= paired.MAX_RAW
            and 0 < meter["peak_mib"] < 850 and 0 < meter["longest"] < 150
            and meter["longest"] <= meter["seconds"] <= meter["batches"]*meter["longest"]
            and meter["start"] <= meter["end"], "supplemental cost")
    counts, expected, cases = Counter(), Counter(), []
    proofs = set()
    maximum = 0.
    for number in sample["secondary_blocks"]:
        guard()
        row = body["blocks"][str(number)]
        require(set(row) == {"proofs", "changed", "worst"} and len(row["proofs"]) == 4
                and all(valid_hash(k) for k in row["proofs"]) and isfinite(row["worst"])
                and 0 <= row["worst"] <= 1e-12, "reversal evidence")
        proofs.update(row["proofs"])
        maximum = max(maximum, row["worst"])
        a, b = variant(number, entries[number], census["blocks"][number], row["changed"])
        totals, ref, sample_cases = comparison(a, b, row["changed"])
        counts.update(totals)
        expected.update(ref)
        cases.extend(sample_cases)
    require(len(proofs) == len(jobs), "duplicate reversal receipt")
    return dict(sha256=proof["sha256"], worst=maximum, costs=meter, **report(counts, expected, cases))


if __name__ == "__main__":
    with batch() as guard:
        print(canonical(verify(guard)))
