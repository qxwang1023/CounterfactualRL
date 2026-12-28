"""Post-registration diagnostic for the time locations of sparse checks."""
from __future__ import annotations

from collections import Counter
from math import comb, fsum

from .replication_data import identify, positions
from .replication_stats import intervals, spells
from .replication_tables import distribution
from .storage import digest
from .write_fork import check

SCHEDULES = {
    "registered": (0, 16, 128, 512),
    "even_four": (0, 171, 341, 512),
    **{f"stride_{k}": tuple(range(0, 513, k)) for k in (128, 64, 32, 16, 8, 4, 2, 1)},
}


def expected_hits(high):
    """Count successful schedules among all pairs of distinct interior steps."""
    check(len(set(high)) == len(high) and all(type(i) is int and 0 <= i <= 512 for i in high),
          "duplicate inspection or step outside observation window")
    choices = comb(511, 2)
    if 0 in high or 512 in high:
        return choices
    return choices - comb(511-len(high), 2)


def inspect_one(gaps, scale):
    """Absolute gaps in integer units. No interpolation between complete steps."""
    check(scale > 0 and len(gaps) == 513 and gaps[0] == 0 and 0 <= min(gaps) <= max(gaps) <= scale,
          "gap window")
    high = [i for i, v in enumerate(gaps) if 20*v >= scale]
    segments = spells(high)
    longest = max((b-a+1 for a, b in segments), default=0)
    peak = max(gaps)
    sampled = {}
    previous = 0
    for label, times in SCHEDULES.items():
        observed = max(gaps[i] for i in times)
        caught = observed*20 >= scale
        if label.startswith("stride_"):
            check(observed >= previous, "refinement lost a previous peak")
            check(caught or longest < times[1], "guaranteed detection missed")
            previous = observed
        sampled[label] = dict(caught=caught, residual=(peak-observed)/scale)
    check(previous == peak, "incomplete dense sequence")
    hits = [h for h in SCHEDULES["registered"] if h in high]
    onset = next((h for h in high),None)
    first_zero = (next((h for h in range(onset+1,513) if gaps[h]*10**12 <= scale),None)
                  if onset is not None else None)
    return dict(schedules=sampled, longest=longest, high=len(high), spells=len(segments),
                hits=hits, onset=onset, first_zero=first_zero,
                recurred=first_zero is not None and high[-1] > first_zero,
                neighbours=[gaps[h]*20 >= scale for h in (127,128,129)],
                first_gap=next((i for i,(a,b) in enumerate(zip((0,16,128),(16,128,512)))
                                if onset is not None and a < onset < b),None),
                expected=expected_hits(high)/comb(511, 2),
                only_between=bool(high and 128 < high[0] and high[-1] < 512))


def hit_profile(eligible):
    """Attribute the first scheduled hit once. Adjacent checks remain paired."""
    checkpoint = {}
    for h in SCHEDULES["registered"]:
        observed = [v for v in eligible if h in v["hits"]]
        checkpoint[str(h)] = dict(total=len(observed), first=sum(v["hits"][0] == h for v in observed),
                                  only=sum(len(v["hits"]) == 1 for v in observed))
    misses = [v for v in eligible if not v["hits"]]
    first = [sum(v["first_gap"] == i for v in misses) for i in range(3)]
    check(sum(first) == len(misses) and sum(v["first"] for v in checkpoint.values()) ==
          len(eligible)-len(misses), "time attribution")
    around = Counter("".join(str(int(x)) for x in v["neighbours"]) for v in eligible)
    patterns = {f"{i:03b}":around[f"{i:03b}"] for i in range(8)}
    check(sum(v for k,v in patterns.items() if k[1] == "1") == checkpoint["128"]["total"],
          "neighbourhood denominator")
    returns = [r for r in eligible if r["first_zero"] is not None]
    return dict(ever=len(eligible), checks=checkpoint, first_missed=first, around=patterns,
                returned_to_zero=len(returns), recurred_after_zero=sum(r["recurred"] for r in returns),
                time_to_zero=distribution(r["first_zero"]-r["onset"] for r in returns))


def schedule_review(events, seeds, denoms, p, guard, decoder):
    """Matched seed-level count intervals. Fixed and random schedules share all outcomes."""
    check(set(events) == set(positions(p, seeds)), "wrong subset")
    stats = {}
    paired = Counter()
    for key in positions(p, sorted(seeds)):
        guard()
        den = denoms[identify(key)[1]]
        path = events[key]
        rows = decoder(path["whole"], den)
        check(digest(rows) == path["sha256"], "path digest")
        stats[key] = inspect_one([abs(a+c-b-d) for a, b, c, d in rows], 2*den)
        x = stats[key]["schedules"]
        paired[int(x["registered"]["caught"]), int(x["even_four"]["caught"])] += 1
    eligible = [r for r in stats.values() if r["high"]]
    missed = [r for r in eligible if not r["schedules"]["registered"]["caught"]]
    n = len(eligible)
    comparison = {}
    for label, times in SCHEDULES.items():
        count = sum(v["schedules"][label]["caught"] for v in eligible)
        loss = distribution(v["schedules"][label]["residual"] for v in eligible)
        comparison[label] = dict(checks=len(times), caught=count, missed=n-count,
                                 capture=count/n if n else None, peak_loss=loss)
    columns = {k: [] for k in ("ever", "registered", "even", "random", "delta_even", "delta_random")}
    for s in sorted(seeds):
        group = [stats[k] for k in positions(p, [s])]
        actual = sum(x["schedules"]["registered"]["caught"] for x in group)
        even = sum(x["schedules"]["even_four"]["caught"] for x in group)
        rand = fsum(x["expected"] for x in group)
        for k, value in (("ever", sum(x["high"] > 0 for x in group)), ("registered", actual),
                         ("even", even), ("random", rand), ("delta_even", even-actual),
                         ("delta_random", rand-actual)):
            columns[k].append(value)
    bounds = intervals(columns, p["bootstrap"], guard,
                       ratios={f"{k}_rate": (k, "ever") for k in columns if k != "ever"})
    expected = fsum(v["expected"] for v in eligible)
    return dict(n=len(events), ever=n, grids=comparison, expected=expected, profile=hit_profile(eligible),
                expected_rate=expected/n if n else None, schedules=comb(511, 2),
                fixed_only=paired[1, 0], even_only=paired[0, 1], both=paired[1, 1],
                neither=n-paired[1, 0]-paired[0, 1]-paired[1, 1],
                rates={k: v for k, v in bounds.items() if k.endswith("_rate")},
                misses=dict(n=len(missed), longest=distribution(r["longest"] for r in missed),
                            one_step=sum(v["high"] == 1 for v in missed),
                            recurrent=sum(v["spells"] > 1 for v in missed),
                            late_only=sum(v["only_between"] for v in missed)))
