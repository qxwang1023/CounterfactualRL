"""Post-outcome diagnostics of seat allocation and ordering within a scene.

Do not import this analysis in any ranking process. No ordering, collection or
interval depends on it. The reader reconstructs the original decisions first.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.storage import atomic, read
from tools import screen_read as reader
from tools.screen_evidence import packet
from tools.screen_results import RESULTS
from tools.screen_tables import section
from tools.write_reference import require
from tools.write_runtime import batch

PLAN = "config/screen-resolution-plan.json"
PAGE = "docs/screen-resolution.md"
LABELS = ("split", "target", "after_split")
SCENES = tuple(f"{name} {t}" for name in ("short", "medium", "long") for t in (1500, 3000, 4500))


@dataclass(frozen=True, slots=True)
class Case:
    p: Fraction
    selected: bool
    split: bool
    target: bool

    def __post_init__(self):
        require(type(self.p) is Fraction and 0 <= self.p <= 1, "expect an exact probability")
        require(all(type(x) is bool for x in (self.split, self.selected, self.target)), "invalid indicator")
        require((not self.target or self.split) and (not self.split or self.p > 0), "inconsistent native label")


def ceiling(rows):
    return min(sum(x.target for x in rows), sum(x.selected for x in rows))


def allocation(rows):
    """Fixed counts for a single scene within a single block."""
    support = sum(ceiling([x for x in rows if bool(x.p) == v]) for v in (False, True))
    t = sum(x.target for x in rows)
    c = ceiling(rows)
    hits = sum(x.selected and x.target for x in rows)
    require(hits <= support <= c <= t, "nested upper bounds")
    return Counter(targets=t, seats=sum(x.selected for x in rows), scene=c, support=support, hits=hits)


def comparisons(rows, label):
    """One pair per positive and negative in the same block and scene."""
    require(label in LABELS, "unexpected contrast")
    pos, neg = [], []
    for x in rows:
        if not x.p or (label == "after_split" and not x.split):
            continue
        outcome = x.split if label == "split" else x.target
        (pos if outcome else neg).append(x.p)
    pairs = len(pos)*len(neg)
    win = tie = 0
    for p in pos:
        for q in neg:
            win += p > q
            tie += p == q
    return Counter(n=len(pos)+len(neg), positive=len(pos), compared=len(pos) if neg else 0,
                   win=win, tie=tie, loss=pairs-win-tie, pairs=pairs,
                   groups=int(pairs > 0), credit=Fraction(2*win+tie, 2*pairs) if pairs else 0)


def fraction(wins, ties, pairs):
    return Fraction(2*wins+ties, 2*pairs) if pairs else None


def summarize(by_block):
    """Delete a whole block, including all of its scenes, on each pass."""
    total = Counter()
    for item in by_block:
        total.update(item)
    defined = []
    for item in by_block:
        part = fraction(total["win"]-item["win"], total["tie"]-item["tie"], total["pairs"]-item["pairs"])
        if part is not None:
            defined.append(part)
    require(total["pairs"] == sum(total[k] for k in ("win", "tie", "loss")), "pair partition")
    total.update(blocks=sum(x["pairs"] > 0 for x in by_block), valid=len(defined))
    return dict(total, pooled=fraction(total["win"], total["tie"], total["pairs"]),
                equal=total["credit"]/total["groups"] if total["groups"] else None,
                low=min(defined, default=None), high=max(defined, default=None))


def cells(observed):
    q = observed.queue
    seats = set(q.selected("weighted"))
    require(q.tag == "128" and len(seats) == len(q.pool)//10 and observed.first is not None,
            "expected the native 128-step main panel")
    p = {i: reader.ratio(q.scores["split"][i]) for i in q.pool}
    w = {i: reader.ratio(q.scores["weighted"][i]) for i in q.pool}
    result = []
    for j in range(9):
        slots = [i for i in q.pool if i % 9 == j]
        for i in slots:
            for k in slots:
                require((p[i] > p[k]) == (w[i] > w[k]), "different within-scene orders")
        result.append([Case(p[i], i in seats, observed.first[i] is not None, i in observed.positive)
                       for i in slots])
    return result


def collect(blocks):
    allocation_rows = [Counter() for _ in range(9)]
    strata = {label: [[] for _ in SCENES] for label in LABELS}
    totals = {label: [] for label in LABELS}
    overall = Counter()
    for b in blocks:
        by_scene = cells(b)
        whole = [x for group in by_scene for x in group]
        raw = Counter(block=ceiling(whole))
        for j, group in enumerate(by_scene):
            counts = allocation(group)
            allocation_rows[j].update(counts)
            raw.update(counts)
        require(raw["targets"] >= raw["block"] >= raw["scene"], "block bound")
        overall.update(raw)
        for label in LABELS:
            counts = Counter()
            for j, group in enumerate(by_scene):
                pairs = comparisons(group, label)
                strata[label][j].append(pairs)
                counts.update(pairs)
            totals[label].append(counts)
    reports = {k: [summarize(x) for x in strata[k]]+[summarize(totals[k])] for k in LABELS}
    return overall, allocation_rows, reports


def check(panels, data, plan):
    spec = plan["inputs"]
    ids = spec["identity"]
    stats = data["body"]
    require(plan["schema"] == "post-hoc-resolution/1" and
            spec["coupling"] == "native" and spec["rule"] == "weighted" and
            spec["budget_percent"] == 10 and spec["horizon"] == 128 and
            len(panels.main) == spec["blocks"] == 512 and spec["positions_per_block"] == 72 and
            [v.queue.number for v in panels.main] == list(range(512)), "study scope")
    require(stats["inputs"] == panels.identification and
            ids == dict(queues=panels.identification["seal"], outcomes=panels.identification["outcomes"],
                        summary=data["sha256"]), "different source files")
    totals, quotas, reports = collect(panels.main)
    primary = stats["primary"]
    require(sum(len(b.queue.pool) for b in panels.main) == primary["eligible"] and
            totals["seats"] == primary["audits"] and totals["targets"] == primary["targets"] and
            totals["hits"] == primary["hits"], "seat accounting")
    support = stats["zones"]["slices"]["possible"]
    for label in LABELS:
        all_rows = reports[label][-1]
        require(all_rows["n"] == support["splits" if label == "after_split" else "pool"] and
                all_rows["positive"] == support["splits" if label == "split" else "targets"], "label partition")
    require(len(stats["strata"]) == len(SCENES), "missing scenes")
    for j, entry in enumerate(stats["strata"]):
        require(f'{entry["map"]} {entry["step"]}' == SCENES[j] and
                entry["targets"] == quotas[j]["targets"] and entry["selected"] == quotas[j]["seats"] and
                entry["hits"] == quotas[j]["hits"] and entry["possible"] == reports["split"][j]["n"],
                "scene counts")
    return totals, quotas, reports


def percent(value):
    return "—" if value is None else f"{100*float(value):.2f}%"


def row(name, counts):
    count_keys = ("n", "positive", "compared", "blocks", "groups", "pairs", "win", "tie", "loss")
    rate_keys = ("pooled", "equal", "low", "high")
    return [name, *(counts[k] for k in count_keys), *(percent(counts[k]) for k in rate_keys), counts["valid"]]


def render(totals, quotas, reports):
    limits = ["targets", "block", "scene", "support", "hits"]
    budget = [totals[x] for x in limits]
    names = ["全部目标 · Targets", "块 · Block", "再固定地图和时点 · Also scene",
             "再固定分歧标记 · Also split flag", "实际 · Observed"]
    definition = [
        "# 名额与排序 · Allocation and ranking",
        "[研究结果 · Findings](screen-results.md) · [逐例遗漏 · Omissions](screen-omissions.md) · "
        "[事后分析方案 · Post-hoc plan](../config/screen-resolution-plan.json)",
        "**探索性分析。** 看过主结果后，沿用原生配对的 128 步候选池和 10% 封存名单。"
        "只读普查和原队列。没有重新分配名额或增加抽查。\n\n"
        "**Exploratory.** We examined the native 128-step pool and sealed 10% selection after the primary findings. "
        "These calculations use the original census and queues with no new orders or audits.",
        section("给定名额最多能查到几个 · How many targets could fit?",
                "假设事先知道真值，按每组的目标数和原名额取较小者，再求和。每往下一行多固定一项，末行为实际命中。"
                "下降列为与上一行的差额。这是名额允许的上限，现实筛查时无法知道真值。\n\n"
                "Take the smaller of the original seat count and the number of targets in each cell, then sum. "
                "Each constraint is added to the earlier ones. The final row gives the observed count. "
                "The ceilings require knowledge of the outcomes.",
                "保留名额 · Quotas / 命中 · Finds / 下降 · Shortfall from previous",
                [[name, n, "—" if not j else budget[j-1]-n]
                 for j, (name, n) in enumerate(zip(names, budget, strict=True))]),
        section("各场景上限 · Ceilings by scene",
                "同一地图和时点组成一个场景。先在块内算上限，再跨块求和。标记指 p > 0。\n\n"
                "Scenes fix the map and training step. Apply each ceiling within blocks before summing. "
                "The flag means p > 0.",
                "场景 · Scene / 目标 · Targets / 名额 · Seats / 固定场景 · Scene / 再固定标记 · Flag / 实际 · Hits",
                [[name, *(q[k] for k in ("targets", "seats", "scene", "support", "hits"))]
                 for name, q in zip(SCENES, quotas, strict=True)]),
        "## 同场景内的分数 · Scores within a scene",
        "每块每场景最多有八处，只比较 p > 0 的候选。同场景的平滑权重严格为正且相同，"
        "用精确分歧概率 p 和用主分数的高低次序一致。把一个正例与同组每个负例配对。"
        "按正例分数较高、相等、较低分别记 1、½、0。并列不用签号。\n\n"
        "Each block has at most eight positions in one scene. Use candidates with p > 0. "
        "Their shared smoothing weight is positive, so the exact split probability p and the primary score "
        "give the same order. Pair each positive with every negative in that group. Award one point when "
        "the positive has higher p, half for a tie, and zero when lower. Ignore tie tickets.",
        "可比正例至少有一个对手。块数和组数只计有配对者。按对是合并全部配对后取平均，按组给每个有配对的组同一权重。"
        "末三列逐次删除一个整块，列出按对平均的范围和分母仍非零的次数。破折号表示没有可比对。\n\n"
        "Compared positives have at least one negative in their group. Blocks and groups count only those "
        "with pairs. Pair weighting averages all pairs. Group weighting averages the informative group means. "
        "The final three columns give the range and count of defined pair averages after omitting each whole "
        "block in turn. A dash means no comparison.",
        "同一位置可以多次配对，不能将配对数当作独立样本量。删块范围只检查集中度。"
        "最后一张表按普查结果筛选，只能用于事后解释。\n\n"
        "Pairs can share positions. They are dependent, and the deletion ranges only check concentration. "
        "The last table conditions on observed outcomes and can only help explain the result after the fact."
    ]
    details = [
        ("实际动作分歧 · Native split", "正例为动作曾分开。 Positive if the actions ever split."),
        ("真漏报 · Target", "正例为在线差绝对值至少 5 点。 Positive if the absolute online gap reached five points."),
        ("已分歧位置的真漏报 · Target among observed splits",
         "只保留动作实际分开的位置，正例仍为真漏报。 Restrict to actual splits. A positive is still a target.")
    ]
    header = ("场景 Scene / n / 正例 Pos / 可比 Compared / 块 Blocks / 组 Groups / 配对 Pairs / "
              "高 Higher / 同 Equal / 低 Lower / 按对 Pair / 按组 Group / 最低 Min / 最高 Max / 有效 Valid")
    for label, (heading, note) in zip(LABELS, details, strict=True):
        definition.append(section(heading, note, header,
                                  [row(k, c) for k, c in zip((*SCENES, "合计 Total"), reports[label], strict=True)]))
    definition.append("复算 · Reproduce with `python tools/screen_resolution.py`. "
                      "独立核对 · Independent check with `python -I -S tools/check_screen_resolution.py`.")
    return "\n\n".join(definition)+"\n"


def verify(*, write=False):
    with batch() as guard:
        summary = check(reader.load(guard), packet(ROOT/RESULTS), read(ROOT/PLAN))
        data = render(*summary).encode("utf-8")
        path = ROOT/PAGE
        require(path.resolve() == path, "unexpected output")
        if write and (not path.exists() or path.read_bytes() != data):
            atomic(path, data)
        require(path.read_bytes() == data, "stale resolution table")
        print(PAGE, "ceilings", dict(summary[0]), "pairs", [summary[2][k][-1]["pairs"] for k in LABELS])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    verify(**vars(cli.parse_args()))
