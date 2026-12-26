"""Verify three exported keys/1 JSON files against a fresh Python replay, offline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.oracle import Oracle
from lab.replay import branch, restore
from lab.storage import canonical
from lab.world import ACTIONS, boards

MAX_BYTES = 128 * 1024
ROLES = ("original", "suffix", "plan")


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field in trace")
        result[key] = value
    return result


def reject_noninteger(_token):
    raise ValueError("trace numbers must use integer notation")


def read_trace(path: Path):
    with path.open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("trace exceeds 128 KiB")
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields,
                      parse_float=reject_noninteger, parse_constant=reject_noninteger)
    if not isinstance(data, dict) or not data.get("actions"):
        raise ValueError("expected a nonempty trace")
    if data.get("board") not in [b.data() for b in boards().values()]:
        raise ValueError("unknown map")
    seed = data.get("seed")
    if type(seed) is not int or abs(seed) >= 2**53:
        raise ValueError("invalid seed")
    trace = restore(data)
    # Match the strict snapshot checks in the viewer, including booleans versus numbers.
    if canonical(trace.export(seed)) != canonical(data):
        raise ValueError("snapshot fields differ from the replay")
    return trace, seed


def verify(original: Path, suffix: Path, plan: Path, step: int, action: str):
    if action not in ACTIONS:
        raise ValueError("unknown replacement action")
    rows = []
    for role, path in zip(ROLES, (original, suffix, plan), strict=True):
        try:
            rows.append(read_trace(path))
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            raise ValueError(f"{role} ({path.name}) failed validation: {exc}") from exc
    base, seed = rows[0]
    expected = branch(base, step, action, Oracle(base.last.board))
    for role, (got, other_seed), want in zip(ROLES[1:], rows[1:], expected, strict=True):
        if other_seed != seed or got != want:
            raise ValueError(f"{role} does not match {action} at step {step} of the original")
    return tuple(trace for trace, _ in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ROLES:
        parser.add_argument(name, type=Path)
    parser.add_argument("--step", type=int, default=2, help="one-based decision number")
    parser.add_argument("--action", choices=ACTIONS, default="N", help="replacement, default north")
    args = parser.parse_args()
    try:
        results = verify(args.original, args.suffix, args.plan, args.step, args.action)
    except ValueError as exc:
        parser.error(str(exc))
    for name, trace in zip(ROLES, results, strict=True):
        print(f"{name:8} {len(trace.actions):2} actions  {len(trace.states):2} snapshots  {trace.outcome}")
    print(f"All snapshots and both branches match ({args.step}, {args.action})")


if __name__ == "__main__":
    main()
