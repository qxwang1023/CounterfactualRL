"""Generate and validate the numerical passages and bilingual tables for the 024 reader.

No raw run is needed. The source is the same set of signed projections used
by the offline reader. This tool does not simulate, fit or resample anything.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as F
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab import quota_plot as plot, quota_view as view
from lab.storage import atomic
from lab.world import ROOT
from tools.write_runtime import batch

START, END = "<!-- quota:begin -->", "<!-- quota:end -->"
FOUR = plot.METHODS
OLD, OLD_P, NEW_FLAG, NEW = FOUR
METHODS = (*FOUR, "updated_flag", "updated_p", "smooth_flag", "smooth_p",
           "weighted_flag", "weighted", "history_scene_p", "within", "random")
TIMED = (*FOUR, "quota_lazy", "updated_flag", "smooth_flag", "weighted")
CHEAP = (OLD, NEW_FLAG, "updated_flag", "smooth_flag")
RATES = ("2", "5", "10")
BANDS = plot.ESTIMATES
TITLES = {
    "primary": ("组合策略 − 原规则", "Combined − original"),
    "allocation_at_lottery": ("换名额，同为抽签", "Change allocation, tickets"),
    "allocation_at_p": ("换名额，同为精排", "Change allocation, exact"),
    "ordering_at_old": ("精排，原名额", "Exact, old quotas"),
    "ordering_at_new": ("精排，新名额", "Exact, new quotas"),
    "interaction": ("交互", "Interaction"),
}
DIRECTIONS = {"positive": ("正向", "Positive"), "negative": ("反向", "Negative"),
              "inconclusive": ("未能区分", "Inconclusive"), "undefined": ("不可判定", "Undefined")}
MAPS = {"short": ("短图", "Short"), "medium": ("中图", "Medium"), "long": ("长图", "Long")}
DOCS = {True: "docs/quota-tables.md", False: "docs/quota-tables.en.md"}
READMES = {True: "README.zh-CN.md", False: "README.md"}


def check(value, why):
    if not value:
        raise ValueError("quota tables: "+why)


def n(x):
    return "—" if x is None else f"{int(x):,}"


def num(x, digits=2, *, signed=False):
    if isinstance(x, str):
        x = float(F(x))
    return plot.number(x, signed=signed, places=digits)


def delta(x, digits=0):
    return num(x, digits, signed=True)


def percent(x):
    return "—" if x is None else num(x)+"%"


def seconds(ns, digits=3):
    return num(int(ns)/1e9, digits)


def milli(ns):
    return num(float(ns)/1e6, 3, signed=True)


def code(name):
    return "`"+name+"`"


def table(columns, rows, *, first=1):
    lines = [columns, ["---"]*first+["---:"]*(len(columns)-first)]
    for row in rows:
        check(len(row) == len(columns), "row width")
        lines.append([str(v) for v in row])
    check(len(lines) > 2 and all(item and "|" not in item and "\n" not in item
          for line in lines for item in line), "empty or unsafe table")
    return "\n".join("| "+" | ".join(row)+" |" for row in lines)


def named(values, names):
    return [values[key] for key in names]


def reconcile(after):
    """Refuse inconsistent aggregate passages even if a generated table would look plausible."""
    stats = after["stats"]
    sample, panels, boot = named(stats, ("cohort", "panels", "bootstrap"))
    hits, comparison, estimates = plot.summary(stats)
    size, targets, blocks = sample["eligible"], sample["targets"], sample["blocks"]
    check(sample["seeds"] == blocks*8 and sample["positions"] == blocks*72, "cohort")
    check(sample["zero_target_blocks"]+comparison["wins"]+comparison["losses"] <= blocks,
          "target-free blocks cannot contribute a win")
    check(set(panels) == set(RATES), "budget levels")
    for r in RATES:
        row, ties = panels[r], after["ties"][r]
        check(set(row["rules"]) == set(ties["rules"]) == set(METHODS), "method roster")
        counts = row["by_seats"]
        check(sum(counts.values()) == blocks and sum(int(k)*v for k, v in counts.items()) == row["seats"]
              and counts.get("0", 0) == row["zero_budget_blocks"], "budget distribution")
        rounding = after["mechanism"]["rounding"][r]
        check(F(rounding["nominal"]) == F(size*int(r), 100) == row["seats"]+F(rounding["unused"]),
              "rounding")
        for key in METHODS:
            rule = row["rules"][key]
            cap = after["mechanism"]["ceilings"][r]["rules"][key]
            check(rule["hits"] == ties["rules"][key]["observed"] == cap["hits"]
                  and rule["hits"]+rule["missed"] == targets and
                  sum(cap[k] for k in ("shortage", "allocation", "flag", "ordering")) == rule["missed"],
                  "capacity "+key)
        for path in ("paths_observed", "paths_expected"):
            x = ties[path]
            check(F(x["allocation"])+F(x["ordering"]) == F(x["total"]), "two paths")
        for value in row["comparisons"].values():
            left, right = (row["rules"][value[z]]["hits"] for z in ("left", "right"))
            check(left-right == value["net"] == value["gained"]-value["lost"]
                  and left == value["common"]+value["gained"]
                  and value["common"]+value["both_missed"]+value["gained"]+value["lost"] == targets
                  and value["wins"]+value["draws"]+value["losses"] == blocks, "paired accounting")
    main = panels["5"]
    scenes = after["mechanism"]["scenes"]
    check([v["scene"] for v in scenes] == list(range(9)), "nine scenes")
    for key in METHODS:
        check(sum(row["rules"][key]["seats"] for row in scenes) == main["seats"]
              and sum(row["rules"][key]["hits"] for row in scenes) == main["rules"][key]["hits"],
              "scene partition "+key)
    for k in ("gained", "lost", "net"):
        check(sum(row[k] for row in scenes) == comparison[k], "scene "+k)
    check(sum(row["targets"] for row in scenes) == targets and sum(row["pool"] for row in scenes) == size,
          "scene population")
    check(main["seats"]*len(METHODS) == after["audits"]["purchases"] ==
          after["audits"]["unique"]+after["audits"]["repeated"], "actual branch purchases")
    matched = after["clock"]["matched"]
    check(set(matched["results"]) == set(TIMED), "timed roster")
    for method, v in matched["results"].items():
        check(v["wall"] == v["work"]["wall_ns"] and
              v["end_to_end"] == matched["common"] + v["wall"] + v["paid"] and
              0 <= v["hits"] <= matched["seats"], "end-to-end accounting "+method)
    check(all(matched["results"][NEW][tag] == matched["results"]["quota_lazy"][tag]
              for tag in ("hits", "paid")), "delayed replay")
    check(boot["draws"] == 20000 and all(boot["draws"]-boot["zero_seat_draws"] == x["ci95"]["valid"]
          for x in estimates.values()), "paired resampling")
    for tag, key in (("history", OLD_P), ("quota", NEW)):
        original = OLD if tag == "history" else NEW_FLAG
        op = after["opportunities"]
        rows = op["full"][tag]
        check(rows["total"]["net"] == main["rules"][key]["hits"]-main["rules"][original]["hits"],
              "fixed seats "+tag)
        check(rows["total"]["precise"] == sum(v["precise"] for v in rows["groups"].values())
              and op["timed"][tag]["total"]["precise"] ==
              after["clock"]["matched"]["results"][key]["work"]["precise"], "work "+tag)
    check(after["robustness"]["subsets"][-1]["net"]["primary"] == hits[-1]-hits[0],
          "full subset")
    return True


class Report:
    def __init__(self, after, zh):
        self.a, self.zh = after, zh
        self.stats = after["stats"]
        self.cohort = self.stats["cohort"]
        self.panels = self.stats["panels"]
        self.row = self.panels["5"]
        self.effects = self.stats["bootstrap"]["estimates"]
        self.pair = self.row["comparisons"]["primary"]
        self.clock = after["clock"]
        self.mechanism = after["mechanism"]
        self.ties = after["ties"]["5"]

    def t(self, cn, en):
        return cn if self.zh else en

    def title(self, key):
        return self.t(*TITLES[key])

    def direction(self, name):
        return self.t(*DIRECTIONS[name])

    def map(self, code):
        return self.t(*MAPS[code])

    def headline(self):
        t, row, c, x = self.t, self.row, self.cohort, self.effects["primary"]
        old, exact, cheap = (n(row["rules"][key]["hits"]) for key in (OLD, NEW, NEW_FLAG))
        seats, pool, targets = n(row["seats"]), n(c["eligible"]), n(c["targets"])
        extra, limits = delta(x["per_100"], 2), plot.interval(x["ci95"])
        fixed = self.effects["ordering_at_new"]
        order, band = delta(fixed["per_100"], 2), plot.interval(fixed["ci95"])
        quota_trial = {
            "positive": t("固定新名额后，次要比较支持精排有增益。",
                          "The secondary contrast supports a ranking gain at fixed new quotas."),
            "negative": t("固定新名额后，次要比较支持抽签命中率更高。",
                          "The secondary contrast favors tickets at fixed new quotas."),
            "inconclusive": t("无法单独确认精排增益，也未检验等效。",
                              "A separate ranking gain remains unconfirmed. Equivalence was not tested."),
            "undefined": t("精排的单独贡献不可判定。", "The ranking contrast is undefined."),
        }[fixed["direction"]]
        matched = self.clock["matched"]
        clock = matched["results"]
        full, lottery = (seconds(clock[k]["end_to_end"]) for k in (NEW, NEW_FLAG))
        timing = t(f"在单机计时的 {n(matched['blocks'])} 块中，同样复核 {n(matched['seats'])} 次，"
                   f"新名额下精排全程用时 {full} 秒，抽签 {lottery} 秒。",
                   f"On one machine, each rule ran {n(matched['seats'])} audits across "
                   f"{n(matched['blocks'])} timed blocks. With new quotas, end-to-end times were {full} s "
                   f"for exact ranking and {lottery} s for tickets.")
        grade = {
            "positive": t("主区间支持组合策略有优势。", "The primary interval favors the combined rule."),
            "negative": t("主区间支持原规则命中率更高。", "The primary interval favors the original rule."),
            "inconclusive": t("区间包含零，无法判定优劣或等效。", "The interval includes zero. Equivalence is unproven."),
            "undefined": t("主差异不可判定。", "The primary contrast is undefined."),
        }[x["direction"]]
        return "\n\n".join([START,
            t(f"{n(c['seeds'])} 颗独立新种子产生 {pool} 个候选，其中 {targets} 个是真漏报。"
              f"5% 档每条规则复核 {seats} 次。新名额加精排命中 **{exact}** 例，原名额抽签命中 **{old}** 例。"
              f"每百次命中差为 **{extra}**，95% 配对区间 {limits}。{grade}",
              f"Across {n(c['seeds'])} new seeds, {targets} of {pool} candidates were missed effects. "
              f"At the 5% budget each rule used {seats} audits. New quotas with exact ranking found **{exact}**, "
              f"compared with **{old}** for the original ticket rule. The difference was **{extra}** per 100 audits, "
              f"with a 95% paired interval of {limits}. {grade}"),
            t(f"同样采用新名额，廉价抽签命中 **{cheap}** 例。固定名额后，精排相对抽签每百次命中差为 {order}，"
              f"95% 区间 {band}。{quota_trial}", f"Tickets alone found **{cheap}** under the new quotas. Holding those quotas fixed, "
              f"exact ranking changed yield by {order} per 100 audits, with a 95% interval of {band}. {quota_trial}"),
            timing,
            END])

    def population(self):
        c, t, a = self.cohort, self.t, self.a["audits"]
        rows = []
        for r, panel in ((r, self.panels[r]) for r in RATES):
            rounded = self.mechanism["rounding"][r]
            dist = ", ".join(f"{k} × {n(v)}" for k, v in sorted(
                panel["by_seats"].items(), key=lambda pair: int(pair[0])))
            rows.append([r+"%", num(rounded["nominal"]), n(panel["seats"]), percent(panel["actual_pct"]),
                         num(rounded["unused"]), percent(rounded["unused_pct"]), dist or "—",
                         n(panel["zero_budget_blocks"])])
        return [
            t("## 样本与整块取整", "## Cohort and integer budgets"),
            t(f"{n(c['seeds'])} 颗种子，{n(c['blocks'])} 块，{n(c['positions'])} 个位置。"
              f"{n(c['eligible'])} 个候选中有 {n(c['flagged'])} 个标记为分歧。"
              f"{n(c['targets'])} 个真漏报分布在 {n(c['target_seeds'])} 颗种子上，"
              f"其中 {n(c['zero_gap_targets'])} 个的单侧差严格为零。{n(c['zero_target_blocks'])} 块没有真漏报。",
              f"{n(c['seeds'])} seeds in {n(c['blocks'])} blocks yield {n(c['positions'])} sites. "
              f"The flag was positive on {n(c['flagged'])} of {n(c['eligible'])} candidates. "
              f"There were {n(c['targets'])} targets across {n(c['target_seeds'])} seeds. "
              f"The one-sided gap was exactly zero on {n(c['zero_gap_targets'])} targets. "
              f"{n(c['zero_target_blocks'])} blocks had no targets."),
            table(t(["预算", "理论席位", "实际席位", "实际占比", "余数合计", "占理论席位", "每块席位 × 块数", "零席块"],
                    ["Budget", "Nominal", "Seats", "Pool share", "Remainder", "Of nominal",
                     "Seats × blocks", "Zero seats"]), rows),
            t(f"每块 8 颗种子，各 9 个位置。块内向下取整，不借席。**只有 5% 是主预算**。"
              f"13 条规则分别实际执行了 {n(a['seats_per_rule'])} 次 R 分支，合计 {n(a['purchases'])} 次，"
              f"覆盖 {n(a['unique'])} 个不同位置。重合的 {n(a['repeated'])} 次也分别计算。"
              f"随后对全部 {n(a['census_positions'])} 个位置独立普查。2% 和 10% 只查封存队列的前缀。",
              f"Each block has eight seeds with nine sites each. Round down within each block. No borrowing. "
              f"**Only 5% is primary.** Each of the 13 rules executed {n(a['seats_per_rule'])} R branches, "
              f"or {n(a['purchases'])} purchases across {n(a['unique'])} distinct sites. "
              f"All {n(a['repeated'])} repeats were run separately. A separate census of "
              f"{n(a['census_positions'])} sites came last. Only sealed prefixes are scored at 2% and 10%."),
        ]

    def paired(self):
        t, pair, boot = self.t, self.pair, self.stats["bootstrap"]
        rows = []
        for key in BANDS:
            v = self.effects[key]
            rows.append([self.title(key), delta(v["net"]), delta(v["per_100"], 3), plot.interval(v["ci95"]),
                         self.direction(v["direction"]), plot.interval(v["ci99"]) if "ci99" in v else "—",
                         self.direction(v["direction99"]) if "direction99" in v else "—"])
        key = ("gained", "lost", "net", "common", "both_missed", "swapped_each_way",
               "changed_blocks", "wins", "draws", "losses")
        swaps = []
        for tag in (*BANDS[:-1], "new_over_updated", "new_over_smooth", "new_over_weighted",
                    "refreshed_history", "smoothing", "slope_at_lottery", "slope_at_p"):
            row = self.row["comparisons"][tag]
            swaps.append([code(row["left"]), code(row["right"]),
                          *[delta(row[k]) if k == "net" else n(row[k]) for k in key]])
        return [
            t("## 5% 配对比较", "## Paired comparisons at 5%"),
            t(f"唯一主比较是 `quota_p` 减 `history_flag`。增获 {n(pair['gained'])} 例，"
              f"丢失 {n(pair['lost'])} 例。以块为单位有放回配对重抽 {n(boot['draws'])} 次，"
              f"每次用总净命中除以总复核数再乘 100。零分母 {n(boot['zero_seat_draws'])} 次。"
              "按未舍入端点判断。只有主区间下界严格为正才支持主优势。余下五行是次要比较，另列 99% 区间。",
              f"Only `quota_p` minus `history_flag` is primary. It gained {n(pair['gained'])} and lost "
              f"{n(pair['lost'])} targets. Each of {n(boot['draws'])} paired draws samples whole blocks with "
              f"replacement and recomputes 100 × total net hits / total audits. "
              f"{n(boot['zero_seat_draws'])} draws had zero denominator. Use unrounded endpoints. "
              "Primary superiority requires a strictly positive lower 95% bound. "
              "The five secondary comparisons also carry 99% intervals."),
            table(t(["比较", "净命中", "每百次差", "95% 区间", "95% 判向", "99% 区间", "99% 判向"],
                    ["Contrast", "Net", "Δ/100", "95% interval", "95% sign", "99% interval", "99% sign"]), rows),
            t("交互为新名额下的精排收益减去原名额下的精排收益。要归因于精排，须看固定名额后的比较。"
              "下表均为左减右。换席数按单边计，胜平负按块计。即使命中数相同，名单也可能改变。",
              "Interaction subtracts the within-quota ranking gain under old quotas from the gain under new quotas. "
              "Attributing a benefit to ranking requires a fixed-quota contrast. "
              "Rows below subtract right from left. Swaps count one side. Wins, draws and losses count blocks. "
              "The chosen set can change even when the hit count stays the same."),
            table(t(["左", "右", "增获", "丢失", "净值", "均中", "均漏", "换席", "换席块", "胜", "平", "负"],
                    ["Left", "Right", "Gained", "Lost", "Net", "Both", "Neither", "Swaps",
                     "Changed blocks", "W", "D", "L"]), swaps, first=2),
        ]

    def scores(self):
        t = self.t
        rows = []
        for key in METHODS:
            v, x = self.row["rules"][key], self.ties["rules"][key]
            rows.append([code(key), n(v["hits"]), n(v["missed"]), num(v["per_100"]), percent(v["recall_pct"]),
                         num(x["expected"], 3), n(x["variable_groups"]),
                         *[n(self.panels[r]["rules"][key]["hits"]) for r in ("2", "10")]])
        return [
            t("## 13 条规则", "## All 13 rules"),
            t("前四行是 2 × 2 主设计。`updated_flag` 在同一开发集上刷新旧权重，仍以全体候选为分母。"
              "`smooth_flag` 把分母改成有标记者并平滑，因此这一步同时改变两项。"
              "除最后两列外都按 5% 计算。抽签期望固定已观察到的候选和真值，"
              "在每个同分边界按均匀签精确求和。可变组指抽签能改变命中数的边界组。",
              "The first four rows form the 2 × 2 design. `updated_flag` refreshes the old weights "
              "on the same development data and still uses all candidates as denominator. "
              "`smooth_flag` switches to flagged candidates and also applies smoothing. "
              "All columns use 5% except the last two. "
              "Expected hits integrate uniform ties at the cutoff exactly, holding candidates and outcomes fixed. "
              "Variable groups are cutoff ties where the ticket can change hits."),
            table(t(["规则", "命中", "遗漏", "每百次", "召回", "抽签期望", "可变组", "2% 命中", "10% 命中"],
                    ["Rule", "Hits", "Misses", "Per 100", "Recall", "Expected", "Variable groups",
                     "2% hits", "10% hits"]), rows),
        ]


    def lotteries(self):
        t, x = self.t, self.ties
        shared = [(self.title("primary"), x["shared_primary"])]
        for tag, key in (("history", "ordering_at_old"), ("quota", "ordering_at_new")):
            shared.append((self.title(key), self.a["opportunities"]["full"][tag]["shared"]))
        rows = []
        for title, v in shared:
            rows.append([title, delta(v["observed"]), delta(v["mean"], 3), num(v["sd"], 3),
                         *[num(v["sign"][name], 4) for name in ("negative", "zero", "positive")],
                         "["+", ".join(map(str, v["central95"]))+"]", n(v["variable_blocks"])])
        paths = []
        for key, label in (("paths_observed", t("实际", "Observed")),
                           ("paths_expected", t("换签期望", "Ticket expectation"))):
            p = x[key]
            paths.append([label, *[delta(p[k], 3) for k in ("allocation", "ordering", "total", "interaction")]])
        return [
            t("## 重抽同分签", "## Shared tickets at the cutoff"),
            t("下表是给定样本时净命中数的分布，两个方法共用签。首行让原规则按全池边界重新抽签。"
              "后两行固定场景和标记的实际名额，只在组内换签。概率、标准差及分位点按精确分布计算。"
              "这三个区间只反映换签影响。",
              "These are distributions of net hits on the observed sample under a common ticket. "
              "The first row redraws the old cutoff globally. The other rows keep the realized scene and flag "
              "counts and redraw only within cells. Probabilities, standard deviations and quantiles come from "
              "the exact laws. These ranges reflect ticket variability alone."),
            table(t(["比较", "实抽", "期望", "标准差", "负概率", "零概率", "正概率", "中间 95%", "可变块"],
                    ["Contrast", "Draw", "Mean", "SD", "P(−)", "P(0)", "P(+)", "Central 95%", "Variable blocks"]),
                  rows),
            t(f"按两条替换路径平均分摊主差，单位为例。第二行允许旧全局同分重抽时场景名额变化，"
              f"对应 `history_p` 期望 {num(x['history_p_with_moving_counts'], 3)} 例。"
              "分摊只是描述，不能替代固定名额比较。",
              f"Average the two paths from the original to the combined rule, in hits. "
              f"The second row lets scene counts move under the global historical tie, giving "
              f"{num(x['history_p_with_moving_counts'], 3)} expected hits for `history_p`. "
              "These summaries are descriptive. Fixed-quota comparisons remain necessary."),
            table(t(["路径平均", "名额", "精排", "合计", "交互"],
                    ["Path average", "Allocation", "Ranking", "Sum", "Interaction"]), paths),
        ]

    def by_scene(self):
        t, rows, changes = self.t, [], []
        for v in self.mechanism["scenes"]:
            scene = self.map(v["map"])+" "+str(v["step"])
            a, b, c, d = named(v["rules"], FOUR)
            rows.append([scene, *[n(v[k]) for k in ("pool", "flags", "targets")], n(a["seats"]), n(d["seats"]),
                         *[n(rule["hits"]) for rule in (a, b, c, d)], n(v["gained"]), n(v["lost"]), delta(v["net"])])
            changes.append([scene, n(v["target_blocks"]), n(a["target_blocks_without_seats"]),
                            n(d["target_blocks_without_seats"]), n(a["scene_limit"]), n(d["scene_limit"]),
                            n(a["cell_limit"]), n(d["cell_limit"]), delta(v["contribution_per_100"], 3)])
        return [
            t("## 九个场景", "## Nine scenes"),
            t("A、B 分别在原名额下抽签和精排，C、D 在新名额下做同样的事。四个字母列是命中数。"
              "增获、丢失和净值均比较 D 与 A。",
              "A and B use the old quotas with tickets and exact ranking. C and D do the same with the new ones. "
              "The letters show hits. Gains, losses and net compare D with A."),
            table(t(["地图与时点", "池", "标记", "真例", "原席", "新席", "A", "B", "C", "D", "增", "失", "净"],
                    ["Map and step", "Pool", "Flag", "Targets", "Old seats", "New seats",
                     "A", "B", "C", "D", "Gain", "Loss", "Net"]), rows),
            t("零席块只计该场景有真例的块。场景上限固定场景名额，单元上限再固定标记名额。"
              "贡献按全部复核数归一，未舍入时加总为每百次的主差。",
              "Seatless blocks count only those with a target in that scene. Scene ceilings fix scene counts. "
              "Cell ceilings also fix flag counts. Each contribution uses all audits as denominator. "
              "Contributions sum to the primary difference per 100 before rounding."),
            table(t(["地图与时点", "有真例块", "原零席", "新零席", "原场景上限", "新场景上限", "原单元上限",
                     "新单元上限", "贡献"],
                    ["Map and step", "Target blocks", "Old zero", "New zero", "Old scene", "New scene",
                     "Old cell", "New cell", "Δ/100"]), changes),
        ]

    def ceilings(self):
        t, panel = self.t, self.mechanism["ceilings"]["5"]["rules"]
        rows, detail = [], []
        for method in METHODS:
            v = panel[method]
            rows.append([code(method), *[n(v[k]) for k in ("targets", "block", "scene", "cell", "hits",
                                                           "shortage", "allocation", "flag", "ordering")]])
            if method in self.a["robustness"]["ceilings"]:
                cut = self.a["robustness"]["ceilings"][method]
                detail.append([code(method),
                               *[n(cut["ceilings"][k]) for k in ("block", "map", "time", "scene")],
                               *[num(cut["mean_loss"][k], 1) for k in ("map", "time")]])
        return [
            t("## 哪些遗漏靠重排无法追回", "## Misses beyond the reach of reordering"),
            t("依次固定每块、每场景、每个标记单元的席位，假设已知真值，计算至多能命中多少。"
              "相邻两列的落差给出最后四列。顺序会影响归因。真值只用于普查后的诊断。",
              "Assume an oracle knows the outcomes. In order, constrain its counts by block, scene and flag cell. "
              "Successive drops give the last four columns. The order matters for attribution. "
              "This is a post-census diagnostic."),
            table(t(["规则", "真例", "块上限", "场景上限", "单元上限", "命中", "预算损失", "名额损失", "标记损失", "排序损失"],
                    ["Rule", "Targets", "Block", "Scene", "Cell", "Hits", "Budget loss", "Quota loss",
                     "Flag loss", "Rank loss"]), rows),
            t("场景名额损失再按地图和时点拆分。先约束地图或先约束时点，分别计算两条路径的损失再取平均。"
              "表中地图、时点两列都从块上限单独施加约束。",
              "Split quota loss by imposing the map and time constraints in either order and averaging the drops. "
              "Map and time ceilings each start from the block ceiling with only one added constraint."),
            table(t(["规则", "块上限", "地图上限", "时点上限", "场景上限", "地图损失", "时点损失"],
                    ["Rule", "Block", "Map", "Time", "Scene", "Map loss", "Time loss"]), detail),
        ]


    def opportunities(self):
        t, records = self.t, self.a["opportunities"]["full"]
        groups = [
            ("unfunded", t("零席", "No seats")), ("full", t("满额", "All seats")),
            ("no_target", t("无真例", "No targets")), ("all_targets", t("全是真例", "All targets")),
            ("one_score", t("混合，同分", "Mixed, tied")), ("mixed_scores", t("混合，异分", "Mixed, varied")),
        ]
        rows, total = [], []
        for key, name in (("history", t("原", "Old")), ("quota", t("新", "New"))):
            panel = records[key]
            for tag, label in groups:
                v = panel["groups"][tag]
                rows.append([name, label, *[n(v[k]) for k in ("cells", "candidates", "seats", "targets", "precise",
                             "swaps", "gained", "lost")], delta(v["net"]), delta(v["expected_net"], 3)])
            v = panel["total"]
            total.append([name, n(panel["partial_blocks"]), n(panel["unflagged_seats"]), n(v["precise"]),
                          n(v["ceiling"]), *[n(v[k]) for k in ("wins", "ties", "losses", "pairs")],
                          num(v["concordance"], 4), delta(v["net"]), delta(v["expected_net"], 3)])
        return [
            t("## 精排有几次机会改变命中", "## Where can ranking change the count?"),
            t("在每块的场景内只看有标记的非空组。只有部分入选的组需要精算全部成员。"
              "表中先剔除零席和满额，剩余四行按真例组成及分数分类。"
              "真例组成在决策时未知。增失为精排相对同名额抽签的变化，换席按单边计。",
              "Use nonempty groups of flagged candidates within a block and scene. Only partly funded groups "
              "require scoring every member. After the zero and full cases, the last four rows split partial "
              "groups by outcomes and scores. Outcomes are unknown at decision time. Gains and losses compare "
              "exact ranking with tickets at the same quotas. Swaps count one side."),
            table(t(["名额", "类别", "组", "人数", "席位", "真例", "精算", "换席", "增", "失", "净", "期望净"],
                    ["Quotas", "Group", "Cells", "Size", "Seats", "Targets", "Scored", "Swaps", "Gain",
                     "Loss", "Net", "Mean net"]), rows, first=2),
            t("在部分入选组内，真例与非真例两两配对。分数较高算胜，同分计半胜。配对相互依赖。"
              "组上限只计算有标记位置。另列无标记席位。",
              "Within partial cells, compare each target to each non-target. A higher score for the target "
              "wins and ties count half. Pairs are dependent. The ceiling is for flagged candidates alone. "
              "Unflagged seats are shown separately."),
            table(t(["名额", "有部分组的块", "无标记席", "精算", "组上限", "胜", "平", "负", "配对数", "一致率",
                     "净", "期望净"],
                    ["Quotas", "Partial blocks", "Unflagged seats", "Scored", "Ceiling", "Wins", "Ties", "Losses",
                     "Pairs", "Concordance", "Net", "Mean net"]), total),
        ]

    def stability(self):
        t, detail = self.t, self.mechanism["leave_one_out"]
        rows, remainders = [], []
        for kind, label in (("ticket", t("换签", "Redraw")), ("regroup", t("重组", "Regroup"))):
            panel = self.a["redraws"][kind]
            for k in BANDS:
                d = panel["estimates"][k]["per_100"]
                rows.append([label, self.title(k), n(d["valid"]), delta(d["mean"], 3),
                             *[delta(q, 3) for q in (d["quantiles"] or [None]*3)],
                             *[n(d[j]) for j in ("negative", "zero", "positive")]])
        for r in RATES:
            d = self.mechanism["rounding"][r]
            for key in FOUR:
                v = d["rules"][key]
                remainders.append([r+"%", code(key), n(v["integer_hits"]), n(v["next_would_hit"]),
                                   num(v["marginal_hits"], 3), num(v["fractional_hits"], 3),
                                   num(v["fractional_per_100"], 3)])
        worst = detail.get("most_influential")
        leave = t(f"每次去掉一块，主差每百次为正、零、负或未定义的次数分别为 "
                  f"{n(detail['positive'])}、{n(detail['zero'])}、{n(detail['negative'])}、{n(detail['undefined'])}。",
                  f"Leaving out one block at a time, the primary contrast per 100 was positive in "
                  f"{n(detail['positive'])} cases, zero in {n(detail['zero'])}, negative in {n(detail['negative'])} "
                  f"and undefined in {n(detail['undefined'])}.")
        if worst:
            lo, hi = (delta(detail[k]["per_100"], 4) for k in ("minimum", "maximum"))
            shift = delta(worst["change"], 4)
            leave += t(f"范围 [{lo}, {hi}]。去掉块 `{worst['omitted']}` 时影响最大，变化 {shift}。",
                       f" Range [{lo}, {hi}]. Omitting block `{worst['omitted']}` gave the largest shift, {shift}.")
        return [
            t("## 取整、留一块和重新打散", "## Rounding, deletion and permutation checks"),
            t("下一席命中数逐块查看前缀的下一个位置。以实际小数余量给该席赋权，得到期望增量和插值后的命中。"
              "只作诊断，实际席位保持整数。",
              "Count hits at the first position outside each block prefix. Weight the position by the fractional "
              "remainder to obtain the expected increment and interpolated yield. Actual purchases stay integral."),
            table(t(["预算", "规则", "整数命中", "下一席命中", "加权增量", "插值命中", "插值每百次"],
                    ["Budget", "Rule", "Hits", "Next hits", "Weighted gain", "Interpolated hits",
                     "Interpolated /100"]), remainders, first=2),
            leave,
            t("各做 512 次同块换签和整种子打散重组。下表是每百次差值的条件分布。"
              "重组让每颗种子的九个位置留在一起，并重新计算每块的整数席位。",
              "Use 512 ticket redraws and 512 whole-seed regroupings. These are conditional distributions "
              "of the difference per 100. Regrouping keeps the nine sites of a seed together and recalculates "
              "the integer seats in every block."),
            table(t(["处理", "比较", "有效", "平均", "2.5%", "50%", "97.5%", "负", "零", "正"],
                    ["Check", "Contrast", "Valid", "Mean", "2.5%", "50%", "97.5%", "−", "0", "+"]),
                  rows, first=2),
        ]

    def subsets(self):
        t, robust = self.t, self.a["robustness"]
        rows, cuts = [], []
        for v in robust["subsets"]:
            k, x = v["seats"], v["net"]["primary"]
            rows.append([" + ".join(map(self.map, v["maps"])), n(v["eligible"]), n(v["targets"]), n(k),
                         n(v["zero_target_blocks"]), n(v["zero_budget_blocks"]),
                         *[n(v["hits"][key]) for key in FOUR], delta(x), delta(100*x/k if k else None, 3)])
        sub = self.mechanism["robustness"]
        for group, keys in [
            ("without_map", [(k, t("去掉", "Omit ")+self.map(k)) for k in MAPS]),
            ("slices", [("zero_gap", t("单侧零差", "Zero gap")), ("nonzero_gap", t("非零差", "Nonzero gap")),
                        ("supported", t("有标记", "Flag")), ("no_support", t("无标记", "No flag"))]),
        ]:
            for key, label in keys:
                v = sub[group][key]
                a, d = named(v["rules"], (OLD, NEW))
                cuts.append([label, n(v["pool"]), n(v["targets"]), n(a["seats"]), n(d["seats"]),
                             n(a["hits"]), n(d["hits"]), n(v["gained"]), n(v["lost"]), delta(v["net"]),
                             delta(v["contribution_per_100"], 3)])
        return [
            t("## 地图组合与固定队列切片", "## Map subsets and fixed-queue slices"),
            t("在各地图组合内重建候选、5% 名额及排序，A 至 D 与场景表相同。各行人群和预算不同。",
              "Rebuild the pool, 5% allocations and rankings within each map subset. "
              "A through D follow the scene table. Populations and budgets vary across rows."),
            table(t(["保留地图", "候选", "真例", "席位", "零真例块", "零席块", "A", "B", "C", "D", "净", "每百次差"],
                    ["Maps kept", "Pool", "Targets", "Seats", "No targets", "No seats", "A", "B", "C", "D",
                     "Net", "Δ/100"]), rows),
            t("下表在完整队列作出决策后剔除地图或查看切片，不补位。贡献以全体主预算为分母。切片有重叠。",
              "The table below restricts the original decisions after allocation without backfilling. "
              "Contributions use the full primary budget. Slices overlap."),
            table(t(["切片", "候选", "真例", "A 席", "D 席", "A 中", "D 中", "增", "失", "净", "贡献"],
                    ["Slice", "Pool", "Targets", "A seats", "D seats", "A hits", "D hits", "Gain", "Loss",
                     "Net", "Δ/100"]), cuts),
        ]


    def resampling(self):
        t, x = self.t, self.a["robustness"]["resampling"]
        names = {
            "updated_over_old": t("刷新权重", "Refresh weights"),
            "smoothed_over_updated": t("条件化并平滑", "Condition and smooth"),
            "marginal_over_smoothed": t("逐席优先级", "Per-seat priority"),
            "primary_over_updated": t("组合 − 刷新", "Combined − refreshed"),
            "primary_over_smoothed": t("组合 − 平滑", "Combined − smoothed"),
            "ordering_minus_allocation": t("原名额精排 − 新名额抽签", "Old exact − new tickets"),
        }
        rows = []
        for key in (*BANDS, *names):
            v = x["estimates"][key]
            sign = v["sign"]
            def ci(tag):
                item = (v["intervals"] or {}).get(tag)
                return "["+", ".join(num(q, 4) for q in item["exact"])+"]" if item else "—"
            label = self.title(key) if key in BANDS else names[key]
            rows.append([label, delta(v["net"]), *[sign[k] or "—" for k in ("negative", "zero", "positive")],
                         ci("ci95"), ci("ci99")])
        return [
            t("## 整块重抽的精确分布核验", "## Exact check on the empirical block bootstrap"),
            t("将观测块视作经验总体，对有放回整块重抽的所有结果计数。按整数权重合并净命中数，去除零分母。"
              "方向概率按至多 12 位有效数字显示，不能解释为假设检验的 p 值。"
              "只有每块席位相同且为正时才额外给出每百次的分位数。"
              "前三个扩展比较均固定抽签。后三项均为描述。主判据始终采用已登记的 20,000 次配对重抽。",
              "Treat observed blocks as the empirical population and count draws with replacement by integer "
              "weights on net hits. Omit zero denominators. Sign probabilities use up to 12 significant digits. "
              "They do not give hypothesis-test p-values. Additional percentiles per 100 require positive, "
              "constant block budgets. The first three added comparisons keep ticket ordering. "
              "The other additions are descriptive. The decision still uses the 20,000 registered paired draws."),
            table(t(["比较", "净命中", "负概率", "零概率", "正概率", "95% 区间", "99% 区间"],
                    ["Contrast", "Net", "P(−)", "P(0)", "P(+)", "95% interval", "99% interval"]), rows),
        ]

    def measurement(self):
        t, phases = self.t, self.clock["phases"]
        v, s = phases["visible"], phases["shared"]
        rows = [
            (t("M 真实轨迹", "Factual M trajectory"), v["factual"]),
            (t("M 投影", "M projection"), v["project"]),
            (t("可见重放", "Visible replay"), v["replay"]),
            (t("单流前缀复核", "Single-stream prefix check"), s["prefix"]),
            (t("分歧标记", "Disagreement flags"), s["classify"]),
            (t("五种分配合计", "Five allocation passes"), sum(phases["allocation"].values())),
            (t("封存队列精算", "Exact scoring for sealed queues"), s["exact"]),
            (t("封存队列排序", "Sorting sealed queues"), s["sort"]),
            (t("队列组合", "Queue assembly"), s["compose"]),
        ]
        branch = phases["branch"]
        for key, title in (("restore", t("R 恢复", "Restore R")),
                           ("continuation", t("R 续跑", "R continuation")),
                           ("frozen", t("R 冻结评估", "R frozen evaluation"))):
            rows.append((title, sum(branch[rule][key] for rule in METHODS)))
        rows.extend([
            (t("普查重建轨迹", "Census trajectory recreation"), s["census_recreation"]),
            (t("普查四格", "All four census endpoints"), s["four_cells"]),
            (t("普查进程总计", "Census worker total"), s["census_process"]),
            (t("平坦表复核", "Flat-table check"), s["flat"]),
            (t("原实现复核", "Original implementation check"), phases["original"]),
        ])
        x, timed = self.clock["matched"], []
        for key in TIMED:
            r = x["results"][key]
            w = r["work"]
            timed.append([code(key), n(w["precise"]), seconds(w["replay_ns"]), seconds(w["assign_ns"]),
                          seconds(w["exact_ns"]), seconds(w["finish_ns"]), seconds(r["wall"]), seconds(r["paid"]),
                          seconds(r["end_to_end"]), n(r["hits"]), num(r["seconds_per_hit"], 3)])
        return [
            t("## 实际计算代价", "## Measured costs"),
            t("全样本各阶段的实测秒数。封存全部队列共用计算。R 三项合计 13 条规则的实际分支，排除指纹。"
              "普查进程总计已含重建和四格。各行有嵌套或独立复核，不能直接相加。",
              "Seconds by stage over the whole cohort. Sealed queues share computation. The three R rows sum "
              "actual branches across 13 rules, excluding fingerprints. Census worker time includes reconstruction "
              "and all four endpoints. Rows include nested operations or separate checks and do not add to a total."),
            table(t(["阶段", "秒"], ["Stage", "Seconds"]), [[k, seconds(ns, 4)] for k, ns in rows]),
            t(f"按预定顺序抽出的 {n(x['blocks'])} 个计时块，每条队列 {n(x['seats'])} 席。单位为秒。"
              f"每个端到端值包含公共的 M 生成与投影 {seconds(x['common'])} 秒、本方法完整决策和所选 R。"
              "重放及判标、名额、精算和收尾均包含在决策中。`quota_lazy` 延后重放并复用 `quota_p` 的 R。"
              "这里排除普查、封存、核验和计时输入的重复构造。",
              f"The {n(x['blocks'])} preselected timing blocks have {n(x['seats'])} seats per queue. Times are seconds. "
              f"Each end-to-end value includes the same {seconds(x['common'])} s for M and projection plus "
              "that method's decision and selected R branches. Decision includes replay with flags, allocation, "
              "scoring and finishing. `quota_lazy` delays replay and uses the R measurements for `quota_p`. "
              "Exclude census, sealing, verification and rebuilding inputs for measurement."),
            table(t(["实现", "精算数", "重放判标", "名额", "精算", "收尾", "决策", "R", "端到端", "命中", "秒/例"],
                    ["Method", "Scored", "Replay + flags", "Quotas", "Scoring", "Finish", "Decision", "R",
                     "Total", "Hits", "s/hit"]), timed),
        ]

    def timing_pairs(self):
        t = self.t
        differences, costs = [], []
        for key in TIMED:
            if key == NEW:
                continue
            d = self.clock["matched"]["primary_minus_comparator"][key]
            x, y = d["screen"], d["end_to_end"]
            differences.append([code(key), milli(x["total"]), milli(x["median"]),
                                milli(y["total"]), milli(y["median"]), milli(y["p10"]), milli(y["p90"]),
                                n(y["below_zero"]), n(y["equal"]), n(y["above_zero"])])
        strata = (("all", t("全部", "All")), ("partial_cell", t("有", "Yes")),
                  ("no_partial_cell", t("无", "No")))
        for key in (OLD_P, NEW, "quota_lazy"):
            for k, label in strata:
                v = self.a["opportunities"]["cost"][key][k]
                data = v["extra_ns"]
                clock = data["total_ns"]
                costs.append([code(key), label, n(v["blocks"]), n(v["seats"]),
                              *[milli(data[tag]["total"]) for tag in ("wall_ns", "paid_ns", "total_ns")],
                              milli(clock["median"]) if clock["median"] is not None else "—",
                              n(clock["negative"]), n(clock["zero"]), n(clock["positive"])])
        return [
            t("### 同块时间差", "### Paired time differences"),
            t("`quota_p` 减对照，单位为毫秒。负值表示组合方法更快。分位数和方向次数针对单块端到端时差。",
              "`quota_p` minus each comparator in milliseconds. Negative means faster for the combined rule. "
              "Percentiles and direction counts refer to block differences in end-to-end time."),
            table(t(["对照", "决策总差", "决策中位差", "全程总差", "全程中位差", "10%", "90%", "更快", "相同", "更慢"],
                    ["Comparator", "Σ decision", "Median decision", "Σ total", "Median total", "10%", "90%",
                     "Faster", "Same", "Slower"]), differences),
            t("精排减同名额抽签，按该块是否有部分入选的标记组拆分。毫秒计。"
              "中位数和方向次数针对单块总时差。若公共 M 已生成，双方都扣去同一用时，差值不变。",
              "Exact minus tickets at fixed quotas, separated by presence of a partly funded flagged group. "
              "Times in milliseconds. Medians and signs use within-block total differences. "
              "If M is cached, subtract the same time from both sides, leaving the differences unchanged."),
            table(t(["精排", "部分组", "块", "席位", "决策总差", "R 总差", "全程总差", "中位差", "更快", "相同", "更慢"],
                    ["Exact", "Partial", "Blocks", "Seats", "Σ decision", "Σ R", "Σ total", "Median",
                     "Faster", "Same", "Slower"]), costs, first=2),
        ]


    def equal_time(self):
        t, rows = self.t, []
        for key in CHEAP:
            for scale in ("1/2", "1", "2", "extra"):
                extra = scale == "extra"
                v = self.clock["extension_charge"][key] if extra else self.clock["equal_time"][key][scale]
                a, b = named(v["rules"], (NEW, key))
                cap = F(v["cap_ns"])
                check(all(F(r["spent_ns"])+F(r["leftover_ns"]) == cap and
                          r["seats"] == self.clock["matched"]["seats"]+r["extra_seats"] for r in (a, b))
                      and a["hits"]-b["hits"] == v["net"], "paired time budget")
                rows.append([code(key), t("另收费", "Extra") if extra else scale, num(float(cap)/1e9, 3),
                             n(a["seats"]), n(b["seats"]), n(a["hits"]), n(b["hits"]),
                             delta(v["net"]), delta(v["fractional_net"], 3)])
        return [
            t("## 等时间离线计价", "## Equal-time offline pricing"),
            t("每块都用同一张逐位置 R 价表。给 `quota_p` 和对照相同的时间上限，取二者执行至 K 时较高的价格。"
              "扣除各自前置时间后，按封存顺序购买完整席位。上限列是各块上限合计，单位为秒。"
              "净命中按 `quota_p` 减对照计算，插值净值额外按余额计入下一席的一部分。"
              "各行都是离线估算，正式分支数不变。",
              "Each block uses one R price schedule. Both rules receive the larger total price to reach K. "
              "After each rule pays its own setup cost, buy whole seats in sealed order. "
              "The cap sums block limits in seconds. Net hits subtract the comparator from `quota_p`. "
              "Interpolated net hits give partial credit for the next seat using the remaining budget. "
              "All rows are offline estimates. Actual audit counts stay fixed."),
            table(t(["对照", "R 倍率", "上限秒", "组合席", "对照席", "组合中", "对照中", "净命中", "插值净值"],
                    ["Comparator", "R scale", "Cap s", "New seats", "Other seats", "New hits",
                     "Other hits", "Net", "Interpolated net"]), rows, first=2),
            t("前三行只调整 R 价格，沿用 K 席的决策成本。另收费行将 R 倍率固定在 1，"
              "当组合策略尝试超过 K 席时，再收取该块旧乘积法全量精算及最后排序的时间。"
              "该费用是一种压力假设。用时只描述这台机器和这些块。",
              "The first three rows per comparator scale R prices with the decision cost fixed at K seats. "
              "Extra uses scale 1 and charges one additional full product scoring and final sort pass from "
              "that block if the combined rule extends beyond K. This is a stress assumption. "
              "Timings describe one machine and these blocks."),
        ]

    def render(self):
        t = self.t
        parts = [
            t("# 024 · 5% 抽查结果表", "# 024 · Audit tables at 5%"),
            t("[English](quota-tables.en.md) · [主登记](quota-protocol.md) · [离线页](../report/quota.html)",
              "[中文](quota-tables.md) · [Registration](quota-protocol.md) · [Offline page](../report/quota.html)"),
            t("候选要求单流差绝对值小于 1 个百分点，真漏报还须在线差绝对值至少为 5 点。"
              "所有差值先汇总再舍入。— 表示未定义或未计算。用 `python tools/quota_tables.py` 核对两种语言和首页摘要。",
              "Candidates have an absolute single-stream gap below one percentage point. A target also has "
              "an absolute online gap of at least five points. Aggregate before rounding. "
              "A dash marks undefined or uncomputed entries. Run `python tools/quota_tables.py` "
              "to check both languages and the README excerpts."),
        ]
        for section in (self.population, self.paired, self.scores, self.lotteries, self.by_scene, self.ceilings,
                        self.opportunities, self.stability, self.subsets, self.resampling, self.measurement,
                        self.timing_pairs, self.equal_time):
            parts.extend(section())
        return "\n\n".join(parts)+"\n"


def replace(text, excerpt):
    check(text.count(START) == text.count(END) == 1 and text.index(START) < text.index(END),
          "missing, duplicate or reversed README markers")
    check(excerpt.startswith(START) and excerpt.endswith(END) and
          excerpt.count(START) == excerpt.count(END) == 1, "invalid numerical excerpt")
    return text[:text.index(START)]+excerpt+text[text.index(END)+len(END):]


def outputs(after, readmes):
    reconcile(after)
    files = {}
    for zh in (True, False):
        report = Report(after, zh)
        files[DOCS[zh]] = report.render()
        files[READMES[zh]] = replace(readmes[READMES[zh]], report.headline())
    return files


def run(write=False):
    with batch() as guard:
        after = view.payload(ROOT)["after"]
        readmes = {key: (ROOT/key).read_text(encoding="utf-8") for key in READMES.values()}
        files = outputs(after, readmes)
        for key in files:
            check((ROOT/key).resolve() == ROOT/key, "unsafe publication path")
        for name, content in files.items():
            guard()
            file = ROOT/name
            if write and (not file.exists() or file.read_bytes() != content.encode("utf-8")):
                atomic(file, content)
            check(file.read_bytes() == content.encode("utf-8"), "stale publication "+name)
        print("Verified "+", ".join(files))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="refresh numerical passages and generated tables")
    run(cli.parse_args().write)
