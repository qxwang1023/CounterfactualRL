"""Export and verify the sealed audit's sparse exact outcomes and separate cost ledger.

Outcome code runs only after the full M-side queue seal is available. An export
never replaces an existing public file. Clones can also rebuild a single block
in a disposable directory and compare every scientific digest.
"""
from __future__ import annotations

from argparse import ArgumentParser
from datetime import datetime
from hashlib import sha256
from math import fsum
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read, write
from tools import screen_batch as receipts
from tools import screen_seal as archive
from tools.screen_capture import scheduled_audits
from tools.screen_protocol import PHASES, POST, PRE, SUPPLEMENT
from tools.screen_rank import CLOCKS, HORIZONS, POSITIONS, RULES
from tools.screen_study import open_study
from tools.write_reference import require
from tools.write_runtime import batch, check_stop

OUTCOMES = "config/screen-outcomes.json"
COSTS = "config/screen-costs.json"
OUTCOME_FORMAT = "paid-write-outcomes/1"
COST_FORMAT = "paid-write-costs/1"
COLUMNS = ["slot", "first_action", "unequal_next_states", "first_reunion",
           "unequal_real", "unequal_simulated", "unequal_source"]


def envelope(body):
    return dict(body=body, sha256=digest(body))


def sparse(vector):
    return [[i, x] for i, x in enumerate(vector) if x]


def secondary_truth(rows):
    """Use differences on the same integer denominator as the public M column."""
    data = {str(h): sparse([v["gaps"][j] for v in rows]) for j, h in enumerate(HORIZONS) if h != 128}
    data.update({k: sparse([v[k] for v in rows]) for k in ("reverse", "independent", "placebo", "fresh")})
    data["first"] = [[i, *v["split"]] for i, v in enumerate(rows) if any(v["split"])]
    return data


def scientific_projection(n, cache, tags):
    def fetch(k, part=0):
        return cache[k, n, part][0]

    values = fetch("census")["rows"]
    paths = fetch("replica")["paths"]
    delta, separated = [], []
    for i, (row, path) in enumerate(zip(values, paths, strict=True)):
        mm, mr, rm, rr = row["values"]
        delta.append(mm-rr)
        if row["first"] is not None:
            separated.append([i, row["first"], *path])
        else:
            require(mm == mr and rm == rr and path == [0, None, 0, 0, 0], "unsplit shared draws")
    proofs = {k: [cache[k, n, j][1] for j in receipts.parts(k)] for k in POST if k in tags}
    result = dict(science=proofs, difference=sparse(delta), separated=separated)
    if "stress" in tags:
        result["secondary"] = secondary_truth(fetch("stress")["rows"])
    return result


def book(n, cache, tags):
    """Integer work counts. Each paid continuation is counted, including repeated slots."""
    def fetch(k, part=0):
        return cache[k, n, part][0]

    m, truth = fetch("visible")["rows"], fetch("census")["rows"]
    paid = fetch("audit")
    plan = scheduled_audits(fetch("order")["128"])
    require(all([r[0] for r in paid[k]] == plan[k] for k in plan), "audit accounting")
    seats = {k: len(v) for k, v in plan.items()}
    require(len({seats[k] for k in RULES}) == 1 and seats["sentinel"] <= 1, "unequal branch counts")
    matched_maps = {slot//3 for roster in plan.values() for slot in roster}
    maps = len(fetch("visible")["anchors"])
    require(POSITIONS == len(truth) == len(m) == maps*3, "incomplete cost census")
    checks = dict(maps=maps, positions=POSITIONS, factual_training_steps=6000*maps,
                  ordered_transitions_per_table=2*128*POSITIONS, first_writes_per_table=POSITIONS,
                  audited_branch_steps=128*sum(seats.values()), audit_recreated_maps=len(matched_maps),
                  audit_recreated_training_steps=6000*len(matched_maps),
                  census_branches=POSITIONS, census_R_steps=128*POSITIONS,
                  primary_rebuilt_maps=sum(fetch("original", j)["maps"] for j in receipts.parts("original")),
                  primary_rebuilt_positions=sum(fetch("original", j)["positions"] for j in receipts.parts("original")),
                  replica_rebuilt_positions=len(fetch("replica")["paths"]),
                  m_resets=sum(row["resets"] for row in m), r_resets=sum(row["resets"] for row in truth),
                  overflow_words=sum(row["extra"] for row in truth),
                  overflow_positions=sum(row["extra"] > 0 for row in truth),
                  positions_with_menu_changes=sum(bool(row["choices"]) for row in m),
                  unequal_menus=sum(len(row["choices"]) for row in m),
                  native_first_actions=sum(row["first"] is not None for row in truth),
                  secondary_positions=POSITIONS if "stress" in tags else 0)
    bills = {}
    for rule, slots in plan.items():
        prefix = sum(CLOCKS[i % 3] for i in slots)
        steps = len(slots)*128
        end = prefix+steps
        bills[rule] = dict(branches=len(slots), continuation_steps=steps, continuation_queries=steps,
                           continuation_updates=2*steps, steps_with_prefix=end, queries_with_prefix=end,
                           used_answers_with_prefix=end-len(slots), paid_discards=len(slots),
                           replay_writes=len(slots), updates_with_prefix=2*end,
                           r_resets=sum(v[4] for v in paid[rule]),
                           overflow_words=sum(v[3] for v in paid[rule]))
    error = max(fetch("original", j)["max_error"] for j in receipts.parts("original"))
    return dict(counts=checks, bills=bills, max_float_error=error)


def read_block(study, n, guard):
    require(study.seal and study.entries is not None, "outcomes need a complete first seal")
    cache = {}
    tags = [k for k in PHASES if n in study.numbers[k]]
    for k in tags:
        for j in receipts.parts(k):
            study.visit(k, n, j, guard, cache, verify=True)
    pre = {k: cache[k, n, 0] for k in PRE if k in tags}
    extra = ((pre["secondary_visible"][0], pre["secondary_order"][0]) if "stress" in tags else ())
    record = archive.commit_block(pre["visible"][0], pre["order"][0],
                                  {k: v[1] for k, v in pre.items()}, *extra)
    require(digest(record) == digest(study.entries[n]), "M record or queue changed")
    result = scientific_projection(n, cache, tags)
    charges = book(n, cache, tags)
    timers = []
    for (phase, i, part), (_, science, timing, fresh) in cache.items():
        require(i == n and not fresh, "unexpected receipt in evidence")
        path = receipts.path_for(study.folder(phase), study.key(phase, n, part))
        data = path.read_bytes()
        timers.append(dict(phase=phase, n=i, part=part, seconds=timing["seconds"],
                           start=timing["start"], end=timing["end"], peak_mib=timing["peak_mib"],
                           components=timing["components"], bytes=len(data), scientific=science,
                           raw=sha256(data).hexdigest()))
    return result, charges, timers


def total(rows):
    """Sum nested costs in deterministic input order, allowing an empty audit roster."""
    if not rows:
        return {}
    if isinstance(rows[0], dict):
        require(all(type(v) is dict for v in rows), "inconsistent cost columns")
        names = sorted(set().union(*(r.keys() for r in rows)))
        return {k: total([r[k] for r in rows if k in r]) for k in names}
    require(all(type(v) in (int, float) and v >= 0 for v in rows), "cost number")
    return sum(rows) if all(type(v) is int for v in rows) else fsum(rows)


def phase_cost(rows):
    require(bool(rows), "missing phase measurements")
    key = lambda stamp: datetime.fromisoformat(stamp).timestamp()
    require(all(key(x["end"]) >= key(x["start"]) for x in rows), "negative wall duration")
    return dict(timed_batches=len(rows), bytes=sum(v["bytes"] for v in rows),
                start=min((v["start"] for v in rows), key=key),
                end=max((v["end"] for v in rows), key=key),
                longest=max(v["seconds"] for v in rows), peak_mib=max(v["peak_mib"] for v in rows),
                measured_seconds=fsum(v["seconds"] for v in rows),
                components=total([v["components"] for v in rows]),
                raw_index=digest([[v["n"], v["part"], v["raw"]] for v in rows]),
                scientific_index=digest([[v["n"], v["part"], v["scientific"]] for v in rows]))


def build(study, progress=None):
    with batch(study.root):
        require(study.seal, "no precommitted queue")
        for k in PHASES:
            study.inventory(k, complete=True)
    rows, costs, timed = [], [], []
    for n in study.numbers["visible"]:
        with batch(study.root) as guard:
            result, bills, measures = read_block(study, n, guard)
            require(n == len(rows), "unexpected block sequence")
            rows.append(result)
            costs.append(bills)
            timed.extend(measures)
        if progress:
            progress(n, digest(result), guard.elapsed(), guard.peak)
    with batch(study.root):
        phases = {k: phase_cost([x for x in timed if x["phase"] == k]) for k in PHASES}
        require(all(v["timed_batches"] == len(study.numbers[k])*len(receipts.parts(k))
                    for k, v in phases.items()), "incomplete audit timers")
        counts = total([v["counts"] for v in costs])
        require(counts["positions"] == counts["primary_rebuilt_positions"] ==
                counts["replica_rebuilt_positions"] == POSITIONS*len(rows), "cold verification coverage")
        summary = dict(counts=counts, bills=total([v["bills"] for v in costs]),
                       max_float_error=max(v["max_float_error"] for v in costs))
        outcomes = envelope(dict(schema=OUTCOME_FORMAT, registration=study.signature, seal=study.seal,
                                 separated_columns=COLUMNS, blocks=rows, checks=summary))
        clock = envelope(dict(schema=COST_FORMAT, outcomes=outcomes["sha256"], phases=phases,
                              batches=len(timed), bytes=sum(v["bytes"] for v in timed),
                              peak_mib=max(v["peak_mib"] for v in timed),
                              longest=max(v["seconds"] for v in timed),
                              measured_seconds=fsum(v["seconds"] for v in timed)))
    return outcomes, clock


def packet(path):
    require(path.is_file() and path.resolve() == path, "missing local public evidence")
    doc = read(path)
    require(set(doc) == {"body", "sha256"} and digest(doc["body"]) == doc["sha256"]
            and path.read_bytes() == (canonical(doc)+"\n").encode("utf-8"), "invalid evidence envelope")
    return doc


def official(study, *, export=False, progress=None):
    study.connect()
    data, meter = build(study, progress)
    files = [(ROOT / OUTCOMES, data), (ROOT / COSTS, meter)]
    with batch(study.root):
        for path, doc in files:
            require(path.resolve() == path, "unsafe export path")
            if path.exists():
                require(packet(path)["sha256"] == doc["sha256"], "existing evidence disagrees")
        for path, doc in files:
            if export and not path.exists():
                write(path, doc)
            require(packet(path)["sha256"] == doc["sha256"], "receipts differ from publication")
    return dict(outcomes=data["sha256"], costs=meter["sha256"], batches=meter["body"]["batches"],
                verified=data["body"]["checks"]["counts"]["positions"])


def replay(number, progress=None):
    """Cold data from the original inputs. Never copy raw runs into a clone."""
    base = ROOT / ".local"
    base.mkdir(exist_ok=True)
    require(base.resolve() == base, "non-local scratch directory")
    with TemporaryDirectory(dir=base, prefix="screen-check-") as scratch:
        test = Path(scratch).resolve()
        require(test.parent == base, "scratch path changed")
        study = open_study(test, train=True)
        require(type(number) is int and number in study.numbers["visible"], "unknown block")
        for phase in PHASES:
            if phase in SUPPLEMENT and number not in study.numbers[phase]:
                continue
            check_stop()
            if phase == "audit":
                study.connect()
            study.run(phase, number=number, progress=progress)
        with batch(test) as guard:
            result, counts, timers = read_block(study, number, guard)
            # Outcome evidence is opened only after the reconstruction is finished.
            expected = packet(ROOT / OUTCOMES)["body"]
            require(expected["schema"] == OUTCOME_FORMAT and expected["registration"] == study.signature
                    and expected["seal"] == study.seal, "wrong cohort")
            require(digest(result) == digest(expected["blocks"][number]), "cold outcome mismatch")
            return dict(block=number, sha256=digest(result), positions=counts["counts"]["positions"],
                        checks=len(timers), phases=sorted(result["science"]))


def main():
    parser = ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--export", action="store_true", help="create missing public files from all local units")
    actions.add_argument("--verify", action="store_true", help="compare all raw receipts to public evidence")
    actions.add_argument("--replay", type=int, help="independently retrain one block, no local receipts needed")
    args = parser.parse_args()
    check_stop()
    if args.replay is not None:
        result = replay(args.replay)
    else:
        result = official(open_study(), export=args.export)
    print(canonical(result))


if __name__ == "__main__":
    main()
