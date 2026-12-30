"""Two isolated stdin workers for the prospective low-budget audit.

Assign seats from flags first. In a different invocation, refine the registered
cells without moving their seats. Only the caller knows the permutation, block
identity and training sample. The worker cannot open files after initialization.
"""
from __future__ import annotations

from fractions import Fraction as F
import json
from pathlib import Path
import sys
from time import perf_counter_ns

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import screen_rank as old

# The development checker derives these constants without any prospective inputs.
BASE = tuple(map(F, ("211/1164", "1/108", "1/22", "4/941", "109/895", "133/895",
                     "1/881", "1/819", "1/803")))
UPDATED = tuple(map(F, ("10/217", "0", "0", "3/4642", "36/1537", "33/1148", "0", "0", "0")))
SLOPE = F(124389897327222066540, 195759495522728009549)
RATES = (2, 5, 10)
SCENES = 9
CELLS = SCENES*2
SIZE = old.POSITIONS
HORIZON = 128
CHEAP = ("history_flag", "quota_flag", "updated_flag", "smooth_flag", "weighted_flag")
REFINED = {"history_p": "history_flag", "quota_p": "quota_flag",
           "updated_p": "updated_flag", "smooth_p": "smooth_flag"}
RULES = (*CHEAP, *REFINED, "history_scene_p", "weighted", "within", "random")
PRIMARY = "quota_p"
CONTROL = "history_flag"
FLAG_WEIGHT = {"history_flag": old.HISTORY, "updated_flag": UPDATED,
               "smooth_flag": BASE, "weighted_flag": old.WEIGHTS}


def require(ok, why):
    if not ok:
        raise ValueError("quota: " + why)


def validate_rows(rows):
    require(type(rows) is list and len(rows) == SIZE, "complete anonymous block required")
    counts = [0]*SCENES
    for row in rows:
        old.validate_row(row, HORIZON)
        counts[old.stratum(row)] += 1
    require(counts == [old.BLOCK]*SCENES, "incomplete scenes")


def permutation(values, length):
    return old.integers(values, length) and sorted(values) == list(range(length))


def budgets(n):
    return {str(percent): n*percent//100 for percent in RATES}


def histogram(order, labels, n=CELLS):
    out = [0]*n
    for i in order:
        out[labels[i]] += 1
    return out


def classify(rows):
    """Encode a scene and flag in one integer. A negative code is ineligible."""
    codes = []
    for row in rows:
        if 100*abs(row["gap"]) >= old.DENOMINATORS[row["map"]]:
            codes.append(-1)
        else:
            codes.append(2*old.stratum(row) + int(old.possible(row["choices"])))
    return codes


def priority(scene, size, seat):
    """Frozen marginal priority. No individual p or ticket appears here."""
    return BASE[scene] * (1 + SLOPE * F(size+1-2*seat, size+1))


def quota_order(codes, scene_order):
    """Offer exactly as many seats as positive flags in each scene.

    In a tied offer use the independent scene ticket, then earlier seats.
    Each seat initially names the next anonymous flagged row of that scene.
    When flags run out fill in the shared anonymous order of unflagged rows.
    """
    buckets = [[] for _ in range(SCENES)]
    fillers = []
    for i, code in enumerate(codes):
        if code >= 0:
            if code % 2:
                buckets[code//2].append(i)
            else:
                fillers.append(i)
    offers = []
    for ticket, s in enumerate(scene_order):
        m = len(buckets[s])
        for j, i in enumerate(buckets[s], 1):
            offers.append((-priority(s, m, j), ticket, j, i))
    return [item[-1] for item in sorted(offers)] + fillers


def flag_order(codes, weights):
    # Zero historical risk really is zero. A flagged row in that scene has
    # the same tie priority as an unflagged row in the original baseline.
    pool = [i for i, c in enumerate(codes) if c >= 0]
    return sorted(pool, key=lambda i: -(weights[codes[i]//2] * (codes[i] % 2)))


def allocate(codes, scene_order, meter=None):
    """This is the entire allocation interface. Its input contains no menus."""
    require(old.integers(codes, SIZE) and all(-1 <= v < CELLS for v in codes), "cell codes")
    require(permutation(scene_order, SCENES), "scene permutation")
    require(all(sum(code//2 == s for code in codes) <= old.BLOCK for s in range(SCENES)),
            "scene capacity")
    k = budgets(sum(code >= 0 for code in codes))
    orders, quotas = {}, {}
    for rule in CHEAP:
        start = perf_counter_ns()
        order = (quota_order(codes, scene_order) if rule == "quota_flag"
                 else flag_order(codes, FLAG_WEIGHT[rule]))
        if meter is not None:
            meter[rule] = perf_counter_ns()-start
        orders[rule] = order
        quotas[rule] = {r: histogram(order[:count], codes) for r, count in k.items()}
    return dict(codes=codes, seats=k, orders=orders, quotas=quotas)


def assign(packet, timer=None):
    require(type(packet) is dict and set(packet) == {"stage", "rows", "scenes"}
            and packet["stage"] == "assign", "assignment fields")
    rows = packet["rows"]
    validate_rows(rows)
    start = perf_counter_ns()
    codes = classify(rows)
    elapsed = perf_counter_ns()-start
    meter = {}
    out = allocate(codes, packet["scenes"], meter)
    if timer is not None:
        timer.update(classify_ns=elapsed, allocation_ns=meter)
    return out


def validate_allocation(value, rows):
    """Check the locked seat sequence without consulting any precise score."""
    require(type(value) is dict and set(value) == {"codes", "seats", "orders", "quotas"},
            "allocation fields")
    codes = value["codes"]
    require(old.integers(codes, SIZE) and codes == classify(rows), "changed flags")
    pool = [i for i, c in enumerate(codes) if c >= 0]
    k = budgets(len(pool))
    require(value["seats"] == k and all(type(v) is int for v in value["seats"].values()),
            "budgets")
    for field in ("orders", "quotas"):
        require(type(value[field]) is dict and set(value[field]) == set(CHEAP), "allocation rules")
    for rule in CHEAP:
        queue = value["orders"][rule]
        require(old.integers(queue, len(pool)) and sorted(queue) == pool, "allocation coverage")
        counts = value["quotas"][rule]
        require(type(counts) is dict and counts.keys() == k.keys(), "allocation rates")
        for rate, limit in k.items():
            require(old.integers(counts[rate], CELLS) and
                    counts[rate] == histogram(queue[:limit], codes), "allocation quota")
        require(refill(queue, pool, codes) == queue, "inconsistent within-cell ticket")
    return pool


def refill(sequence, preference, labels):
    """Preserve the label of every seat, including seats beyond the cutoff."""
    queues = {}
    for i in reversed(preference):
        queues.setdefault(labels[i], []).append(i)
    return [queues[labels[j]].pop() for j in sequence]


def rank(packet, timer=None):
    require(type(packet) is dict and set(packet) == {"stage", "rows", "allocation", "within", "random"}
            and packet["stage"] == "rank", "ranking fields")
    rows, value = packet["rows"], packet["allocation"]
    validate_rows(rows)
    pool = validate_allocation(value, rows)
    for name in ("random", "within"):
        require(permutation(packet[name], SIZE), name + " permutation")
    codes = value["codes"]
    scene = [x//2 for x in codes]
    start = perf_counter_ns()
    p = {i: old.split(rows[i]["step"], rows[i]["choices"]) for i in pool}
    counted = perf_counter_ns()
    require(all(bool(p[i]) == bool(codes[i] % 2) for i in pool), "support disagrees with p")
    orders = value["orders"].copy()
    mark = perf_counter_ns()
    preference = sorted(pool, key=p.get, reverse=True)
    sorted_at = perf_counter_ns()
    for name, source in REFINED.items():
        orders[name] = refill(orders[source], preference, codes)
    # An extra control allows movement between flag cells only within a
    # scene. Its difference from history_p isolates the old zero-risk tier.
    orders["history_scene_p"] = refill(orders[CONTROL], preference, scene)
    orders["weighted"] = sorted(pool, key=lambda i: -(p[i]*old.WEIGHTS[scene[i]]))
    orders["within"] = refill(orders["quota_flag"], [i for i in packet["within"] if codes[i] >= 0], scene)
    orders["random"] = [i for i in packet["random"] if codes[i] >= 0]
    done = perf_counter_ns()
    if timer is not None:
        timer.update(exact_ns=counted-start, sort_ns=sorted_at-mark,
                     compose_ns=done-sorted_at)
    selections = {}
    for name in RULES:
        order = orders[name]
        require(sorted(order) == pool, "decision coverage")
        if name in REFINED:
            source = orders[REFINED[name]]
            require([codes[i] for i in order] == [codes[i] for i in source], "seat movement")
        selections[name] = {rate: order[:k] for rate, k in value["seats"].items()}
    return dict(probability=[[i, old.compact(p[i])] for i in pool if p[i]],
                orders=orders, selected=selections)


def main():
    require(len(sys.argv) == 1 and sys.flags.isolated and sys.flags.no_site,
            "invoke an isolated worker with -I -S")
    sys.addaudithook(old.deny_io)
    raw = sys.stdin.buffer.read(4_000_001)
    require(len(raw) <= 4_000_000, "packet size")
    packet = json.loads(raw.decode("ascii"), object_pairs_hook=old.unique_object)
    timer = {}
    require(type(packet) is dict and "stage" in packet, "packet type")
    output = (assign if packet["stage"] == "assign" else rank)(packet, timer)
    print(json.dumps(output, separators=(",", ":"), sort_keys=True))
    print(json.dumps(timer, separators=(",", ":"), sort_keys=True), file=sys.stderr)


if __name__ == "__main__":
    main()
