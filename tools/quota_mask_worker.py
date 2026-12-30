"""Pipe-only perturbation check of the registered ranking functions.

No training, seal or file name is supplied on the input pipe. One process
only assigns seats. A fresh process receives these assignments when ranking.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys


def check(ok, message):
    if not ok:
        raise ValueError("masked replay: "+message)


def forbidden(*args, **kwargs):
    raise ValueError("precise evaluation during allocation")


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def validate_rows(rows, allocation):
    check(len(rows) == 72, "one block")
    for row in rows:
        check(set(row) == {"map", "step", "gap", "choices"}, "row fields")
        threshold = 600**((16, 20, 25)[row["map"]])//100
        check(abs(row["gap"]) in (threshold-1, threshold), "gap was not normalized")
        if allocation:
            check(row["choices"] in ([[1, 2, 1, 2, 0]], [[1, 2, 1, 2, 1]]), "unreduced menu")


def main():
    check(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode,
          "use an isolated Python worker")
    check(len(sys.argv) == 2 and sys.argv[1] in ("assign", "rank"), "one stage required")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools import quota_rank as registered
    check(not any(k == "lab" or k.startswith("lab.") for k in sys.modules), "unexpected dependency")
    assigning = sys.argv[1] == "assign"
    if assigning:
        registered.old.count = registered.old.split = forbidden
    sys.addaudithook(registered.old.deny_io)
    # Verify that an attempted file read is trapped even with a known path.
    try:
        open(__file__, "rb").close()
    except PermissionError:
        pass
    else:
        raise ValueError("worker file access enabled")
    raw = sys.stdin.buffer.read(16_000_001)
    check(len(raw) <= 16_000_000, "oversize pipe")
    work = json.loads(raw.decode("ascii"), object_pairs_hook=registered.old.unique_object)
    check(type(work) is list and 1 <= len(work) <= 128, "batch size")
    out = []
    for packet in work:
        check(packet["stage"] == sys.argv[1], "mixed stages")
        validate_rows(packet["rows"], assigning)
        if assigning:
            out.append(registered.assign(packet))
        else:
            out.append(digest(registered.rank(packet)))
    print(json.dumps(out, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
