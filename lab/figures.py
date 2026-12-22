"""Static, bilingual SVG companions to the interactive learning curves."""
from __future__ import annotations

from html import escape
from math import ceil

from .storage import atomic

INK, MUTED, LINE = "#142943", "#526981", "#d9e4ed"
COLORS = {"A": "#455e78", "B1": "#995f0b", "C1": "#2b55bd"}
BUDGET_COLORS = ("#2b55bd", "#00715a")


def start(width, height, title, description):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
            '<rect width="100%" height="100%" rx="16" fill="#fff"/>',
            '<g font-family="Segoe UI, Microsoft YaHei, Arial, sans-serif" fill="#142943">']


def text(x, y, value, size=15, fill=INK, weight=400, anchor="start"):
    return (f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" font-weight="{weight}" '
            f'font-size="{size}" fill="{fill}">{escape(str(value))}</text>')


def line(x, y, xx, yy, color=LINE, width=1, dash=""):
    style = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{xx:.2f}" y2="{yy:.2f}" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round"{style}/>')


def dot(x, y, radius, color):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}"/>'


def signed(v, n=3):
    return f"{v:+.{n}f}".replace("-", "−")


def interval(delta):
    return f"{signed(delta['mean'])}   [{signed(delta['low'])}, {signed(delta['high'])}]"


def curves(study, zh):
    cfg = study["config"]
    title = "同样的学习器，两种预算" if zh else "One-step learning under two budgets"
    subtitle = (f"成功率按 {len(cfg['seeds'])} 个训练种子和 3 张地图等权平均。点间相隔 "
                f"{cfg['budget']//cfg['intervals']:,} 个预算单位。" if zh else
                f"Mean success across {len(cfg['seeds'])} paired training seeds and 3 maps. "
                f"Checkpoints every {cfg['budget']//cfg['intervals']:,} budget units.")
    svg = start(1120, 506, title, subtitle)
    svg += [text(36, 44, title, 26, weight=700), text(36, 76, subtitle, 15, MUTED)]
    labels = (["A 真实", "B1 回放", "C1 分支"] if zh else ["A Real", "B1 Replay", "C1 Branch"])
    for j, (name, c) in enumerate(COLORS.items()):
        x = 714+129*j
        svg += [line(x, 36, x+24, 36, c, 3, "5 4" if name == "A" else ""),
                text(x+32, 41, labels[j], 14, c, 650)]
    for j, axis in enumerate(("real", "total")):
        left = 86 + j*541
        width, top, height = 446, 141, 211
        group = study["views"][axis]["all"]
        heading = (["固定真实步", "固定训练总转移"] if zh else
                   ["Fixed real steps", "Fixed total training transitions"])[j]
        xlabel = (["真实环境步数", "真实与模拟转移总数"] if zh else
                  ["Real steps", "Real and simulated transitions"])[j]
        svg.append(text(left, 117, heading, 18, weight=650))
        for step in range(6):
            y = top + (5-step)*height/5
            svg += [line(left, y, left+width, y, "#96afc1" if step==4 else LINE, 1,
                         "5 5" if step==4 else ""),
                    text(left-12, y+5, f"{step*20}%", 13, MUTED, anchor="end")]
        for i in range(5):
            x = left+i*width/4
            svg.append(text(x, top+height+23, f"{cfg['budget']*i//4:,}", 13, MUTED, anchor="middle"))
        svg.append(text(left+width/2, 401, xlabel, 14, MUTED, anchor="middle"))
        for name, color in COLORS.items():
            values = group["rows"][name]["curve"]
            points = [(left+i*width/(len(values)-1), top+(1-value)*height)
                      for i, value in enumerate(values)]
            coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
            style = ' stroke-dasharray="5 4"' if name == "A" else ""
            svg.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" '
                       f'stroke-linejoin="round" stroke-linecap="round" points="{coords}"{style}/>')
            svg.append(dot(*points[-1], 4, color))
        effect = group["pairs"]["C1-B1"]
        caption = "C1 减 B1 的面积差" if zh else "C1 minus B1 area"
        svg += [line(left, 417, left+width, 417),
                text(left, 445, caption, 15, MUTED, 550),
                text(left+width, 445, interval(effect), 16, INK, 650, "end")]
    svg.append(text(36, 483, ("方括号为配对种子重采样的 95% 区间。横向虚线标出 80% 成功率。"
        if zh else "Brackets give paired seed bootstrap 95% intervals. Dashed horizontal lines mark 80% success."),
                    13, MUTED))
    return "\n".join(svg+["</g></svg>"])+"\n"


def effects(study, zh):
    names = ("B1-A", "C1-B1", "D1-C1", "C2-B2", "C4-B4", "M4-C4", "R4-M4", "R4-B4")
    title = "哪些改动提高了归一化面积" if zh else "Changes in normalized learning area"
    description = ("点为均值差，横线为配对种子重采样的 95% 区间。正值有利于左边的方法。"
                   if zh else "Points are mean differences with 95% paired seed intervals. Positive values favor the first method.")
    svg = start(1120, 568, title, description)
    svg += [text(36, 43, title, 26, weight=700), text(36, 75, description, 15, MUTED)]
    tables = [study["views"][axis]["all"]["pairs"] for axis in ("real","total")]
    extent = max(abs(table[p][side]) for table in tables for p in names for side in ("low","high"))
    bound = ceil(extent*10)/10
    for i, key in enumerate(names):
        y = 155+i*46
        if i in (1, 5, 6):
            svg.append(f'<rect x="23" y="{y-21}" width="1074" height="42" fill="#f0f6fb" rx="6"/>')
        svg.append(text(36, y+5, key.replace("-", " − "), 15, INK, 630))
    for j, table in enumerate(tables):
        color = BUDGET_COLORS[j]
        heading = (["固定真实步", "固定总转移"] if zh else ["Fixed real steps", "Fixed total transitions"])[j]
        x0 = 273+j*482
        scale = 113/bound
        svg.append(text(x0-113, 113, heading, 18, color, 650))
        for tick in (-bound, 0, bound):
            x = x0+scale*tick
            svg += [line(x, 133, x, 503, "#91a4b6" if tick==0 else LINE, 1.4 if tick==0 else 1),
                    text(x, 524, signed(tick,1) if tick else "0", 13, MUTED, anchor="middle")]
        for i, key in enumerate(names):
            y, delta = 155+i*46, table[key]
            low, high = x0+scale*delta["low"], x0+scale*delta["high"]
            svg += [line(low, y, high, y, color, 2.4), line(low, y-4, low, y+4, color, 1.5),
                    line(high, y-4, high, y+4, color, 1.5), dot(x0+scale*delta["mean"], y, 4.8, color),
                    text(x0+138, y+5, interval(delta), 14, INK)]
    note = ("跨过零的区间不能区分两种方法。多项切片仅作描述。" if zh else
            "An interval spanning zero is inconclusive. Additional contrasts are descriptive.")
    svg.append(text(36, 551, note, 13, MUTED))
    return "\n".join(svg+["</g></svg>"])+"\n"


def save(target, study):
    for name, fn in (("curves",curves), ("effects",effects)):
        for zh, ext in ((True,".svg"), (False,".en.svg")):
            atomic(target / (name+ext), fn(study, zh))
