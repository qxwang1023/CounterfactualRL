"""Accessible static preview of both seed intervals and the timing check."""
from __future__ import annotations

from html import escape
from math import ceil


def preview(data, zh):
    def lang(cn, en):
        return cn if zh else en

    def text(x, y, label, kind="small", anchor="start"):
        return f'<text x="{x}" y="{y}" class="{kind}" text-anchor="{anchor}">{escape(str(label))}</text>'

    rows = [(name, data["cohorts"][name]["tables"]["128"]) for name in ("022", "021")]
    dense = data["dense"]
    overall = dense["overall"]
    ever, caught, missed = (overall[k] for k in ("ever", "caught", "missed"))
    rate = f"{caught/ever:.1%}" if ever else "—"
    ceiling = max(2., ceil(2*max(r["intervals"]["abs_E"]["ci"][1]*100 for _,r in rows))/2)
    title = lang("固定后续经验的绝对误差与四次检查的检出比例",
                 "Absolute error from holding later records fixed and capture by four checks")
    details = []
    for name,row in rows:
        lo,hi = row["intervals"]["abs_E"]["ci"]
        mean = row["overall"]["mean"]["abs_E"]
        details.append(f"{name} · {row['seeds']} · {100*mean:.3f} [{100*lo:.3f}, {100*hi:.3f}]")
    details.append(lang(f"预选子集有 {ever} 个位置曾达 5 点，漏掉 {missed} 个。",
                        f"Four checks missed {missed} of {ever} positions ever reaching 5 pp."))
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 328" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title>',
        f'<desc id="desc">{escape(" · ".join(details))}</desc>',
        '<style>',
        'text{font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;fill:#163749}',
        '.title{font-size:24px;font-weight:650}.small{font-size:16px;fill:#496573}',
        '.value{font-size:19px;font-weight:650}.big{font:bold 46px Georgia,serif;fill:#08695f}',
        '.note{font-size:16px;fill:#a74025}.accent{font-size:18px;fill:#08695f;font-weight:650}',
        '</style>',
        '<rect x="1" y="1" width="1078" height="326" rx="20" fill="#fafbf8" stroke="#cedbd8"/>',
        '<path d="M660 34 V294" fill="none" stroke="#cedbd8"/>',
        text(34,49,lang("第 128 步 · 平均绝对误差","Mean absolute error at h = 128"),"title"),
        text(34,81,lang("按整颗训练种子重采样，单位为百分点","95% whole-seed intervals in percentage points")),
        text(696,49,lang("四点检查捕获了多少？","What did four checks catch?"),"title"),
        text(696,81,lang(f"022 预选子集 · {dense['seeds']} 颗种子",
                         f"Preselected 022 subset · {dense['seeds']} seeds")),
    ]
    left, right = 170, 483

    def x(points):
        return f"{left + (right-left)*points/ceiling:.2f}"

    parts.append(f'<path d="M{x(1)} 104 V236" stroke="#a74025" stroke-width="2" stroke-dasharray="5 5"/>')
    for j,(name,row) in enumerate(rows):
        y = 135+72*j
        color = "#08695f" if j==0 else "#496573"
        value = 100*row["overall"]["mean"]["abs_E"]
        a,b = [100*v for v in row["intervals"]["abs_E"]["ci"]]
        parts.extend([
            text(34,y-3,name,"accent" if not j else "value"),
            text(34,y+20,str(row["seeds"])+lang(" 颗种子"," seeds")),
            f'<path d="M{left} {y} H{right}" stroke="#c8d8d7" stroke-width="1.5"/>',
            f'<path d="M{x(a)} {y} H{x(b)}" stroke="{color}" stroke-linecap="round" stroke-width="5"/>',
            f'<circle cx="{x(value)}" cy="{y}" r="8.5" fill="{color}" stroke="white" stroke-width="2"/>',
            text(630,y-2,f"{value:.3f}","value","end"),
            text(630,y+21,f"[{a:.3f}, {b:.3f}]","small","end"),
        ])
    bar = 344
    caught_width = caught*bar/ever if ever else 0.
    parts.extend([
        text(left,258,"0","small","middle"), text(x(1),258,1,"note","middle"),
        text(right,258,f"{ceiling:g}","small","middle"),
        text(34,294,lang("虚线为 1 点关注线。两组样本分别计算。",
                         "Dashed line at 1 pp. Cohorts estimated separately.")),
        text(696,149,rate,"big"), text(1038,147,f"{caught} / {ever}","value","end"),
        f'<rect x="696" y="172" width="{bar}" height="15" fill="#efad8c" rx="4"/>',
        f'<rect x="696" y="172" width="{caught_width:.2f}" height="15" fill="#08695f" rx="4"/>',
        text(696,222,lang(f"检出 {caught}",f"Caught {caught}"),"accent"),
        text(1038,222,lang(f"漏检 {missed}",f"Missed {missed}"),"note","end"),
        text(696,262,lang("分母为窗口内误差曾达 5 点的位置。",
                          "Among positions ever reaching 5 pp.")),
        text(696,294,lang("观测步为 0、16、128、512。","Checks at steps 0, 16, 128 and 512.")),
        '</svg>',
    ])
    return "\n".join(parts)+"\n"
