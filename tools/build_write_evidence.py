"""Extract compact descriptive evidence for the verified secondary checks."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import canonical, digest, read, write
from lab.write_grid import jobs_for
from lab.write_records import record_path
from lab.write_view import DISPLAY, EVIDENCE, REPETITIONS, envelope, event_key
from tools.check_write_ledger import summary
from tools.check_write_time import FOLDER as TIME, load as load_time, load_cell
from tools.write_case_paths import FOLDER as CASES, load as load_cases
from tools.write_reference import require
from tools.write_runtime import batch, check_stop
from tools.write_stress import FOLDER as CENSUS, load as load_stress


def timing(base, guard):
    p, lock, design, signature = load_time()
    totals = summary(TIME/"summary.json")
    native = ROOT/".local/write-windows"
    traces = summary(native/"summary.json")
    require(traces["meta"]["time"] == digest(totals) and
            set(traces["cases"]) == set(design["examples"]), "native timeline identity")
    require(totals["signature"] == signature and design["examples"] == sorted(set(base["examples"].values())),
            "different cases or timing design")
    windows, ids = {}, []
    for job in jobs_for(p,lock["design"]["selection"],"main"):
        guard()
        body = load_cell(record_path(TIME,job),job,signature)["result"]
        ids.append(digest(body))
        for event in body["events"]:
            key = event_key(job["map"], job["seed"], event["t"])
            require(key not in windows and body["original"] == base["events"][key]["science"],
                    "wrong timeline parent")
            detail = {field:event[field] for field in ("first","first_any","first_large",
                      "last_large","large_steps","large_spells","primary_spell","neighborhood",
                      "peak_signed","peak_after_step","series_sha256")}
            if key in design["examples"]:
                rows = []
                include = {0,16,127,128,129,512}
                for field in ("first","first_large","last_large","action","peak_after_step"):
                    if event[field] is not None:
                        include.add(event[field])
                for frame in event["examples"]:
                    if frame["h"] in include and frame["stage"] != "real":
                        rows.append([frame["h"],*[x/body["denominator"] for x in frame["counts"]]])
                require(set(row[0] for row in rows) == include, "partial example time series")
                detail["points"] = rows
                stored = read(native/(key.replace("/","-")+".json"))
                evidence = stored["result"]
                require(stored["checksum"] == digest([traces["meta"],evidence]) and
                        digest(evidence) == traces["cases"][key]["sha256"] and
                        evidence["sha256"] == detail["series_sha256"] and
                        evidence["key"] == key, "unverified step detail")
                detail["nextWrites"] = [entry for entry in evidence["sample"]
                                        if entry["h"] == p["primary"]+1]
            windows[key] = detail
    require(totals["cells"] == digest(ids) and set(windows) == set(base["events"]),
            "incomplete timing data")
    return dict(summary=totals, positions=windows)


def high_precision(base, repeat):
    design, signature = load_cases()
    saved = summary(CASES/"summary.json")
    paired = summary(ROOT/".local/write-case-pairs/summary.json")
    require(saved["signature"] == signature and saved["prior"] == repeat["source"] and
            saved["n"] == design["repeats"] and saved["inherited"] == repeat["n"], "case overlap")
    require(paired["source"] == digest(saved) and paired["post_hoc"] and
            set(paired["cases"]) == set(base["examples"].values()), "case pairing identity")
    rows = {}
    for label, example in saved["positions"].items():
        key = example["key"]
        require(key == base["examples"][label], "wrong illustration")
        chosen = example["primary"]
        stats = paired["cases"][key]
        subsets = {k:dict(n=stats[k]["n"], **stats[k]["D"]) for k in ("first","added","all")}
        blocks = {k:stats["blocks"][k] for k in ("size","n","opposite")}
        rows[key] = dict(counts=chosen["counts"], se=chosen["monte_carlo_se"],
                         means={k: chosen["means"][k] for k in ("D","F","E","abs_E","abs_mean_E")},
                         paired_D=subsets, blocks=blocks,
                         alternate=example["reverse"]["means"]["abs_E"])
    require(set(rows) == set(base["examples"].values()), "missing conditional path illustration")
    return dict(positions=rows,n=saved["n"],sha256=digest(saved),paired_sha256=digest(paired))


def extract(guard):
    display = envelope(ROOT/"config"/DISPLAY)
    repeat = envelope(ROOT/"config"/REPETITIONS)
    data = display["body"]
    require(repeat["body"]["parent"] == display["sha256"], "wrong display")
    p, lock, d, signature = load_stress()
    require(data["signature"] == lock["signature"] and p["primary"] == 128, "wrong experiment")
    future = summary(ROOT/"runs/014/analysis/future.json")
    estimates = {}
    for h in d["horizons"]:
        guard()
        census = summary(CENSUS/"analysis"/f"h{h}.json")
        require(census["signature"] == signature and census["planned_parent"] == digest(future),
                "wrong census")
        if h == p["primary"]:
            require(digest(census) == repeat["body"]["source"], "wrong pairing")
        estimates[str(h)] = {k: {metric:values[metric] for metric in ("mean","ci95")}
                              for k,values in census["estimates"].items()}
    time = timing(data, guard)
    conditional = high_precision(data, repeat["body"])
    return dict(schema="paid-write-evidence/1", parent=display["sha256"], repeats=repeat["sha256"],
                planned=future["estimates"], census=estimates, time=time, conditional=conditional)


def main(capture):
    check_stop()
    with batch() as guard:
        body = extract(guard)
        file = ROOT/"config"/EVIDENCE
        data = dict(body=body,sha256=digest(body))
        if capture and not file.exists():
            write(file,data)
        require(envelope(file) == data,"secondary evidence differs from the archived extract")
        guard(probe=True)
    print(canonical(dict(sha256=data["sha256"],positions=len(body["time"]["positions"]),
                         examples=len(body["conditional"]["positions"]),seconds=guard.elapsed())))
    check_stop()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture",action="store_true",help="create the research supplement once")
    main(cli.parse_args().capture)
