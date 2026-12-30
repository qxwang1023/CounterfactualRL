"""Assemble the two offline 024 packets, checking each upstream commitment."""
from __future__ import annotations

from hashlib import sha256
import re

from . import quota_sheet as sheet
from .screen_view import escaped, wire
from .storage import atomic, canonical, digest, read
from .world import ROOT

REPORT = "quota.html"
SUMMARY = "config/quota-opportunities.json"
SCRIPTS = ("engine", "screen_queue", "quota_queue", "quota_sheet", "quota_bootstrap", "quota_reveal", "quota_format",
           "quota_decisions", "quota_summary", "quota_examples", "quota_markup", "quota_reader")
STYLES = ("quota", "quota_results")
DOCS = ("paid", "outcomes", "costs", "results", "timing", "extremes", "diagnostics", "opportunities")
CASES = ("quota", "ordering", "largest_primary", "largest_control")
MAPS = ("short", "medium", "long")
STEPS = (1500, 3000, 4500)


def require(ok, reason):
    if not ok:
        raise ValueError("quota reader: "+reason)


def entry_link():
    return ('<div class="lower-heading"><div>'
            '<h2>只抽查 5%，名额怎么分？</h2>'
            '<p>先看各场景能分到几席，再按名单复核。揭示后比较命中、漏报和实际计算时间。</p></div>'
            '<a id="quotaStudy" class="source" href="quota.html" '
            'style="white-space:nowrap;padding:9px 12px;text-underline-offset:4px">'
            '查看名额 · 中 / EN</a></div>')


def validate(before, commitment, documents):
    require(commitment == sheet.declaration(before), "input packet differs from pre-audit commitment")
    require(set(documents) == set(DOCS), "incomplete reveal")
    for name, item in documents.items():
        require(set(item) == {"body", "sha256"} and item["sha256"] == digest(item["body"])
                and item["body"]["schema"] == "quota-"+name+"/1", "changed "+name)
    src = {k: v["body"] for k, v in documents.items()}
    ids = {k: v["sha256"] for k, v in documents.items()}
    prev = before["queues"]
    for tag in ("paid", "outcomes", "costs"):
        record = src[tag]
        require(record["registration"] == before["registration"]
                and record["experiment"] == before["experiment"] and record["previous"] == prev
                and len(record["blocks"]) == len(before["blocks"]), "unlinked "+tag)
        prev = ids[tag]
    results = src["results"]
    require(results["registration"] == before["registration"] and results["experiment"] == before["experiment"]
            and results["outcomes"] == ids["outcomes"] and src["timing"]["costs"] == ids["costs"]
            and all(src[k]["results"] == ids["results"]
                    for k in ("timing", "extremes", "diagnostics", "opportunities"))
            and src["opportunities"]["timing"] == ids["timing"], "detached evidence")
    stats = results["statistics"]
    totals = before["totals"]
    require(all(stats["cohort"][k] == totals[k] for k in ("positions", "eligible", "flagged"))
            and stats["cohort"]["blocks"] == len(before["blocks"])
            and all(stats["panels"][k]["seats"] == n for k, n in totals["budgets"].items())
            and results["audits"]["purchases"] == totals["budgets"]["5"]*len(before["rules"])
            and src["extremes"]["cells"] == ["MM", "MR", "RM", "RR"], "changed scope")
    return src, ids


def observations(before, sources, offset):
    from tools.quota_blind import lottery
    records, tickets = [], []
    unique = targets = purchases = splits = 0
    for i, (doc, check, clock, packet) in enumerate(zip(
            *(sources[key]["blocks"] for key in ("outcomes", "paid", "costs")),
            before["blocks"], strict=True)):
        n = offset+i
        require(n == doc["number"] == check["number"] == clock["number"], "block order")
        index = {v: j for j, v in enumerate(lottery(n, "blind"))}
        require(packet["layers"] == "".join(str(k % 9) for k in index), "ticket order")
        tickets.append(index)
        gap = {j: int(x) for j, x in packet["gaps"]}
        online = dict(doc["difference"])
        split = {row[0]: row[1] for row in doc["splits"]}
        paid = check["observations"]
        require(len(online) == len(doc["difference"]) and len(split) == len(doc["splits"])
                and all(v and type(v) is int for v in online.values())
                and all(type(v) is int and 0 < v <= 128 for v in split.values()), "online table")
        eligible = 0
        for slot, j in index.items():
            den = 600**(16, 20, 25)[slot % 9//3]
            actual = online.get(slot, 0)
            require(abs(actual) <= den and (slot in split or actual == gap.get(j, 0)), "online numerator")
            if 100*abs(gap.get(j, 0)) < den:
                eligible += 1
                targets += 20*abs(actual) >= den
        require(check["purchases"] == len(before["rules"])*(eligible//20)
                and len(set(row[0] for row in paid)) == len(paid)
                and all(m-r == online.get(slot, 0) and h == split.get(slot)
                        for slot, m, r, h, *_ in paid), "actual R versus census")
        records.append(dict(online=sorted([index[k], str(v)] for k, v in online.items()),
                            split=sorted([index[k], v] for k, v in split.items()),
                            audited=sorted(index[row[0]] for row in paid)))
        unique += len(paid)
        splits += len(split)
        purchases += check["purchases"]
    result = sources["results"]
    require(targets == result["statistics"]["cohort"]["targets"]
            and unique == result["audits"]["unique"] and purchases == result["audits"]["purchases"]
            and splits == result["audits"]["split_actions"], "reveal totals")
    return records, tickets


def examples(sources, tickets, records, offset):
    """The viewer uses anonymous IDs throughout, including the selected witnesses."""
    extreme = sources["extremes"]
    cases = sources["results"]["mechanism"]["cases"]
    require(set(cases) == set(extreme["cases"]) == set(CASES), "case categories")
    traces, cards, needed = {}, {}, set()
    for bundle in extreme["seeds"]:
        i = bundle["number"]-offset
        require(0 <= i < len(records), "trace block")
        for item in bundle["traces"]:
            slot = item["slot"]
            j = tickets[i][slot]
            name = f"{i}/{j}"
            event = item["event"]
            first = event["first"]["action"]
            online = int(dict(records[i]["online"]).get(j, "0"))
            require(name not in traces and slot//9 == bundle["index"]
                    and item["map"] == MAPS[slot % 9//3] and item["step"] == STEPS[slot % 3]
                    and digest([event[k] for k in ("t", "source", "first", "decision", "tapes", "end_q", "bills")])
                    == item["trajectory"] and event["t"] == item["step"]
                    and first == dict(records[i]["split"]).get(j), "trajectory identity")
            steps = item["timeline"]
            require(steps[0][0] == 0 and steps[-1][0] == 128
                    and steps[-1][1]-steps[-1][4] == online and
                    steps[-1][1:] == bundle["positions"][slot % 9]["values"], "trace endpoint")
            frames = {}
            for side in ("M", "R"):
                values = item["frames"][side]
                require(len(values) == 128 and digest(values) == event["tapes"][side], "changed frames")
                # Retain every real transition and the simulated action. Complete
                # source and response transitions remain in the portable JSON.
                frames[side] = [[row[4], row[5], row[6], row[8][1]] for row in values]
            traces[name] = dict(map=item["map"], step=item["step"], first=first,
                                trajectory=item["trajectory"], decision=event["decision"],
                                source=event["source"], timeline=[[h, *map(str, v)] for h, *v in steps],
                                frames=frames)
    for key in CASES:
        chosen, linked = cases[key], extreme["cases"][key]
        require((chosen is None) == (linked is None), "missing case link")
        if not chosen:
            cards[key] = None
            continue
        i = chosen["number"]-offset
        slot, other = chosen["slot"], chosen["witness"]
        require(0 <= i < len(tickets) and linked["number"] == chosen["number"]
                and linked["missed"] == slot and linked["rule"] == chosen["rule"]
                and linked["selected"] == (None if other is None else other["slot"])
                and chosen["missed"] and (key not in ("quota", "ordering") or chosen[key]),
                "wrong missed example or counterpart")
        j = tickets[i][slot]
        witness = None if other is None else tickets[i][linked["selected"]]
        needed.add(f"{i}/{j}")
        if witness is not None:
            needed.add(f"{i}/{witness}")
        shown = {k: chosen[k] for k in (
            "scene", "map", "step", "rule", "rank", "scene_rank", "scene_seats", "scene_targets", "scene_hits",
            "cell_seats", "cell_targets", "cell_hits", "scene_extra_needed", "seats", "quota", "ordering")}
        cards[key] = dict(**shown, block=i, missed=j, witness=witness,
                          same_cell=linked["same_cell"], selected_target=linked["selected_target"],
                          direct_swap_net=linked["direct_swap_net"], next_in_scene=linked["next_in_scene"])
    require(set(traces) == needed, "unmatched traces")
    return dict(cards=cards, traces=traces)


def assemble(before, commitment, documents, boards, *, offset=0):
    src, identities = validate(before, commitment, documents)
    records, tickets = observations(before, src, offset)
    cases = examples(src, tickets, records, offset)
    results = src["results"]
    parts = {k: v for k, v in results["mechanism"].items() if k != "cases"}
    redraws = {k: {tag: v[tag] for tag in ("totals", "estimates", "sha256")}
               for k, v in results["redraws"].items()}
    require(set(boards) == set(MAPS) and tuple(boards[m]["limit"] for m in MAPS) == (16, 20, 25),
            "map version")
    after = dict(schema="quota-reveal/1", packet=commitment["body"]["packet"],
                 commitment=commitment["sha256"], receipts=identities, blocks=records, boards=boards,
                 examples=cases, stats=results["statistics"], mechanism=parts, audits=results["audits"],
                 redraws=redraws, ties=results["ties"], clock=src["timing"]["accounting"],
                 robustness=src["diagnostics"], opportunities=src["opportunities"])
    return dict(before=before, after=wire(after))


def payload(root=ROOT):
    before = sheet.sheet(root)
    commitment = sheet.confirm(before, root)
    ready = sheet.checked(root, "config/quota-ready.json")
    require(ready["sha256"] == before["experiment"]
            and ready["body"]["registration"] == before["registration"], "code version")
    documents = {k: sheet.checked(root, f"config/quota-{k}.json") for k in DOCS}
    boards = read(root/"config/maps.json")
    return assemble(before, commitment, documents, boards)


def page(data, root=ROOT):
    def asset(name):
        return (root/"web"/name).read_text(encoding="utf-8")
    def checksum(text):
        return sha256(text.encode("utf-8")).hexdigest()
    before, after = (escaped(data[k]) for k in ("before", "after"))
    require(checksum(before) == data["after"]["packet"], "pre-audit bytes")
    template = asset(REPORT)
    style = "\n".join(asset(tag+".css") for tag in STYLES)
    scripts = "\n".join(asset(tag+".js") for tag in SCRIPTS)
    bindings = dict(STYLE=style, SCRIPTS=scripts, INPUT=before, OUTCOME=after, COUNT=str(len(data["before"]["blocks"])),
                    INPUT_SHA=checksum(before), OUTCOME_SHA=checksum(after))
    require("</script" not in scripts.lower() and "</style" not in style.lower()
            and sorted(re.findall(r"@@([A-Z_]+)@@", template)) == sorted(bindings), "unsafe template")
    return re.sub(r"@@([A-Z_]+)@@", lambda m: bindings[m.group(1)], template)


def materials(data, root=ROOT):
    """Compute all five files before publishing the first one."""
    from . import quota_plot
    outputs = {REPORT: page(data, root)}
    for zh, ending in ((True, ".svg"), (False, ".en.svg")):
        outputs["quota"+ending] = quota_plot.preview(data["after"]["stats"], zh)
        outputs["quota-cost"+ending] = quota_plot.timing(data["after"]["clock"], zh)
    return outputs


def build(root=ROOT, *, target=None):
    folder = target if target is not None else root/"report"
    outputs = materials(payload(root), root)
    for name, body in outputs.items():
        atomic(folder/name, body)
    return folder/REPORT


if __name__ == "__main__":
    print(build().name)
