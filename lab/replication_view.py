"""Produce a portable bilingual reader from the public frozen evidence.

The page needs no experiment directory, network, JS package, or web server.
Every plotted point represents a recorded complete step. Exact integer counts
remain in the source package. Only the rendered probabilities use binary64.
"""
from __future__ import annotations

from collections import Counter
from math import fsum
from pathlib import Path

from .replication_data import (CELLS, MARKS, TICKET, VALUES, checked, history, identify,
                               opening, positions, read_panel)
from .replication_stats import category, contrast, timeline
from .storage import atomic, canonical, digest, read
from .write_fork import check

ROOT = Path(__file__).resolve().parents[1]
REPORT = "replication.html"
SUMMARY = "replication-summary.json"


def entry_link():
    """Keep the original replay controls in view, with the new study below the replay."""
    return ('<div class="lower-heading"><div>'
            '<h2>固定后续经验，估计会差多少？</h2>'
            '<p>同一次已支付的模拟，分别写入答案或回放来源经验。'
            '对照新旧样本，追踪四次检查之间的误差。</p></div>'
            '<a id="replicationStudy" class="source" href="replication.html" '
            'style="white-space:nowrap;padding:9px 12px;text-underline-offset:4px">'
            '查看误差时间轴 · 中 / EN</a></div>')


def change_points(rows, denominator, pool):
    """Run lengths for each of the four cells. Identical channels share a column."""
    output = []
    unique = {}
    for j, column in enumerate(zip(*rows, strict=True)):
        if column in unique:
            output.append(unique[column])
            continue
        unique[column] = j
        changes = []
        last = None
        for h, x in enumerate(column):
            if last != x:
                value = x/denominator
                changes.extend((h, pool.setdefault(value, len(pool))))
                last = x
        output.append(changes)
    return output


def compact(event, data, scope, denominator, pool, plan):
    from tools.replication_engine import decode_path

    path = decode_path(data["whole"], denominator)
    check(digest(path) == data["sha256"], "timeline integrity")
    for h, coarse in zip(plan["horizons"], event["y"], strict=True):
        check(all(abs(n/denominator-v) <= plan["tolerance"]
                  for n, v in zip(path[h], coarse, strict=True)), "four-cell timeline alignment")
    info = timeline(path, denominator, plan["horizons"])
    state = data["state"]
    check(state["rejoin"] is None or state["split"] is not None and
          1 <= state["split"] < state["rejoin"] <= 512, "state recovery order")
    action = event["first"][MARKS.index("action")]
    check(info["first"] is None or action is not None and info["first"] >= action,
          "gap before behavior")
    return dict(scope=scope, steps=change_points(path, denominator, pool),
                bouts=info["bouts"], peak=info["peak_h"], sparse=info["sparse_h"],
                first=info["first"], state=state, sha256=data["sha256"])


def cohort(events, seeds, headline, plan):
    """Check the summary fields used in the reader against the actual selected sample."""
    expected = list(positions(plan, seeds))
    check(set(events) == set(expected) and len(expected) == 9*len(seeds), "event coverage")
    check(all(k is None or k in events for k in headline["examples"].values()), "case selection")
    panels = {}
    for i, h in enumerate(plan["horizons"]):
        table = headline["tables"][str(h)]
        row = table["overall"]
        n = len(expected)
        check(row["n"] == n and table["seeds"] == len(seeds), "cohort size")
        values = [contrast(events[k]["y"][i]) for k in expected]
        for k, actual in row["mean"].items():
            check(abs(fsum(s[k] for s in values)/n-actual) <= plan["tolerance"], "cohort mean")
        check(sum(v["abs_E"] >= plan["tail"] for v in values) == row["tail"], "tail size")
        for target in ("F", "FM", "FR"):
            counts = Counter(category(v["D"], v[target], plan["material"]) for v in values)
            stats = row["screening"][target]
            check(sum(counts.values()) == stats["total"] and
                  all(stats[k] == counts[k] for k in
                      ("same", "reversal", "miss", "false_alarm", "neither")), "screening counts")
        panels[str(h)] = {k: table[k] for k in ("seeds", "overall", "tail_seeds", "influence")}
        if h == plan["primary"]:
            key = expected[max(range(n), key=lambda j: values[j]["abs_E"])]
            check(key == headline["examples"]["largest"], "maximum example")
            panels[str(h)].update(intervals=table["intervals"], decision=table["decision"])
    return dict(events=events, seeds=seeds, examples=headline["examples"], tables=panels)


def diagnostics(folder, maps, main, summary, plan):
    """Render signed terms only for the new cohort at the audited horizon."""
    traces = checked(folder / "replication-traces.json")
    panel = checked(folder / "replication-components.json")
    rates = checked(folder / "replication-screening.json")
    check(panel["trace"] == digest(traces) and traces["info"]["grid"] == summary["panels"]["main"]
          and traces["info"]["reference"] == rates["reference"] == summary["panels"]["reference"]
          and traces["info"]["signature"] == rates["signature"] == summary["signature"]
          and traces["info"]["h"] == rates["h"] == plan["primary"]
          and panel["rows"].keys() == main["events"].keys(), "diagnostic scope")
    slot = plan["horizons"].index(plan["primary"])
    fields = ("real", "model", "real_changes", "model_changes", "source_changes", "state_count")
    rows = {}
    for key, values in panel["rows"].items():
        scale = 4 * 600**maps[identify(key)[1]]["limit"]
        entry = dict(zip(panel["fields"], values, strict=True))
        result = [entry[f]/scale if f in ("real","model") else entry[f] for f in fields]
        error = contrast(main["events"][key]["y"][slot])["E"]
        check(abs(result[0]+result[1]-error) <= plan["tolerance"], "diagnostic total")
        top = entry["leading"]
        result.append(dict(state=top["state"], term=top["term"]/scale) if top else None)
        rows[key] = result
    values = summary["current"]["tables"][str(plan["primary"])]["overall"]["screening"]["F"]
    rate = rates["rates"]["large_miss"]
    check((values["online_tail"], values["missed_tail"]) == (rate["denominator"], rate["numerator"]),
          "screening denominator")
    return dict(rows=rows, fields=[*fields, "leading"], components_sha256=digest(panel),
                large_miss=dict(rate=rate["rate"], seeds=rate["contributing_seeds"],
                                ci=rates["resampled"]["large_miss"]["ci"]))


def payload(root=ROOT):
    p, _, selection, signature = opening(root)
    folder = root / "config"
    summary = checked(folder / SUMMARY)
    main = read_panel("main", root)
    dense = read_panel("dense", root)
    illustrations = checked(folder / "replication-illustrations.json")
    historical_seeds, historical = history(root)
    historical_trace = checked(folder / "write-evidence.json")["time"]["positions"]
    maps = read(folder / "maps.json")
    info = illustrations["info"]
    check(signature == info["signature"] == summary["signature"] and
          digest(main) == info["panel"] == summary["panels"]["main"] and
          digest(dense) == summary["panels"]["dense"], "timeline parent")
    check(historical_seeds == info["historical"] and
          info["predecessors"] == digest(historical_trace), "historical parent")
    extras = set(info["case_only"])
    check(set(illustrations["events"]) == set(historical) | extras and
          extras == {k for k in summary["current"]["examples"].values() if k} - dense["events"].keys(),
          "wrong illustration population")
    curves, pool = {}, {}
    for scope, group in (("planned", dense["events"]), ("archive", illustrations["events"])):
        for key in sorted(group):
            record = group[key]
            if key in historical:
                check(record["half_and_whole"] == historical_trace[key]["series_sha256"],
                      "historical sequence")
                event = historical[key]
            else:
                event = main["events"][key]
            den = 600**maps[identify(key)[1]]["limit"]
            check(key not in curves, "overlapping timeline sets")
            curves[key] = compact(event, record, "illustration" if key in extras else scope, den, pool, p)
    high = [value for value in curves.values() if value["scope"] == "planned" and value["bouts"]]
    caught = sum(any(a <= h <= b for a, b in row["bouts"] for h in p["horizons"]) for row in high)
    target = summary["dense"]["overall"]
    check((len(dense["events"]), len(high), caught) ==
          (target["n"], target["ever"], target["caught"]), "incorrect observation subset")
    fresh = cohort(main["events"], selection["training"], summary["current"], p)
    prior = cohort(historical, historical_seeds, summary["prior"], p)
    previous = checked(folder / "write-display.json")
    check(previous["signature"] == read(folder / "write-lock.json")["signature"], "earlier study")
    fresh.update(design=signature, observations=summary["panels"]["main"])
    prior.update(design=previous["signature"], observations=digest(previous))
    return dict(schema="paid-write-reader/1", signature=signature, summary=digest(summary),
                plan={k: p[k] for k in ("maps", "interventions", "horizons", "primary", "epsilon",
                                        "material", "attention", "tail", "tolerance")},
                diagnostics=diagnostics(folder, maps, main, summary, p),
                maps=maps, fields=dict(y=list(CELLS), ticket=list(TICKET), q=list(VALUES),
                                       first=list(MARKS), decision=["x", "y", "left", "M", "R"]),
                cohorts={"022": fresh, "021": prior}, curves=curves, pool=list(pool),
                dense=summary["dense"], schedules=summary["schedules"],
                anchor=summary["anchor"], future=summary["future"])


def page(data, root=ROOT):
    def asset(suffix):
        return (root / "web" / ("replication."+suffix)).read_text(encoding="utf-8")

    safe = canonical(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    code = (root / "web/replication_math.js").read_text(encoding="utf-8") + "\n" + asset("js")
    return (asset("html").replace("@@STYLE@@", asset("css"))
            .replace("@@CODE@@", code).replace("@@DATA@@", safe))


def build(root=ROOT, *, target=None):
    from .replication_plot import preview
    output = (target if target is not None else root/"report") / REPORT
    data = payload(root)
    atomic(output, page(data, root))
    for zh, name in ((True,"replication.svg"), (False,"replication.en.svg")):
        atomic(output.with_name(name), preview(data, zh))
    return output


if __name__ == "__main__":
    print(build().name)
