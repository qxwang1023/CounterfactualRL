"""Signed toy projections for validation tests. No simulation, no formal study IDs."""
from dataclasses import replace

from lab import quota_stats as stats
from lab.storage import digest
from tests.quota_examples import fake_row, fixture
from tools import quota_evidence as q
from tools.quota_blind import lottery


def toy(sizes=(72, 39, 19, 0)):
    s, docs, raw = fixture(sizes)
    s = replace(s, timed=tuple(reversed(s.numbers))[-2:], original=tuple(s.numbers[1:2] or s.numbers))
    chain = q.seal.Chain(s)
    for stage, doc in docs.items():
        chain.accept(stage, doc)
    meters = {k: {} for k in q.unit.PHASES}
    outcomes, costs = [], []
    for n in s.numbers:
        v = raw[n]
        rows = v["visible"][0]["rows"]
        decision = v["rank"][0]["decision"]
        perm, scores, orders = q.physical(n, decision)
        splits, diffs, paths = [], [], []
        for i, cell in enumerate(rows):
            mm, rm = cell["points"][0]
            if (n+i) % 4 == 1:
                rr = mm-stats.denominator(i)//20
                path = [3, 4, 4, 0, 0]
                splits.append([i, 1, 0, i % 8, *path, mm, mm])
            else:
                rr = rm
                path = [0, None, 0, 0, 0]
            paths.append(path)
            if mm != rr:
                diffs.append([i, mm-rr])
        ids = {"census": digest(["census", n])}
        replica = digest(["rebuild", n])
        current = dict(number=n, sources=ids, difference=diffs, splits=splits, replica=replica,
                       original=[])
        b = stats.Block(n, [r["points"][0][0]-r["points"][0][1] for r in rows],
                        [dict(diffs).get(i, 0) for i in range(72)], scores, perm, lottery(n, "scene"), orders)
        cost = fake_row(b, s.timed.index(n) if n in s.timed else 0, n in s.original)
        parents = {k: item[1] for k, item in v.items()}
        parents["census"] = ids["census"]

        def signature(k, data, j=0):
            inputs = {tag: parents[tag] for tag in q.unit.PARENTS[k]}
            bind = q.unit.binding(s.task(k, n, j), s.experiment, inputs, chain.signature("paid"))
            return digest([bind, data])

        ids["flat"] = signature("flat", dict(paths=paths, rebuilt=replica))
        if n in s.timed:
            obs = cost["diagnostic"]
            checks = {k: dict(zip(q.prices.WORK, row[-3:], strict=True))
                      for k, row in zip(q.prices.TIMED, obs["measured"], strict=True)}
            ids["screen"] = signature("screen", dict(order=obs["order"], checks=checks,
                                                      decisions=digest(decision)))
            ids["price"] = digest(["price", n])
        else:
            del cost["diagnostic"]
        if n in s.original:
            ids["original"] = []
            for j in range(8):
                original = dict(maps=3, positions=9, rebuilt=digest([n, j]), max_error=0.)
                current["original"].append(original)
                ids["original"].append(signature("original", original, j))
        outcomes.append(current)
        costs.append(cost)
        for name in q.unit.PHASES:
            if n in s.blocks(name):
                for j in q.unit.parts(name):
                    meters[name][n, j] = [100, 3., "2002-12-01T00:00:00+08:00",
                                          "2002-12-01T00:00:00+08:00", digest([name, n, j])]
    inventory = dict(phases=[dict(phase=k, bytes=200) for k in meters], raw_limit=4000,
                     raw_left=1900, rejected_bytes=100)
    truth = q.document(s, "outcomes", chain.signature("paid"), outcomes, q.metadata(chain, outcomes))
    bill = q.document(s, "costs", truth["sha256"], costs, q.phase_totals(s, inventory, meters))
    return chain, truth, bill
