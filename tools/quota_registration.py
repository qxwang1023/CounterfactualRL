"""Record the prospective 024 cohort. Normal CLI use only verifies an existing lock."""
from __future__ import annotations

import argparse
from datetime import datetime
from fractions import Fraction
from math import sqrt
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab.storage import canonical, digest, read
from lab.world import ROOT
from tools import quota_protocol as protocol
from tools.quota_blind import TICKETS, lottery
from tools.write_reference import require

PREVIOUS = "acd1d2de8f2d5ba8085d2cf54077f1ed64c387d9"
PILOT = "752f9f6a14fdaa2852b7911f5aaaa87ae43e624b"
SCHEMA = "quota-registration/1"


def tickets(blocks):
    """Commit every row ticket and the hashes of all other permutations."""
    require(type(blocks) is int and 0 < blocks <= 2048, "invalid block count")
    hashes = {}
    for tag in TICKETS:
        values = [lottery(n, tag) for n in range(blocks)]
        hashes[tag] = digest(values)
        if tag == "blind":
            blind = values
    return dict(blind=blind, by_tag=hashes)


def planning(blocks):
    """Use only the historical held-out paired residuals."""
    dev = read(ROOT / protocol.DEVELOPMENT)["body"]
    data = dev["planning"]
    fit = data["options"][data["comparison"]]
    counts = fit["counts"]
    n = sum(v for _, v in counts)
    k = Fraction(dev["reference"]["seats"], n)
    mean = Fraction(sum(x*v for x, v in counts), n)
    residual = sum(v*(x-mean)**2 for x, v in counts)/(n-1)
    require(n == data["historical_blocks"] == 512 and k == 3
            and residual == Fraction(fit["residual_variance"]), "development variance")
    se = 100 * sqrt(float(residual)/blocks) / float(k)
    return dict(historical_blocks=n, mean_seats=str(k), residual_variance=str(residual),
                projected_seats=int(k*blocks),
                projected_targets=float(Fraction(dev["reference"]["targets"]*blocks, n)),
                se_per_100=round(se, 6), detectable_per_100=round(2.802*se, 6))


def provenance(revision, measured_at, locked_at, used_bytes):
    require(type(revision) is str and re.fullmatch("[0-9a-f]{40}", revision)
            and revision not in (PREVIOUS, PILOT), "source revision")
    start, end = (datetime.fromisoformat(x) for x in (measured_at, locked_at))
    require(start.utcoffset() is not None and end.utcoffset() == start.utcoffset()
            and end.utcoffset().total_seconds() == 28800 and start <= end, "registration clock")
    require(type(used_bytes) is int and 0 < used_bytes < 250_000_000, "metered growth")
    return dict(baseline=PREVIOUS, pilot=PILOT, source=revision, measured_at=measured_at,
                locked_at=locked_at, used_at_sizing_bytes=used_bytes)


def build(*, metered, revision, measured_at, locked_at, used_bytes, seconds):
    """Construct from precommitted inputs and timing receipts. Does not write files."""
    _, s = protocol.inputs()
    who = provenance(revision, measured_at, locked_at, used_bytes)
    identity = protocol.pilot_identity(train=True)
    costs = protocol.measured(metered["receipts"])
    require(canonical(metered) == canonical(dict(pilot_hash=digest(identity),
            costs=costs, receipts=metered["receipts"])), "pilot data mismatch")
    remaining = s["disk"]["project_increment_bytes"] - used_bytes
    choice = protocol.allocation(s, costs, remaining, seconds)
    count = choice["blocks"]
    design = dict(schema=SCHEMA, provenance=who, python=identity["python"],
                  inputs=protocol.source_hashes(protocol.REGISTRATION_INPUTS),
                  pilot=identity, **metered, chosen=choice, planning=planning(count),
                  training_hash=digest(choice["training"]), tickets=tickets(count))
    return dict(design=design, signature=digest(design))


def verify(*, train=False, raw_pilot=False):
    p, d, signature = protocol.registered(train=train)
    _, s = protocol.inputs()
    require(set(d) == {"schema", "provenance", "inputs", "pilot", "pilot_hash", "receipts",
            "costs", "chosen", "python", "planning", "training_hash", "tickets"}, "lock fields")
    who = d["provenance"]
    expected = provenance(who["source"], who["measured_at"], who["locked_at"],
                          who["used_at_sizing_bytes"])
    require(canonical(who) == canonical(expected), "source versions")
    c = d["chosen"]
    require(c["available_bytes"] + who["used_at_sizing_bytes"] == s["disk"]["project_increment_bytes"]
            and c["available_seconds"] <= s["clock"]["formal_seconds"], "allowance changed")
    require(canonical(d["planning"]) == canonical(planning(c["blocks"]))
            and d["training_hash"] == digest(c["training"])
            and canonical(d["tickets"]) == canonical(tickets(c["blocks"])), "cohort or ticket changed")
    path = ROOT / protocol.LOCK
    require(path.read_bytes() == (canonical(dict(design=d, signature=signature))+"\n").encode("utf-8"),
            "registration encoding")
    if raw_pilot:
        from tools.quota_pilot import measure
        require(canonical(measure(verify=True)) == canonical(
            {k: d[k] for k in ("pilot_hash", "receipts", "costs")}), "raw timing reconstruction")
    return p, d, signature


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw-pilot", action="store_true", help="also inspect local timing receipts")
    args = cli.parse_args()
    _, d, signature = verify(raw_pilot=args.raw_pilot)
    c = d["chosen"]
    print(f"{c['blocks']} blocks, {len(c['training'])} training seeds "
          f"({c['training'][0]}..{c['training'][-1]}), {d['planning']['detectable_per_100']:.3f}"
          " per 100 approximate planning difference")
    print("registration", signature)


if __name__ == "__main__":
    main()
