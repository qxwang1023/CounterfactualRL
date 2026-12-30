"""Static bilingual evidence panels. Both drawings use the verified offline reader inputs."""
from __future__ import annotations

from fractions import Fraction
from html import escape
from math import ceil, isfinite, log10
from typing import Iterable

METHODS = ("history_flag", "history_p", "quota_flag", "quota_p")
ESTIMATES = ("primary", "allocation_at_lottery", "allocation_at_p", "ordering_at_old", "ordering_at_new",
             "interaction")
WIDTH = 1160
INK = "#123748"
TEAL = "#00695f"
LINE = "#c9dce0"
RUST = "#ac411a"
MINT = "#dff5ed"
PALE = "#f1f6f8"


def require(test, reason):
    if not test:
        raise ValueError("quota preview: "+reason)


def text(x, y, label, kind="small", anchor="start"):
    return (f'<text x="{x}" y="{y}" class="{kind}" text-anchor="{anchor}">'
            f'{escape(str(label))}</text>')


def box(x, y, width, height, fill=PALE, radius=9):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{fill}" rx="{radius}"/>'


def line(x, y, u, v, color=LINE, width=1, pattern=""):
    attr = f' stroke-dasharray="{pattern}"' if pattern else ""
    return (f'<path d="M{x} {y}L{u} {v}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round"{attr}/>')


def page(title: str, detail: str, height: int, content: Iterable[str]):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
        'role="img" aria-labelledby="title detail">',
        f'<title id="title">{escape(title)}</title>',
        f'<desc id="detail">{escape(detail)}</desc>',
        '<style>text{font:18px "Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif;'
        'font-variant-numeric:tabular-nums;fill:#123748}'
        '.title{font-size:32px;font-weight:700}.head{font-size:21px;font-weight:650}'
        '.small{font-size:17px;fill:#405e6c}.foot{font-size:16px;fill:#425e6c}'
        '.key{font-size:16px;fill:#00695f;font-weight:700;letter-spacing:.5px}'
        '.num{font-size:30px;font-weight:700}.num.main{fill:#00695f}'
        '.column{font-size:17px;font-weight:650}.strong{font-size:18px;font-weight:700;fill:#00695f}'
        '.light{font-size:17px;fill:#e2f6ff}.white{font-size:22px;font-weight:650;fill:white}'
        '.accent{font-size:22px;fill:#a5ebcf;font-weight:700}</style>',
        box(0, 0, WIDTH, height, "#ffffff", 0), *content, "</svg>", "",
    ])


def number(value, *, signed=False, places=2):
    """Keep a visible sign for values smaller than the display precision."""
    if value is None:
        return "—"
    require(isfinite(value), "non-finite label")
    if value and abs(value)*10**places < 0.5:
        return ("< " if value > 0 else "> −")+f"{10**(-places):.{places}f}"
    prefix = "−" if value < 0 else "+" if value > 0 and signed else ""
    return prefix+f"{abs(value):.{places}f}"


def interval(ci):
    return ("["+", ".join(map(number, ci["limits"]))+"]") if ci["limits"] else "—"


def ceiling(values):
    extent = max(1e-6, *map(abs, values))
    unit = 10**(ceil(log10(extent))-1)
    return max(1, ceil(extent*1.05/unit)*unit)


def summary(stats):
    cohort, primary, boot = stats["cohort"], stats["panels"]["5"], stats["bootstrap"]
    a, b, c, d = hits = [primary["rules"][k]["hits"] for k in METHODS]
    found = primary["comparisons"]["primary"]
    targets, eligible, seats = cohort["targets"], cohort["eligible"], primary["seats"]
    require(0 <= targets <= eligible and 0 <= seats <= eligible//20
            and all(type(v) is int and 0 <= v <= min(seats, targets) for v in hits), "invalid counts")
    require(found["common"]+found["lost"] == a and found["common"]+found["gained"] == d
            and found["both_missed"]+found["common"]+found["lost"]+found["gained"] == targets
            and found["net"] == d-a, "gain/loss accounting")
    require(boot["draws"] == 20000 and boot["totals"] == [seats, targets, *hits], "bootstrap population")
    deltas = (d-a, c-a, d-b, b-a, d-c, d-c-b+a)
    for name, delta in zip(ESTIMATES, deltas, strict=True):
        item = boot["estimates"][name]
        ci = item["ci95"]
        require(item["net"] == delta and (abs(100*delta/seats-item["per_100"]) <= 1e-8
                if seats else item["per_100"] is None), "wrong contrast "+name)
        decision = "undefined"
        if ci["valid"]:
            low, high = map(Fraction, ci["exact"])
            require(low <= high and len(ci["limits"]) == 2
                    and all(abs(float(x)-y) <= 1e-8 for x, y in zip((low, high), ci["limits"], strict=True)),
                    "interval endpoints")
            decision = "positive" if low > 0 else "negative" if high < 0 else "inconclusive"
        else:
            require(not ci["limits"], "interval without valid resamples")
        expected = decision if seats and targets and ci["valid"] else "undefined"
        require(item["direction"] == expected, "direction from rounded endpoints")
    return hits, found, boot["estimates"]


def preview(stats, zh):
    def t(cn, en):
        return cn if zh else en

    hits, comparison, effects = summary(stats)
    target = stats["cohort"]["targets"]
    n = stats["cohort"]["eligible"]
    totals = stats["panels"]["5"]["seats"]
    counts = t(f'{stats["cohort"]["seeds"]:,} 颗种子   ·   {stats["cohort"]["blocks"]:,} 块',
               f'{stats["cohort"]["seeds"]:,} seeds   ·   {stats["cohort"]["blocks"]:,} blocks')
    title = t("5% 的复核名额，分配和精排各有何用？", "At 5%, what changes when we allocate or rank?")
    heading = t(f"候选 {n:,} 个，真例 {target:,} 个。每条规则复核 {totals:,} 次，各块分别向下取整。",
                f"{n:,} candidates, {target:,} targets and {totals:,} audits per rule. Each block rounds down.")
    labels = [t("组合策略 − 原规则", "Combined − original"),
              t("改分配，均抽签", "Allocation · tickets"), t("改分配，均精排", "Allocation · exact"),
              t("精排，原名额", "Ranking · old seats"), t("精排，新名额", "Ranking · new seats"),
              t("交互", "Interaction")]
    first = effects["primary"]
    numbers = [number(effects[k]["per_100"], signed=True) for k in ESTIMATES]
    ranges = [interval(effects[k]["ci95"]) for k in ESTIMATES]
    statement = {
        "positive": t("新名额加精排的命中率更高", "Higher yield with new quotas and exact ranking"),
        "negative": t("原名额抽签的命中率更高", "Higher yield with the original ticket rule"),
        "inconclusive": t("主区间包含零，无法判定优劣或等效", "Interval includes zero. Equivalence is unproven."),
        "undefined": t("无法估计主比较", "No primary estimate available"),
    }[first["direction"]]
    changes = [comparison[k] for k in ("gained", "lost", "net")]
    net = number(changes[2], signed=True, places=0)
    gains = t(f"增获 {changes[0]:,}  ·  丢失 {changes[1]:,}  ·  净增 {net}",
              f"Gained {changes[0]:,}  ·  Lost {changes[1]:,}  ·  Net {net}")
    detail = " ".join([heading, statement, gains, t("每百次净命中差", "Net hits per 100 audits"),
                       *(f"{k} {n} {r}" for k, n, r in zip(labels, numbers, ranges, strict=True))])
    items = [
        text(32, 35, t("024    /    在线复核  ·  5%", "024    /    ONLINE AUDITS   ·   5%"), "key"),
        text(1128, 35, counts, "small", "end"),
        text(31, 79, title, "title"), text(33, 112, heading),
        line(32, 133, 1128, 133),
        box(30, 155, 386, 344, PALE, 13),
        text(52, 193, t("实际找到的漏报数", "Missed effects found"), "head"),
        text(230, 236, t("同组抽签", "Ticket"), "column", "middle"),
        text(336, 236, t("精确 p", "Exact p"), "column", "middle"),
        line(52, 251, 394, 251),
        text(52, 297, t("原名额", "Old seats"), "column"),
        text(52, 366, t("新名额", "New seats"), "column"),
        box(181, 261, 98, 57, "#dce9ef", 6), box(287, 330, 98, 57, MINT, 6),
        line(52, 401, 394, 401), text(52, 435, gains, "column"),
        text(52, 471, t("组合策略与原规则之差", "Combined vs original"), "foot"),
        text(448, 188, t("每百次复核的净命中差", "Net hits per 100 audits"), "head"),
        text(1128, 187, t("点估计与 95% 配对区间", "Estimate and 95% paired interval"), "small", "end"),
        box(436, 207, 702, 45, MINT, 7),
    ]
    for i, hit in enumerate(hits):
        items.append(text(230+106*(i % 2), 300+69*(i//2), f"{hit:,}",
                          "num main" if i == 3 else "num", "middle"))
    center, half = 763, 112
    values = [v for k in ESTIMATES for v in [effects[k]["per_100"], *(effects[k]["ci95"]["limits"] or [])]
              if v is not None]
    extent = ceiling(values or [1])

    def x(value):
        return round(center+half*value/extent, 3)

    items.append(line(center, 207, center, 467, "#90a6ad", 1.5))
    for i, k in enumerate(ESTIMATES):
        y = 230+i*43
        data = effects[k]
        kind = "strong" if not i else "column"
        color = TEAL if not i else INK
        items.extend([text(448, y+6, labels[i], kind),
                      text(948, y+6, numbers[i], kind, "end"),
                      text(1128, y+6, ranges[i], "small", "end")])
        if data["ci95"]["limits"]:
            a, b = map(x, data["ci95"]["limits"])
            items.extend([line(a, y, b, y, color, 2.5), line(a, y-5, a, y+5, color, 2),
                          line(b, y-5, b, y+5, color, 2)])
        if data["per_100"] is not None:
            point = x(data["per_100"])
            if i:
                items.append(f'<circle cx="{point}" cy="{y}" r="5.6" fill="{color}" stroke="white"/>')
            else:
                items.append(box(round(point-6, 3), y-6, 12, 12, color, 2))
    for value in (-extent, 0, extent):
        items.append(text(x(value), 489, number(value, signed=True, places=0), "foot", "middle"))
    items.extend([
        box(30, 521, 1100, 101, INK, 12),
        text(54, 561, statement, "white"),
        text(1106, 561, t("主比较  ", "Primary  ")+numbers[0]+"    "+ranges[0], "accent", "end"),
        text(54, 595, t("按整块配对重抽 20,000 次。首行为唯一主比较，其余五项分别考察分配、精排与交互。",
                        "20,000 paired block resamples. Only the first row is primary. The other five contrasts are secondary."),
             "light")
    ])
    return page(title, detail, 646, items)


def timing(clock, zh):
    """Show actual component seconds separately from the scenario at a common cap."""
    def t(cn, en):
        return cn if zh else en

    def sec(value):
        return number(int(value)/1e9, places=3)

    measured = clock["matched"]
    n, k, common = measured["blocks"], measured["seats"], int(measured["common"])
    rows = measured["results"]
    labels = {
        "history_flag": t("原名额 · 抽签", "Old seats · tickets"),
        "history_p": t("原名额 · 精排", "Old seats · exact"),
        "quota_flag": t("新名额 · 抽签", "New seats · tickets"),
        "quota_p": t("新名额 · 精排", "New seats · exact"),
        "quota_lazy": t("新名额 · 延迟精排", "Deferred exact"),
        "updated_flag": t("更新历史率 · 抽签", "Updated rate · tickets"),
        "smooth_flag": t("平滑率 · 抽签", "Smoothed rate · tickets"),
        "weighted": t("旧权重 × p", "Old weight × p"),
    }
    require(n > 0 and k >= 0 and common >= 0 and set(labels) == set(rows), "timing groups")
    title = t("相同的复核次数，实际花了多少时间？", "How long did the same number of audits take?")
    sub = t(f"预定的 {n:,} 个计时块，每种方法复核 {k:,} 次。每行全程都计入同一份 M 与投影用时 {sec(common)} 秒。",
            f"{n:,} timed blocks, {k:,} audits per method. Each total includes {sec(common)} s for the same M work and projection.")
    items = [
        text(32, 35, t("024    /    计时子集  ·  5%", "024    /    TIMED SUBSET   ·   5%"), "key"),
        text(31, 79, title, "title"), text(33, 112, sub),
        line(32, 132, 1128, 132), text(40, 168, t("实测方法", "Measured method"), "column"),
        text(301, 168, t("命中", "Hits"), "column", "end"),
        text(414, 168, t("精算数", "Scores"), "column", "end"),
        box(456, 155, 13, 13, TEAL, 2), text(479, 168, t("决策", "Decision"), "column"),
        box(595, 155, 13, 13, RUST, 2), text(618, 168, t("实查 R", "Paid R"), "column"),
        text(869, 168, t("决策秒数", "Decision s"), "column", "end"),
        text(981, 168, t("R 秒数", "R s"), "column", "end"),
        text(1116, 168, t("全程秒数", "Total s"), "column", "end"),
    ]
    largest = max(1, max(int(row["wall"])+int(row["paid"]) for row in rows.values()))
    for j, (key, name) in enumerate(labels.items()):
        row = rows[key]
        wall, paid, total = (int(row[x]) for x in ("wall", "paid", "end_to_end"))
        scores = row["work"]["precise"]
        require(min(wall, paid, scores) >= 0 and total == common+wall+paid and 0 <= row["hits"] <= k,
                "cost identity")
        require(int(row["work"]["wall_ns"]) == wall == sum(int(row["work"][x+"_ns"]) for x in
                ("replay", "assign", "exact", "finish")), "decision clock")
        if key.endswith("_flag"):
            require(not scores, "an exact calculation was charged to a flag")
        y = 198+j*38
        if key == "quota_p":
            items.append(box(29, y-18, 1102, 36, MINT, 5))
        elif not j % 2:
            items.append(box(29, y-18, 1102, 36, PALE, 4))
        width = 294
        w = round(width*wall/largest, 3)
        r = round(width*paid/largest, 3)
        style = "strong" if key == "quota_p" else "column"
        items.extend([
            text(40, y+6, name, style),
            text(301, y+6, f'{row["hits"]:,}', style, "end"),
            text(414, y+6, f"{scores:,}", style, "end"),
            box(456, y-6, width, 12, "#e0e9ec", 0),
            box(456, y-6, w, 12, TEAL, 0), box(round(456+w, 3), y-6, r, 12, RUST, 0),
            text(869, y+6, sec(wall), style, "end"), text(981, y+6, sec(paid), style, "end"),
            text(1116, y+6, sec(total), style, "end"),
        ])
    require(rows["quota_p"]["hits"] == rows["quota_lazy"]["hits"]
            and rows["quota_p"]["paid"] == rows["quota_lazy"]["paid"], "deferred picks changed")
    note = t("柱长只比较决策与实查。延迟精排沿用新名额精排的同一次 R。精算数按实际打分的位置计。",
             "Bars exclude shared M time. Deferred ranking reuses the same paid R branches. Scores count positions.")
    items.append(text(33, 512, note, "foot"))
    items.extend([
        box(30, 535, 1100, 153, INK, 12),
        text(53, 573, t("若按相同时间上限购买", "At an equal time cap"), "white"),
        text(1105, 573, t("按 1× 实测单价估算  ·  席数 / 命中", "At 1× measured R prices   ·   seats / hits"), "accent", "end"),
    ])
    detail = [sub, note]
    for i, other in enumerate(("history_flag", "quota_flag")):
        pair = clock["equal_time"][other]["1"]
        a, b = (pair["rules"][key] for key in ("quota_p", other))
        require(pair["net"] == a["hits"]-b["hits"] and all(0 <= row["hits"] <= row["seats"]
                and int(row["spent_ns"]) <= int(pair["cap_ns"]) for row in (a, b)), "time scenario")
        sentence = t(f'新名额精排 {a["seats"]:,} / {a["hits"]:,}　对　{labels[other]} {b["seats"]:,} / {b["hits"]:,}',
                     f'New exact {a["seats"]:,} / {a["hits"]:,}   vs   {labels[other]} {b["seats"]:,} / {b["hits"]:,}')
        items.append(text(53+i*542, 616, sentence, "light"))
        detail.append(sentence)
    items.append(text(53, 658, t("每块、每对规则各取查满原名额所需时间的较大者。固定决策费，沿队列补买。这是离线计价。",
                                  "Per block, use the higher cost of filling the two quotas. Reprice prefixes offline with decision fees fixed."),
                      "light"))
    return page(title, " ".join(detail), 710, items)
