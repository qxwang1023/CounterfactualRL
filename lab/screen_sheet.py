"""Build the decision side of the offline reader without any outcome files."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from .screen_wire import ALPHABET, pack
from .storage import canonical, digest, read

ROOT = Path(__file__).resolve().parents[1]
FORMAT = "prospective-audit-sheet/1"
COMMITMENT = "config/screen-reader-lock.json"


def sheet(root=ROOT):
    """Retain all exact M-only inputs and a compact check on each complete order."""
    from tools import screen_rank as rank, screen_seal as archive
    from tools.screen_protocol import LOCK, SEAL
    from tools.write_reference import require

    lock = read(root/LOCK)
    registration = lock["signature"]
    require(digest(lock["design"]) == registration, "changed registration")
    entries, seal = archive.published(lock["design"]["chosen"], registration, root/SEAL)
    require(len(entries) == 512, "incomplete cohort")
    blocks, totals = [], Counter()
    for n, entry in enumerate(entries):
        if (root/"STOP_REQUESTED").exists():
            raise RuntimeError("stopped before rendering the next block")
        ranked, rows = archive.recover(n, entry)
        inputs = pack(rows, ranked["permutation"], ranked["lotteries"])
        decision = ranked["decision"]
        totals.update(positions=len(rows), eligible=len(decision["pool"]), seats=decision["k"]["10"])
        visible = ranked["permutation"]
        orders = ["".join(ALPHABET[visible[j]] for j in decision["orders"][key]) for key in rank.RULES]
        blocks.append(dict(input=inputs, orders=orders, seal=entry["queues"]["128"]))
    return dict(schema=FORMAT, registration=registration, seal=seal, rules=list(rank.RULES),
                rates=list(rank.RATES), totals=dict(totals), blocks=blocks)


def reallocations(data):
    """A label-free upper bound on the difference in hit counts.

    Shared seats cancel. Each replaced seat can change the total by at most
    one. Here the alternative uses just the support flag and the same weights.
    """
    i, j = (data["rules"].index(name) for name in ("weighted", "weighted_flag"))
    result = {}
    for percent in data["rates"]:
        seats = changed = different = 0
        for block in data["blocks"]:
            full, flag = block["orders"][i], block["orders"][j]
            k = len(full)*percent//100
            left, right = set(full[:k]), set(flag[:k])
            if len(left) != k or len(right) != k:
                raise ValueError("unexpected repeated seat")
            seats += k
            different += int(left != right)
            changed += len(left-right)
        result[str(percent)] = dict(seats=seats, changed=changed, different_blocks=different)
    return result


def declaration(data):
    """A commitment to the visible packet, independent of any labels or example roles."""
    body = dict(schema="audit-initial-view/1", registration=data["registration"], seal=data["seal"],
                packet=digest(data), blocks=len(data["blocks"]), totals=data["totals"],
                decisions=len(data["blocks"])*len(data["rules"])*len(data["rates"]),
                weighted_flag_replacements=reallocations(data),
                initial=dict(block=0, rule="weighted", percent=10, focus="first-ranked", reveal=False))
    return dict(body=body, sha256=digest(body))


def confirm(data, root=ROOT):
    doc = read(root/COMMITMENT)
    if canonical(doc) != canonical(declaration(data)):
        raise ValueError("the initial decision packet differs from its pre-outcome commitment")
    return doc["body"]


if __name__ == "__main__":
    print(canonical(confirm(sheet())))
