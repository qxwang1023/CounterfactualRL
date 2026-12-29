"""Assemble the offline audit reader from portable evidence only."""
from __future__ import annotations

from hashlib import sha256
import re

from . import screen_sheet
from .storage import atomic, canonical, digest, read
from .world import ROOT

REPORT = "screen.html"
SUMMARY = "config/screen-checks.json"
SCRIPTS = ("engine", "screen_queue", "screen_sheet", "screen_format", "screen_grid", "screen_review",
           "screen_replay", "screen_curve", "screen_ledger", "screen_findings", "screen_examples", "screen")
STYLES = ("screen", "screen_findings")


def entry_link():
    return ('<div class="lower-heading"><div>'
            '<h2>只有少量抽查名额，先查哪几处？</h2>'
            '<p>看完已有记录后排队，再揭示在线结果。用相同名额比较十种规则，追踪抽查的得失。</p></div>'
            '<a id="screenStudy" class="source" href="screen.html" '
            'style="white-space:nowrap;padding:9px 12px;text-underline-offset:4px">'
            '打开抽查名单 · 中 / EN</a></div>')


def checked(root, name):
    """Do not need a training interpreter, local runs or even a docs tree here."""
    path = root / name
    doc = read(path)
    if (path.resolve() != path or set(doc) != {"body", "sha256"} or digest(doc["body"]) != doc["sha256"]
            or path.read_bytes() != (canonical(doc)+"\n").encode("utf-8")):
        raise ValueError("Invalid public evidence in "+name)
    return doc


def wire(value):
    """Only integers that cannot round-trip through binary64 become strings."""
    if type(value) is int and abs(value) >= 2**53:
        return str(value)
    if isinstance(value, dict):
        return {k: wire(v) for k, v in value.items()}
    if isinstance(value, list):
        return [wire(v) for v in value]
    return value


def observations(outcomes):
    """Retain just D and the first action split on the main 128-step panel."""
    records = []
    for block in outcomes["blocks"]:
        records.append(dict(difference=[[i, str(n)] for i, n in block["difference"]],
                            first=[[v[0], v[1]] for v in block["separated"]]))
    return records


def payload(root=ROOT):
    before = screen_sheet.sheet(root)
    reader = screen_sheet.confirm(before, root)
    linked = checked(root, SUMMARY)["body"]
    if linked["schema"] != "audit-reader-checks/1":
        raise ValueError("Wrong sensitivity summary")
    results = checked(root, "config/screen-results.json")
    outcomes = checked(root, "config/screen-outcomes.json")
    costs = checked(root, "config/screen-costs.json")
    items = checked(root, "config/screen-examples.json")
    draws = checked(root, "config/screen-conditional.json")
    variants = checked(root, "config/screen-witness.json")
    pairs = checked(root, "config/screen-pairs.json")
    prior = checked(root, screen_sheet.COMMITMENT)
    s, truth, examples = results["body"], outcomes["body"], items["body"]
    if (linked["inputs"] != dict(estimates=results["sha256"], conditional=draws["sha256"], witness=variants["sha256"],
                                  examples=items["sha256"], reader=prior["sha256"], pairs=pairs["sha256"])
            or linked["pairs"]["sha256"] != pairs["sha256"]
            or truth["seal"] != before["seal"] or truth["registration"] != before["registration"]
            or s["inputs"] != dict(registration=before["registration"], seal=before["seal"],
                                   outcomes=outcomes["sha256"], costs=costs["sha256"])
            or costs["body"]["outcomes"] != outcomes["sha256"]
            or truth["checks"] != s["verification"] or len(truth["blocks"]) != reader["blocks"]
            or examples["estimates"] != results["sha256"] or examples["registration"] != before["registration"]
            or draws["body"]["inputs"]["cases"] != items["sha256"]
            or variants["body"]["inputs"]["cases"] != items["sha256"]
            or set(variants["body"]["cases"]) != set(examples["cases"])
            or examples["roster"]["planned"] != s["examples"]):
        raise ValueError("Wrong parent study for the revealed evidence")
    if (s["primary"] != s["curve"]["10"] or s["primary"]["audits"] != before["totals"]["seats"]
            or s["primary"]["eligible"] != before["totals"]["eligible"]):
        raise ValueError("Budget or pool changed")
    for rate, bound in reader["weighted_flag_replacements"].items():
        if any(linked["replacements"][rate][k] != v for k, v in bound.items()):
            raise ValueError("Changed pre-reveal replacement bound")
    after = dict(schema="audit-review/1", records=observations(truth), stats=s,
                 costTest=linked["prices"], pairTest=linked["pairs"], examples=examples,
                 oneStep={k: v["summary"] for k,v in variants["body"]["cases"].items()},
                 conditional=draws["body"]["cases"], lotteries=linked["lotteries"],
                 replacements=linked["replacements"], maps=read(root/"config/maps.json"))
    return dict(before=before, after=wire(after))


def escaped(data):
    return canonical(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def page(data, root=ROOT):
    def asset(name):
        return (root / "web" / name).read_text(encoding="utf-8")

    def checksum(s):
        return sha256(s.encode("utf-8")).hexdigest()

    template = asset("screen.html")
    before, after = (escaped(data[k]) for k in ("before", "after"))
    style = "\n".join(asset(k+".css") for k in STYLES)
    scripts = "\n".join(asset(k+".js") for k in SCRIPTS)
    params = dict(STYLE=style, DATA=before, TRUTH=after, CODE=scripts,
                  BEFORE_SHA=checksum(before), AFTER_SHA=checksum(after))
    if ("</script" in scripts.lower() or "</style" in style.lower()
            or sorted(re.findall(r"@@([A-Z_]+)@@", template)) != sorted(params)):
        raise ValueError("Unsafe script or inconsistent reader template")
    return re.sub(r"@@([A-Z_]+)@@", lambda m: params[m.group(1)], template)


def build(root=ROOT, *, target=None):
    from .screen_plot import preview
    output = (target if target is not None else root/"report") / REPORT
    data = payload(root)
    atomic(output, page(data, root))
    for zh, name in ((True, "screen.svg"), (False, "screen.en.svg")):
        atomic(output.with_name(name), preview(data["after"]["stats"], zh))
    return output


if __name__ == "__main__":
    print(build().name)
