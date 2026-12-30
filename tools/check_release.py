"""Read-only checks for a full distribution with its saved data and offline reports."""
from __future__ import annotations

import csv
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import posixpath
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
sys.path.insert(0, str(ROOT))
from lab.analysis import parameters, require
from lab.figures import seeds
from lab.preview import preview
from lab.publication import check_references
from lab.replay import restore
from lab.runner import job_path, jobs, verify_record
from lab.storage import read
from lab import replication_view, write_view
from tests.test_publication import OfflineMarkup
from tools.check_engine import payload
from tools.distribution import FIGURES, PROFILES, REPORTS, check_group, public_names
from tools.history import sources
from tools.milestone import listed
from tools.tables import verify


CONTEXT_CITATIONS = frozenset({
    "https://arxiv.org/html/2610.28883v1#S3",
    "https://arxiv.org/html/2612.10058v1",
    "https://github.com/TakuyaHiraoka/Which-Experiences-Are-Influential-for-RL-Agents/blob/main/loo-main-TH.py#L1371-L1434",
    "https://github.com/Bowen1911/CEA/blob/main/utils/CEA.py#L436-L524",
})


def check_links(path, published=None):
    hrefs = re.findall(r"\[[^\]\n]*\]\(([^)\n]+)\)", path.read_text(encoding="utf-8"))
    for href in hrefs:
        if path == ROOT/"docs/write-context.md" and href in CONTEXT_CITATIONS:
            continue  # Bibliography only. HTML resources are checked independently below.
        name = href.partition("#")[0]
        target = (path.parent / name).resolve()
        require(not Path(name).is_absolute() and ":" not in name and "\\" not in name and
                target.is_relative_to(ROOT) and target.exists(), (path.name, href))
        if published is not None:
            # Windows may resolve a misspelled case or an ignored local file.
            key = posixpath.normpath(posixpath.join(path.parent.relative_to(ROOT).as_posix(), name))
            require(key in published, f"{path.name} links outside the public tree: {href}")
    return len(hrefs)


def local_navigation(markup, name):
    """Only the named, user-activated links to sibling documents are allowed."""
    targets = {"index": [("writeLink", "write.html")], "write": [("home", "index.html")],
               "replication": [("home", "index.html"), ("archive", "write.html")],
               "screen": [("home", "index.html"), ("previous", "replication.html")],
               "quota": [("home", "index.html"), ("previous", "screen.html"), ("returnHome", "index.html")]}
    if "replicationLink" in markup.elements:
        targets["write"].append(("replicationLink", "replication.html"))
    if "replicationStudy" in markup.elements:
        targets["index"].append(("replicationStudy", "replication.html"))
    if "screenStudy" in markup.elements:
        targets["index"].append(("screenStudy", "screen.html"))
    if "quotaStudy" in markup.elements:
        targets["index"].append(("quotaStudy", "quota.html"))
    wanted = targets.get(name, [])
    if markup.external != [v for k, v in wanted]:
        return False
    for key, expected in wanted:
        tag, attrs = markup.elements.get(key, ("", {}))
        if (tag != "a" or attrs.get("href") != expected or
                any(k in attrs for k in ("download", "ping", "target"))):
            return False
    return True


def check_write_page():
    data = write_view.payload()
    html = (REPORT/"write.html").read_bytes()
    require(html == write_view.page(data).encode("utf-8"), "stale four-cell display")
    text = html.decode("utf-8")
    markup = OfflineMarkup()
    markup.feed(text)
    markup.close()
    require(local_navigation(markup, "write") and markup.scripts == 2, "write: resource dependency")
    require(len(markup.ids) == len(set(markup.ids)) and set(markup.targets) <= set(markup.ids),
            "write: missing or duplicate target")
    for directive in ("default-src", "connect-src", "base-uri", "form-action"):
        require(markup.policy.get(directive) == ["'none'"], f"write: unexpected {directive}")
    require(all(token not in text for token in ("@@", "fetch(", "@import ", "XMLHttpRequest",
            "WebSocket(", "localStorage", "import(", "indexedDB", "eval(", "new Worker(")),
            "write: network, dynamic evaluation or persistence")
    require({"replicationLink", "map", "seed", "time", "horizons", "language", "save", "matrix", "bills",
             "qTable", "divergence", "impact", "byMap", "atlas", "records"} <= set(markup.ids),
            "write: missing display controls")
    print(f"Four-cell display verified against {len(data['events'])} frozen records")


def check_replication_page():
    from lab.replication_plot import preview as comparison
    data = replication_view.payload()
    for zh, name in ((True,"replication.svg"), (False,"replication.en.svg")):
        require((REPORT / name).read_bytes() == comparison(data,zh).encode("utf-8"),
                "stale replication preview " + name)
    html = (REPORT / replication_view.REPORT).read_bytes()
    require(html == replication_view.page(data).encode("utf-8"), "stale replication reader")
    text = html.decode("utf-8")
    markup = OfflineMarkup()
    markup.feed(text)
    markup.close()
    require(local_navigation(markup, "replication") and markup.scripts == 2, "timeline resource")
    require(len(markup.ids) == len(set(markup.ids)) and set(markup.targets) <= set(markup.ids),
            "replication: missing or duplicate target")
    for directive in ("default-src", "connect-src", "base-uri", "form-action"):
        require(markup.policy.get(directive) == ["'none'"], f"replication: unexpected {directive}")
    require(all(token not in text for token in ("@@", "fetch(", "@import ", "XMLHttpRequest",
            "WebSocket(", "localStorage", "import(", "indexedDB", "eval(", "new Worker(")),
            "replication: network, dynamic evaluation or persistence")
    require({"language", "fresh", "prior", "map", "time", "seed", "matrix", "effects",
             "save", "csv", "export", "filter", "timeline", "scrub", "screening", "duration",
             "groups", "spacing", "schedules", "recovery", "coupling", "trace",
             "components", "showSevere", "replicationData"} <= set(markup.ids), "replication: missing controls")
    print(f"Replication reader verified against {len(data['curves'])} complete trajectories")


def check_screen_page():
    from lab import screen_plot, screen_view
    data = screen_view.payload()
    stats = data["after"]["stats"]
    for zh, name in ((True, "screen.svg"), (False, "screen.en.svg")):
        require((REPORT/name).read_bytes() == screen_plot.preview(stats, zh).encode("utf-8"),
                "stale screen preview " + name)
    html = (REPORT/screen_view.REPORT).read_bytes()
    require(html == screen_view.page(data).encode("utf-8"), "stale audit reader")
    text = html.decode("utf-8")
    markup = OfflineMarkup()
    markup.feed(text)
    markup.close()
    require(local_navigation(markup, "screen") and markup.scripts == 2, "audit reader dependency")
    require(len(markup.ids) == len(set(markup.ids)) and set(markup.targets) <= set(markup.ids),
            "missing or duplicate audit control")
    for key in ("default-src", "connect-src", "base-uri", "form-action"):
        require(markup.policy.get(key) == ["'none'"], f"screen: unexpected {key}")
    require(all(token not in text for token in ("@@", "fetch(", "@import ", "XMLHttpRequest",
            "WebSocket(", "localStorage", "import(", "indexedDB", "eval(", "new Worker(", "innerHTML")),
            "screen: network, persistence or dynamic interpretation")
    require({"language", "prevBlock", "nextBlock", "block", "rule", "rate", "cells", "precision",
             "status", "matrix", "save", "saveTruth", "reveal", "overview", "findings", "curve",
             "examples", "costs", "problem", "screenData", "afterAudit"} <= set(markup.ids),
            "incomplete audit reader")
    require(all("hidden" in markup.elements[k][1] for k in ("overview", "findings", "observed", "saveTruth"))
            and markup.elements["afterAudit"][0] == "template"
            and markup.elements["screenData"][1]["type"] == "application/json"
            and markup.elements["reveal"][1]["aria-expanded"] == "false", "bad initial audit display")
    print(f"Verified audit reader for {len(data['before']['blocks'])} whole blocks")


def check_quota_navigation(text):
    """Check the two independently hashed packets and the initially hidden outcomes."""
    markup = OfflineMarkup()
    markup.feed(text)
    markup.close()
    require(local_navigation(markup, "quota") and markup.scripts == 3, "quota reader dependency")
    require(len(markup.ids) == len(set(markup.ids)) and set(markup.targets) <= set(markup.ids),
            "missing or duplicate quota control")
    for key in ("default-src", "connect-src", "base-uri", "form-action"):
        require(markup.policy.get(key) == ["'none'"], f"quota: unexpected {key}")
    require(all(token not in text for token in ("@@", "fetch(", "@import ", "XMLHttpRequest",
            "WebSocket(", "localStorage", "import(", "indexedDB", "eval(", "new Worker(", "innerHTML")),
            "quota: network, persistence or direct markup assignment")
    require({"language", "prevBlock", "nextBlock", "number", "percent", "rule", "scope", "scene",
             "matrix", "four", "rows", "position", "saveJSON", "saveCSV", "workflow", "steps", "problem",
             "nextStep", "reveal", "bar", "changes", "tabs", "analysis", "quota-input", "quota-outcome"}
            <= set(markup.ids), "incomplete quota reader")
    require(all("hidden" in markup.elements[k][1] for k in (
        "overview", "decisions", "changes", "findings", "examples", "jump", "ready", "problem"))
        and "disabled" in markup.elements["nextStep"][1], "bad initial quota display")
    for tag in ("input", "outcome"):
        script = re.findall(r'<script id="quota-'+tag+r'" type="application/json">([^<>]+)</script>', text)
        expected = re.findall(r'data-'+tag+r'-sha="([0-9a-f]{64})"', text)
        require(len(script) == len(expected) == 1 and sha256(script[0].encode("utf-8")).hexdigest() == expected[0],
                f"quota: {tag} checksum")


def check_quota_page():
    from lab import quota_view
    data = quota_view.payload()
    outputs = quota_view.materials(data)
    require(set(outputs) <= REPORTS, "missing quota assets from public inventory")
    for name, content in outputs.items():
        require((REPORT/name).read_bytes() == content.encode("utf-8"), "stale quota asset "+name)
    check_quota_navigation(outputs[quota_view.REPORT])
    print(f"Rebuilt both packets and four figures for {len(data['before']['blocks'])} quota blocks")


def check_page(name):
    path = REPORT / (name + ".html")
    html = path.read_text(encoding="utf-8")
    markup = OfflineMarkup()
    markup.feed(html)
    markup.close()
    require(local_navigation(markup, name) and markup.scripts == 3, f"{name}: resource dependency")
    if name == "index":
        require("replicationStudy" in markup.ids, "index: missing timeline link")
        require("screenStudy" in markup.ids, "index: missing audit link")
        if "quota.html" in REPORTS:
            require("quotaStudy" in markup.ids, "index: missing quota link")
    for directive in ("default-src", "connect-src", "base-uri", "form-action"):
        require(markup.policy.get(directive) == ["'none'"], f"{name}: unexpected {directive}")
    require(len(markup.ids) == len(set(markup.ids)) and set(markup.targets) <= set(markup.ids),
            f"{name}: duplicate or missing markup target")
    require("branchDownloads" in markup.ids and markup.branch_downloads == ["1", "2"],
            f"{name}: missing compact replay downloads")
    require({"beforeFork","afterFork","endFrame","margins","marginTime","compactOriginal",
             "toolsToggle","fileTools"} <= set(markup.ids), f"{name}: missing reachability or compact controls")
    require(all(part not in html for part in ("@@", "fetch(", "@import ", "localStorage",
                                             "XMLHttpRequest", "WebSocket(", "import(")),
            f"{name}: unfinished template or runtime dependency")
    require({"selfCheck", "checkPanel", "checkStatus", "checkRows", "closeCheck"} <= set(markup.ids),
            f"{name}: missing offline check controls")
    require({"reviewDownloads", "reviewFiles", "reviewPanel", "reviewRows", "reviewStatus"} <= set(markup.ids)
            and "multiple" in markup.elements["reviewFiles"][1] and "multiple" not in markup.elements["file"][1],
            f"{name}: incomplete download review or single-file picker")
    require({"exportAcceptance", "acceptanceNotice", "acceptanceHelp"} <= set(markup.ids),
            f"{name}: missing acceptance report export")
    require({"importAcceptance", "analysisPanel", "analysisStatus", "analysisFindings", "acceptanceFile"}
            <= set(markup.ids) and "multiple" not in markup.elements["acceptanceFile"][1],
            f"{name}: missing acceptance analysis or wrong picker")
    require({"reportJump", "reportContext", "reportFocus", "returnToReport", "reportJumpNotice"}
            <= set(markup.ids) and "hidden" in markup.elements["reportJump"][1]
            and "hidden" in markup.elements["reportContext"][1],
            f"{name}: incomplete diagnostic navigation or visible before import")
    require({"retestPanel", "retestStatus", "retestDetails", "retestChanges",
             "exportRetest", "retestHelp", "retestReceipt"} <= set(markup.ids)
            and "disabled" in markup.elements["exportRetest"][1]
            and "hidden" in markup.elements["retestPanel"][1],
            f"{name}: missing or prematurely visible retest panel")
    require({"compareAcceptance", "comparisonFile", "pairPanel", "pairStatus", "pairMeta",
             "pairDetails", "pairChanges", "closePair"} <= set(markup.ids)
            and "hidden" in markup.elements["pairPanel"][1]
            and "multiple" not in markup.elements["comparisonFile"][1],
            f"{name}: missing or invalid saved comparison controls")
    require({"verifyOriginals", "originalsFiles", "originalsPanel", "originalsCase", "originalsStatus",
             "originalsRows", "originalsNote", "closeOriginals"} <= set(markup.ids)
            and "hidden" in markup.elements["originalsPanel"][1]
            and "multiple" in markup.elements["originalsFiles"][1],
            f"{name}: missing independent three-file verification")
    for panel in ("originalsPanel", "pairPanel", "retestPanel"):
        require(markup.elements[panel][1].get("class") == "report-comparison",
                f"{name}: {panel} shares the study layout")
    require({"pairSelect","pairCounts","seedChart","seedRows","pairCosts","savePair"} <= set(markup.ids),
            f"{name}: missing paired budget comparisons")
    for asset in ("style.css", "engine.js", "app.js", "study.js", "pairs.js", "art.js", "selfcheck.js", "review.js",
                  "acceptance.js", "report-analysis.js", "report-retest.js", "report-originals.js", "report-import.js"):
        require((ROOT / "web" / asset).read_text(encoding="utf-8") in html,
                f"{name}: stale embedded {asset}")
    data = payload(path)
    require(data.get("selfCheck") == check_references(data), f"{name}: stale self-check references")
    require(data["initial"] in {c["id"] for c in data["cases"]}, f"{name}: initial example")
    for c in data["cases"]:
        trace = restore(c["trace"])
        require(trace.last.board.data() == data["maps"][c["layout"]] and
                1 <= c["t"] <= len(trace.actions) and c["policy"] in data["policies"],
                f"{name}: invalid replay metadata")
    return data


def check_distribution():
    paths = listed()
    names = public_names()
    missing = [n for n in sorted(names) if not n.startswith("runs/") and not (ROOT/n).is_file()]
    require(not missing, f"missing public files: {missing}")
    published = names | {d.as_posix() for n in names for d in Path(n).parents}
    links = sum(check_links(p, published) for p in paths if p.suffix == ".md")
    plots = [REPORT / name for name in sorted(FIGURES)]
    for p in plots:
        svg = ET.parse(p).getroot()
        require(svg.tag.endswith("}svg") and svg.get("viewBox") and
                svg.findtext("{*}title") and svg.findtext("{*}desc"), f"incomplete {p.name}")
    for p in paths + [REPORT / name for name in REPORTS]:
        if not p.is_file():
            continue
        data = p.read_text(encoding="utf-8")
        require(str(ROOT) not in data and ROOT.as_posix() not in data and
                not re.search(r"(?i)[a-z]:[\\/]+users[\\/]", data),
                f"machine-specific path in {p.name}")
    print(f"{len(paths)} source files, {links} links, {len(plots)} SVGs")
    check_write_page()
    check_replication_page()
    check_screen_page()
    if "quota.html" in REPORTS:
        check_quota_page()
    main = check_page("index")
    require(main.get("study") is not None and "learned-error" in {case["id"] for case in main["cases"]},
            "The distribution needs a complete study index. For a manual build run tools/verify.py --demo.")
    isolated = check_page("branch")
    manual = check_page("manual")
    drift = check_page("drift")
    require(manual["cases"][0]["trace"] == read(REPORT / "demo.json"), "manual example")
    for embedded in (manual, isolated, drift):
        require(embedded["study"] is None and embedded["maps"] == main["maps"] and
                embedded["draws"] == main["draws"], "standalone data mismatch")
    for c in main["cases"]:
        if c["origin"] == "学得策略":
            require(c["trace"] == read(REPORT / f"{c['id']}.json"), "lost learned trace")
    example = read(REPORT / "intervention.json")["case"]
    require(isolated["cases"] == [example], "isolated example")
    for zh, name in ((True, "fork.svg"), (False, "fork.en.svg")):
        require((REPORT / name).read_bytes() == preview(example, zh).encode("utf-8"),
                f"stale replay preview: {name}")
    checkpoints = read(REPORT / "drift.json")["checkpoints"]
    require([c["trace"] for c in drift["cases"]] == [p["trace"] for p in checkpoints],
            "drift checkpoints")
    print(f"{sum(name.endswith('.html') for name in REPORTS)} offline documents, "
          "embedded scripts, all case exports and policy references OK")
    return main["study"]


def check_tables(study):
    for zh, filename in ((False, "seeds.en.svg"), (True, "seeds.svg")):
        require((REPORT / filename).read_bytes() == seeds(study, zh).encode("utf-8"),
                f"stale paired seed preview: {filename}")
    observations = study.pop("observations")
    require(study == read(REPORT / "summary.json"), "summary differs from dashboard")
    require(study["failure"] == read(REPORT / "failure.json"), "failure selection mismatch")
    cfg = study["config"]
    n = 0
    with (REPORT / "metrics.csv").open(encoding="utf-8", newline="") as metrics, \
            (REPORT / "curves.csv").open(encoding="utf-8", newline="") as curves:
        rows = csv.DictReader(curves)
        for record, stored in zip(observations, csv.DictReader(metrics), strict=True):
            expected = {k: "" if v is None else str(v) for k, v in record.items() if k != "curve"}
            require(expected == stored, "cell metrics disagree with dashboard")
            for index, rate in enumerate(record["curve"]):
                point = next(rows)
                require(all(point[k] == stored[k] for k in ("map", "seed", "method", "raw_method", "axis"))
                        and int(point["episodes"]) == cfg["episodes"]
                        and int(point["wins"]) / cfg["episodes"] == rate
                        and int(point["budget"]) == index * cfg["budget"] // cfg["intervals"],
                        "plotted curve differs from CSV")
                n += 1
        require(next(rows, None) is None, "extra curve rows")
    print(f"{len(observations)} budget-specific records and {n} curve points agree")
    verify(False)


def check_records():
    counts, rates = {}, {}
    profiles = read(REPORT / "audit.json")["profiles"]
    runs = {p["run"]: p for p in profiles}
    registered = read(ROOT / "config/records.json")
    require(set(registered) == {f"{i:03d}" for i in range(1, len(PROFILES)+1)},
            "missing or unexpected published run identifiers")
    for number in sorted(set(registered) | set(runs)):
        if (ROOT / "STOP_REQUESTED").exists():
            raise SystemExit("release check stopped")
        folder = ROOT / "runs" / number
        info = parameters(folder)
        hashes = {f"runs/{number}/parameters.json": sha256((folder / "parameters.json").read_bytes()).hexdigest()}
        sources(folder)
        schedule = list(jobs(info))
        require({job_path(folder, j) for j in schedule} == set((folder/"cells").glob("*.json")),
                f"{number}: missing or unexpected cell")
        counts[number] = len(schedule)
        if number in runs:
            require(info["signature"] == runs[number]["signature"], "audit signature mismatch")
        for j in schedule:
            cell = job_path(folder, j)
            raw = cell.read_bytes()
            hashes[cell.relative_to(ROOT).as_posix()] = sha256(raw).hexdigest()
            record = json.loads(raw)
            verify_record(record, j)
            if number not in runs:
                continue
            result = record["result"]
            for indices in result["views"].values():
                p = result["points"][indices[-1]]
                k = number, j["map"], j["seed"], j["method"], p["real"]
                rates[k] = p["wins"] / p["episodes"]
        if number in registered:
            check_group(number, hashes, registered[number])
    n = len(rates)
    with (REPORT / "endpoint-probabilities.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            k = row["run"], row["map"], int(row["seed"]), row["raw_method"], int(row["real"])
            require(rates.pop(k, None) == float(row["sampled"]), "stale or duplicate endpoint")
            parts = [float(row[x]) for x in ("won", "timeout", "jammed")]
            require(all(0 <= p <= 1 for p in parts) and isclose(sum(parts), 1, abs_tol=1e-12, rel_tol=0),
                    "terminal outcome mass")
    require(not rates and sum(p["counts"]["endpoints"] for p in profiles) == n, "missing endpoint")
    print(f"{len(counts)} runs, {sum(counts.values())} committed cells and {n} distinct budget endpoints")


if __name__ == "__main__":
    check_tables(check_distribution())
    check_records()
