"""Conditional redraws of anonymous tickets or whole seeds from a fixed census."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from operator import itemgetter
from random import Random

from lab.quota_stats import CONTRASTS, FOUR, contrasts, percentile, require
from lab.storage import digest

TRIALS = {"ticket": range(14001, 14513), "regroup": range(14513, 15025)}
LABELS = {"ticket": "quota-ticket-024", "regroup": "quota-regroup-024"}


def key(kind, trial):
    require(kind in TRIALS and type(trial) is int and trial in TRIALS[kind], "unregistered redraw")
    return int.from_bytes(sha256(f"{LABELS[kind]}|{trial}".encode("ascii")).digest(), "big")


def dense_ranks(values):
    """Replace exact rational values by order-preserving integers, retaining all ties."""
    table = {value: i for i, value in enumerate(sorted(set(values)))}
    return tuple(table[v] for v in values)


def priorities(base, slope):
    """Precompute the complete 9 by 8 triangular table before any redraw."""
    values = {(s, m, j): base[s]*(1+slope*F(m+1-2*j, m+1))
              for s in range(9) for m in range(1, 9) for j in range(1, m+1)}
    table = dict(zip(values, dense_ranks(values.values()), strict=True))
    return tuple(tuple(tuple(table[s, m, j] for j in range(1, m+1))
                       for m in range(9)) for s in range(9))


class Ranker:
    """Conditional orders on anonymous physical indices, with no target or seed values."""

    def __init__(self, blocks, history, base, slope):
        require(len(blocks) and len(history) == len(base) == 9 and all(w >= 0 for w in history)
                and all(w > 0 for w in base) and 0 <= slope <= 1, "conditional coefficients")
        self.count = len(blocks)
        self.blind = tuple(b.blind for b in blocks)
        self.scenes = tuple(b.scenes for b in blocks)
        self.codes = tuple(c for b in blocks for c in b.codes)
        self.scores = dense_ranks([p for b in blocks for p in b.probability])
        by_scene = dense_ranks([0, *history])
        self.history = tuple(by_scene[1+c//2] if c >= 0 and c % 2 else 0 for c in self.codes)
        self.offers = priorities(base, slope)

    def select(self, rows, scenes):
        """Choose only the first floor(N/20) seats in each of four rules."""
        codes = self.codes
        pool = [i for i in rows if codes[i] >= 0]
        k = len(pool)//20
        if not k:
            return ([], [], [], [])
        eligible = [[] for _ in range(9)]
        for i in pool:
            c = codes[i]
            if c % 2:
                eligible[c//2].append(i)
        # Old zero weights participate in a single stable global tie.
        old = sorted(pool, key=self.history.__getitem__, reverse=True)[:k]
        offers = []
        for s in scenes:
            bucket = eligible[s]
            if bucket:
                offers.extend(zip(self.offers[s][len(bucket)], bucket, strict=True))
        offers.sort(key=itemgetter(0), reverse=True)
        new = [v for _, v in offers[:k]]
        if len(new) < k:
            new.extend([i for i in pool if not codes[i] % 2][:k-len(new)])
        # Only now read the precise ranks. An unflagged seat has p=0 and
        # already follows the common ticket within its cell under both rules.
        ranked = {}
        for i in old+new:
            c = codes[i]
            if c % 2 and c not in ranked:
                ranked[c] = sorted(eligible[c//2], key=self.scores.__getitem__, reverse=True)

        def refill(order):
            used = [0]*18
            out = []
            for i in order:
                c = codes[i]
                if c % 2:
                    i = ranked[c][used[c]]
                    used[c] += 1
                out.append(i)
            return out

        return old, refill(old), new, refill(new)

    def verify(self, blocks):
        """Require exact individual identities, including on zero-target blocks."""
        require(len(blocks) == self.count, "redraw panel")
        for j, b in enumerate(blocks):
            ranked = self.select([72*j+i for i in b.blind], b.scenes)
            for name, seats in zip(FOUR, ranked, strict=True):
                require(tuple(i-72*j for i in seats) == b.selected(name),
                        "redraw ranker changed " + name)

    def panels(self, kind, trial):
        """Yield the block permutation for a single registered diagnostic trial."""
        rng = Random(key(kind, trial))
        if kind == "ticket":
            for b in range(self.count):
                ids = list(range(72*b, 72*b+72))
                rng.shuffle(ids)
                yield ids
        else:
            indices = list(range(8*self.count))
            rng.shuffle(indices)
            for b, permutation in enumerate(self.blind):
                starts = [v*9 for v in indices[8*b:8*b+8]]
                yield [starts[j//9]+j % 9 for j in permutation]

    def redraw(self, kind, trial, guard=None):
        for j, rows in enumerate(self.panels(kind, trial)):
            if guard and j % 128 == 0:
                guard()
            yield self.select(rows, self.scenes[j])


def outcome_vector(blocks):
    return tuple(int(i in b.targets) for b in blocks for i in range(72))


def trial_totals(ranker, kind, trial, facts, guard=None):
    require(len(facts) == 72*ranker.count, "redraw truth coverage")
    seats = 0
    hits = [0]*4
    for orders in ranker.redraw(kind, trial, guard):
        seats += len(orders[0])
        for j, chosen in enumerate(orders):
            hits[j] += sum(map(facts.__getitem__, chosen))
    return [trial, seats, *hits]


def distribution(values):
    if not values:
        return dict(valid=0, mean=None, minimum=None, maximum=None, quantiles=None,
                    positive=0, negative=0, zero=0)
    freq = Counter(values)
    return dict(valid=len(values), minimum=str(min(values)), maximum=str(max(values)),
                mean=str(sum(values, F(0))/len(values)),
                quantiles=[str(percentile(freq, q)) for q in (F(1, 40), F(1, 2), F(39, 40))],
                positive=sum(x > 0 for x in values), negative=sum(x < 0 for x in values),
                zero=freq.get(0, 0))


def summarize(kind, rows):
    require([r[0] for r in rows] == list(TRIALS[kind]), "incomplete or reordered redraws")
    counts = {tag: [] for tag in CONTRASTS}
    gains = {tag: [] for tag in CONTRASTS}
    for trial, seats, *hits in rows:
        require(len(hits) == 4 and type(trial) is int and type(seats) is int and seats >= 0
                and all(type(x) is int and 0 <= x <= seats for x in hits), "redraw row")
        for k, v in contrasts(hits).items():
            counts[k].append(F(v))
            if seats:
                gains[k].append(F(100*v, seats))
    if kind == "ticket":
        require(len({r[1] for r in rows}) == 1, "reshuffled tickets changed membership")
    return dict(labels=["trial", "seats", *FOUR], rows=rows, sha256=digest(rows),
                totals=distribution([F(r[1]) for r in rows]),
                estimates={k: dict(net=distribution(counts[k]), per_100=distribution(gains[k]))
                           for k in CONTRASTS})


def report(blocks, history, base, slope, *, guard=None):
    ranker = Ranker(blocks, history, base, slope)
    ranker.verify(blocks)
    facts = outcome_vector(blocks)
    result = {}
    for kind, draws in TRIALS.items():
        rows = [trial_totals(ranker, kind, i, facts, guard) for i in draws]
        result[kind] = summarize(kind, rows)
    return result
