"""A static, bilingual view of the selected decision for Markdown readers."""
from __future__ import annotations

from .figures import INK, MUTED, dot, line, start, text
from .oracle import Oracle
from .replay import branch, restore

COLORS = ("#b13d37", "#3558b9", "#05715d")
TINTS = ("#fcf0ec", "#edf2ff", "#e4f5ef")
ROLES = ("original", "suffix", "plan")


def box(x, y, w, h, radius, color):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{color}"/>')


def arrow(x, y, dx, dy, color):
    points = [(x + 6*dx, y + 6*dy), (x - 4*dx + 7*dy, y - 4*dy - 7*dx),
              (x - 4*dx - 7*dy, y - 4*dy + 7*dx)]
    coords = " ".join(f"{u},{v}" for u, v in points)
    return f'<polygon points="{coords}" fill="{color}"/>'


def route(board, states, x0, color):
    """Keep the walkable rows in their original coordinates. Waiting adds no line."""
    points = [(s.pose.x, s.pose.y) for s in states]
    tiles = [(x, y, tile) for y, row in enumerate(board.grid)
             for x, tile in enumerate(row) if tile != "#"]
    top = min(y for _, y, _ in tiles)
    height = 1 + max(y for _, y, _ in tiles) - top
    width = len(board.grid[0])
    side = min(294 // width, 168 // height)
    left = x0 + (344 - width*side)//2
    upper = 147 + (168 - height*side)//2

    def center(x, y):
        return left + x*side + side//2, upper + (y-top)*side + side//2

    elements = [box(x0+15, 137, 314, 188, 12, "#d9e3ed")]
    for x, y, tile in tiles:
        a, b = center(x, y)
        fill = "#fff" if tile not in "AB" else "#fff2c7"
        elements.append(box(a-side//2+1, b-side//2+1, side-2, side-2, 5, fill))
    # Offset a return along the first edge so both directions show.
    first = points[:2]
    for i in range(1, len(points)):
        (x, y), (u, v) = points[i-1:i+1]
        if (x, y) == (u, v):
            continue
        a, b = center(x, y)
        c, d = center(u, v)
        dx, dy = u-x, v-y
        if i > 1 and [(u, v), (x, y)] == first:
            a, c, b, d = a+10*dy, c+10*dy, b+10*dx, d+10*dx
        segment = line(a, b, c, d, color, 6 if i == 1 else 4, "" if i == 1 else "5 7")
        elements.append(segment.replace("<line ", f'<line data-move="{x},{y} {u},{v}" '))
        if i == 1:
            elements.append(arrow((a+c)//2, (b+d)//2, dx, dy, color))
    for x, y, tile in tiles:
        a, b = center(x, y)
        if tile in "AB":
            elements += [dot(a, b, 12, "#ffdd80"), text(a, b+5, tile, 15, "#674508", 700, "middle")]
        if tile == "D":
            elements += [box(a-8, b-11, 16, 22, 2, INK), dot(a+3, b, 1.8, "#fff")]
        if tile == "G":
            elements += [line(a-5, b-8, a-5, b+8, "#075b4e", 3),
                         f'<path d="M{a-4} {b-9}l14 4-14 5z" fill="#05715d"/>']
    elements.append(dot(*center(*points[0]), 8, INK))
    a, b = center(*points[-1])
    elements.append(f'<circle cx="{a}" cy="{b}" r="15" fill="none" stroke="{color}" stroke-width="3"/>')
    return elements


def preview(case, zh):
    base = restore(case["trace"])
    board = base.last.board
    step, alt = case["t"], case["alt"]
    oracle = Oracle(board)
    tracks = (base, *branch(base, step, alt, oracle))
    moves = {"W": ("向左", "Left"), "E": ("向右", "Right"), "N": ("向上", "Up"),
             "S": ("向下", "Down"), "PICK": ("拾取", "Pick"), "OPEN": ("开门", "Open"),
             "WAIT": ("等待", "Wait")}
    outcomes = {"timeout": ("超时", "Timeout"), "won": ("抵达", "Goal"),
                "jammed": ("卡门", "Jammed"), "unfinished": ("未完成", "Unfinished")}
    labels = ("原轨迹", "照旧回放", "重新规划") if zh else ("original", "same later actions", "replan")
    left = base.states[step].left
    title = f"第 {step} 步，换个动作还能赢吗？" if zh else f"Step {step} · can one move save the run?"
    subtitle = (f"需要钥匙 {board.target}，这一步之后还剩 {left} 步。" if zh else
                f"Key {board.target} opens the door. After this move, {left} steps remain.")
    alt_text = ("圆点标出分叉位置，箭头表示本步移动，虚线为之后的移动，圆环标出终点。" if zh else
                "The dot marks the fork. Arrows show the turn, dashes show later moves and rings mark endpoints.")
    svg = start(1120, 417, title, subtitle + " " + alt_text)
    svg.extend((text(26, 41, title, 28, weight=700), text(26, 71, subtitle, 18, MUTED)))
    legend = ("分叉位置", "本步移动", "后续移动", "最后位置") if zh else ("Fork", "This move", "Later moves", "End")
    svg += [dot(601, 50, 7, INK), line(706, 50, 732, 50, INK, 5), arrow(728, 50, 1, 0, INK),
            line(851, 50, 879, 50, INK, 4, "4 7"),
            '<circle cx="1017" cy="50" r="9" fill="none" stroke="#142943" stroke-width="3"/>']
    svg.extend(text(x, 56, label, 16, INK, 600) for x, label in zip((618, 742, 890, 1034), legend))
    language = 0 if zh else 1
    for i, tr in enumerate(tracks):
        x, color = 24+364*i, COLORS[i]
        action = moves[tr.actions[step-1]][language]
        result = outcomes[tr.outcome][language]
        ticks = len(tr.actions)
        state = tr.states[step]
        distance = oracle.distance(state)
        if distance is None:
            detail = "目标已不可达" if zh else "No route to the goal"
        elif tr.outcome == "timeout" and state.pose.latch == board.target and not tr.last.pose.key:
            detail = f"进了 {board.target} 房，却没有拾取钥匙" if zh else f"Entered {board.target} but never picked up the key"
        else:
            detail = (f"此时最短还需 {distance} 步" if zh else
                      f"The shortest route takes {distance} more steps")
        label = f"{action} · {labels[i]}"
        final = f"第 {ticks} 步{result}" if zh else f"{result} at step {ticks}"
        svg += [f'<g data-track="{ROLES[i]}" data-outcome="{tr.outcome}" data-step="{ticks}">',
                box(x, 92, 344, 309, 16, TINTS[i]),
                text(x+18, 123, label, 21, color, 700), *route(board, tr.states[step-1:], x, color),
                text(x+18, 357, final, 21, color, 700), text(x+18, 383, detail, 16), "</g>"]
    return "\n".join(svg+["</g></svg>"])+"\n"
