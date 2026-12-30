"""Three immutable checkpoints for the prospective quota comparison.

A seat seal can be rebuilt without calling any exact ranker. A queue seal
can be rebuilt without opening any paid outcomes. A paid seal retains the
distinct observations plus enough information to restore every rule's own
ordered receipt, including the repeated calls for overlapping selections.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from lab.storage import canonical, digest, read
from tools import quota_batch as unit
from tools import quota_blind as blind
from tools import quota_rank as rank
from tools import screen_seal as sparse
from tools.screen_batch import proof_shape
from tools.screen_capture import valid_hash
from tools.screen_rank import DENOMINATORS, possible
from tools.write_reference import require

STAGES = tuple(unit.GATES)
FORMATS = {s: "quota-" + s + "/1" for s in STAGES}


@dataclass(frozen=True)
class Schedule:
    """Identity of a sample and an implementation, including any test offset."""
    registration: str
    experiment: str
    training: tuple[int, ...]
    timed: tuple[int, ...]
    original: tuple[int, ...]
    offset: int = 0

    def __post_init__(self):
        require(valid_hash(self.registration) and valid_hash(self.experiment)
                and self.experiment != self.registration, "sample or code commitment")
        require(type(self.offset) is int and self.offset >= 0
                and all(type(t) is tuple and all(type(i) is int and 0 <= i < 2**32 for i in t)
                        and len(set(t)) == len(t) for t in (self.training, self.timed, self.original))
                and self.training and len(self.training) % 8 == 0, "complete and unique identities")
        require(set(self.timed).issubset(self.numbers)
                and self.timed[:len(self.original)] == self.original, "diagnostic subsets")

    @classmethod
    def cohort(cls, registration, experiment, chosen):
        return cls(registration, experiment, *(tuple(chosen[k])
                   for k in ("training", "timed", "original")))

    @property
    def numbers(self):
        return range(self.offset, self.offset+len(self.training)//8)

    def blocks(self, phase):
        require(phase in unit.PHASES, "unregistered phase")
        if phase in ("screen", "price"):
            return self.timed
        if phase == "original":
            return self.original
        return self.numbers

    def index(self, number):
        require(type(number) is int and number in self.numbers, "unregistered block")
        return number-self.offset

    def task(self, phase, number, part=0):
        start = self.index(number)*8
        require(number in self.blocks(phase), "ineligible diagnostic block")
        period = self.timed.index(number) % 8 if phase == "screen" else 0
        return unit.job(phase, number, list(self.training[start:start+8]), part, period)

    def tasks(self, phase):
        for n in self.blocks(phase):
            for j in unit.parts(phase):
                yield self.task(phase, n, j)


def filename(stage):
    require(stage in STAGES, "unknown seal")
    return "quota-" + stage + ".json"


def document(schedule, stage, previous, entries):
    """The previous digest binds the complete predecessor across *all* blocks."""
    require(stage in STAGES and (previous is None if stage == "seats" else valid_hash(previous)),
            "predecessor")
    require(type(entries) is list and [v["number"] for v in entries] == list(schedule.numbers),
            "seal coverage")
    body = dict(schema=FORMATS[stage], registration=schedule.registration,
                experiment=schedule.experiment, previous=previous, blocks=entries)
    return dict(body=body, sha256=digest(body))


def seat_entry(n, inputs, receipts, assignment):
    value = assignment["allocation"]
    return dict(number=n, inputs=inputs, receipts=receipts, budgets=value["seats"],
                quotas=value["quotas"])


def m_commitment(n, decision, visible):
    """Fix the M marginals of all purchases before any corresponding R exists."""
    union = sorted({i for seq in blind.selected(n, decision).values() for i in seq})
    return digest([[i, visible["rows"][i]["points"][0][0]] for i in union])


def queue_entry(n, source, decision, marginals):
    # Use physical positions for the public lists. Full anonymous orders are
    # committed by the decision hash and are recoverable from the seat seal.
    require(valid_hash(marginals), "marginal commitment")
    return dict(number=n, source=source, decision=digest(decision), marginals=marginals,
                members={str(rate): blind.selected(n, decision, rate) for rate in rank.RATES})


def paid_entry(n, source, rows, visible):
    """Losslessly factor repetitions across methods after all R audits."""
    observations, purchases = {}, 0
    for name in rank.RULES:
        for slot, *answer in rows[name]:
            mm = visible["rows"][slot]["points"][0][0]
            row = [slot, mm, *answer]
            require(observations.setdefault(slot, row) == row, "repeated R answers differ")
            purchases += 1
    return dict(number=n, source=source, purchases=purchases,
                observations=[observations[i] for i in sorted(observations)])


def from_raw(n, stage, results):
    """Read (output, scientific digest, ...) records validated against their parents."""
    if stage == "seats":
        sources = {p: results[p][1] for p in unit.GATES[stage]}
        return seat_entry(n, sparse.compress(results["visible"][0]), sources, results["assign"][0])
    if stage == "queues":
        decision = results["rank"][0]["decision"]
        return queue_entry(n, results["rank"][1], decision,
                           m_commitment(n, decision, results["visible"][0]))
    require(stage == "paid", "unknown raw checkpoint")
    return paid_entry(n, results["audit"][1], results["audit"][0], results["visible"][0])


def assignment(entry):
    """Only the public M projection is used here, even for post-census checks."""
    n = entry["number"]
    rows = sparse.restore(entry["inputs"], rank.HORIZON)
    packet = blind.offer_packet(n, rows)
    return rows, dict(packet=digest(packet), allocation=rank.assign(packet))


def precise(entry):
    """Caller must have validated the seat commitment before this stage."""
    rows, value = assignment(entry)
    packet = blind.precision_packet(entry["number"], rows, value["allocation"])
    return dict(packet=digest(packet), decision=rank.rank(packet))


def rebuild_payments(entry, memberships, inputs):
    """Reconstruct ordered raw paid rows and check the marginal M values."""
    expected = memberships["5"]
    union = sorted({i for order in expected.values() for i in order})
    facts = entry["observations"]
    require(type(facts) is list and all(type(v) is list and len(v) == 7 for v in facts)
            and [v[0] for v in facts] == union, "paid observations")
    records = {}
    gaps = dict(inputs["gaps"]["128"])
    menus = dict(inputs["choices"])
    for i, mm, *proof in facts:
        den = DENOMINATORS[(i % 9)//3]
        gap = gaps.get(i, 0)
        require(type(i) is int and type(mm) is int and 0 <= mm <= den and 0 <= mm-gap <= den
                and 100*abs(gap) < den, "paid position or M marginal")
        proof_shape(proof, den)
        rr, first, extra, _, _ = proof
        if first is None:
            require(rr == mm-gap and not extra, "different R trajectory before any action split")
        else:
            require(possible([row for row in menus.get(i, []) if row[0] == first]),
                    "impossible paid split")
        records[i] = [i, *proof]
    return {key: [records[i] for i in expected[key]] for key in rank.RULES}


class Chain:
    """Accept whole stages in order. Never infer a missing stage from a later one."""
    def __init__(self, schedule):
        self.schedule = schedule
        self.seals = {}

    def previous(self, stage):
        index = STAGES.index(stage)
        if not index:
            return None
        return self.signature(STAGES[index-1])

    def signature(self, stage):
        require(stage in self.seals, "missing seal " + stage)
        return self.seals[stage]["sha256"]

    def entry(self, stage, n):
        require(stage in self.seals, "seal not loaded " + stage)
        return self.seals[stage]["body"]["blocks"][self.schedule.index(n)]

    def verify_entry(self, stage, entry, n):
        require(type(entry) is dict and type(entry["number"]) is int and entry["number"] == n,
                "block order")
        schedule = self.schedule
        if stage == "seats":
            ids = entry["receipts"]
            require(set(ids) == set(unit.GATES[stage]) and all(valid_hash(v) for v in ids.values()),
                    "seat receipts")
            _, data = assignment(entry)
            bound = unit.binding(schedule.task("assign", n), schedule.experiment,
                                 {"visible": ids["visible"]}, None)
            require(ids["assign"] == digest([bound, data]), "allocation commitment")
            expected = seat_entry(n, entry["inputs"], ids, data)
        elif stage == "queues":
            seats = self.entry("seats", n)
            data = precise(seats)
            parents = {p: seats["receipts"][p] for p in unit.PARENTS["rank"]}
            bound = unit.binding(schedule.task("rank", n), schedule.experiment,
                                 parents, self.signature("seats"))
            expected = queue_entry(n, digest([bound, data]), data["decision"], entry["marginals"])
        else:
            require(stage == "paid", "wrong stage")
            decisions = self.entry("queues", n)
            rows = rebuild_payments(entry, decisions["members"], self.entry("seats", n)["inputs"])
            require(digest([row[:2] for row in entry["observations"]]) == decisions["marginals"],
                    "altered M marginal after queue seal")
            bound = unit.binding(schedule.task("audit", n), schedule.experiment,
                                 {"rank": decisions["source"]}, self.signature("queues"))
            expected = dict(number=n, source=digest([bound, rows]),
                            purchases=sum(map(len, rows.values())), observations=entry["observations"])
        require(canonical(entry) == canonical(expected), "unreproducible " + stage + " entry")

    def accept(self, stage, value, guard=lambda: None):
        require(stage in STAGES and STAGES.index(stage) == len(self.seals), "seal order")
        entries = value["body"]["blocks"]
        expected = document(self.schedule, stage, self.previous(stage), entries)
        require(set(value) == {"body", "sha256"} and value["sha256"] == expected["sha256"]
                and digest(value["body"]) == value["sha256"], "seal header " + stage)
        for n, item in zip(self.schedule.numbers, entries, strict=True):
            guard()
            self.verify_entry(stage, item, n)
        self.seals[stage] = value

    def load(self, directory: Path, through, guard=lambda: None):
        require(through in STAGES, "unknown seal")
        for stage in STAGES[:STAGES.index(through)+1]:
            path = directory / filename(stage)
            require(path.is_file() and path.resolve() == path, "missing or redirected seal " + stage)
            data = read(path)
            require(path.read_bytes() == (canonical(data)+"\n").encode("utf-8"),
                    "noncanonical seal " + stage)
            if stage in self.seals:
                require(canonical(data) == canonical(self.seals[stage]), "changed seal on disk")
            else:
                self.accept(stage, data, guard)
        return self

    def check_receipt(self, phase, number, checksum):
        """Check cached and freshly reproduced raw units against any existing seal."""
        if phase in unit.GATES["seats"] and "seats" in self.seals:
            expected = self.entry("seats", number)["receipts"][phase]
        elif phase == "rank" and "queues" in self.seals:
            expected = self.entry("queues", number)["source"]
        elif phase == "audit" and "paid" in self.seals:
            expected = self.entry("paid", number)["source"]
        else:
            return
        require(checksum == expected, "receipt conflicts with seal: " + phase)
