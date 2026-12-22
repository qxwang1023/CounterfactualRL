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


def verify(update: bool):
    study = read(ROOT/"report/summary.json")
    for filename, zh in [("README.md",False),("README.zh-CN.md",True)]:
        path = ROOT/filename
        contents = path.read_text(encoding="utf-8")
        if contents.count(BEGIN)!=1 or contents.count(END)!=1:
            raise SystemExit("result markers missing in "+filename)
        front, rest = contents.split(BEGIN)
        existing, back = rest.split(END)
        desired = "\n\n"+block(study,zh)+"\n\n"
        if update:
            atomic(path,front+BEGIN+desired+END+back)
        elif existing != desired:
            raise SystemExit(f"table mismatch in {filename}")
    print("readme tables", "updated" if update else "match report/summary.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    verify(parser.parse_args().write)
