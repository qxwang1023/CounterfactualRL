"""Content identities and read-only checks for the paid-write study."""
from __future__ import annotations

import hashlib
from math import isfinite
from pathlib import Path
import sys

from .storage import canonical, digest, read
from .world import LIVE, ROOT, Pose, State, boards, initial, legal, step
from .write_fork import check, inserted_at
from .write_grid import job_name, jobs_for, validate_plan, work_counts
from .write_replay import CELLS, state_key

SCHEMA = "paid-write-record/1"
ENGINE = (
    "config/maps.json", "config/study.json", "config/write-plan.json", "docs/write-protocol.md",
    "lab/design.py", "lab/world.py", "lab/learn.py", "lab/probability.py", "lab/storage.py",
    "lab/resources.py", "lab/runner.py", "lab/write_fork.py", "lab/write_replay.py",
    "lab/write_grid.py", "lab/write_records.py", "tools/write_runtime.py",
)
ANALYSIS = ("lab/write_stats.py", "tools/write_study.py", "tools/write_summary.py")
RUN = {"main": "012", "reverse": "013", "future": "013"}
LOCK = ROOT/"config/write-lock.json"


def hashes(files):
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in files}


def engine_info():
    return dict(schema=SCHEMA, python=[sys.implementation.name, *sys.version_info[:2]],
                inputs=hashes(ENGINE))


def locked_plan(*, training=False):
    p = read(ROOT/"config/write-plan.json")
    validate_plan(p, read(ROOT/"config/study.json"))
    lock = read(LOCK)
    body = lock["design"]
    check(digest(body) == lock["signature"], "bad design signature")
    check(hashes(ENGINE) == body["engine"]["inputs"], "engine or original inputs changed")
    check(hashes(ANALYSIS) == body["analysis"], "locked analysis changed")
    if training:
        check(engine_info() == body["engine"], "need locked CPython major/minor for training")
    sel = body["selection"]
    check(sel["seeds"] == p["candidates"][:len(sel["seeds"])] and
          len(sel["seeds"]) in p["tiers"], "training seed list")
    check(sel["repeats"] in p["secondary"]["replicate_tiers"] + [0] and sel["block"] >= 1,
          "repetition plan")
    return p, lock


def verify_y(values):
    check(len(values) == 4 and all(type(x) in (int, float) and isfinite(x) and 0 <= x <= 1
                                 for x in values), "invalid probability")


def check_sample(board, saved):
    key, action, reward, after = saved
    s = State(board, Pose(*key[:5]), *key[5:])
    check(s.status == LIVE and 1 <= s.left <= board.limit and action in legal(s), "sample input")
    transition = step(s, action)
    check(transition.reward == reward and state_key(transition.after) == after, "sample output")
    return s, transition.after


def check_source(info, board, t, p):
    s, _ = check_sample(board, info["original"])
    other, _ = check_sample(board, info["proposed"])
    _, after = check_sample(board, info["real"])
    check(info["reset"] is after.ended and
          info["resume"] == state_key(initial(board) if after.ended else after), "bad reset")
    check(s == other and info["original"][1] != info["proposed"][1], "alternative identity")
    check(inserted_at(t, info["slot"]) == info["inserted"], "bad replay identity")
    if info["inserted"] == t:
        check(info["real"] == info["original"], "current real entry")
    before = info["before"]
    check(set(before) == set(legal(s)), "wrong source row")
    for write, sample in (("M", "proposed"), ("R", "original")):
        row = info[write]
        chosen = info[sample][1]
        check(before.keys() == row.keys() and all(row[a] == before[a] for a in row if a != chosen),
              "unexpected Q write")
        check(all(isfinite(v) for v in (*row.values(), *before.values())), "invalid Q value")
        boot = info["bootstrap"][write]
        check((boot is None) == (info[sample][-1][-1] != LIVE), "terminal bootstrap")
        target = info[sample][2] + p["learning"]["gamma"]*(boot or 0.)
        expected = before[chosen]+p["learning"]["alpha"]*(target-before[chosen])
        check(row[chosen] == expected, "first write TD")


def check_event(event, t, board, horizons, p, backward):
    check(event["t"] == t, "wrong intervention position")
    check_source(event["source"], board, t, p)
    for h, point, bill in zip(horizons, event["points"], event["bills"], strict=True):
        check(h == point["h"] == bill["h"], "wrong horizon")
        verify_y([point[k] for k in CELLS])
        for letter in "MR":
            n, d = t+h, int(letter == "R")
            check(bill[letter] == dict(real=n, charged=n, used=n-d, discarded=d,
                                       replay_writes=d, updates=2*n), "online ledger")
        if h == 0:
            check(point["MM"] == point["MR"] and point["RR"] == point["RM"], "initial columns")
        if (event["first"]["action"] or horizons[-1]+1) > h:
            check(point["MM"] == point["MR"] and point["RR"] == point["RM"],
                  "column gap without different training behavior")
    checks = event["checks"]
    h = horizons[-1]
    check(checks == dict(self_updates=4*h, crossed_updates=4*h,
                         backward_cells=4*len(horizons) if backward else 0), "replay audit")
    first = event["first"]
    for key, x in first.items():
        check(x is None or (type(x) is int and int(key != "greedy") <= x <= h), "invalid time")
    check(first["action"] == first["buffer"], "first action or cache mismatch")
    action, decision = first["action"], event["decision"]
    if action is None:
        check(decision is None and event["tapes"]["M"] == event["tapes"]["R"], "tape identity")
    else:
        check(decision["h"] == action and decision["real"] == t+action and
              decision["M"] != decision["R"] and first["greedy"] < action and
              first["at_decision"] <= action, "action onset")
        check(event["tapes"]["M"] != event["tapes"]["R"], "different actions, same tape")


def verify_result(job, result, p):
    role = job["role"]
    horizons = p["horizons"] if role == "main" else [0, p["primary"]]
    events, counts = result["events"], result["anchor"]["counts"]
    board = boards()[job["map"]]
    n = {"main": p["anchor_steps"], "reverse": p["interventions"][-1]+p["primary"],
         "future": p["interventions"][-1]-1}[role]
    check(counts["real"] == counts["simulated"] == n and counts["updates"] == 2*n and
          counts["replayed"] == 0, "anchor counts")
    for t, event in zip(p["interventions"], events, strict=True):
        if role == "future":
            check(t == event["t"] and len(event["origin"]) == 64, "wrong replicated source")
            trials = range(job["first"], job["first"]+job["count"])
            for i, row in zip(trials, event["trials"], strict=True):
                check(row["i"] == i and i > 0, "missing or repeated future")
                verify_y(row["y"])
                if row["action"] is None:
                    a, b, c, d = row["y"]
                    check(a == b and c == d, "replicated gap without different behavior")
                else:
                    check(1 <= row["action"] <= horizons[-1], "replicated divergence time")
        else:
            check_event(event, t, board, horizons, p, role == "main")
    check(result["work"] == work_counts(n, len(events), horizons[-1], horizons, role == "main",
                                        job.get("count", 1)), "work outside the online budget")


def verify_record(record, signature, job, p):
    check(record["signature"] == signature and canonical(record["job"]) == canonical(job),
          "foreign job or changed inputs")
    check(digest([signature, job, record["result"]]) == record["science"], "science checksum")
    check(digest([record["science"], record["runtime"]]) == record["checksum"], "runtime checksum")
    check(0 < record["runtime"]["seconds"] < 165 and
          0 <= record["runtime"]["peak_mib"] < 850, "resource limit")
    verify_result(job, record["result"], p)
    return record


def record_path(folder: Path, job):
    return folder/"cells"/(job_name(job)+".json")


def records(p, lock, role, guard, root=ROOT):
    """Yield a complete ordered grid or fail. An absent or unplanned cell is not a zero."""
    selected = lock["design"]["selection"]
    folder = root/"runs"/RUN[role]
    jobs = list(jobs_for(p, selected, role))
    files = [record_path(folder, j) for j in jobs]
    present = set((folder/"cells").glob(f"{role}-*.json"))
    check(len(files) == len(set(files)) and set(files) == present,
          f"{role}: missing {len(set(files)-present)}, unexpected {len(present-set(files))}")
    for job, path in zip(jobs, files, strict=True):
        guard()
        yield verify_record(read(path), lock["signature"], job, p)
