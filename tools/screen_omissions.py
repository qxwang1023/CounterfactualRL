"""List every target missed by at least one of the three fixed audit queues.

A post-outcome description. Reuse the registered orders and integer thresholds
without fitting a classifier, moving a seat, or making an additional test.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import atomic
from tools import screen_read as reader
from tools.screen_evidence import packet
from tools.screen_rank import CLOCKS, HISTORY, RATES
from tools.screen_results import RESULTS
from tools.screen_tables import section
from tools.write_reference import require
from tools.write_runtime import batch

NAME = "docs/screen-omissions.md"
RULES = ("weighted", "weighted_flag", "history_flag")
MAPS = ("short", "medium", "long")


def overlap(main, other, truth):
    """Discard common inspections before comparing what each rule uniquely found."""
    require(len(main) == len(other), "unequal seat counts")
    left, right = len((main-other) & truth), len((other-main) & truth)
    return dict(audits=len(main), exchanged=len(main-other), shared=len(main & other & truth),
                primary_only=left, control_only=right, neither=len(truth-main-other),
                won=int(left > right), lost=int(left < right))


def selected(block, rule, rate):
    roster = block.queue.selected(rule, rate)
    require(len(set(roster)) == len(roster) == len(block.queue.pool)*rate//100
            and set(roster) <= set(block.queue.pool), "invalid selection")
    return set(roster)


def totals(blocks, result):
    rows = []
    for rate in RATES:
        expected = result["curve"][str(rate)]
        for rule in RULES[1:]:
            x = Counter()
            for b in blocks:
                x.update(overlap(selected(b, RULES[0], rate), selected(b, rule, rate), b.positive))
            a, c = x["shared"]+x["primary_only"], x["shared"]+x["control_only"]
            require(x["audits"] == expected["audits"] and a == expected["hits"] and
                    c == expected["controls"][rule]["hits"] and
                    a+x["control_only"]+x["neither"] == expected["targets"], "inconsistent target partition")
            rows.append([f"{rate}%", rule, *(x[k] for k in ("audits", "exchanged", "shared", "primary_only",
                                                          "control_only", "neither", "won", "lost"))])
    return rows


def decimals(n, d, digits=3):
    """Signed percentage points. Preserve the true side of integer thresholds."""
    if n == 0:
        return "0"
    require(d > 0 and abs(n) <= d and digits >= 1, "probability range")
    scale = 10**digits
    top = abs(n)*100*scale
    sign = "+" if n > 0 else "−"
    unit = (top*2+d)//(2*d)
    if unit == 0:
        return ("<+" if n > 0 else ">−")+"0."+"0"*(digits-1)+"1"
    value = f"{unit//scale}.{unit%scale:0{digits}d}"
    if unit % scale == 0 and unit*d != top:
        return ("<" if (unit*d > top) == (n > 0) else ">")+sign+value
    return sign+value


def links(n, i):
    link = f"../report/screen.html#b={n}&rule=weighted&k=10&s={i}&lang="
    return f"[{n}/{i}]({link}zh) · [EN]({link}en)"


def detail(blocks, result):
    rows, counts, misses = [], [Counter(), Counter()], Counter()
    for b in blocks:
        q = b.queue
        picks = [selected(b, rule, 10) for rule in RULES]
        k = len(picks[0])
        aggregate = set.intersection(*picks)
        for i in sorted(b.positive):
            require(i in q.pool and q.scores["possible"][i] == 1 and b.first[i] is not None,
                    "native target outside split support")
            observed = int(bool(HISTORY[i % 9]))
            bucket = counts[observed]
            bucket["targets"] += 1
            for method, seats in zip(RULES, picks, strict=True):
                if i in seats:
                    bucket[method] += 1
                else:
                    misses[method] += 1
            if i in aggregate:
                continue
            ranks = [q.orders[r].index(i)+1 for r in RULES]
            require(all((rank <= k) == (i in seats) for rank, seats in zip(ranks, picks, strict=True)),
                    "rank and selection disagree")
            display = [f"**{v}**" if v > k else str(v) for v in ranks]
            den = reader.denominator(i)
            rows.append([links(q.number, i), MAPS[i % 9//3], CLOCKS[i % 3], k, *display, b.first[i],
                         decimals(q.gap[i], den), decimals(b.delta[i], den)])
    point = result["primary"]
    require(sum(c["targets"] for c in counts) == point["targets"], "wrong historical partition")
    for method in RULES:
        expected = point["hits"] if method == "weighted" else point["controls"][method]["hits"]
        require(misses[method] == point["targets"]-expected and
                sum(c[method] for c in counts) == expected, "omission total")
    buckets = [[key, c["targets"], *(c[k] for k in RULES)] for key, c in zip(("0", "> 0"), counts, strict=True)]
    return rows, buckets


def render(blocks, result):
    rows, groups = detail(blocks, result)
    return "\n\n".join([
        "# 三条队列漏掉了哪些真例？ · Which targets did the queues miss?",
        "[研究结果 / Findings](screen-results.md) · [全部对照 / All controls](screen-tables.md) · "
        "[复算 / Reproduce](screen-reproduction.md)",
        "这是看过主结果后的描述性追查。用同一份封存名单，逐块比较三条原有规则。A 是主排序，B 把分歧概率换成有无分歧的标记，"
        "C 用该标记乘以旧样本同地图、同一时点的漏报率。主比较仍是 A 对同块均匀随机的精确期望。",
        "This descriptive review follows the primary analysis. A uses the weighted split probability, "
        "B the same weights times the split flag, and C the historical target rate by map and step times that flag. "
        "All three orders were sealed before online auditing. Only A versus the exact uniform expectation is primary.",
        section("10% 档的遗漏 · Omissions at the 10% budget",
                "列出至少一条队列漏掉的全部真例，按块号和位置号排序。粗体名次超出本块名额 K。h 是首次动作分歧步，"
                "Fₘ 和 D 的单位是百分点。下载项目后在本地打开位置链接，先看 A 的排队决定，再揭示该处的在线差。\n\n"
                "Every target missed by at least one queue, in block and slot order. Bold ranks exceed K. "
                "The first action difference occurs at h. Both gaps use percentage points. "
                "Open the links from a local copy for a blind view of A, then reveal the online outcome.",
                "块与位置 · Block and slot / Map / t / K / A / B / C / h / Fₘ / D", rows),
        section("旧样本的空白 · Strata with no historical hits",
                "按旧样本是否出现过目标分组。后三列均为在本次新样本的 10% 档命中的数量。\n\n"
                "Partition the new targets by the old target rate of their stratum. The last three columns "
                "count discoveries at the registered 10% budget.",
                "旧漏报率 · Old rate / 目标 · Targets / A / B / C", groups),
        section("交换了多少名额 · Where the choices differ",
                "换位列是每条队列各自独有的名额。随后四列把真例分成共同查到、仅 A 查到、仅对照查到、共同遗漏。"
                "胜负按整块命中数计，平局不计。只有 10% 档另跑过入选分支。\n\n"
                "Exchanged seats count one side of a swap. The next four columns partition all targets. "
                "Wins and losses count blocks where A found more or fewer targets, excluding ties. "
                "Only the 10% selections were audited separately.",
                "预算 · Rate / 对照 · Control / K total / Exchanged / Both / A only / Control only / Neither / Wins / Losses",
                totals(blocks, result)),
        "A = `weighted` · B = `weighted_flag` · C = `history_flag`",
        "核对本页 · Verify this page with `python tools/screen_omissions.py`."
    ])+"\n"


def verify(*, write=False):
    with batch() as guard:
        panels = reader.load(guard)
        result = packet(ROOT/RESULTS)["body"]
        require(result["inputs"] == panels.identification and result["primary"] == result["curve"]["10"],
                "different studies")
        data = render(panels.main, result).encode("utf-8")
        path = ROOT/NAME
        require(path.resolve() == path, "unexpected destination")
        if write and (not path.exists() or path.read_bytes() != data):
            atomic(path, data)
        require(path.read_bytes() == data, "stale omission register")
        print(NAME, len(panels.main), "blocks,", result["primary"]["targets"], "targets")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    verify(**vars(cli.parse_args()))
