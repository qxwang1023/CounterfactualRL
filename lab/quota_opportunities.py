"""How often can exact ordering matter at the realized 5% cell quotas?"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from statistics import median

from lab import quota_lottery as tickets, quota_prices as cost
from lab.quota_stats import paired, require

CLASSES = ("unfunded", "full", "no_target", "all_targets", "one_score", "mixed_scores")
PAIRS = {"history": ("history_flag", "history_p"), "quota": ("quota_flag", "quota_p")}
COMPARISONS = (*PAIRS.values(), ("quota_flag", "quota_lazy"))
GROUPS = ("all", "no_partial_cell", "partial_cell")
COUNTS = ("cells", "candidates", "seats", "targets", "ceiling", "precise",
          "flag_hits", "p_hits", "swaps", "gained", "lost", "wins", "losses", "ties",
          "expected_flag", "expected_p")
EXPECTED = ("expected_flag", "expected_p")


def part(order, k, p, targets):
    """One flagged cell, in ascending common ticket order. Only observed masks enter m."""
    m, members = len(order), frozenset(order)
    require(0 <= k <= m <= 8 and len(members) == m and m and all(0 < p[i] < 1 for i in order),
            "flagged cell")
    goals = targets & members
    t = len(goals)
    ranked = sorted(order, key=lambda i: -p[i])
    varied = p[ranked[0]] != p[ranked[-1]]
    if not k:
        tag = "unfunded"
    elif k == m:
        tag = "full"
    elif not t:
        tag = "no_target"
    elif t == m:
        tag = "all_targets"
    else:
        tag = "mixed_scores" if varied else "one_score"
    loose = 0 < k < m
    control = tickets.Selection(0, (tickets.Tie(members, k),)) if loose else tickets.Selection(t if k else 0)
    treatment = tickets.cutoff(ranked, k, p, goals)
    law = tickets.shared_difference(treatment, control, goals) if tag == "mixed_scores" else {0: F(1)}
    before, after = set(order[:k]), set(ranked[:k])
    a, b = before & goals, after & goals
    require(len(b)-len(a) in law and (tag == "mixed_scores" or len(a) == len(b)), "cell law")
    comparisons = Counter()
    if loose:
        for i in goals:
            for j in members-goals:
                comparisons[(p[i] > p[j])-(p[i] < p[j])] += 1
        require(sum(comparisons.values()) == t*(m-t), "pair count")
    row = dict(cells=1, candidates=m, seats=k, targets=t, ceiling=min(k, t), precise=m if loose else 0,
               flag_hits=len(a), p_hits=len(b), swaps=len(after-before), gained=len(b-a), lost=len(a-b),
               wins=comparisons[1], losses=comparisons[-1], ties=comparisons[0],
               expected_flag=F(t*k, m), expected_p=treatment.expected(goals))
    require(sum(v*chance for v, chance in law.items()) == row["expected_p"]-row["expected_flag"],
            "cell expectation")
    return tag, row, law


def packed(counts):
    pairs = sum(counts[k] for k in ("wins", "losses", "ties"))
    out = {k: str(counts[k]) if k in EXPECTED else counts[k] for k in COUNTS}
    out.update(pairs=pairs, concordance=str(F(2*counts["wins"]+counts["ties"], 2*pairs)) if pairs else None,
               net=counts["p_hits"]-counts["flag_hits"],
               expected_net=str(counts["expected_p"]-counts["expected_flag"]))
    require(out["net"] == counts["gained"]-counts["lost"], "group summary")
    return out


def explain(blocks, stem, guard):
    cheap, exact = PAIRS[stem]
    table = {key: Counter() for key in CLASSES}
    work, laws = {}, []
    for block in blocks:
        guard()
        a, b = block.selected(cheap), block.selected(exact)
        offered = Counter(block.codes[i] for i in a)
        require(offered == Counter(block.codes[i] for i in b), "changed quota")
        count, cells = 0, []
        grouped = tickets.groups([i for i in block.blind if i in block.pool], block.codes)
        for code, members in grouped.items():
            k = offered[code]
            observed = [i for i in a if block.codes[i] == code]
            chosen = [i for i in b if block.codes[i] == code]
            require(members[:k] == observed and chosen == sorted(
                members, key=lambda i: -block.probability[i])[:k], "wrong in-cell selection")
            if code % 2:
                tag, row, law = part(members, k, block.probability, block.targets)
                table[tag].update(row)
                cells.append(law)
                count += row["precise"]
        require(count == cost.selected_work(block, exact), "partial-cell count versus deployed exact work")
        work[block.number] = count
        laws.append(tickets.combine(cells))
    combined = Counter()
    for entry in table.values():
        combined.update(entry)
    total = packed(combined)
    pair = paired(blocks, 5, exact, cheap)
    require(total["flag_hits"] == sum(len(b.found(cheap)) for b in blocks)
            and total["p_hits"] == sum(len(b.found(exact)) for b in blocks)
            and total["targets"] == sum(len(b.targets) for b in blocks)
            and total["candidates"] == sum(sum(map(bool, b.probability)) for b in blocks)
            and total["swaps"] == pair["swapped_each_way"]
            and all(total[k] == pair[k] for k in ("net", "gained", "lost"))
            and total["precise"] == sum(work.values()), "opportunity totals")
    summary = tickets.mass_summary(tickets.combine(laws, guard), total["net"])
    require(summary["mean"] == total["expected_net"], "pooled ticket expectation")
    summary.update(variable_blocks=sum(len(law) > 1 for law in laws),
                   blocks_with_both_signs=sum(min(law) < 0 < max(law) for law in laws))
    seats = sum(b.seats() for b in blocks)
    return dict(blocks=len(blocks), seats=seats, unflagged_seats=seats-total["seats"],
                partial_blocks=sum(c > 0 for c in work.values()), total=total,
                groups={name: packed(entry) for name, entry in table.items()}, shared=summary), work


WALL = ("wall_ns", "paid_ns", "cached_ns", "total_ns")


def clocks(block, record, method):
    key = "quota_p" if method == "quota_lazy" else method
    x = cost.screen(record, method)
    metrics = dict(zip((*cost.EXECUTION, *cost.WORK), x, strict=True))
    common, paid = cost.common(record), cost.actual_r(record, key)
    return dict(**metrics, common_ns=common, paid_ns=paid, cached_ns=x[0]+paid, total_ns=common+x[0]+paid,
                hits=len(block.found(key)))


def duration(delta):
    return dict(total=sum(delta), median=median(delta) if delta else None,
                negative=sum(i < 0 for i in delta), zero=delta.count(0), positive=sum(i > 0 for i in delta))


def billed(pair, subset, work, guard):
    cheap, exact = pair
    differences = {key: [] for key in WALL}
    fields = (*cost.EXECUTION, *cost.WORK, "common_ns", "paid_ns", "cached_ns", "total_ns", "hits")
    amounts = {method: Counter(dict.fromkeys(fields, 0)) for method in pair}
    for block, record in subset:
        guard()
        a, b = (clocks(block, record, key) for key in pair)
        require(a["precise"] == 0 and b["precise"] == work[block.number]
                and (b["second_passes"] == (b["precise"] if exact == "quota_lazy" else 0)),
                "observed exact work differs from partial cells")
        amounts[cheap].update(a)
        amounts[exact].update(b)
        for key in differences:
            differences[key].append(b[key]-a[key])
    ratios = {}
    for key in ("cached_ns", "total_ns"):
        ratios[key] = {name: str(F(1_000_000_000*v["hits"], v[key])) if v[key] else None
                       for name, v in amounts.items()}
    return dict(blocks=len(subset), seats=sum(b.seats() for b, _ in subset),
                methods={name: dict(v) for name, v in amounts.items()},
                extra_ns={k: duration(seq) for k, seq in differences.items()}, hits_per_second=ratios)


def implementation(timed, records, counts, guard):
    """Observational timings, including zero-work blocks and the delayed implementation."""
    panel = list(zip(timed, records, strict=True))
    require(panel and all(b.number == row["number"] and "diagnostic" in row for b, row in panel),
            "timing blocks")
    results = {}
    for pair in COMPARISONS:
        key = pair[0].split("_")[0]
        work = counts[key]
        require(set(work) == {b.number for b, _ in panel}, "diagnostic roster")
        groups = (panel, [x for x in panel if not work[x[0].number]],
                  [x for x in panel if work[x[0].number]])
        results[pair[1]] = {label: billed(pair, subset, work, guard)
                            for label, subset in zip(GROUPS, groups, strict=True)}
    return results
