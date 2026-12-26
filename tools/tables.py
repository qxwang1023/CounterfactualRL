"""Generate and check bilingual README excerpts against the same saved metrics."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.storage import atomic, read

BEGIN, END = "<!-- results:begin -->", "<!-- results:end -->"
METHODS = "A B1 C1 D1 B2 C2 D2 B4 C4 D4 M4 R4".split()


def fmt_effect(obj):
    return (f"{obj['mean']:+.4f} [{obj['low']:+.4f}, {obj['high']:+.4f}]").replace("-", "−")


def area(r):
    return f"{r['auc']:.3f} ± {r['auc_sd']:.3f}"


def headline(study, zh):
    """Summarize the primary contrast from the same paired estimates as the full table."""
    budget = study["config"]["budget"]
    lines = [("|预算|C1 减 B1 的面积差|95% 配对区间|C1 更高 / 持平 / B1 更高|" if zh else
              "|Budget|Area difference, C1 − B1|Paired 95% interval|C1 higher / tied / B1 higher|"),
             "|---|---:|---:|---:|"]
    labels = (("个真实步", "次真实与模拟转移") if zh else
              ("real steps", "real + simulated transitions"))
    for axis, label in zip(("real", "total"), labels):
        effect = study["views"][axis]["all"]["pairs"]["C1-B1"]
        delta, interval = fmt_effect(effect).split(" ", 1)
        positive, negative = effect["positive"], effect["negative"]
        tied = effect["n"] - positive - negative
        lines.append(f"|{budget:,} {label}|**{delta}**|{interval}|{positive} / {tied} / {negative}|")
    return "\n".join(lines)


def budget_shift(study, zh):
    """Show both sides of the change in the primary contrast."""
    real, total = [study["views"][axis]["all"]["rows"] for axis in ("real", "total")]
    c = real["C1"]["auc"] - total["C1"]["auc"]
    b = real["B1"]["auc"] - total["B1"]["auc"]
    if not (c > b > 0):
        raise ValueError("Review the direction of the primary contrast before updating the caption.")
    steps = f"{total['C1']['real']:,.0f}"
    replay = f"{total['B1']['replay']:,.0f}"
    if zh:
        return (f"换成总转移预算后，C1 只走 {steps} 个真实步，平均面积下降 {c:.4f}。"
                f"B1 的回放也减至 {replay} 次，平均面积下降 {b:.4f}。C1 减 B1 的面积差共下降 {c-b:.4f}。")
    return (f"Under the total budget, C1 takes {steps} real steps and its mean area falls by {c:.4f}. "
            f"B1 also cuts replay to {replay} updates and loses {b:.4f}. "
            f"The gap shifts by {c-b:.4f} toward B1.")


def block(study, zh):
    left, right = (study["views"][axis]["all"] for axis in ("real","total"))
    caption = ("每格为 20 个种子的均值。面积另列种子间样本标准差。先在同一种子内平均三图。"
               if zh else "Means across 20 seeds after averaging three maps per seed. Area includes the sample SD across seeds.")
    head = ("|方法|真实步面积|总量面积|真实步末端成功|总量末端成功|" if zh else
            "|Method|Real-step area|Total-cost area|End success, real|End success, total|")
    lines = [caption, "", head, "|---|---:|---:|---:|---:|"]
    for name in METHODS:
        a, b = left["rows"][name], right["rows"][name]
        lines.append(f"|{name}|{area(a)}|{area(b)}|{a['rate']:.1%}|{b['rate']:.1%}|")
    lines += ["", "配对面积差与 95% 区间" if zh else "Paired area differences and 95% intervals", "",
              "|对照|固定真实步|固定总转移|" if zh else "|Contrast|Fixed real steps|Fixed total transitions|",
              "|---|---:|---:|"]
    for key in ("C1-B1", "D1-C1", "M4-C4", "R4-M4", "R4-B4"):
        a = fmt_effect(left["pairs"][key])
        b = fmt_effect(right["pairs"][key])
        lines.append(f"|{key.replace('-', ' − ')}|{a}|{b}|")
    return "\n".join(lines)


def diagnostic(data, zh):
    early, late = data["checkpoints"]
    before = early["probability"]["won"]
    after = late["probability"]["won"]
    edited = data["restored_preference"]["won"]
    changes = [r for r in data["row_updates"] if "p_before" in r]
    last = changes[-1]
    if zh:
        return (f"两个检查点的整局胜率从 {before:.2%} 降到 {after:.2%}。"
                f"只把末端的这个表项恢复为原来的首选，保留探索率，胜率回到 {edited:.2%}。"
                f"该路口首选在这段时间变了 {len(changes)} 次。最后一次是第 {last['update']:,} 次 Q 更新，"
                f"更新前后胜率从 {last['p_before']:.2%} 降到 {last['p_after']:.2%}。")
    return (f"Success fell from {before:.2%} to {after:.2%} between checkpoints. "
            f"Restoring only the earlier preference at that one state, with exploration still active, "
            f"gave {edited:.2%}. The preferred turn changed {len(changes)} times in this interval. "
            f"The last switch was Q update {last['update']:,}, when success moved from "
            f"{last['p_before']:.2%} to {last['p_after']:.2%}.")


def verify(update: bool):
    study = read(ROOT/"report/summary.json")
    drift = read(ROOT/"report/drift.json")
    if drift["signature"] != study["signature"]:
        raise SystemExit("the drift diagnostic comes from a different study")
    for filename, zh in [("README.md",False),("README.zh-CN.md",True)]:
        path = ROOT/filename
        contents = path.read_text(encoding="utf-8")
        for begin, end, body in (("<!-- headline:begin -->", "<!-- headline:end -->", headline(study, zh)),
                                 ("<!-- shift:begin -->", "<!-- shift:end -->", budget_shift(study, zh)),
                                 (BEGIN, END, block(study, zh)),
                                 ("<!-- audit:begin -->", "<!-- audit:end -->", diagnostic(drift, zh))):
            if contents.count(begin) != 1 or contents.count(end) != 1:
                raise SystemExit("result markers missing in "+filename)
            front, rest = contents.split(begin)
            existing, back = rest.split(end)
            desired = "\n\n" + body + "\n\n"
            if not update and existing != desired:
                raise SystemExit(f"data mismatch in {filename}")
            contents = front+begin+desired+end+back
        if update:
            atomic(path, contents)
    print("readme tables and diagnostic", "updated" if update else "match summary.json and drift.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    verify(parser.parse_args().write)
