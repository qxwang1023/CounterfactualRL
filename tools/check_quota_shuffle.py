"""Second implementation of both 024 conditional redraws.

Use explicit Fisher-Yates swaps, integer-scaled seat priorities and a greedy
next-seat comparison. Outcomes are joined only after the four sets are final.
"""
from __future__ import annotations

from fractions import Fraction as F
from hashlib import sha256
from math import lcm
from pathlib import Path
from random import Random
import sys

if __package__:
    from . import check_quota_facts as facts, check_quota_intervals as direct
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_facts as facts
    import check_quota_intervals as direct

check, same = facts.check, facts.same
SERIES = {"ticket": 14001, "regroup": 14513}
COUNT = 512


def shuffle(values, bits):
    """Draw an index in [0,i) by rejection at each decreasing width."""
    for width in range(len(values), 1, -1):
        size = width.bit_length()
        j = bits(size)
        while j >= width:
            j = bits(size)
        values[width-1], values[j] = values[j], values[width-1]


def integers(values):
    unit = lcm(*(v.denominator for v in values))
    return tuple(v.numerator*(unit//v.denominator) for v in values)


def scaled(weights):
    """Common scale for exact seat-by-seat comparisons across all capacities."""
    prior = integers(weights["smooth_flag"])
    slope = weights["slope"]
    a, b = slope.as_integer_ratio()
    unit = lcm(*range(2, 10))
    table = []
    for base in prior:
        by_count = [()]
        for count in range(1, 9):
            row = tuple(base*(unit//(count+1))*(b*(count+1)+a*(count+1-2*j))
                        for j in range(1, count+1))
            check(all(x > 0 for x in row) and all(u > v for u, v in zip(row, row[1:])),
                  "nondecreasing offer prices")
            by_count.append(row)
        table.append(by_count)
    return table


class Selector:
    """Operate on position numbers, labels, risk and registered orders only."""
    def __init__(self, items, weights):
        self.size = len(items)
        self.risk = tuple(x for b in items for x in b.p)
        self.code = tuple(x for b in items for x in b.labels)
        self.blind = tuple(b.blind for b in items)
        self.scenes = tuple(b.scenes for b in items)
        self.raw = integers(weights["history_flag"])
        self.schedule = scaled(weights)

    def choose(self, order, scenes):
        """Allocate before consulting p. At most three seats need to be compared."""
        candidates = 0
        flagged = [[], [], [], [], [], [], [], [], []]
        earlier, low, plain = [], [], []
        codes, priority = self.code, self.raw
        for i in order:
            label = codes[i]
            if label < 0:
                continue
            candidates += 1
            if label & 1:
                scene = label//2
                flagged[scene].append(i)
                if priority[scene] > 0:
                    earlier.append(i)
                    continue
            elif len(plain) < 3:
                plain.append(i)
            if len(low) < 3:
                low.append(i)
        k = candidates//20
        if not k:
            return ([], [], [], [])
        earlier.sort(key=lambda i: -priority[codes[i]//2])
        old = (earlier+low)[:k]
        available = [s for s in scenes if flagged[s]]
        taken = [0]*9
        new = []
        for _ in range(k):
            best, chosen = -1, None
            for scene in available:
                j, m = taken[scene], len(flagged[scene])
                if j < m:
                    offer = self.schedule[scene][m][j]
                    if offer > best:
                        best, chosen = offer, scene
            if chosen is None:
                new += plain[:k-len(new)]
                break
            new.append(flagged[chosen][taken[chosen]])
            taken[chosen] += 1

        # Pull the best remaining positive from a copied list. max returns
        # the first index in ticket order on an exact rational tie.
        def selected(choices):
            queues = {}
            result = []
            for i in choices:
                label = codes[i]
                if label & 1:
                    s = label//2
                    if s not in queues:
                        queues[s] = list(flagged[s])
                    group = queues[s]
                    if len(group) > 1:
                        i = max(group, key=self.risk.__getitem__)
                        group.remove(i)
                    else:
                        i = group.pop()
                result.append(i)
            return result

        return old, selected(old), new, selected(new)

    def verify(self, items):
        for j, b in enumerate(items):
            ids = [72*j+i for i in self.blind[j]]
            actual = self.choose(ids, self.scenes[j])
            for rule, chosen in zip(facts.FOUR, actual, strict=True):
                check(tuple(i-72*j for i in chosen) == b.picks(rule), "greedy 5% redraw control "+rule)

    def blocks(self, name, number):
        check(name in SERIES and SERIES[name] <= number < SERIES[name]+COUNT, "redraw seed")
        token = f"quota-{name}-024|{number}".encode("ascii")
        bits = Random(int(sha256(token).hexdigest(), 16)).getrandbits
        indices = list(range(8*self.size))
        if name == "regroup":
            shuffle(indices, bits)
        for j in range(self.size):
            if name == "ticket":
                ordered = list(range(j*72, (j+1)*72))
                shuffle(ordered, bits)
            else:
                physical = [i for seed in indices[8*j:8*j+8] for i in range(seed*9, seed*9+9)]
                ordered = [physical[v] for v in self.blind[j]]
            yield ordered, self.scenes[j]

    def row(self, name, number, marks, guard):
        answer = [number, 0, 0, 0, 0, 0]
        for j, (ids, scenes) in enumerate(self.blocks(name, number)):
            if not j % 128:
                guard()
            a, b, c, d = self.choose(ids, scenes)
            answer[1] += len(a)
            answer[2] += sum(marks[i] for i in a)
            answer[3] += sum(marks[i] for i in b)
            answer[4] += sum(marks[i] for i in c)
            answer[5] += sum(marks[i] for i in d)
        return answer


def summary(values):
    a = sorted(map(F, values))
    if not a:
        return dict(valid=0, minimum=None, maximum=None, mean=None, quantiles=None,
                    positive=0, negative=0, zero=0)
    return dict(valid=len(a), minimum=str(a[0]), maximum=str(a[-1]), mean=str(sum(a)/len(a)),
                quantiles=[str(direct.quantile(a, F(i, 40))) for i in (1, 20, 39)],
                positive=sum(x > 0 for x in a), negative=sum(x < 0 for x in a), zero=a.count(F(0)))


def validate_rows(name, section):
    rows = section["rows"]
    same(section["labels"], ["trial", "seats", *facts.FOUR], "redraw headings")
    check(len(rows) == COUNT and facts.key(rows) == section["sha256"], "incomplete redraws")
    pairs = []
    for j, row in enumerate(rows):
        check(len(row) == 6 and all(type(v) is int for v in row) and row[0] == SERIES[name]+j
              and row[1] >= 0 and all(0 <= x <= row[1] for x in row[2:]), "redraw totals")
        pairs.append((row[1], direct.net(*row[2:])))
    same(section["totals"], summary([n for n, _ in pairs]), "sensitivity budgets")
    for contrast in pairs[0][1]:
        effect = summary([val[contrast] for _, val in pairs])
        rates = summary([F(100*val[contrast], k) for k, val in pairs if k])
        same(section["estimates"][contrast], dict(net=effect, per_100=rates), "sensitivity summary")
    return rows


def verify(ds, *, quick=False, progress=None):
    guard = facts.Watch("redraw controls")
    chooser = Selector(ds.items, facts.queues.coefficients())
    chooser.verify(ds.items)
    marks = bytes(int(i in b.goals) for b in ds.items for i in range(72))
    guard()
    totals = {}
    for name in SERIES:
        rows = validate_rows(name, ds.report["redraws"][name])
        if name == "ticket":
            lower, upper = ds.report["ties"]["5"]["shared_primary"]["support"]
            check(all(v[1] == ds.payments["seats"] and lower <= v[5]-v[2] <= upper for v in rows),
                  "ticket controls")
        totals[name] = 0
        if not quick:
            for start in range(0, len(rows), 64):
                guard = facts.Watch("independent "+name)
                for published in rows[start:start+64]:
                    answer = chooser.row(name, published[0], marks, guard)
                    check(answer == published, "independent "+name+" trial "+str(published[0]))
                    totals[name] += 1
                guard()
                if progress:
                    progress(dict(phase=name, seen=totals[name], expected=len(rows)))
    return totals
