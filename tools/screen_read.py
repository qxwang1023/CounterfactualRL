"""Read the public evidence. Rebuild every blind decision before attaching any outcome."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from math import isclose
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.screen_stats import eligible, large_effect
from lab.storage import canonical, digest
from tools import screen_evidence as evidence
from tools import screen_rank as rank
from tools import screen_seal as archive
from tools.screen_batch import parts
from tools.screen_capture import scheduled_audits, valid_hash
from tools.screen_protocol import PHASES, POST, PRE, SUPPLEMENT, registered
from tools.screen_visible import risk
from tools.write_reference import require

SLOTS = range(rank.POSITIONS)


def denominator(i):
    return rank.DENOMINATORS[i % 9 // 3]


def ratio(x):
    if type(x) is int:
        return Fraction(x)
    a, b = x.split("/")
    return Fraction(int(a, 16), int(b, 16))


@dataclass(frozen=True, slots=True)
class Queue:
    number: int
    tag: str
    horizon: int
    pool: tuple
    gap: tuple
    menus: tuple
    scores: dict
    orders: dict
    sentinel: tuple

    def selected(self, rule, percent=10):
        require(type(percent) is int and percent in rank.RATES, "unregistered rate")
        return self.orders[rule][:len(self.pool)*percent//100]


@dataclass(frozen=True, slots=True)
class Observed:
    queue: Queue
    delta: tuple
    positive: frozenset
    first: tuple | None
    paths: dict | None = None


@dataclass(slots=True)
class Panels:
    main: list
    diagnostic: dict
    counts: dict
    phases: dict
    identification: dict


def decode_queue(n, entry, tag):
    """Use no outcome archive here. Validate the menus by a different counting algorithm."""
    packed, rows = archive.recover(n, entry, tag)
    d, inverse = packed["decision"], packed["permutation"]
    horizons = 128 if tag == "reverse" else int(tag)
    gaps = tuple(r["gap"] for r in rows)
    menus = tuple(r["choices"] for r in rows)
    pool = tuple(i for i in SLOTS if eligible(gaps[i], denominator(i)))
    anonymous = [inverse[i] for i in d["pool"]]
    require(sorted(anonymous) == list(pool), "incorrect prospective pool")
    scores = {k: dict(zip(anonymous, v, strict=True)) for k, v in d["scores"].items()}
    orders = {k: tuple(inverse[i] for i in order) for k, order in d["orders"].items()}
    for i in pool:
        p = risk(rows[i]["step"], menus[i], reverse=tag == "reverse")
        require(ratio(scores["split"][i]) == p and scores["possible"][i] == int(p > 0) and
                ratio(scores["weighted"][i]) == p*rank.WEIGHTS[i % 9], "independent menu recount")
    sentinel = tuple(scheduled_audits(packed)["sentinel"]) if tag == "128" else ()
    return Queue(n, tag, horizons, pool, gaps, menus, scores, orders, sentinel)


def margins(pairs):
    values = archive.sparse(pairs)
    full = tuple(values.get(i, 0) for i in SLOTS)
    require(all(type(x) is int and abs(x) <= denominator(i) for i, x in enumerate(full)),
            "online margins")
    return full


def check_lag(value, limit):
    return value is None or type(value) is int and 1 <= value <= limit


def read_paths(rows):
    require(type(rows) is list and len(rows) <= rank.POSITIONS, "path vector")
    prior, paths = -1, {}
    for row in rows:
        require(type(row) is list and len(row) == len(evidence.COLUMNS), "path columns")
        i, first, apart, reunion, real, simulated, source = row
        require(type(i) is int and prior < i < rank.POSITIONS and first is not None and
                check_lag(first, 128) and check_lag(reunion, 128), "path order or timing")
        require(all(type(x) is int and 0 <= x <= 129-first for x in (apart, real, simulated, source))
                and real >= 1 and simulated <= source and (reunion is None or apart and reunion > first),
                "impossible post-split counts")
        prior, paths[i] = i, tuple(row[1:])
    return paths


def attach(q, delta, *, first=None, paths=None):
    """Only joint couplings can invoke the action support result."""
    require(len(delta) == rank.POSITIONS, "missing outcomes")
    if first is not None:
        require(len(first) == rank.POSITIONS, "missing first-action checks")
        for i, h in enumerate(first):
            if h is None:
                require(delta[i] == q.gap[i], "no split yet D differs from F_M")
            else:
                change = [item for item in q.menus[i] if item[0] == h]
                require(check_lag(h, q.horizon) and len(change) == 1 and
                        risk(rank.CLOCKS[i % 3], change, reverse=q.tag == "reverse") > 0,
                        "split at an impossible decision")
    targets = frozenset(i for i in q.pool if large_effect(delta[i], denominator(i)))
    if first is not None:
        require(all(q.scores["possible"][i] == 1 for i in targets), "miss with zero split risk")
    return Observed(q, delta, targets, first, paths)


def secondary(queues, records, main):
    require(set(records) == {"16", "64", "256", "512", "reverse", "first", "independent",
                             "placebo", "fresh"}, "secondary fields")
    firsts = [[None]*rank.POSITIONS for _ in range(3)]
    prior = -1
    for row in records["first"]:
        require(type(row) is list and len(row) == 4 and any(row[1:]), "secondary split columns")
        i, *lags = row
        require(type(i) is int and prior < i < rank.POSITIONS, "secondary split order")
        for h, limit, column in zip(lags, (512, 128, 128), firsts, strict=True):
            require(check_lag(h, limit), "secondary split time")
            column[i] = h
        prior = i
    result = {}
    for h in rank.HORIZONS:
        first = tuple(v if v and v <= h else None for v in firsts[0])
        if h == 128:
            require(first == main.first, "short/long outcome clocks")
            result["128"] = main
        else:
            result[str(h)] = attach(queues[str(h)], margins(records[str(h)]), first=first)
    result["reverse"] = attach(queues["reverse"], margins(records["reverse"]), first=tuple(firsts[1]))
    independent, placebo, fresh = (margins(records[k]) for k in ("independent", "placebo", "fresh"))
    require(all(i == p+f for i, p, f in zip(independent, placebo, fresh, strict=True)),
            "independent-R placebo decomposition")
    # The fresh pair's split times concern its own M. They cannot certify an
    # original-M-versus-fresh-R split, or support p=0 pruning on the original M.
    result["independent"] = attach(main.queue, independent)
    result["placebo"] = attach(main.queue, placebo)
    return result


def check_ledger(main, outcome, meter, clocks):
    checks = outcome["checks"]
    require(set(checks) == {"counts", "bills", "max_float_error"}
            and 0 <= checks["max_float_error"] <= 1e-12, "reconstruction accuracy")
    seen = Counter()
    audit_maps = 0
    roster = {k: [] for k in (*rank.RULES, "sentinel")}
    for b in main:
        q = b.queue
        maps = set()
        for rule in roster:
            chosen = q.sentinel if rule == "sentinel" else q.selected(rule)
            roster[rule].extend(chosen)
            maps.update(i//3 for i in chosen)
        audit_maps += len(maps)
        seen.update(native_first_actions=len(b.paths), unequal_menus=sum(map(len, q.menus)),
                    positions_with_menu_changes=sum(map(bool, q.menus)))
    require(set(checks["bills"]) == set(roster), "audit roles")
    for rule, selected in roster.items():
        n = len(selected)
        end = sum(rank.CLOCKS[i % 3]+128 for i in selected)
        expected = dict(branches=n, continuation_steps=128*n, continuation_queries=128*n,
                        continuation_updates=256*n, steps_with_prefix=end, queries_with_prefix=end,
                        used_answers_with_prefix=end-n, paid_discards=n, replay_writes=n,
                        updates_with_prefix=2*end)
        real = checks["bills"][rule]
        require(set(real) == set(expected) | {"r_resets", "overflow_words"} and
                all(type(x) is int and x >= 0 for x in real.values()) and
                real["r_resets"] <= 128*n and all(real[k] == v for k, v in expected.items()),
                "paid audit ledger")
    n = len(main)*rank.POSITIONS
    seen.update(maps=n//3, positions=n, factual_training_steps=2000*n, ordered_transitions_per_table=256*n,
                first_writes_per_table=n, audited_branch_steps=128*sum(map(len, roster.values())),
                audit_recreated_maps=audit_maps, audit_recreated_training_steps=6000*audit_maps,
                census_branches=n, census_R_steps=128*n, primary_rebuilt_maps=n//3,
                primary_rebuilt_positions=n, replica_rebuilt_positions=n,
                secondary_positions=len(clocks["stress"])*rank.POSITIONS)
    counts = checks["counts"]
    require(set(counts) == set(seen) | {"m_resets", "r_resets", "overflow_words", "overflow_positions"}
            and all(type(x) is int and x >= 0 for x in counts.values())
            and all(counts[k] == v for k, v in seen.items())
            and max(counts["m_resets"], counts["r_resets"]) <= 128*n
            and counts["overflow_positions"] <= min(n, counts["overflow_words"]), "census work")
    phases = meter["phases"]
    require(set(phases) == set(PHASES) and meter["batches"] == sum(map(len, clocks.values()))
            and meter["bytes"] == sum(x["bytes"] for x in phases.values())
            and isclose(meter["measured_seconds"], sum(x["measured_seconds"] for x in phases.values()),
                        rel_tol=1e-12), "meter totals")
    for k, group in clocks.items():
        p = phases[k]
        require(p["timed_batches"] == len(group) and p["scientific_index"] == digest(group) and
                valid_hash(p["raw_index"]) and 0 < p["longest"] < 150 and 0 < p["peak_mib"] < 850 and
                p["longest"] <= p["measured_seconds"] <= 150*len(group), "phase index or bounds")
    require(meter["longest"] == max(x["longest"] for x in phases.values()) and
            meter["peak_mib"] == max(x["peak_mib"] for x in phases.values()), "meter extremes")
    # Original collection is prospective across the *entire* panel. A cold
    # one-block replay on an existing seal need not reproduce wall times.
    pre = max(datetime.fromisoformat(phases[k]["end"]) for k in PRE)
    post = min(datetime.fromisoformat(phases[k]["start"]) for k in POST)
    require(pre <= post, "online collection predates final queue inputs")


def read_panels(entries, signature, seal, outcome_doc, meter_doc, *, guard=lambda: None):
    out, times = outcome_doc["body"], meter_doc["body"]
    require(set(out) == {"schema", "registration", "seal", "separated_columns", "blocks", "checks"}
            and out["schema"] == evidence.OUTCOME_FORMAT and out["registration"] == signature
            and out["seal"] == seal and out["separated_columns"] == evidence.COLUMNS
            and len(out["blocks"]) == len(entries), "public cohort")
    require(times["schema"] == evidence.COST_FORMAT and times["outcomes"] == digest(out)
            == outcome_doc["sha256"] and meter_doc["sha256"] == digest(times), "cost linkage")
    main, diagnostics = [], {}
    clocks = {k: [] for k in PHASES}
    for n, (entry, block) in enumerate(zip(entries, out["blocks"], strict=True)):
        guard()
        extra = "secondary" in entry
        require(set(block) == {"science", "difference", "separated"} | ({"secondary"} if extra else set())
                and set(block["science"]) == {k for k in POST if extra or k not in SUPPLEMENT},
                "online evidence columns")
        queues = {k: decode_queue(n, entry, k) for k in entry["queues"]}
        for k in PHASES:
            if k in SUPPLEMENT and not extra:
                continue
            values = [entry["receipts"][k]] if k in PRE else block["science"][k]
            require(len(values) == len(parts(k)) and all(valid_hash(x) for x in values), "block proof coverage")
            clocks[k].extend([n, j, sha] for j, sha in enumerate(values))
        paths = read_paths(block["separated"])
        first = tuple(paths[i][0] if i in paths else None for i in SLOTS)
        observed = attach(queues["128"], margins(block["difference"]), first=first, paths=paths)
        main.append(observed)
        if extra:
            scenes = secondary(queues, block["secondary"], observed)
            for k, v in scenes.items():
                diagnostics.setdefault(k, []).append(v)
    check_ledger(main, out, times, clocks)
    ids = dict(registration=signature, seal=seal, outcomes=outcome_doc["sha256"], costs=meter_doc["sha256"])
    return Panels(main, diagnostics, out["checks"], times, ids)


def load(guard=lambda: None):
    _, d, signature = registered()
    entries, seal = archive.published(d["chosen"], signature)
    return read_panels(entries, signature, seal, evidence.packet(ROOT / evidence.OUTCOMES),
                       evidence.packet(ROOT / evidence.COSTS), guard=guard)


if __name__ == "__main__":
    from tools.write_runtime import batch
    with batch() as guard:
        study = load(guard)
        print(canonical(dict(inputs=study.identification, counts=study.counts)))
