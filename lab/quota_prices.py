"""024 clock accounting, conditional on the independently chosen cost panel.

All inputs are integer nanoseconds after a single conversion of each raw
clock. Charges for counterfactual extra seats are offline summaries only.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from statistics import median

from lab.quota_stats import PRIMARY, RULES, percentile, rate100, require
from lab.storage import digest

TIMED = ("history_flag", "history_p", "quota_flag", "quota_p", "updated_flag", "smooth_flag",
         "weighted", "quota_lazy")
OFFSETS = (0, 1, 7, 2, 6, 3, 5, 4)
CONTROL_COSTS = ("history_flag", "quota_flag", "updated_flag", "smooth_flag")
FACTORS = (F(1, 2), F(1), F(2))
VISIBLE = ("factual", "project", "replay", "verify", "through_anchor", "mm_updates", "rm_updates",
           "menus", "mm_frozen", "rm_frozen")
SHARED = ("prefix", "classify", "assignment_process", "exact", "sort", "compose", "ranking_process",
          "audit_recreation", "census_recreation", "four_cells", "census_process", "flat")
ALLOCATION = RULES[:5]
BRANCH = ("restore", "continuation", "frozen", "fingerprint")
EXECUTION = ("wall_ns", "process_ns", "replay_ns", "assign_ns", "exact_ns", "finish_ns")
WORK = ("menu_pairs", "precise", "second_passes")
SETUP = ("screen_recreation", "price_recreation")
ROWS = {"visible": VISIBLE, "shared": SHARED, "allocation": ALLOCATION}


def columns():
    return dict(unit="ns", visible=list(VISIBLE), shared=list(SHARED), allocation=list(ALLOCATION),
                branch=list(BRANCH), rules=list(RULES), timed=list(TIMED),
                measured=[*EXECUTION, *WORK], setup=list(SETUP),
                prices="physical slot order, zero outside the candidate pool")


def ns(seconds):
    require(type(seconds) in (int, float) and 0 <= seconds < 150, "invalid elapsed seconds")
    return round(1_000_000_000*seconds)


def clock_row(n, clocks, work=None):
    """Project the raw meters once. No labels or rankings enter this conversion."""
    v, a, p = clocks["visible"], clocks["assign"], clocks["rank"]
    r, c = clocks["audit"], clocks["census"]
    shared = [ns(clocks["prefix"]["sparse"]), a["classify_ns"], ns(a["worker_seconds"]),
              p["exact_ns"], p["sort_ns"], p["compose_ns"], ns(p["worker_seconds"]),
              ns(r["recreate_facts"]), ns(c["recreate_facts"]), ns(c["four_cells"]),
              ns(c["worker_seconds"]), ns(clocks["flat"]["flat"])]
    row = dict(number=n, visible=[ns(v[name]) for name in VISIBLE], shared=shared,
               allocation=[a["allocation_ns"][k] for k in ALLOCATION],
               branch=[[ns(r["by_rule"][tag][field]) for field in BRANCH] for tag in RULES],
               original=[ns(part["original"]) for part in clocks.get("original", [])])
    if work is not None:
        screen, price = clocks["screen"], clocks["price"]
        measures, costs = screen["measured"], price["branch_ns"]
        row["diagnostic"] = dict(order=work["order"], measured=[
            [*(measures[k][f] for f in EXECUTION), *(work["checks"][k][f] for f in WORK)] for k in TIMED],
            setup=[ns(screen["recreate_inputs"]), ns(price["recreate_facts"])],
            prices=[costs.get(str(i), 0) for i in range(72)])
    return row


def integers(values, count):
    return type(values) is list and len(values) == count and all(type(i) is int and i >= 0 for i in values)


def selected_work(block, name):
    """How many exact values can possibly affect the 5% set?"""
    if name == "weighted":
        return len(block.pool)
    if name not in ("history_p", "quota_p", "quota_lazy"):
        return 0
    source = "history_flag" if name == "history_p" else "quota_flag"
    seats = Counter(block.codes[i] for i in block.selected(source))
    eligible = Counter(block.codes[i] for i in block.pool)
    return sum(eligible[k] for k, n in seats.items() if k % 2 and n < eligible[k])


def validate(block, row, period, original):
    wanted = {"number", "visible", "shared", "allocation", "branch", "original"}
    if period is not None:
        wanted.add("diagnostic")
    require(set(row) == wanted and type(row["number"]) is int and row["number"] == block.number
            and all(integers(row[k], len(v)) for k, v in ROWS.items()), "clock row fields")
    visible, shared = row["visible"], row["shared"]
    require(abs(sum(visible[:4])-visible[4]) <= 3 and min(visible[:5]) > 0
            and sum(visible[5:]) <= visible[2]+5, "M clock decomposition")
    require(shared[2] >= shared[1]+sum(row["allocation"]) and shared[6] >= sum(shared[3:6])
            and shared[10]+2 >= sum(shared[8:10]) and min(shared[0], shared[2], shared[6],
            shared[9], shared[10], shared[11]) > 0, "independent process timings")
    require(integers(row["original"], 8 if original else 0) and all(row["original"]),
            "original learner timing coverage")
    require(type(row["branch"]) is list and len(row["branch"]) == len(RULES) and all(
            integers(v, 4) and (v[1] > 0 if block.seats() else sum(v) == 0) for v in row["branch"]),
            "per-rule paid clocks")
    if period is None:
        return
    extra = row["diagnostic"]
    require(set(extra) == {"order", "measured", "setup", "prices"} and integers(extra["setup"], 2)
            and extra["order"] == [TIMED[(period+i) % 8] for i in OFFSETS]
            and len(extra["measured"]) == len(TIMED) and integers(extra["prices"], 72)
            and all((i in block.pool) == bool(v) for i, v in enumerate(extra["prices"])),
            "pricing population or crossover order")
    for method, v in zip(TIMED, extra["measured"], strict=True):
        full = method in ("history_p", "quota_p", "weighted")
        require(integers(v, len(EXECUTION)+len(WORK)) and v[0] > 0 and v[0] == sum(v[2:6])
                and v[7] == selected_work(block, method)
                and v[8] == (v[7] if method == "quota_lazy" else 0)
                and (v[6] == 128*72 if full else 128*v[8] <= v[6] <= 128*(72+v[8])),
                "timed work " + method)


def validate_rows(blocks, records, timed, original):
    require(len(records) == len(blocks) and len(set(timed)) == len(timed)
            and list(timed[:len(original)]) == list(original) and set(timed) <= {b.number for b in blocks},
            "diagnostic panel")
    periods = {n: j % 8 for j, n in enumerate(timed)}
    for b, row in zip(blocks, records, strict=True):
        validate(b, row, periods.get(b.number), b.number in original)


def aggregate(names, vectors):
    totals = tuple(map(sum, zip(*vectors, strict=True)))
    require(len(names) == len(totals), "clock columns")
    return dict(zip(names, totals, strict=True))


def process_totals(records):
    """Include diagnostic CPU and checking work separately from deployment."""
    result = {name: aggregate(names, [r[name] for r in records]) for name, names in ROWS.items()}
    result["branch"] = {rule: aggregate(BRANCH, [r["branch"][j] for r in records])
                        for j, rule in enumerate(RULES)}
    result["original"] = sum(sum(r["original"]) for r in records)
    sample = [r["diagnostic"] for r in records if "diagnostic" in r]
    if sample:
        result["setup"] = aggregate(SETUP, [r["setup"] for r in sample])
        result["pricing"] = dict(positions=sum(sum(map(bool, r["prices"])) for r in sample),
                                 total=sum(sum(r["prices"]) for r in sample))
    return result


def description(values):
    """Paired block timings in nanoseconds. Use exact integer order statistics."""
    require(values and all(type(x) is int for x in values), "empty or noninteger clock summary")
    h = Counter(values)
    return dict(total=sum(values), median=median(values),
                p10=float(percentile(h, F(1, 10))), p90=float(percentile(h, F(9, 10))),
                below_zero=sum(x < 0 for x in values), above_zero=sum(x > 0 for x in values),
                equal=h.get(0, 0))


def screen(row, method):
    return row["diagnostic"]["measured"][TIMED.index(method)]


def common(row):
    return row["visible"][0]+row["visible"][1]


def actual_r(row, method):
    key = PRIMARY if method == "quota_lazy" else method
    return sum(row["branch"][RULES.index(key)][:3])


def live_cost(blocks, records):
    seats = sum(b.seats() for b in blocks)
    shared = sum(common(r) for r in records)
    results, differences = {}, {}
    for idx, method in enumerate(TIMED):
        key = PRIMARY if method == "quota_lazy" else method
        selected = sum(len(b.found(key)) for b in blocks)
        table = [row["diagnostic"]["measured"][idx] for row in records]
        actual = [actual_r(row, method) for row in records]
        hits = [len(b.found(key)) for b in blocks]
        decision = [v[0] for v in table]
        total = sum(decision)+sum(actual)+shared
        results[method] = dict(hits=selected, wall=sum(decision), paid=sum(actual), end_to_end=total,
                               per_100=rate100(selected, seats), seconds_per_hit=(
                                   round(total/(selected*1e9), 9) if selected else None),
                               work=aggregate([*EXECUTION, *WORK], table))
        require(selected == sum(hits) and results[method]["work"]["wall_ns"] == sum(decision),
                "matched live accounting")
        if method == PRIMARY:
            continue
        delta = [screen(r, PRIMARY)[0]-t for r, t in zip(records, decision, strict=True)]
        paired = [change+actual_r(r, PRIMARY)-a for r, a, change in zip(records, actual, delta, strict=True)]
        differences[method] = dict(screen=description(delta), end_to_end=description(paired))
    return dict(blocks=len(records), seats=seats, common=shared, results=results,
                primary_minus_comparator=differences)


def purchase(order, goals, prices, budget, fixed, k, multiplier=F(1), extension=0):
    """Pay for a consecutive prefix. Never skip an expensive intervening seat.

    Currency uses integer multiples of 1/multiplier.denominator nanoseconds.
    An optional one-off fee is charged only when extending beyond K.
    """
    require(type(multiplier) is F and multiplier > 0 and 0 <= k <= len(order)
            and all(type(x) is int and x >= 0 for x in (budget, fixed, extension))
            and fixed <= budget, "invalid paired budget")
    scale = multiplier.numerator
    left = budget-fixed
    spent = fixed
    seats = hits = 0
    fraction = extra_hit = F(0)
    for j, i in enumerate(order):
        require(type(prices[i]) is int and prices[i] > 0, "unpriced candidate")
        extra = extension if j == k else 0
        fee = scale*prices[i]
        if left < extra + fee:
            fraction = F(max(0, left-extra), fee)
            extra_hit = fraction*int(i in goals)
            break
        left -= extra+fee
        spent += extra+fee
        seats += 1
        hits += i in goals
    require(seats >= k and spent+left == budget and 0 <= fraction < 1, "paired spending")
    return dict(seats=seats, hits=hits, extra=seats-k, spent=spent, remainder=left,
                fractional_seats=F(seats)+fraction, fractional_hits=F(hits)+extra_hit)


def paired_budget(block, row, other, multiplier, stress=False):
    """Construct the common ceiling within this block, in exact scaled units."""
    require(other in CONTROL_COSTS and multiplier in FACTORS and type(multiplier) is F, "pricing pair")
    costs = row["diagnostic"]["prices"]
    names = (PRIMARY, other)
    fixed = {key: multiplier.denominator*(common(row)+screen(row, key)[0]) for key in names}
    budgets = {key: fixed[key]+multiplier.numerator*sum(costs[j] for j in block.selected(key))
               for key in names}
    cap = max(budgets.values())
    extension = multiplier.denominator*sum(screen(row, "weighted")[4:6]) if stress else 0
    records = {key: purchase(block.orders[key], block.targets, costs, cap, fixed[key],
                             block.seats(), multiplier, extension if key == PRIMARY else 0) for key in names}
    require(all(v["spent"] <= cap for v in records.values()), "cross-block transfer")
    return cap, records


def paired_totals(blocks, records, other, multiplier, stress=False):
    names = (PRIMARY, other)
    caps, summaries, details = [], {name: Counter() for name in names}, []
    extra_blocks = Counter()
    for block, row in zip(blocks, records, strict=True):
        cap, positions = paired_budget(block, row, other, multiplier, stress)
        caps.append(cap)
        checked = []
        for method in names:
            purchase_row = positions[method]
            summaries[method].update(purchase_row)
            extra_blocks[method] += purchase_row["extra"] > 0
            checked.append([purchase_row[key] for key in ("seats", "hits", "spent", "remainder")] +
                           [str(purchase_row[k]) for k in ("fractional_seats", "fractional_hits")])
        details.append([block.number, cap, *checked])
    scale = multiplier.denominator
    sides = {}
    for name, totals in summaries.items():
        require(totals["spent"]+totals["remainder"] == sum(caps), "aggregate spending")
        sides[name] = dict(seats=totals["seats"], hits=totals["hits"], extra_seats=totals["extra"],
                           more_blocks=extra_blocks[name], spent_ns=str(F(totals["spent"], scale)),
                           leftover_ns=str(F(totals["remainder"], scale)),
                           fractional_seats=round(float(totals["fractional_seats"]), 9),
                           fractional_hits=round(float(totals["fractional_hits"]), 9))
    return dict(cap_ns=str(F(sum(caps), scale)), rules=sides,
                net=sides[PRIMARY]["hits"]-sides[other]["hits"],
                fractional_net=round(float(summaries[PRIMARY]["fractional_hits"]
                                           -summaries[other]["fractional_hits"]), 9),
                pairs=digest(details))


def report(blocks, records, timed, original, guard=None):
    validate_rows(blocks, records, timed, original)
    require(blocks and timed, "no registered timing panel")
    by_index = {b.number: (b, record) for b, record in zip(blocks, records, strict=True)}
    subset, priced = zip(*(by_index[n] for n in timed), strict=True)
    result = dict(phases=process_totals(records), matched=live_cost(subset, priced))
    regular, stress = {}, {}
    for other in CONTROL_COSTS:
        if guard:
            guard()
        regular[other] = {str(factor): paired_totals(subset, priced, other, factor) for factor in FACTORS}
        stress[other] = paired_totals(subset, priced, other, F(1), True)
    return dict(**result, equal_time=regular, extension_charge=stress)
