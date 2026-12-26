"""Static, bilingual SVG companions to the interactive learning curves."""
from __future__ import annotations

from html import escape
from math import ceil, floor

from .storage import atomic

INK, MUTED, LINE = "#142943", "#526981", "#d9e4ed"
COLORS = {"A": "#455e78", "B1": "#995f0b", "C1": "#2b55bd"}
BUDGET_COLORS = ("#2b55bd", "#00715a")


def start(width, height, title, description):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
            f'<rect width="{width}" height="{height}" rx="16" fill="#fff"/>',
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


def drift(evidence, zh):
    """Exact whole-policy values and categorical greedy actions on one training interval."""
    early, late = evidence["checkpoints"]
    first = early["real"] + early["replayed"]
    last = late["real"] + late["replayed"]
    path = evidence["probability_by_update"]
    flips = [r for r in evidence["row_updates"] if "p_before" in r]
    change = flips[-1]
    label = ({"N": "向上", "S": "向下", "W": "向左", "WAIT": "等待"} if zh else
             {"N": "North", "S": "South", "W": "West", "WAIT": "Wait"})
    color = {"N": "#00715a", "S": "#bd394c", "W": "#995f0b", "WAIT": "#455e78"}
    title = (f"最后 {last-first:,} 次更新，路口首选变了 {len(flips)} 次" if zh else
             f"The preferred turn changed {len(flips)} times in the last {last-first:,} updates")
    subtitle = ("长图 B2  ·  种子 106  ·  固定总转移。每次更新后，从起点按冻结策略递推整局胜率。"
                if zh else "B2 on the long route, seed 106, total budget. Success probability from the start after each update.")
    svg = start(1120, 570, title, subtitle)
    svg += [text(37, 45, title, 25, weight=700), text(37, 76, subtitle, 15, MUTED)]
    left, width, top, h = 100, 956, 112, 184
    x = lambda step: left+width*(step-first)/(last-first)
    y = lambda p: top+h*(1-p)
    for i in range(6):
        yy = y(i/5)
        svg += [line(left, yy, left+width, yy, "#99aeba" if i==4 else LINE, 1, "6 5" if i==4 else ""),
                text(left-16, yy+5, f"{i*20}%", 13, MUTED, anchor="end")]
    points = [f"M{left} {y(path[0]):.3f}"]
    for i in range(1, len(path)):
        if path[i] != path[i-1]:
            points.append(f"H{x(first+i):.3f}V{y(path[i]):.3f}")
    points.append(f"H{left+width}")
    d = " ".join(points)
    svg += [f'<path d="{d} V{top+h}H{left}Z" fill="#e8effd" fill-opacity=".64"/>',
            f'<path d="{d}" fill="none" stroke="#2b55bd" stroke-width="2.1" stroke-linejoin="round"/>']
    for index, a in enumerate(label):
        yy = 329 + index * 22
        svg += [line(left, yy, left+width, yy, "#eaf0f5", 9),
                text(left-16, yy+4, label[a], 14, color[a], 600, "end")]
    timeline = [(first, early["preferred"]), *((r["update"], r["new"]) for r in flips)]
    for i, (tick, choices) in enumerate(timeline):
        end = timeline[i+1][0] if i+1 < len(timeline) else last
        for a in choices:
            yy = 329 + list(label).index(a) * 22
            svg.append(f'<rect x="{x(tick):.2f}" y="{yy-6}" width="{x(end)-x(tick):.2f}" '
                       f'height="12" rx="1.5" fill="{color[a]}"/>')
    xx = x(change["update"])
    svg.append(line(xx, top-5, xx, 405, "#bd394c", 1.4, "4 4"))
    for p in (change["p_before"], change["p_after"]):
        svg.append(dot(xx, y(p), 4.5, "#bd394c"))
    for i in range(6):
        tick = first+(last-first)*i//5
        svg.append(text(x(tick), 429, f"{tick:,}", 13, MUTED, anchor="middle"))
    svg.append(text(left+width/2, 454, "累计 Q 更新次数" if zh else "Cumulative Q updates",
                    14, MUTED, anchor="middle"))
    turning = (f"第 {change['update']:,} 次更新" if zh else f"Update {change['update']:,}")
    shift = f"{label[change['old'][0]]}  →  {label[change['new'][0]]}"
    percent = f"{change['p_before']:.2%}  →  {change['p_after']:.2%}"
    svg += [line(37, 471, 1083, 471), text(37, 506, turning, 19, INK, 700),
            text(305, 506, shift, 19, INK, 600), text(1082, 506, percent, 21, "#a52c41", 700, "end")]
    note = ("色带标明第 2 步在路口的首选。红点标明最后一次切换前后的整局胜率。此图为单个样例的事后诊断。"
            if zh else "Bands show the preferred action at step 2. Red dots mark the last switch. Post-study analysis of one run.")
    svg.append(text(37, 543, note, 14, MUTED))
    return "\n".join(svg+["</g></svg>"])+"\n"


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


def decision(case, proof, probabilities, zh):
    """Plot every action of the learned example with its true one-based index."""
    from .oracle import Oracle
    from .replay import branch, restore
    original = restore(case["trace"])
    step, action = case["t"], case["alt"]
    same, plan = branch(original, step, action, Oracle(original.last.board))
    actual = original.actions[step-1]
    old, new = (proof["candidates"][k] for k in (actual,action))
    old_name = {"N":"向上","E":"向右","S":"向下","W":"向左","PICK":"拾取","OPEN":"开门","WAIT":"等待"}
    en_name = {"N":"up","E":"right","S":"down","W":"left","PICK":"pick","OPEN":"open","WAIT":"wait"}
    jump = old_name if zh else en_name
    seed = case["trace"]["seed"]
    n = original.last.board.limit
    title = f"第 {step} 步改变了什么" if zh else f"What changed at step {step}?"
    description = (f"C1 学得策略，种子 {seed}。三条轨迹共享前 {step-1} 步，金色框标出分叉动作。"
                   if zh else f"Learned C1 policy, seed {seed}. The first {step-1} actions match. Gold outlines mark the intervention.")
    svg = start(1160, 474, title, description)
    svg += [text(34, 44, title, 26, weight=700), text(34, 76, description, 15, MUTED)]
    left, cell = 170, 815/n
    svg.append(text(35, 120, "决策步" if zh else "Step", 14, MUTED, 600))
    for t in range(1,n+1):
        is_fork = t==step
        svg.append(text(left+(t-.5)*cell,120,t,14,"#915907" if is_fork else MUTED,
                        700 if is_fork else 400,"middle"))
    caption = ["原轨迹","照旧回放","重新规划"] if zh else ["Original","Same suffix","Replanned"]
    outcomes = ({"won":"抵达","jammed":"卡门","timeout":"超时","unfinished":"未完成"} if zh else
                {"won":"Won","jammed":"Jammed","timeout":"Timeout","unfinished":"Unfinished"})
    keys = ({"PICK":"取","OPEN":"开","WAIT":"等"} if zh else {"PICK":"P","OPEN":"O","WAIT":"Ⅱ"})
    inks = ("#b33b36","#4056b9","#09715f")
    fills = ("#fbece9","#eaeefc","#e2f5ee")
    for i, tr in enumerate((original,same,plan)):
        y = 155+i*55
        svg.append(text(35,y+6,caption[i],17,inks[i],650))
        for t, (a,event) in enumerate(zip(tr.actions,tr.transitions),1):
            x = left+(t-.5)*cell
            ink = MUTED if t<step else inks[i]
            fill = "#edf2f6" if t<step else fills[i]
            invalid = event.event=="invalid"
            stroke = "#bc7803" if t==step else "#778da4" if invalid else "none"
            dash = ' stroke-dasharray="3 3"' if invalid else ""
            weight = 2.5 if t==step else 1
            svg.append(f'<rect x="{x-cell/2+2}" y="{y-18}" width="{cell-4}" height="36" '
                       f'rx="6" fill="{fill}" stroke="{stroke}" stroke-width="{weight}"{dash}/>')
            if a in keys:
                svg.append(text(x,y+5,keys[a],14,ink,550,"middle"))
            else:
                angle = {"E":0,"S":90,"W":180,"N":270}[a]
                svg.append(f'<path transform="translate({x} {y}) rotate({angle})" d="M-8 0H8 M2 -6L8 0 2 6" '
                           f'fill="none" stroke="{ink}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
        finish = outcomes[tr.outcome]+(" · " if zh else " at ")+str(len(tr.actions))+(" 步" if zh else "")
        svg.append(text(1005,y+5,finish,15,inks[i],650))
    note = ("等为等待，取为拾取，开为开门。虚线框内动作无效，仍耗一步。"
            if zh else "Ⅱ means wait, P pick and O open. Dashed boxes mark invalid actions that still consume a step.")
    svg += [text(35,315,note,14,MUTED),line(35,337,1125,337)]
    for i, (a, entry) in enumerate(((actual,old),(action,new))):
        x = 35+i*360
        heading = (("原动作" if not i else "替代动作")+"　"+jump[a] if zh else
                   ("Original" if not i else "Replacement")+" · "+jump[a])
        minimum = entry["distance"]
        amount = "无路" if minimum is None else f"最短 {minimum} 步"
        description = (f"剩 {entry['left']} 步，{amount}" if zh else
                       f"{entry['left']} left, "+("no route" if minimum is None else f"{minimum} needed"))
        svg += [text(x,374,heading,16,inks[0 if i==0 else 2],650),text(x,409,description,21,INK,650)]
    v = probabilities[action]*100
    prob = (f"{v:.7f}" if 1e-7 <= v < 1e-3 else f"{v:.3g}")+"%"
    svg += [text(755,374,"替换后冻结 C1" if zh else "Frozen C1 after replacement",16,MUTED,650),
            text(755,409,f"{new['wins']} / {new['n']}",21,INK,650),
            text(855,409,("递推概率 " if zh else "Probability ")+prob,15,MUTED),
            text(35,448,("样本按固定总转移下面积退步选取。可行路径与冻结策略的表现分别计算。" if zh else
                 "Selected for a large loss at fixed total cost. Route feasibility and frozen-policy success are different quantities."),13,MUTED)]
    return "\n".join(svg+["</g></svg>"])+"\n"


def seeds(study, zh):
    """Connect both budget views of the same training seed, averaging the maps first."""
    from .analysis import seed_averages
    cfg = study["config"]
    order = sorted(cfg["seeds"])
    if not order or len(set(order)) != len(order):
        raise ValueError("need distinct training seeds")
    values = {}
    for axis in ("real", "total"):
        averages = []
        for method in ("C1", "B1"):
            rows = [r for r in study["observations"] if r["axis"] == axis and r["method"] == method]
            if {r["map"] for r in rows} != set(cfg["maps"]):
                raise ValueError("paired plot missing a map")
            scores = seed_averages(rows, "auc")
            if sorted(scores) != order:
                raise ValueError("paired plot missing a seed")
            averages.append(scores)
        a, b = averages
        values[axis] = [a[s]-b[s] for s in order]

    def diamond(x, y, color):
        return f'<path d="M{x:.2f} {y-7:.2f}l7 7-7 7-7-7Z" fill="{color}"/>'

    title = "每个种子的面积差" if zh else "Area difference by training seed"
    desc = ("C1 减 B1，种子内三张地图等权平均。每条线连接同一种子的两种预算结果。"
            if zh else "C1 minus B1, averaged over three maps. Each line connects the two budgets for one seed.")
    svg = start(1120, 414, title, desc)
    real, total = BUDGET_COLORS
    svg += [text(34, 43, title, 26, weight=700), text(34, 75, desc, 16, MUTED),
            dot(731, 35, 6, real), text(746, 41, "固定真实步" if zh else "Fixed real steps", 16, real, 600),
            diamond(904, 35, total), text(919, 41, "固定总转移" if zh else "Fixed total transitions", 16, total, 600)]
    low = min(-1, floor(min(v for row in values.values() for v in row)*20))
    high = max(1, ceil(max(v for row in values.values() for v in row)*20))
    y = lambda v: 110 + (high-v*20)*220/(high-low)
    for tick in range(low, high+1):
        py = y(tick/20)
        svg.append(line(105, py, 1080, py, LINE if tick else "#8b9fb4", 1 if tick else 1.6,
                        "" if tick else "5 4"))
        svg.append(text(89, py+5, signed(tick/20, 2) if tick else "0", 15, MUTED, anchor="end"))
    for i, seed in enumerate(order):
        x = 105 + 975*(i+.5)/len(order)
        a, b = values["real"][i], values["total"][i]
        caption = (f"种子 {seed}，真实步 {signed(a,4)}，总转移 {signed(b,4)}" if zh else
                   f"Seed {seed}, real {signed(a,4)}, total {signed(b,4)}")
        svg.extend([f'<g data-seed="{seed}"><title>{caption}</title>',
                    line(x-5, y(a), x+5, y(b), "#a3b6c8", 2.2),
                    dot(x-5, y(a), 5.5, real), diamond(x+5, y(b), total),
                    text(x, 359, seed, 15, INK, 600, "middle"), "</g>"])
    svg.append(text(590, 392, "训练种子" if zh else "Training seed", 16, MUTED, anchor="middle"))
    return "\n".join(svg+["</g></svg>"])+"\n"


def save(target, study):
    for name, fn in (("curves",curves), ("effects",effects), ("seeds",seeds)):
        for zh, ext in ((True,".svg"), (False,".en.svg")):
            atomic(target / (name+ext), fn(study, zh))
