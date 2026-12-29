"""Finite-population audit estimates and diagnostics on verified public blocks."""
from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction
from math import fsum

from lab.screen_stats import Block, cutoff, expect, large_effect, matched, per100, summarize
from tools import screen_rank as rank
from tools.screen_dispatch import MAPS
from tools.screen_read import SLOTS, denominator, ratio
from tools.write_reference import require

MAIN = "weighted"
CHEAP = ("history", "possible", "absolute", "weighted_flag", "history_flag")
CONDITIONED = ("same_stratum", "same_support")


def cell(b, percent=10, *, detail=True):
    q, y = b.queue, b.positive
    seats = q.selected(MAIN, percent)
    other = {}
    if detail:
        other = {rule: len(y.intersection(q.selected(rule, percent))) for rule in rank.RULES if rule != MAIN}
        flag = q.scores["possible"]
        strata = {i: i % 9 for i in q.pool}
        units = {i: (i % 9, flag[i]) for i in q.pool}
        other["same_stratum"] = matched(strata, seats, y)
        other["same_support"] = matched(units, seats, y)
        for rule, group in (("within", strata), ("within_possible", units)):
            require([group[i] for i in q.selected(rule, percent)] == [group[i] for i in seats],
                    "conditional allocation changed")
    return Block(len(q.pool), len(y), len(seats), len(y.intersection(seats)), other)


def estimate(blocks, percent):
    observations = [cell(b, percent) for b in blocks]
    summary = summarize(observations, cheap=CHEAP)
    observed = summary["controls"]
    top = observed["best_cheap"]["expected_or_observed"]
    summary["best_cheap_rules"] = [k for k in CHEAP if observed[k]["expected_or_observed"] == top]
    return summary


def tie_report(blocks, percent=10):
    result = {}
    for rule in rank.RULES:
        if rule in ("within", "within_possible"):
            continue
        costs, actual, expected, exposed, opportunities = 0, 0, Fraction(), 0, 0
        lowest = highest = 0
        for b in blocks:
            q, y = b.queue, b.positive
            chosen = q.selected(rule, percent)
            observed = len(y.intersection(chosen))
            item = cutoff(q.orders[rule], q.scores[rule], len(chosen), y)
            draw, hits, total = (item[k] for k in ("drawn", "targets", "tied"))
            lo = item["fixed"] + max(0, draw+hits-total)
            hi = item["fixed"] + min(draw, hits)
            require(lo <= observed <= hi, "unattainable cutoff hits")
            if 0 < draw < total:
                exposed += 1
                opportunities += int(lo < hi)
            expected += item["expected"]
            costs += len(chosen)
            actual += observed
            lowest += lo
            highest += hi
        result[rule] = dict(partial_tie_blocks=exposed, variable_hit_blocks=opportunities,
                            actual=actual, minimum=lowest, maximum=highest,
                            exact=str(expected), expectation=float(expected),
                            yield_per100=per100(float(expected), costs))
    best = max(Fraction(result[k]["exact"]) for k in CHEAP)
    return dict(rules=result, best_cheap_rules=[k for k in CHEAP if Fraction(result[k]["exact"]) == best],
                gain_over_best_in_hits=float(Fraction(result[MAIN]["exact"])-best))


def allocation(blocks):
    """Exact telescoping decomposition at the primary seats. Denominators are global."""
    groups = [Counter() for _ in range(9)]
    cost = 0
    for b in blocks:
        q, y = b.queue, b.positive
        selected = set(q.selected(MAIN))
        flag = q.scores["possible"]
        cost += len(selected)
        for j, out in enumerate(groups):
            pool = {i for i in q.pool if i % 9 == j}
            seats = pool & selected
            hits = pool & y
            slots = sum(flag[i] for i in pool)
            out.update(pool=len(pool), possible=slots, targets=len(hits), selected=len(seats),
                       hits=len(seats & hits), missed=len(hits-seats),
                       split=sum(b.first[i] is not None for i in pool),
                       flag_hits=len(hits.intersection(q.selected("weighted_flag"))))
            out["uniform"] += expect(len(selected), len(hits), len(q.pool))
            out["within"] += expect(len(seats), len(hits), len(pool))
            for f in (0, 1):
                segment = {i for i in pool if flag[i] == f}
                out["support"] += expect(len(seats & segment), len(hits & segment), len(segment))
    rows = []
    for j, out in enumerate(groups):
        u, w, p = (out.pop(k) for k in ("uniform", "within", "support"))
        a = out["hits"]
        terms = dict(scene=w-u, support=p-w, ranking=a-p, total=a-u)
        require(terms["scene"] + terms["support"] + terms["ranking"] == terms["total"],
                "decomposition")
        rows.append(dict(map=MAPS[j//3], step=rank.CLOCKS[j % 3], **out,
                         uniform_hits=float(u), same_stratum_hits=float(w), same_support_hits=float(p),
                         terms_per100={k: per100(float(v), cost) for k, v in terms.items()},
                         terms_exact={k: str(v) for k, v in terms.items()}))
    return rows


def concentration(blocks):
    rows = [cell(b, detail=False) for b in blocks]
    audits = sum(x.slots for x in rows)
    total = sum((x.hits - x.uniform for x in rows), Fraction())
    seed_targets = Counter((b.queue.number, i//9) for b in blocks for i in b.positive)
    seed_hits = Counter((b.queue.number, i//9) for b in blocks for i in
                        b.positive.intersection(b.queue.selected(MAIN)))
    n = sum(seed_targets.values())
    leave = [float(100*(total-x.hits+x.uniform)/(audits-x.slots)) for x in rows if x.slots < audits]
    def distribution(counts, size):
        histogram = Counter(counts)
        histogram[0] += size-sum(histogram.values())
        return {str(k): v for k, v in sorted(histogram.items())}
    return dict(target_seeds=len(seed_targets), hit_seeds=len(seed_hits),
                target_blocks=sum(x.targets > 0 for x in rows), hit_blocks=sum(x.hits > 0 for x in rows),
                by_seed=distribution(seed_targets.values(), len(blocks)*rank.BLOCK),
                by_block=distribution([x.targets for x in rows], len(blocks)),
                maximum_targets_per_block=max(x.targets for x in rows),
                largest_five_blocks_percent=per100(sum(sorted((x.targets for x in rows), reverse=True)[:5]), n),
                leave_one_block_out_per100=[min(leave), max(leave)] if leave else None)


def zones(blocks):
    """Use literal integer zero, and separately the registered numerical tolerance."""
    result = {k: Counter() for k in ("zero_gap", "tiny_gap", "nonzero_gap", "no_split_possible",
                                      "possible", "actual_split", "did_not_split")}
    totals = Counter()
    calibration = []
    for b in blocks:
        q = b.queue
        seats = set(q.selected(MAIN))
        totals.update(positions=len(q.gap), large_any=sum(large_effect(v, denominator(i))
                                                        for i, v in enumerate(b.delta)),
                      sentinels=len(q.sentinel), targets=len(b.positive))
        for i in b.positive:
            totals.update(positive=int(b.delta[i] > 0), negative=int(b.delta[i] < 0))
        for i in q.pool:
            p = ratio(q.scores["split"][i])
            calibration.append(float(p))
            zero = q.gap[i] == 0
            tiny = 10**12*abs(q.gap[i]) <= denominator(i)
            separated = b.first[i] is not None
            y, a = i in b.positive, i in seats
            names = ["zero_gap" if zero else "nonzero_gap",
                     "possible" if p else "no_split_possible", "actual_split" if separated else "did_not_split"]
            if tiny:
                names.append("tiny_gap")
            for name in names:
                result[name].update(pool=1, selected=int(a), targets=int(y), hits=int(y and a),
                                    omitted=int(y and not a), splits=int(separated))
    require(result["no_split_possible"]["splits"] == result["did_not_split"]["targets"] == 0,
            "zero-split certificate")
    keys = ("pool", "selected", "targets", "hits", "omitted", "splits")
    return dict(counts={k: totals[k] for k in ("positions", "large_any", "targets", "positive",
                                                "negative", "sentinels")},
                slices={k: {h: v[h] for h in keys} for k, v in result.items()},
                compatible_expected_splits=fsum(calibration))


def path_groups(blocks):
    slices = {k: Counter() for k in ("never", "1", "2-16", "17-64", "65-128")}
    for b in blocks:
        q, y = b.queue, b.positive
        seats = set(q.selected(MAIN))
        for i in q.pool:
            t = b.first[i]
            key = ("never" if not t else "1" if t == 1 else
                   "2-16" if t <= 16 else "17-64" if t <= 64 else "65-128")
            stats = slices[key]
            stats.update(eligible=1, selected=int(i in seats), targets=int(i in y), hits=int(i in y & seats))
            if t:
                _, apart, reunion, real, sim, source = b.paths[i]
                stats.update(state_steps=apart, rejoined=int(reunion is not None), real_changes=real,
                             simulated_changes=sim, source_changes=source)
    return {k: {name: group[name] for name in ("eligible", "selected", "targets", "hits",
                "state_steps", "rejoined", "real_changes", "simulated_changes", "source_changes")}
            for k, group in slices.items()}


def example_indices(blocks):
    """Ties within a criterion go to the first ascending (block, slot)."""
    picks, strength = {}, {}
    tied = defaultdict(dict)
    for b in blocks:
        q, y = b.queue, b.positive
        seats = set(q.selected(MAIN))
        for i in q.pool:
            score = ratio(q.scores[MAIN][i])
            position = [q.number, i]
            hit = i in y
            if score:
                tied[score].setdefault(hit, position)
            if hit:
                key = "hit" if i in seats else "omission"
                merit = Fraction(abs(b.delta[i]), denominator(i))
            elif i in seats:
                key, merit = "false_positive", score
            else:
                continue
            if key not in picks or merit > strength[key]:
                picks[key] = position
                strength[key] = merit
    pairs = [pair for pair in tied.values() if len(pair) == 2]
    if pairs:
        pair = min(pairs, key=lambda x: (x[True], x[False]))
        picks.update(tied_target=pair[True], tied_other=pair[False])
    return picks


def coupling(blocks):
    """Cross-evaluate alternative futures on the same eligible identities."""
    base = blocks["128"]
    results = {}
    for tag in ("reverse", "independent", "placebo"):
        compared = blocks[tag]
        result = Counter()
        for a, b in zip(base, compared, strict=True):
            q = a.queue
            require(q.number == b.queue.number and q.pool == b.queue.pool, "different M in pair comparison")
            seats = set(q.selected(MAIN))
            zeros = {i for i in q.pool if not q.scores["possible"][i]}
            both = a.positive & b.positive
            result.update(pool=len(q.pool), targets=len(b.positive), shared=len(both),
                          lost=len(a.positive-both), new=len(b.positive-both),
                          native_zero_targets=len(zeros & b.positive),
                          native_queue_hits=len(seats & b.positive),
                          reranked_hits=len(set(b.queue.selected(MAIN)) & b.positive))
        results[tag] = dict(result)
    return results


def costs(panels):
    """Separate observed wall costs and component clocks. Nested times must not be summed twice."""
    timings = panels.phases["phases"]
    visible = timings["visible"]["components"]
    ranker = timings["order"]["components"]["128"]
    paid = timings["audit"]["components"]
    learner = visible["mm_updates"] + visible["mm_frozen"]
    alternative = visible["rm_updates"] + visible["rm_frozen"]
    branches = {}
    for key, entries in panels.counts["bills"].items():
        n = entries["branches"]
        value = fsum(paid["by_rule"][key].values())
        branches[key] = dict(n=n, seconds=value, milliseconds_each=1000*value/n if n else None)
    weighted = (ranker["probability_ns"] + ranker["weighted_order_ns"])*1e-9
    flagged = (ranker["support_ns"] + ranker["flagged_order_ns"])*1e-9
    return dict(factual=visible["factual"], projection=visible["project"], mm=learner, rm=alternative,
                menu_extraction=visible["menus"], replay_inclusive=visible["replay"],
                worker_inclusive=ranker["worker_seconds"], queue_inclusive=ranker["elapsed"],
                weighted_count_and_order=weighted, support_and_order=flagged, paid=branches,
                audit_fact_rebuild=paid["recreate_facts"],
                census_inclusive=timings["census"]["measured_seconds"],
                cold_original=timings["original"]["measured_seconds"],
                cold_flat=timings["replica"]["measured_seconds"],
                study_batch_seconds=panels.phases["measured_seconds"])
