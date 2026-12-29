"""Check the fixed-case sensitivity to changing one compatible pair, without training."""
from __future__ import annotations

from argparse import ArgumentParser
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import canonical, digest, read
from lab.world import Board, Pose, State, legal
from tools import screen_evidence, screen_reassign
from tools.write_reference import require
from tools.write_runtime import batch

PLAN = "config/screen-witness-plan.json"
FILE = "config/screen-witness.json"
CODE = ("tools/screen_witness.py", "tools/check_screen_witness.py", "tools/screen_witness_run.py")
FORMAT = "single-behavior-outcomes/1"
GRID = 1 << 53
# int((j / GRID) * 3) first rounds to 2 at floor(2 * GRID / 3).
CUTS = {k: tuple(i*GRID//k for i in range(k+1)) for k in (1, 2, 4)}
CUTS[3] = (0, GRID//3+1, 2*GRID//3, GRID)


def setup(train=False):
    ids, examples = screen_reassign.inputs(train)
    plan = read(ROOT/PLAN)
    require(plan["schema"] == "single-behavior-pair-design/1"
            and plan["registration"] == ids["registration"] and plan["case_design"] == ids["plan"]
            and plan["seal"] == read(ROOT/"config/screen-queues.json")["sha256"]
            and plan["horizon"] == 128 and plan["lags_per_part"] == 16 and plan["run"] == "042"
            and plan["raw_limit_bytes"] == 2_000_000 and plan["all_new_raw_limit_bytes"] == 58_000_000,
            "unrelated single-pair plan")
    return dict(**ids, witness=digest(plan),
                sources={name: sha256((ROOT/name).read_bytes()).hexdigest() for name in CODE}), examples


def action_counts(left, right, observed, step):
    """Group adjacent integer intervals independently of the rectangle implementation."""
    bits = {}
    epsilon = max(.04, .28/(1+(step-1)/2000))
    a, b = epsilon.as_integer_ratio()
    x = (a*GRID+b-1)//b
    for ranks, m, r in zip((x, GRID-x), left, right, strict=True):
        boundaries = sorted(set(CUTS[len(m)]) | set(CUTS[len(r)]))
        for low, high in zip(boundaries, boundaries[1:]):
            selected = m[int(low/GRID*len(m))]
            other = r[int(low/GRID*len(r))]
            require(m[int((high-1)/GRID*len(m))] == selected and r[int((high-1)/GRID*len(r))] == other,
                    "nonconstant action cell")
            if selected == observed:
                bits[other] = bits.get(other, 0) + (high-low)*ranks
    require(0 < sum(bits.values()) <= GRID*GRID, "no compatible pair")
    return bits


def label(n, den):
    require(type(n) is int and abs(n) <= den, "invalid final margin")
    return 20*abs(n) >= den


def inspect_piece(trace, result, part):
    basic = {"part", "rows"}
    require(set(result) == (basic if part else basic | {"no_split"}) and result["part"] == part
            and type(part) is int and 0 <= part < 8 and len(result["rows"]) == 16, "single-pair part")
    board = Board.from_dict(read(ROOT/"config/maps.json")[trace["map"]])
    den = 600**board.limit
    mm, _, rm, rr = trace["profiles"][-1]
    require(trace["denominator"] == den and abs(mm-rm)*100 < den, "eligible case")
    first = trace["first"]["action"]
    possibilities = {x["lag"]: x for x in trace["compatible"]}
    positive = {h for h, group in possibilities.items() if group["common"] < group["compatible"]}
    if not part:
        patched = result["no_split"]
        conflicts = patched["changed"]
        require(set(patched) == {"gap", "changed"} and type(conflicts) is list
                and conflicts == sorted(set(conflicts)) and set(conflicts) <= positive
                and (conflicts[0] if conflicts else None) == first and patched["gap"] == mm-rm,
                "witness for identical actions")
    for lag, row in enumerate(result["rows"], part*16+1):
        require(set(row) == {"lag", "left", "right", "observed", "trials"} and row["lag"] == lag,
                "lag assignment")
        frame = trace["frames"][lag-1]
        for side, key in enumerate(("left", "right")):
            index, act, _ = frame[2+side]
            x, y, obj, door, room, left, status = trace["states"][index]
            state = State(board, Pose(x,y,obj,door,room), left, status)
            actions, best = row[key]
            require(legal(state) == tuple(actions) and act == row["observed"][side] and act in actions
                    and best and best == [a for a in actions if a in best], "illegal menu")
        a, b = row["observed"]
        if lag in possibilities:
            menu = possibilities[lag]
            require(row["left"] == [menu["legal"], menu["best_m"]] and a == menu["chosen"], "changed M menu")
        if first is None or first >= lag:
            expected = possibilities[lag]["best_rm"] if lag in possibilities else row["left"][1]
            require(row["right"] == [row["left"][0], expected], "pre-split R menu")
        groups = action_counts(row["left"], row["right"], a, trace["step"]+lag)
        observed = []
        for action, total, h, delta in row["trials"]:
            require(type(total) is int and total == groups.get(action) and total > 0, "action mass")
            label(delta, den)
            if first is not None and first < lag:
                require(h == first, "changed the past")
            elif action != a:
                require(h == lag, "expected immediate divergence")
            else:
                require(h is None or h > lag, "invented earlier split")
            if h is None:
                require(delta == mm-rm, "matched trajectory")
            else:
                require(type(h) is int and h in positive, "split outside support")
            if action == b:
                require(delta == mm-rr and h == first, "native outcome changed")
            observed.append(action)
        require(b in groups and observed == [c for c in row["right"][0] if c in groups],
                "incomplete R actions")


def summarize(rows, den, native):
    """Choose a lag uniformly, then redraw one pair uniformly given the logged M action."""
    actual = label(native, den)
    possible, changed, weights, values = [], [], [], []
    first = None
    for row in rows:
        mass = flips = 0
        for action, count, _, delta in row["trials"]:
            mass += count
            values.append(delta)
            if label(delta, den) != actual:
                flips += count
                if first is None:
                    first = dict(lag=row["lag"], original=row["observed"][1], other=action, delta=delta)
        require(0 <= flips < mass, "original label must be attainable")
        if len(row["trials"]) > 1:
            possible.append(row["lag"])
        if flips:
            changed.append(row["lag"])
        weights.append(Fraction(flips, mass))
    require(len(rows) == 128, "one perturbation per lag")
    probability = sum(weights, Fraction())/len(rows)
    return dict(variable_actions=len(possible), variable_labels=len(changed), changing_lags=changed,
                first_label_change=first, flip_probability=float(probability),
                flip_exact_hex=f"{probability.numerator:x}/{probability.denominator:x}",
                minimum=min(values), maximum=max(values), distinct=len(set(values)), representatives=len(values))


def case(trace, pieces):
    require(len(pieces) == 8, "missing clocks")
    for part, result in enumerate(pieces):
        inspect_piece(trace, result, part)
    rows = [r for v in pieces for r in v["rows"]]
    den = trace["denominator"]
    mm, _, rm, rr = trace["profiles"][-1]
    summary = summarize(rows, den, mm-rr)
    repaired = pieces[0]["no_split"]["changed"]
    summary.update(minimum_for_same_actions=len(repaired), no_split_gap=mm-rm)
    if not repaired:
        require(mm-rm == mm-rr, "path already matched")
    if len(repaired) == 1 and label(mm-rr, den):
        require(repaired[0] in summary["changing_lags"], "one repair must suffice")
    if Fraction(trace["p"]) == 0:
        require(summary["representatives"] == 128 and summary["distinct"] == 1
                and summary["variable_labels"] == 0, "zero support failure")
    return summary


def verify():
    with batch() as guard:
        ids, examples = setup()
        proof = screen_evidence.packet(ROOT/FILE)
        data = proof["body"]
        require(set(data) == {"schema", "inputs", "cases", "costs"} and data["schema"] == FORMAT and
                data["inputs"] == ids and set(data["cases"]) == set(examples), "witness population")
        output = {}
        for key, entry in data["cases"].items():
            guard()
            require(set(entry) == {"parts", "summary"}, "witness case fields")
            recomputed = case(examples[key]["trace"], entry["parts"])
            require(digest(recomputed) == digest(entry["summary"]), "different sensitivity summary")
            output[key] = {k: v for k, v in recomputed.items() if k not in ("flip_exact_hex", "changing_lags")}
        costs = data["costs"]
        expected = sum(v["representatives"]+1 for v in output.values())
        require(costs["batches"] == 8*len(output) and costs["reference_R"] == costs["original_R"] == expected
                and costs["steps_per_R"] == 128 and 0 < costs["raw_bytes"] <= 2_000_000
                and 0 < costs["longest"] < 150 and 0 < costs["peak_mib"] < 850,
                "wrong single-pair costs")
        return dict(sha256=proof["sha256"], cases=output, costs=costs)


if __name__ == "__main__":
    ArgumentParser(description=__doc__).parse_args()
    print(canonical(verify()))
