"""A static, accessible audit budget curve for each README."""
from __future__ import annotations

from html import escape
from math import ceil


def preview(stats, zh):
    def label(cn, en):
        return cn if zh else en

    def text(x, y, value, css="small", anchor="start"):
        return (f'<text x="{x}" y="{y}" class="{css}" text-anchor="{anchor}">'
                f'{escape(str(value))}</text>')

    def interval(k):
        v = stats["intervals"]["additional_per100"][k]
        return f'[{v["low"]:.2f}, {v["high"]:.2f}]' if v["valid"] else "—"

    def sign(value):
        if value is None:
            return "—"
        return f"{value:+.2f}" if value else "0.00"

    primary = stats["primary"]
    n, a, t, k, missed = (primary[key] for key in ("eligible", "hits", "targets", "audits", "missed"))
    random = primary["controls"]["uniform"]
    flag = primary["controls"]["weighted_flag"]
    coverage = primary["coverage_percent"]
    fraction = f"{coverage:.1f}%" if coverage is not None else "—"
    rates = sorted(map(int, stats["curve"]))
    rows = [stats["curve"][str(r)] for r in rates]
    if len(rates) != 9 or not (rates[0] == 0 and rates[-1] == 100 and 10 in rates):
        raise ValueError("Expected nine budget points")
    if stats["curve"]["10"] != primary:
        raise ValueError("Primary estimate differs from its curve")
    actual = [z["hits"] for z in rows]
    weighted = [z["controls"]["weighted_flag"]["hits"] for z in rows]
    reference = [z["controls"]["uniform"]["hits"] for z in rows]
    headline = label("抽查相同次数，能多找到多少漏报？", "How many more missed effects can the same audits find?")
    delta = sign(random["additional_per100"])
    sub = label(f"候选 {n:,} 处，目标 {t} 处。10% 档查到 {a} 处，均匀随机期望 {random['hits']:.2f} 处。",
                f"{t} targets in {n:,} candidates. At 10%, {a} found versus {random['hits']:.2f} expected under uniform sampling.")
    short = label(f"每百次审计增量 {delta}，95% 区间 {interval('uniform')}。",
                  f"Extra per 100 audits {delta}, 95% interval {interval('uniform')}.")
    opening = label("预登记　·　10% 档", "REGISTERED  ·  10% BUDGET")
    claim = label("每百次相对均匀随机的增量", "Extra per 100 vs uniform")
    compare = label("相对同权重分歧标记", "Versus the same-weight flag")
    legend = [label("主规则", "Primary"), label("加权标记", "Flag × weight"), label("随机期望", "Uniform mean")]
    x0, step, base, height = 464, 78, 405, 217
    limit = max(4, 4*ceil(t/4))
    x = lambda i: x0+i*step
    y = lambda value: round(base-value*height/limit, 2)
    selected = x(rates.index(10))
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 530" role="img" aria-labelledby="title detail">',
        f'<title id="title">{escape(headline)}</title>',
        f'<desc id="detail">{escape(sub+" "+short)}</desc>',
        '<style>text{font:18px "Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;fill:#123747}'
        '.title{font-size:31px;font-weight:650}.meta{font-size:16px;font-weight:650;fill:#08665e}'
        '.large{font-size:58px;font-weight:700;fill:#08665e}.bold{font-weight:650;font-size:20px}'
        '.small{font-size:17px;fill:#456271}.tick{font-size:16px;fill:#456271}</style>',
        '<rect width="1160" height="530" fill="#fff"/>',
        '<path d="M30 102H1130M30 464H1130" fill="none" stroke="#bdd0d8"/>',
        text(32, 46, headline, "title"), text(33, 80, sub),
        '<rect x="30" y="126" width="350" height="320" fill="#f3f8fb" rx="6"/>',
        text(52, 161, opening, "meta"), text(52, 221, delta, "large"), text(52, 253, claim, "bold"),
        text(52, 283, "95% "+interval("uniform")),
        '<path d="M52 304H358" stroke="#bdd0d8"/>',
        text(52, 332, label(f"实查 {k:,} 处 · 覆盖 {fraction}", f"{k:,} audits · {fraction} covered"), "bold"),
        text(52, 358, label(f"剩余 {missed} 处漏报", f"{missed} targets left")),
        text(52, 396, compare, "meta"),
        text(52, 423, sign(flag["additional_per100"])+"   "+interval("weighted_flag")),
        text(425, 140, label("查到的目标数", "Targets found"), "bold"),
        f'<rect x="{selected-29}" y="171" width="58" height="274" rx="5" fill="#eaf1fa"/>'
    ]
    for i in range(5):
        value = i*(limit//4)
        parts.extend([f'<path d="M449 {y(value)}H1101" stroke="#d8e5e9"/>',
                      text(435, y(value)+5, value, "tick", "end")])
    for i, rate in enumerate(rates):
        parts.append(text(x(i), 434, f"{rate}%", "meta" if rate == 10 else "tick", "middle"))
    series = [(actual, "#08665e", "", 606), (weighted, "#71459b", "10 6", 750),
              (reference, "#556e7d", "3 6", 935)]
    for j in (2, 1, 0):
        values, color, stroke, key_x = series[j]
        coords = " ".join(f"{x(i)},{y(z)}" for i, z in enumerate(values))
        pattern = f' stroke-dasharray="{stroke}"' if stroke else ""
        parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}"{pattern} stroke-width="3"/>')
        for px, py in [(key_x, 134), *((x(i), y(v)) for i, v in enumerate(values))]:
            if j == 0:
                parts.append(f'<circle cx="{px}" cy="{py}" r="4.8" fill="{color}"/>')
            elif j == 1:
                parts.append(f'<path d="M{px} {py-9}l8 14h-16Z" fill="white" stroke="{color}" stroke-width="2"/>')
            else:
                parts.append(f'<rect x="{px-6}" y="{py-6}" width="12" height="12" fill="white" stroke="{color}" stroke-width="2"/>')
        parts.append(text(key_x+16, 140, legend[j]))
    note = label("512 块分别取整 · 区间来自 20,000 次整块配对重抽 · 横轴各预算等距排列 · 其他预算仅作敏感性分析",
                 "512 block quotas rounded down · 20,000 paired block resamples · Equally spaced budgets · Only 10% is confirmatory")
    parts.extend([text(32, 503, note, "small"), "</svg>"])
    return "\n".join(parts)+"\n"
