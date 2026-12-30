"""024 reader input for the two decisions. No training IDs or paid results."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as F
from pathlib import Path

from .screen_wire import encode
from .storage import canonical, digest, read

ROOT = Path(__file__).resolve().parents[1]
COMMITMENT = "config/quota-reader-lock.json"
FORMAT = "quota-sheet/1"


def require(value, message):
    if not value:
        raise ValueError("quota sheet: "+message)


def checked(root, name):
    """Reject spliced or noncanonical inputs, including repeated JSON keys."""
    path = root / name
    require(path.is_file() and path.resolve() == path and path.stat().st_nlink == 1, "path "+name)
    doc = read(path)
    require(type(doc) is dict and set(doc) == {"body", "sha256"} and doc["sha256"] == digest(doc["body"])
            and path.read_bytes() == (canonical(doc)+"\n").encode("utf-8"), "evidence "+name)
    return doc


def model(root):
    from tools import quota_rank as rank
    item = read(root/"config/quota-development.json")
    require(item["sha256"] == digest(item["body"]) and item["body"]["use_slope"] is True,
            "historical weights")
    data = item["body"]["model"]
    counts = data["counts"]
    require(len(counts) == 9 and tuple(F(t, e) for e, p, t in counts) == rank.UPDATED
            and tuple(F(t+1, p+16) for e, p, t in counts) == rank.BASE
            and str(rank.SLOPE) == data["slope"], "published priorities")
    return dict(counts=counts, slope=data["slope"])


def pack(number, rows, assignment, decisions):
    """Transport all visible evidence in anonymous order. The order itself breaks ties."""
    from tools import quota_blind as controller
    from tools import quota_rank as rank
    from tools.screen_capture import valid_hash
    rank.validate_rows(rows)
    require(valid_hash(decisions), "decision identifier")
    blind = controller.lottery(number, "blind")
    gaps, changes = [], []
    for j, i in enumerate(blind):
        row = rows[i]
        require(i % 9 == 3*row["map"]+controller.TICKS.index(row["step"]), "scene alignment")
        if row["gap"]:
            gaps.append([j, str(row["gap"])])
        if row["choices"]:
            changes.append([j, [a[:] for a in row["choices"]]])
    return dict(layers="".join(str(i % 9) for i in blind), gaps=gaps, changes=changes,
                scenes="".join(map(str, controller.lottery(number, "scene"))),
                within=encode(controller.lottery(number, "within")),
                random=encode(controller.lottery(number, "random")),
                assignment=digest(assignment), decision=decisions)


def assemble(seat_file, queue_file, history, *, offset=0, guard=lambda: None):
    """Make the browser input with only the first two gates and the frozen coefficients."""
    from tools import quota_seal as seal, quota_rank as rank
    from tools.screen_capture import valid_hash
    require(all(type(item) is dict and set(item) == {"body", "sha256"}
                and item["sha256"] == digest(item["body"]) for item in (seat_file, queue_file)),
            "gate signatures")
    a, b = (x["body"] for x in (seat_file, queue_file))
    header = {"schema", "registration", "experiment", "previous", "blocks"}
    require(set(a) == set(b) == header and a["schema"] == "quota-seats/1" and a["previous"] is None
            and b["schema"] == "quota-queues/1" and b["previous"] == seat_file["sha256"]
            and all(a[k] == b[k] and valid_hash(a[k]) for k in ("registration", "experiment"))
            and a["blocks"] and len(a["blocks"]) == len(b["blocks"]), "gate identity")
    blocks, total, budgets = [], Counter(), Counter()
    for n, (earlier, later) in enumerate(zip(a["blocks"], b["blocks"], strict=True), offset):
        guard()
        require(type(earlier["number"]) is type(later["number"]) is int
                and earlier["number"] == n == later["number"]
                and set(earlier) == {"number", "inputs", "receipts", "budgets", "quotas"}
                and set(later) == {"number", "decision", "source", "marginals", "members"}, "gate fields")
        rows, assignment = seal.assignment(earlier)
        value = assignment["allocation"]
        require(canonical([value["seats"], value["quotas"]]) ==
                canonical([earlier["budgets"], earlier["quotas"]]),
                "inconsistent first stage")
        packet = pack(n, rows, value, later["decision"])
        blocks.append(packet)
        budgets.update(value["seats"])
        total.update(positions=len(rows), eligible=sum(v >= 0 for v in value["codes"]),
                     flagged=sum(v >= 0 and v % 2 == 1 for v in value["codes"]))
    return dict(schema=FORMAT, registration=a["registration"], experiment=a["experiment"],
                seats=seat_file["sha256"], queues=queue_file["sha256"], model=history,
                rules=list(rank.RULES), rates=list(rank.RATES), blocks=blocks,
                totals=dict(**total, budgets=dict(budgets)))


def sheet(root=ROOT, *, count=1280, offset=0, guard=lambda: None):
    first = checked(root, "config/quota-seats.json")
    second = checked(root, "config/quota-queues.json")
    require(len(first["body"]["blocks"]) == count, "expected every block")
    return assemble(first, second, model(root), offset=offset, guard=guard)


def declaration(packet):
    """Commit the portable M-only bytes separately from the later reveal."""
    count = len(packet["blocks"])
    contents = dict(schema="quota-reader-lock/1", packet=digest(packet),
                    registration=packet["registration"], experiment=packet["experiment"],
                    seats=packet["seats"], queues=packet["queues"], totals=packet["totals"],
                    blocks=count, complete_orders=count*len(packet["rules"]),
                    prefixes=count*len(packet["rules"])*len(packet["rates"]))
    return dict(body=contents, sha256=digest(contents))


def confirm(packet, root=ROOT):
    doc = checked(root, COMMITMENT)
    require(canonical(doc) == canonical(declaration(packet)), "different initial view")
    return doc
