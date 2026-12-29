"""Keep both introductions and the compact numerical tables tied to published 023 evidence."""
from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.screen_stats import decision
from lab.storage import atomic
from tools.screen_evidence import COSTS, OUTCOMES, packet
from tools.screen_protocol import PHASES
from tools.screen_results import RESULTS
from tools.write_reference import require
from tools.write_runtime import batch

START, END = "<!-- screen:begin -->", "<!-- screen:end -->"
TABLES = "docs/screen-tables.md"
RATES = [0, 2, 5, 10, 15, 20, 25, 50, 100]
SCENARIOS = ["16", "64", "128", "256", "512", "reverse", "independent", "placebo"]
METHODS = ("weighted", "random", "history", "within", "possible", "absolute",
           "split", "weighted_flag", "history_flag", "within_possible")
MEANS = ("uniform", "same_stratum", "same_support")


def number(value, digits=3, *, signed=False):
    if value is None:
        return "—"
    sign = "+" if signed and value > 0 else ""
    return sign + f"{value:.{digits}f}".replace("-", "−")


def interval(item):
    if item["valid"] == 0:
        require(item["low"] is None and item["high"] is None, "zero valid draws with endpoints")
        return "—"
    require(item["low"] <= item["high"], "reversed bounds")
    return "[" + number(item["low"]) + ", " + number(item["high"]) + "]"


def headline(stats, zh):
    p = stats["primary"]
    n, k, t, a, m = (p[key] for key in ("eligible", "audits", "targets", "hits", "missed"))
    uniform = p["controls"]["uniform"]
    ci = stats["intervals"]
    finding = decision(p, ci, verified=True)
    require(finding == stats["decision"] and a+m == t and 0 <= a <= k <= n, "headline counts")
    if not k or not t:
        if not k:
            return "没有审计名额，无法比较每百次发现数。" if zh else "No audits were available to compare yields."
        return (f"{k:,} 次审计，候选池无真例，覆盖率和效果判断均不可用。" if zh else
                f"No targets in the pool for {k:,} audits. Coverage and an effectiveness claim are unavailable.")
    delta = number(uniform["additional_per100"], signed=True)
    limits = interval(ci["additional_per100"]["uniform"])
    coverage = number(p["coverage_percent"], 1)
    expected = number(uniform["hits"], 2)
    flag = int(p["controls"]["weighted_flag"]["hits"])
    best = int(p["controls"]["best_cheap"]["hits"])
    reason = {
        "higher": ("主区间支持比随机抽查多找到漏报。", "The primary interval supports a gain over uniform sampling."),
        "lower": ("主区间支持比随机抽查找到的漏报更少。", "The primary interval supports a lower yield than uniform sampling."),
        "inconclusive": ("主区间没有确定增量的方向。", "The primary interval leaves the direction uncertain."),
        "undefined": ("主区间无法计算。", "The primary interval is undefined.")
    }[finding][0 if zh else 1]
    if zh:
        return (f"在 4,096 颗新训练种子的 {n:,} 个候选位置中，{t} 处的在线差绝对值达到 5 个百分点。"
                f"逐块按 10% 向下取整，共审计 {k:,} 次，主规则找到 **{a}/{t}** 处（{coverage}%），"
                f"还漏掉 {m} 处。同块均匀随机抽查期望找到 {expected} 处。\n\n"
                f"**每百次审计相对随机的发现数差为 {delta}**，整块配对重抽的 95% 区间为 {limits}。{reason}"
                f"只按相同历史权重和有无分歧可能排序，找到 {flag} 处。五条廉价规则中最多找到 {best} 处。")
    return (f"Of {n:,} candidates from 4,096 new training seeds, {t} had an online difference of at least "
            f"5 percentage points in magnitude. At 10% rounded down within each block, "
            f"{k:,} audits found **{a}/{t}** ({coverage}%) and missed {m}. "
            f"Uniform sampling within the same blocks would find {expected} in expectation.\n\n"
            f"**The difference was {delta} finds per 100 audits** with a paired 95% block interval of {limits}. "
            f"{reason} The same weights applied to a binary disagreement flag found {flag}. "
            f"The highest count across the five inexpensive rules was {best}.")


def section(title, explanation, headings, data):
    columns = headings.split(" / ")
    def row(cells):
        require(len(cells) == len(columns), "table width")
        return "|"+"|".join(map(str, cells))+"|"
    return "\n".join([f"## {title}", "", explanation, "", row(columns),
                      "|---|"+"---:|"*(len(columns)-1), *(row(cells) for cells in data)])


def contrast(stats):
    p = stats["primary"]
    ci = stats["intervals"]["additional_per100"]
    price = stats["costs"]["paid"]
    rows = []
    for rule in (*METHODS, *MEANS, "best_cheap"):
        if rule == "weighted":
            count, rate, extra, limits = p["hits"], p["yield_per100"], 0 if p["audits"] else None, "—"
        else:
            y = p["controls"][rule]
            count = number(y["hits"]) if rule in MEANS else int(y["hits"])
            rate, extra = y["yield_per100"], y["additional_per100"]
            limits = interval(ci[rule])
        billed = price.get(rule)
        if rule in METHODS:
            require(billed is not None and billed["n"] == p["audits"], "different paid branch counts")
        rows.append([f"`{rule}`", count, number(rate), number(extra, signed=True), limits,
                     number(billed["seconds"], 2) if billed else "—"])
    return rows


def curve_row(tag, point, limits):
    u = point["controls"]["uniform"]
    require(point["hits"]+point["missed"] == point["targets"], "curve count")
    return [tag, point["eligible"], point["audits"], point["targets"], point["hits"],
            point["missed"], number(point["coverage_percent"], 1), number(u["hits"]),
            number(u["additional_per100"], signed=True), interval(limits), limits["valid"]]


def allocation(stats):
    rows = []
    contributions = ("scene", "support", "ranking", "total")
    counts = ("pool", "possible", "targets", "selected", "hits", "missed")
    totals = dict.fromkeys(contributions, Fraction(0))
    primary = stats["primary"]
    k = primary["audits"]

    def terms(terms):
        return [number(float(Fraction(terms[key])*100/k) if k else None, signed=True) for key in contributions]

    for item in stats["strata"]:
        exact = item["terms_exact"]
        for key in contributions:
            totals[key] += Fraction(exact[key])
        rows.append([item["map"]+" "+str(item["step"]), *(item[key] for key in counts), *terms(exact)])
    total_counts = [sum(v[key] for v in stats["strata"]) for key in counts]
    require([total_counts[i] for i in (0, 2, 3, 4, 5)] == [primary[key] for key in
            ("eligible", "targets", "audits", "hits", "missed")], "stratum totals")
    require(totals["total"] == primary["hits"]-Fraction(primary["controls"]["uniform"]["expected_or_observed"])
            == sum(totals[key] for key in contributions[:3]), "inexact decomposition")
    return [*rows, ["合计 Total", *total_counts, *terms(totals)]]


def render(stats, clocks):
    curve, diag, ranges = stats["curve"], stats["diagnostics"], stats["descriptive_intervals"]
    require(curve["10"] == stats["primary"] and set(diag) == set(SCENARIOS), "scope of comparisons")
    require(stats["intervals"]["additional_per100"]["uniform"] == ranges["budget"]["10"], "primary limits")
    header = ("样本 Panel / 候选 Pool / 名额 Audits / 真例 Targets / 命中 Found / 遗漏 Missed / "
              "覆盖 Coverage % / 随机期望 Uniform / 增量 Δ/100 / 95% / 有效重抽 Draws")
    content = [
        "# 023 · 审计核算表 · Audit tables",
        "[规则与分母 · Design](screen-protocol.md) · [复算 · Reproduce](screen-reproduction.md) · "
        "[统计量 · Estimates](../config/screen-results.json) · [成本 · Clocks](../config/screen-costs.json)",
        "只有原生配对、128 步、10% 档相对同块均匀随机期望的增量是主比较。"
        "95% 区间对整个训练块配对重抽 20,000 次。破折号表示未定义或不适用。\n\n"
        "Only the 10% native comparison at 128 steps against the exact blockwise uniform mean is primary. "
        "Intervals use 20,000 paired draws of whole training blocks. A dash means undefined or inapplicable.",
        section("预算 · Budget",
                "各块分别向下取整。只有 10% 名单逐条付费运行，其余用普查标签回算。\n\n"
                "Floor the budget in each block. Only the 10% orders received separate paid continuations. "
                "The other budgets use census labels.", header,
                [curve_row(str(k)+"%", curve[str(k)], ranges["budget"][str(k)]) for k in RATES]),
        section("相同名额下的规则 · Equal audit counts",
                "Δ 是主规则减去本行。末四行依次为全池、同层、同层同标记的条件期望，以及五条廉价规则的最高合计命中数。\n\n"
                "Δ subtracts the row from the primary rule. The last four rows are the three conditional means "
                "and the largest aggregate hit count among the five inexpensive rules. The R times cover "
                "paid continuations and scoring. They exclude reconstruction of the factual paths.",
                "规则 Rule / 命中 Found / 每百次 Per 100 / Δ/100 / 95% Δ / R 秒 s", contrast(stats)),
        section("场景和个例 · Where the gain comes from",
                "后三项分解依次考察场景名额、分歧标记和标记后的排序。分母都是全样本主预算。先按精确分数求和，再显示三位小数。\n\n"
                "The three components use the total audit count as a common denominator. "
                "Contributions sum before rounding to three decimals.",
                "图和步 Stratum / 候选 Pool / p > 0 / 真例 Targets / 审计 Audits / 命中 Found / 遗漏 Missed / "
                "场景 Scene / 标记 Flag / 排序 Rank / Δ/100", allocation(stats)),
        section("零差与零分 · Zero gap and zero support",
                "切片有重叠。tiny_gap 包含严格为零的位置，阈值是概率 10⁻¹²。实际分开只在普查后可见。\n\n"
                "Slices overlap. The tiny-gap tolerance is 10⁻¹² in probability and includes exact zeros. "
                "Actual separation requires the online path.",
                "切片 Slice / 候选 Pool / 审计 Audits / 真例 Targets / 命中 Found / 遗漏 Missed / 分开 Splits",
                [[f"`{key}`", *(row[name] for name in ("pool", "selected", "targets", "hits", "omitted", "splits"))]
                 for key, row in sorted(stats["zones"]["slices"].items())]),
        section("同一组 64 个诊断块 · The same 64 diagnostic blocks",
                "数字行按各自时距重新筛查。后三行在 128 步比较反转、独立 R 及首次写入不变的安慰剂。\n\n"
                "Numeric rows rebuild the pool at each horizon. The last three use the inherited reversal, "
                "an independent R future and a placebo holding the first write fixed at 128 steps. "
                "See [the two reversal definitions](screen-coupling.md).", header,
                [curve_row(tag, diag[tag], ranges["diagnostic"][tag]) for tag in SCENARIOS]),
        section("有效原始批次 · Retained batch costs",
                "各阶段合计有效记录内的秒数。计时包含对应的内层操作，不能再加上分项。这里不计失败尝试、重启、封存、补充试验和交接。\n\n"
                "Stage totals already include nested operations. They exclude failed attempts, restarts, "
                "sealing, supplementary tests and handover work. The peak is for the worker.",
                "阶段 Stage / 批数 Units / 合计秒 Total s / 最长秒 Max s / MiB / 字节 Bytes",
                [[f"`{name}`", v["timed_batches"], number(v["measured_seconds"], 2), number(v["longest"], 2),
                  number(v["peak_mib"], 2), v["bytes"]] for name in PHASES for v in [clocks["phases"][name]]]),
        "用 `python tools/screen_tables.py` 核对本页和两份 README。\n\n"
        "Run `python tools/screen_tables.py` to verify these tables and both README summaries."
    ]
    return "\n\n".join(content)+"\n"


def replaced(text, excerpt):
    require(text.count(START) == text.count(END) == 1 and text.index(START) < text.index(END),
            "missing or duplicate audit excerpt")
    return text.split(START)[0]+START+"\n\n"+excerpt+"\n\n"+END+text.split(END)[1]


def run(*, write=False):
    with batch():
        stats = packet(ROOT/RESULTS)["body"]
        outcomes = packet(ROOT/OUTCOMES)
        costs = packet(ROOT/COSTS)
        require(costs["body"]["outcomes"] == outcomes["sha256"] == stats["inputs"]["outcomes"]
                and stats["inputs"]["costs"] == costs["sha256"], "mixed evidence")
        require(stats["primary"]["blocks"] == len(outcomes["body"]["blocks"]) == 512
                and stats["verification"]["counts"]["positions"] == 4096*9, "different cohort size")
        files = {TABLES: render(stats, costs["body"])}
        for name in ("README.md", "README.zh-CN.md"):
            files[name] = replaced((ROOT/name).read_text(encoding="utf-8"), headline(stats, "zh-CN" in name))
        for name, text in files.items():
            dest = ROOT/name
            require(dest.resolve() == dest, "unsafe publication path")
            if write and (not dest.exists() or dest.read_bytes() != text.encode("utf-8")):
                atomic(dest, text)
            require(dest.read_bytes() == text.encode("utf-8"), "different audit summary in "+name)
        print("Verified "+", ".join(files))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="replace only audit excerpts and the audit tables")
    run(write=parser.parse_args().write)
