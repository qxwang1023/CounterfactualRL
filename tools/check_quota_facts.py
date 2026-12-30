"""Read the 024 study in a second implementation, without importing the lab."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import monotonic

if __package__:
    from . import check_quota_queues as queues
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_queues as queues

reg = queues.reg
same, check, key = queues.same, queues.check, reg.sha
ROOT = reg.ROOT
RULES = ("history_flag", "quota_flag", "updated_flag", "smooth_flag", "weighted_flag",
         "history_p", "quota_p", "updated_p", "smooth_p", "history_scene_p", "weighted",
         "within", "random")
FOUR = ("history_flag", "history_p", "quota_flag", "quota_p")
OLD, NEW = FOUR[0], FOUR[3]
PHASES = reg.STAGES
MARGINS = tuple(600**h for h in (16, 20, 25))
EXTRA = ("outcomes", "costs", "results", "timing")
SPLIT_FIELDS = ("slot", "first", "extra", "resets", "apart", "rejoined",
                "real", "model", "source", "MM", "MR")


class Watch:
    """One independent verification stage. Stop between deterministic pieces."""
    def __init__(self, name):
        self.name = name
        self.started = monotonic()
        self.next = self.started
        self()

    def __call__(self):
        now = monotonic()
        if now >= self.next:
            check(not (ROOT/"STOP_REQUESTED").exists(), "STOP_REQUESTED")
            check(now-self.started < 150, "time limit " + self.name)
            self.next = now + 0.1


def canonical_file(path):
    check(path.is_file() and path.resolve() == path and path.stat().st_nlink == 1,
          "missing or redirected " + path.name)
    raw = path.read_bytes()
    value = json.loads(raw, object_pairs_hook=reg.unique)
    same_bytes = reg.encode(value)+b"\n" == raw
    check(same_bytes, "noncanonical " + path.name)
    return value


def public(directory, tag):
    obj = canonical_file(directory/("quota-"+tag+".json"))
    payload = obj["body"]
    check(obj["sha256"] == key(payload) and set(obj) == {"sha256", "body"}
          and payload["schema"] == "quota-"+tag+"/1", "digest or schema " + tag)
    return obj


def denominator(i):
    return MARGINS[i % 9//3]


def digits(ratio):
    return round(float(ratio), 9)


def percent(num, den):
    return digits(F(num, den)*100) if den else None


@dataclass(frozen=True)
class Roster:
    registration: str
    experiment: str
    training: tuple
    timed: tuple
    original: tuple
    raw_limit: int
    offset: int = 0

    def __post_init__(self):
        check(self.training and len(self.training) % 8 == 0 and len(set(self.training)) == len(self.training)
              and set(self.timed) <= set(self.numbers) and len(set(self.timed)) == len(self.timed)
              and self.original == self.timed[:len(self.original)], "independent roster")

    @property
    def numbers(self):
        return range(self.offset, self.offset+len(self.training)//8)

    def seeds(self, n):
        i = self.numbers.index(n)
        return list(self.training[i*8:i*8+8])

    def sequence(self, phase):
        if phase in ("screen", "price"):
            return self.timed
        return self.original if phase == "original" else self.numbers

    def task(self, n, phase, part=0):
        period = self.timed.index(n) % 8 if phase == "screen" else 0
        return dict(number=n, phase=phase, part=part, period=period, seeds=self.seeds(n))

    def binding(self, n, phase, part, gate, parents):
        return dict(schema="low-budget-unit/1", task=self.task(n, phase, part),
                    registration=self.experiment, parents=parents, gate=gate)


def registered():
    """Derive the schedule from the original lock, then check tested source bytes."""
    path = ROOT/"config"
    locked = canonical_file(path/"quota-lock.json")
    signature = reg.check(locked)
    checked = public(path, "ready")
    body = checked["body"]
    check(body["registration"] == signature and
          body["registration_revision"] == "6a21117b517bd992ffe2feeef20b3e10d114b3ad"
          and len(bytes.fromhex(body["source"])) == 20, "registered source")
    required = {"tools/check_quota_math.py", "tools/quota_analyze.py", "tools/quota_ready.py",
                "tools/quota_study.py", "tools/quota_evidence.py", "lab/quota_stats.py",
                "lab/quota_lottery.py", "lab/quota_prices.py", "lab/quota_sensitivity.py",
                "tools/quota_extremes.py", "config/quota-supplement.json", "config/quota-verification.json",
                "config/quota-robustness.json", "tools/quota_robustness.py", "lab/quota_robustness.py",
                "tools/check_quota_robustness.py", "config/quota-opportunity-plan.json",
                "tools/quota_opportunities.py", "tools/check_quota_opportunities.py",
                "lab/quota_opportunities.py", "lab/quota_sheet.py", "tools/quota_sheet.py",
                "web/quota_queue.js", "web/screen_queue.js", "tests/check_quota_queue.js"}
    required.update("tools/check_quota_"+name+".py" for name in (
        "facts", "queues", "raw", "intervals", "shuffle", "tickets", "bills", "limits", "cold"))
    check(required <= set(body["files"]), "implementation inventory")
    for name, expected in body["files"].items():
        file = ROOT/name
        check(ROOT in file.parents and file.resolve() == file and file.is_file()
              and sha256(file.read_bytes()).hexdigest() == expected, "tested source: "+name)
    chosen = locked["design"]["chosen"]
    return Roster(signature, checked["sha256"], tuple(chosen["training"]), tuple(chosen["timed"]),
                  tuple(chosen["original"]), chosen["raw_limit"])


@dataclass(frozen=True, slots=True)
class Item:
    number: int
    blind: tuple
    scenes: tuple
    gap: tuple
    online: tuple
    p: tuple
    labels: tuple
    orders: dict
    pool: frozenset
    goals: frozenset

    def budget(self, pct=5):
        return len(self.pool)//{2: 50, 5: 20, 10: 10}[pct]

    def picks(self, name, pct=5):
        return self.orders[name][:self.budget(pct)]


@dataclass(slots=True)
class Dataset:
    roster: Roster
    docs: dict
    items: list
    receipts: dict
    payments: dict

    def body(self, name):
        return self.docs[name]["body"]

    def row(self, name, n):
        return self.body(name)["blocks"][n-self.roster.offset]

    @property
    def report(self):
        return self.body("results")


def prepared(n, parsed, result, probabilities, paid):
    rows, order, allocation = parsed
    gap = [0]*72
    labels = [-1]*72
    p = [F(0)]*72
    for j, physical in enumerate(order):
        gap[physical] = rows[j]["gap"]
        labels[physical] = allocation["codes"][j]
        p[physical] = probabilities.get(j, F(0))
    full = {name: tuple(order[i] for i in seq) for name, seq in result["orders"].items()}
    check(set(full) == set(RULES), "order tags")
    return n, tuple(order), tuple(gap), tuple(labels), tuple(p), full, paid


def panel(ds, record):
    n, blind, gaps, labels, risk, orders, paid = record
    seat, truth, bill = (ds.row(k, n) for k in ("seats", "outcomes", "paid"))
    check(set(truth) == {"number", "sources", "splits", "difference", "original", "replica"}
          and type(truth["number"]) is int and truth["number"] == n, "outcome shape")
    differences = queues.sparse(truth["difference"], "online numerator")
    online = tuple(differences.get(i, 0) for i in range(72))
    pool, goals = set(), set()
    for i, delta in enumerate(online):
        check(type(delta) is int and -denominator(i) <= delta <= denominator(i), "online value")
        inside = F(abs(gaps[i]), denominator(i)) < F(1, 100)
        if inside:
            pool.add(i)
            if F(abs(delta), denominator(i)) >= F(1, 20):
                goals.add(i)
        check(labels[i] == (2*(i % 9) + bool(risk[i]) if inside else -1), "eligibility or flag")
    check(all(frozenset(order) == pool and len(order) == len(pool) for order in orders.values()),
          "order membership")
    check(all(risk[i] for i in goals), "no split support at a target")
    menus = dict(seat["inputs"]["choices"])
    paths = [[0, None, 0, 0, 0] for _ in range(72)]
    splits = {}
    for row in truth["splits"]:
        i, first, extra, resets, apart, meet, real, simulated, source, mm, mr = row
        check(all(type(x) is int for j, x in enumerate(row) if j != 5)
              and 0 <= i < 72 and i > max(splits, default=-1)
              and queues.supports([v for v in menus.get(i, []) if v[0] == first]),
              "incorrect action split")
        check(0 <= apart <= real <= 129-first and real and 0 <= simulated <= source <= 129-first
              and (meet is None or (type(meet) is int and first < meet <= 128 and apart))
              and extra >= 0 and 0 <= resets <= 128, "split diagnostic")
        check(min(mm, mm-gaps[i], mr, mm-online[i]) >= 0
              and max(mm, mm-gaps[i], mr, mm-online[i]) <= denominator(i), "unreachable endpoint")
        paths[i] = [apart, meet, real, simulated, source]
        splits[i] = (first, extra, resets, mm)
    check(all(i in splits or x == online[i] for i, x in enumerate(gaps)), "unsplit change")
    same(paid, {i: online[i] for i, *_ in bill["observations"]}, "unmatched paid difference")
    for i, mm, _, first, extra, resets, _ in bill["observations"]:
        same(splits.get(i), None if first is None else (first, extra, resets, mm), "unmatched paid path")
    return Item(n, blind, tuple(reg.permutations(n, "scene")), gaps, online, risk, labels,
                orders, frozenset(pool), frozenset(goals)), paths


def verify_sources(ds, n, paths):
    """Check the public raw IDs, including all eight original-learner pieces."""
    s = ds.roster
    truth = ds.row("outcomes", n)
    expected = {k for k in PHASES[5:] if n in s.sequence(k)}
    check(expected == set(truth["sources"]), "missing science receipt")
    ids = {**ds.row("seats", n)["receipts"], "rank": ds.row("queues", n)["source"],
           "audit": ds.row("paid", n)["source"], **truth["sources"]}
    for phase, val in ids.items():
        rows = val if phase == "original" else [val]
        check(type(rows) is list and len(rows) == (8 if phase == "original" else 1)
              and all(queues.is_digest(v) for v in rows), "receipt IDs")
    ds.receipts[n] = ids
    parents = {k: ids[k] for k in ("visible", "census")}
    gate = ds.docs["paid"]["sha256"]
    flat = dict(rebuilt=truth["replica"], paths=paths)
    check(queues.is_digest(flat["rebuilt"]) and
          key([s.binding(n, "flat", 0, gate, parents), flat]) == ids["flat"], "flat paths")
    check(len(truth["original"]) == (8 if n in s.original else 0), "learner coverage")
    for part, obs in enumerate(truth["original"]):
        check(set(obs) == {"maps", "positions", "rebuilt", "max_error"}
              and obs["maps"] == 3 and obs["positions"] == 9 and queues.is_digest(obs["rebuilt"])
              and 0 <= obs["max_error"] <= 1e-12
              and key([s.binding(n, "original", part, gate, parents), obs]) == ids["original"][part],
              "original learner proof")
    if n in s.timed:
        extra = ds.row("costs", n)["diagnostic"]
        timed = ds.body("costs")["metadata"]["columns"]["timed"]
        checks = {k: dict(menu_pairs=row[-3], precise=row[-2], second_passes=row[-1])
                  for k, row in zip(timed, extra["measured"], strict=True)}
        payload = dict(order=extra["order"], checks=checks, decisions=ds.row("queues", n)["decision"])
        source = {k: ids[k] for k in ("visible", "rank")}
        check(key([s.binding(n, "screen", 0, gate, source), payload]) == ids["screen"],
              "screen work proof")


def coverage(ds):
    receipts = {}
    for phase in PHASES:
        seq = []
        for n in ds.roster.sequence(phase):
            v = ds.receipts[n][phase]
            seq.extend(v if phase == "original" else [v])
        receipts[phase] = key(seq)
    meta = dict(scientific=receipts, columns=dict(difference=["slot", "MM-RR"], splits=SPLIT_FIELDS))
    same(ds.body("outcomes")["metadata"], meta, "science coverage")
    payments = ds.payments
    stages = ds.body("costs")["metadata"]
    check(stages["raw_limit"] == ds.roster.raw_limit and set(stages["phases"]) == set(PHASES),
          "raw accounting population")
    check(sum(v["bytes"] for v in stages["phases"].values())
          + stages["rejected_bytes"] + stages["raw_left"] == ds.roster.raw_limit,
          "unbalanced storage")
    for name, phase in stages["phases"].items():
        units = len(ds.roster.sequence(name))*(8 if name == "original" else 1)
        check(units == phase["units"] and phase["max_ns"] <= phase["sum_ns"] <= units*phase["max_ns"]
              and 0 <= phase["max_ns"] < 150*10**9 and 0 <= phase["peak_mib"] < 850
              and queues.is_digest(phase["clock_digest"]), "resource bounds")
    splits = [(b, row) for b in ds.items for row in ds.row("outcomes", b.number)["splits"]]
    original = [o for row in ds.body("outcomes")["blocks"] for o in row["original"]]
    repeats = Counter()
    for b in ds.items:
        for i, *_ in ds.row("paid", b.number)["observations"]:
            repeats[sum(i in b.picks(k) for k in RULES)] += 1
    count = dict(rules=13, seats_per_rule=payments["seats"], purchases=payments["paid"],
                 unique=payments["distinct"], repeated=payments["paid"]-payments["distinct"],
                 multiplicity={str(k): repeats[k] for k in range(1, 14)},
                 census_positions=len(ds.items)*72, flat_positions=len(ds.items)*72,
                 split_actions=len(splits), split_eligible=sum(r[0] in b.pool for b, r in splits),
                 overflow_words=sum(r[2] for _, r in splits), rejoined=sum(r[5] is not None for _, r in splits),
                 priced=sum(len(b.pool) for b in ds.items if b.number in ds.roster.timed),
                 original_seeds=len(original), original_positions=9*len(original),
                 original_max_error=max((o["max_error"] for o in original), default=None))
    same(ds.report["audits"], count, "aggregate auditing")


def read(directory, roster):
    """Recompute all rankings in isolation before joining *any* census fields."""
    guard = Watch("independent gates")
    docs = {name: queues.read_doc(directory, name) for name in queues.STAGES}
    observed = []
    paid = queues.replay(docs, "paid", roster.registration, roster.experiment, roster.training,
                         roster.offset, lambda *x: observed.append(prepared(*x)), guard)
    guard()
    guard = Watch("outcome join")
    for tag in EXTRA:
        docs[tag] = public(directory, tag)
    ds = Dataset(roster, docs, [], {}, paid)
    for tag, previous in (("outcomes", "paid"), ("costs", "outcomes")):
        body = ds.body(tag)
        check(body["registration"] == roster.registration and body["experiment"] == roster.experiment
              and body["previous"] == docs[previous]["sha256"]
              and [v["number"] for v in body["blocks"]] == list(roster.numbers), "source chain "+tag)
    check(ds.report["registration"] == roster.registration and ds.report["experiment"] == roster.experiment
          and ds.report["outcomes"] == docs["outcomes"]["sha256"]
          and ds.body("timing")["costs"] == docs["costs"]["sha256"]
          and ds.body("timing")["results"] == docs["results"]["sha256"], "result attribution")
    for row in observed:
        guard()
        data, paths = panel(ds, row)
        ds.items.append(data)
        verify_sources(ds, data.number, paths)
    coverage(ds)
    guard()
    return ds
