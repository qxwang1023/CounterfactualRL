"""Portable queue commitment. This file never reads a truth table."""
from __future__ import annotations

from lab.storage import canonical, digest, read
from lab.world import ROOT
from tools import screen_rank as rank
from tools.screen_capture import projected, valid_hash, validate_capture
from tools.screen_dispatch import ordered_ids, prepare, public_row
from tools.screen_protocol import PRE, SEAL
from tools.write_reference import require

SCHEMA = "blind-audit-queues/1"


def compress(data):
    """Sparse exact signed differences and unequal ordered menus, in block coordinates."""
    validate_capture(data, extended=len(data["horizons"]) > 1)
    gaps = {}
    for h in data["horizons"]:
        gaps[str(h)] = [[i, row["gap"]] for i, row in enumerate(projected(data, h)) if row["gap"]]
    choices = [[i, row["choices"]] for i, row in enumerate(data["rows"]) if row["choices"]]
    return dict(gaps=gaps, choices=choices)


def sparse(rows):
    require(type(rows) is list and len(rows) <= rank.POSITIONS, "sparse vector")
    result = {}
    previous = -1
    for row in rows:
        require(type(row) is list and len(row) == 2, "sparse row")
        index, value = row
        require(type(index) is int and previous < index < rank.POSITIONS and value, "sparse order")
        result[index] = value
        previous = index
    return result


def restore(features, h, *, extended=False):
    horizons = rank.HORIZONS if extended else (128,)
    require(set(features) == {"gaps", "choices"} and h in horizons and
            set(features["gaps"]) == {str(k) for k in horizons}, "sealed feature schema")
    gaps = sparse(features["gaps"][str(h)])
    changes = sparse(features["choices"])
    rows = []
    for i in range(rank.POSITIONS):
        values = changes.get(i, [])
        # Validate beyond-h decisions separately before cutting the packet.
        if extended:
            public_row(i, 0, values, horizons[-1])
            values = [a for a in values if a[0] <= h]
        rows.append(public_row(i, gaps.get(i, 0), values, h))
    return rows


def commit_block(primary, queues, identities, extended=None, other=None):
    order = queues["128"]
    item = dict(receipts=identities, inputs=compress(primary), queues={"128": digest(order)},
                selected={k: ordered_ids(order, k) for k in rank.RULES})
    if extended is not None:
        item["secondary"] = compress(extended)
        item["queues"].update({tag: digest(result) for tag, result in other.items()})
    return item


def manifest(signature, entries):
    body = dict(schema=SCHEMA, registration=signature, blocks=entries)
    return dict(body=body, sha256=digest(body))


def check(doc, selection, signature):
    body = doc["body"]
    require(set(doc) == {"body", "sha256"} and digest(body) == doc["sha256"] and
            set(body) == {"schema", "registration", "blocks"} and body["schema"] == SCHEMA and
            body["registration"] == signature, "selection seal digest or registration")
    require(type(body["blocks"]) is list and
            len(body["blocks"])*rank.BLOCK == len(selection["training"]), "seal coverage")
    for n, item in enumerate(body["blocks"]):
        extra = n in selection["secondary_blocks"]
        columns = {"receipts", "inputs", "queues", "selected"}
        require(set(item) == (columns | {"secondary"} if extra else columns), "seal columns")
        tags = {"128"}
        if extra:
            tags |= {"reverse", *(str(h) for h in rank.HORIZONS)}
        require(set(item["queues"]) == tags and set(item["selected"]) == set(rank.RULES),
                "all sealed settings and rules")
        for seats in item["selected"].values():
            require(type(seats) is list and rank.integers(seats, len(seats))
                    and len(seats) == len(set(seats)) <= rank.POSITIONS//10
                    and all(0 <= s < rank.POSITIONS for s in seats), "invalid selection")
        require(set(item["receipts"]) == (set(PRE) if extra else {"visible", "order"}) and
                all(valid_hash(x) for x in (*item["receipts"].values(), *item["queues"].values())),
                "seal receipt inventory")
    return body["blocks"], doc["sha256"]


def published(selection, signature, path=ROOT / SEAL):
    require(path.is_file() and path.resolve() == path, "no sealed prospective queues")
    doc = read(path)
    require(path.read_bytes() == (canonical(doc)+"\n").encode("utf-8"), "noncanonical seal")
    return check(doc, selection, signature)


def recover(number, entry, tag="128"):
    """Recompute every rank, exact score, tie and budget from the public features."""
    h = 128 if tag == "reverse" else int(tag)
    extended = tag not in ("128", "reverse")
    features = entry["secondary"] if extended else entry["inputs"]
    rows = restore(features, h, extended=extended)
    if tag == "reverse":
        require(restore(entry["secondary"], 128, extended=True) == rows, "long tape changed primary input")
    order, packet = prepare(number, rows, h, reverse=tag == "reverse")
    result = dict(packet=digest(packet), permutation=order, lotteries=packet["lotteries"],
                  decision=rank.decide(packet))
    require(digest(result) == entry["queues"][tag], "unreproducible queue or lottery")
    if tag == "128":
        require(digest(entry["selected"]) == digest({k: ordered_ids(result, k) for k in rank.RULES}),
                "published selections")
    return result, rows
