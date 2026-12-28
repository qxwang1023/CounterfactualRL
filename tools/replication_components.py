"""Check the h=128 trace diagnostics from integer cells and compact per-position records."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import CELLS, MARKS, address, checked, pack
from lab.storage import canonical, digest, read, write
from tools import trace_replication as trace
from tools.write_reference import require
from tools.write_runtime import batch, check_stop

PUBLIC = ROOT / "config/replication-components.json"
# Fixed column order, followed by the 3 x 3 table of proposal widths (M, R).
WORDS = ("behavior_menus", "different_pool", "early", "overflow", "extra", "skipped",
         "m_words", *(f"width_{a}_{b}" for a in (1, 2, 3) for b in (1, 2, 3)))
DETAIL = ("real_changes", "model_changes", "source_changes", "first_width", "first_unaligned",
          "real", "model", "interaction", "state_count", "absolute", "leading")
CLOCKS = (("word_counts", 128), ("full_words", 512))


def counts(values, h):
    """Recover all counters omitted by the sparse storage format."""
    require(len(values) == len(WORDS) and all(type(x) is int and x >= 0 for x in values),
            "invalid word count")
    row = dict(zip(WORDS, values, strict=True))
    require(sum(values[7:]) == h, "proposal count")
    unequal = h - sum(row[f"width_{a}_{a}"] for a in (1, 2, 3))
    different = row["early"] + row["overflow"]
    require(different <= unequal <= row["different_pool"] <= h and row["behavior_menus"] <= h,
            "width counts")
    for events, words in (("early", "skipped"), ("overflow", "extra")):
        require(row[events] <= row[words] and bool(row[events]) == bool(row[words]), "word boundary")
    r = row["m_words"] - row["skipped"] + row["extra"]
    require(row["m_words"] >= h + row["skipped"], "too few proposal words")
    row.update(ticks=h, r_words=r, different_size=unequal, unaligned=different)
    return {k: v for k, v in row.items() if v or k in ("extra", "skipped")}


def components(y, den, real, model, interaction):
    """Check both signed terms, including the feasibility of the two hybrid column sums."""
    require(len(y) == 4 and all(type(v) is int and 0 <= v <= den for v in y), "integer cells")
    mm, mr, rm, rr = y
    left, right = mm + rm, mr + rr
    error = 2 * (left - right)
    require(real + model == error, "signed error partition")
    # U and V sum success numerators across the two possible first writes.
    # For real-M / simulated-R, 4U = 4*left - 2*model - interaction.
    # For real-R / simulated-M, 4V = 4*right + 2*model - interaction.
    for v in (4*left - 2*model - interaction, 4*right + 2*model - interaction):
        require(v % 4 == 0 and 0 <= v <= 8*den, "impossible hybrid column")
    return 4*(mm-rr), error


def compact(row):
    return [*(row[k] for k in DETAIL),
            *([row[key].get(k, 0) for k in WORDS] for key, _ in CLOCKS)]


def decode(key, values, event, numerators, start):
    h = 128
    den = 600**start[-2]
    require(len(values) == len(DETAIL) + 2, "trace width")
    data = dict(zip(DETAIL, values[:-2], strict=True))
    first = dict(zip(MARKS, event["first"], strict=True))
    for k, kind in (("real_changes", "buffer"), ("model_changes", "model"), ("source_changes", "source")):
        when = first[kind]
        limit = 0 if when is None or when > h else h + 1 - when
        require(type(data[k]) is int and int(limit > 0) <= data[k] <= limit, "first divergence")
    for (field, horizon), row in zip(CLOCKS, values[-2:], strict=True):
        data[field] = counts(row, horizon)
    for k, n in data["word_counts"].items():
        require(n <= data["full_words"].get(k, 0), "decreasing word count")
    for k, kind in (("first_width", "different_size"), ("first_unaligned", "unaligned")):
        when = data[k]
        n = data["word_counts"].get(kind, 0)
        require(when is None if not n else type(when) is int and 1 <= when <= h+1-n,
                "proposal onset")
    if data["first_unaligned"] is not None:
        require(data["first_width"] is not None and data["first_width"] <= data["first_unaligned"],
                "unaligned before unequal width")
    require(all(type(data[k]) is int for k in ("real", "model", "interaction", "state_count", "absolute")),
            "noninteger component")
    online, error = components(numerators, den, data["real"], data["model"], data["interaction"])
    if not data["model_changes"]:
        require(data["model"] == data["interaction"] == 0, "unchanged model stream")
    if not data["real_changes"]:
        require(not data["model_changes"] and not data["source_changes"] and error == 0, "unchanged stream")
    n = data["state_count"]
    total = data["absolute"]
    top = data["leading"]
    require(total >= abs(error) and (total-error) % 2 == 0, "absolute state contributions")
    if n == 0:
        require(top is None and total == 0, "unexpected leading state")
    else:
        require(n > 0 and top and type(top["term"]) is int and
                0 < abs(top["term"]) <= total <= n * abs(top["term"]), "state contribution bound")
        require(abs(error-top["term"]) <= total-abs(top["term"]), "residual state contributions")
        require(set(top["best"]) == set(top["reach"]) == set(CELLS) and
                all(top["best"][k] and 0 <= top["reach"][k] <= 1 for k in CELLS), "leading policy")
    ticket = [*event["ticket"][2:-3], "live"]
    action = first["action"]
    return dict(data, key=key, focus=h, unit=4*den, error=error, online=online, ticket=ticket,
                first_action=action if action and action <= h else None,
                leading_is_source=bool(top and top["state"] == ticket),
                leading_is_start=bool(top and top["state"] == start))


def start_state(board):
    (x, y), = [(x, y) for y, row in enumerate(board["grid"]) for x, ch in enumerate(row) if ch == "S"]
    return [x, y, "", False, "", board["limit"], "live"]


def local_unit(folder, seed, name, signature):
    record = read(folder / "cells" / f"{seed}-{name}.json")
    require(record["sha256"] == digest([signature, record["body"], record["runtime"]]), "trace record")
    return record["body"]


def verify(*, raw=False, create=False, case=None):
    check_stop()
    info, p, main, proof = trace.preparation()
    summary = checked(trace.PUBLIC)
    require(info == summary["info"] and info["h"] == 128, "trace inputs")
    signature = digest(info)
    names = p["maps"]
    seeds = info["seeds"]
    starts = {name: start_state(board) for name, board in read(ROOT/"config/maps.json").items()}
    shape = dict(schema="paid-write-components/1", trace=digest(summary), words=list(WORDS),
                 fields=[*DETAIL, *(k for k, _ in CLOCKS)])
    if create:
        raw = True
    if raw:
        require(read(trace.FOLDER/"manifest.json") == dict(design=info, signature=signature), "trace scope")
        wanted = {f"{s}-{m}.json" for s in seeds for m in names}
        require({f.name for f in (trace.FOLDER/"cells").glob("*.json")} == wanted, "trace inventory")
    if create and not PUBLIC.exists():
        panel = dict(shape, rows={})
    else:
        panel = checked(PUBLIC)
        require(panel.keys() == shape.keys() | {"rows"} and all(panel[k] == v for k, v in shape.items()),
                "component schema or study")
    rows = panel["rows"]
    decoded, units = {}, []
    for i in range(0, len(seeds), 16):
        with batch() as guard:
            for s in seeds[i:i+16]:
                for m in names:
                    guard()
                    stored = local_unit(trace.FOLDER, s, m, signature) if raw else None
                    events = {}
                    for t in p["interventions"]:
                        key = address(m, s, t)
                        if create and key not in rows:
                            rows[key] = compact(stored["entries"][key])
                        require(key in rows and key not in decoded, "missing or repeated trace")
                        events[key] = decode(key, rows[key], main["events"][key], proof["events"][key], starts[m])
                    body = dict(original=main["units"][f"main-{s}-{m}"], entries=events)
                    if raw:
                        require(digest(body) == digest(stored), "local trace mismatch")
                    units.append(digest(body))
                    decoded.update(events)
    with batch():
        require(rows.keys() == decoded.keys() and digest(units) == summary["units"], "trace digest")
        require(digest(trace.summarize(info, decoded, p, units)) == digest(summary), "trace statistics")
        if case:
            require(case in decoded, "unknown case")
        if create and not PUBLIC.exists():
            write(PUBLIC, pack(panel))
        require(checked(PUBLIC) == panel, "portable component table")
    if case:
        return decoded[case]
    return dict(positions=len(decoded), maps=len(units), sha256=digest(panel),
                ticks=summary["words"]["full_words"]["ticks"],
                extra=summary["words"]["full_words"]["extra"], raw=raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="compare all local runs/027 records")
    parser.add_argument("--create", action="store_true", help="derive a missing table from complete local traces")
    parser.add_argument("--case", help="print one reconstructed diagnostic record after verification")
    args = parser.parse_args()
    print(canonical(verify(raw=args.raw, create=args.create, case=args.case)))


if __name__ == "__main__":
    main()
