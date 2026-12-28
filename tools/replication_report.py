"""Checked bilingual displays of the locked primary and descriptive estimates."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.replication_data import checked
from lab.storage import atomic


def points(x, places=3, *, signed=False):
    if x is None:
        return "—"
    if x and abs(x * 100) < .5 * 10**(-places):
        return "≈0"
    sign = "+" if signed and x else ""
    return format(x*100, f"{sign}.{places}f").replace("-", "−")


def percent(x, places=2):
    return points(x,places)+"%" if x is not None else "—"


def limits(row, key, *, ratio=False, places=3):
    bounds = row["intervals"][key]["ci"]
    if bounds is None:
        return "—"
    fmt = percent if ratio else lambda v: points(v, places)
    return "["+", ".join(fmt(v) for v in bounds)+"]"


def decision(row, zh):
    labels = {
        "uncertain": ("区间包含 1 点，均值是否超过它仍不确定。", "The interval includes 1 pp. Whether the mean exceeds it remains uncertain."),
        "above": ("区间下界超过 1 点。", "The lower limit exceeds 1 pp."),
        "below": ("区间上界低于 1 点。", "The upper limit is below 1 pp."),
    }
    return labels[row["decision"]][0 if zh else 1]


def fraction(a,b):
    return f"{a}/{b}" if b else "—"


def finding(result, zh):
    base, dense = result["current"], result["dense"]
    primary = base["tables"]["128"]
    n, ev = primary["seeds"], primary["overall"]
    scope = dense["overall"]
    mean = points(ev["mean"]["abs_E"])
    ci = limits(primary,"abs_E")
    large = fraction(ev["tail"],ev["n"])
    screen = ev["screening"]["F"]
    miss = fraction(screen["missed_tail"],screen["online_tail"])
    four = fraction(scope["caught"],scope["ever"])
    key = base["examples"]["largest"]
    path = "report/replication.html#"+("zh" if zh else "en")+"/022/"+key+"/128"
    if zh:
        return (f"{n} 颗全新训练种子，{ev['n']:,} 个位置。续训 128 个真实步，逐位置取绝对值再平均，"
                f"误差为 **{mean} 个百分点**，整颗种子的 95% 配对区间为 {ci}。{decision(primary,True)}\n\n"
                f"误差至少 5 点的有 {large} 个位置。在线差的绝对值至少 5 点时，"
                f"有 {miss} 个位置的对称锁流差不到 1 点。[查看最大误差个例]({path})。\n\n"
                f"在预选的 {dense['seeds']} 颗种子上，按每个完整步检查 0 到 512 步。"
                f"只看第 0、16、128、512 步，能捕获 {four} 个曾达 5 点的位置，漏掉 {scope['missed']} 个。")
    return (f"Across {ev['n']:,} positions on {n} new training seeds, the mean absolute error after "
            f"128 more real steps was **{mean} percentage points (pp)**. Its whole-seed paired 95% "
            f"interval was {ci}. {decision(primary,False)}\n\n"
            f"The error reached 5 pp at {large} positions. Among online effects of at least 5 pp in "
            f"magnitude, {miss} had a symmetric fixed-record estimate under 1 pp in magnitude. "
            f"[Inspect the largest error]({path}).\n\n"
            f"We observed every complete step from 0 to 512 on {dense['seeds']} preselected seeds. "
            f"Checks at 0, 16, 128 and 512 caught {four} positions that ever reached 5 pp and missed "
            f"{scope['missed']}.")


def tables(result):
    out = ["# 固定经验的误差 · Error from fixing later experience", "",
           "[中文解读与 English summary](replication-results.md) · [Protocol](replication-protocol.md) · "
           "[Offline reader](../report/replication.html) · [Summary JSON](../config/replication-summary.json)", "",
           "成功率和误差以百分点表示。带 % 的数值为比例。区间为 20,000 次整种子配对重采样的百分位数。"
           "除了新样本 h = 128 的平均绝对误差，其余数字用于描述。", "",
           "Effects and errors are in percentage points. Proportions carry a % sign. Intervals use "
           "20,000 paired whole-seed resamples. Only mean absolute error at h = 128 in the new cohort is primary.", ""]

    def section(name):
        out.extend(["## "+name,""])

    def table(headers, rows):
        out.append("|"+"|".join(headers)+"|")
        out.append("|---|"+"---:|"*(len(headers)-1))
        for values in rows:
            if len(values)!=len(headers):
                raise ValueError("incomplete table")
            out.append("|"+"|".join(map(str,values))+"|")
        out.append("")

    main = result["current"]["tables"]
    old = result["prior"]["tables"]
    at = main["128"]
    section("同一时距 · At h = 128")
    comparison = []
    for k,label in (("D","D"),("FM","F_M"),("FR","F_R"),("F","F"),("E","D − F"),
                    ("abs_EM","abs(D − F_M)"),("abs_ER","abs(D − F_R)"),("abs_E","**abs(D − F)**")):
        pair = [label]
        for body in (at,old["128"]):
            pair.extend([points(body["overall"]["mean"][k],signed=not k.startswith("abs")),limits(body,k)])
        comparison.append(pair)
    table(["量 · Metric","022","95%","021","95%"],comparison)

    section("锁流筛查 · Classification at h = 128")
    out.extend(["两侧使用绝对值 1 点线。双方达线且方向不同才计反向。在线达线、锁流未达线为漏报。"
                "最后两列以在线差至少 5 点的位置为分母。", "",
                "A miss reaches 1 pp online only. A reversal requires both estimates to reach 1 pp in "
                "magnitude with opposite signs. The last two columns condition on an online magnitude of at least 5 pp.", ""])
    outcomes = []
    for id, row in (("022",at),("021",old["128"])):
        for k in ("F","FM","FR"):
            s = row["overall"]["screening"][k]
            outcomes.append([id+" · "+k,s["total"],s["same"],fraction(s["reversal"],s["eligible"]),
                             fraction(s["miss"],s["online"]),s["false_alarm"],s["neither"],
                             fraction(s["missed_tail"],s["online_tail"]),fraction(s["zero_tail"],s["online_tail"])])
    table(["流 · Lock","N","同向 · Same","反向 · Reversed","漏报 · Missed","误报 · False alarm",
           "均小 · Neither","大差漏报 · Missed","大差报零 · Zero"],outcomes)

    section("集中度 · Concentration")
    concentration = []
    for id,r in (("022",at),("021",old["128"])):
        x = r["influence"]
        e = r["overall"]
        concentration.append([id,fraction(e["tail"],e["n"]),fraction(r["tail_seeds"],r["seeds"]),
                              x["seed"],percent(x["share"]),points(x["without"]),
                              " – ".join(points(v) for v in x["limits"]),
                              fraction(e["both_zero_tail"],e["screening"]["F"]["online_tail"])])
    table(["样本 · Cohort","达 5 点 · Positions","含大误差 · Seeds","最大贡献 · Seed","份额 · Share",
           "去掉该颗 · Omitted","留一范围 · Leave-one","双流报零 · Both zero¹"],concentration)
    out.extend(["¹ 最后一列以在线差至少 5 点为条件。The last column conditions on an online magnitude of at least 5 pp.", ""])

    section("四个检查点 · Four scheduled horizons")
    horizons = []
    for id,rows in (("022",main),("021",old)):
        for h in (0,16,128,512):
            row = rows[str(h)]["overall"]
            horizons.append([id+" · "+str(h)]+[points(row["mean"][k],signed=True) for k in ("D","F","E")]+
                            [points(row["mean"]["abs_E"]),row["zero"],fraction(row["tail"],row["n"])])
    table(["样本 · h","D","F","E","平均绝对误差 · MAE","数值零 · Zero","≥ 5"],horizons)

    section("新样本切片 · 022 by map and intervention")
    groups = []
    for m in ("all","short","medium","long"):
        for t in ("all","1500","3000","4500"):
            label = m+"/"+t
            e = at["overall"] if label=="all/all" else at["panels"][label]
            screen = e["screening"]["F"]
            groups.append([label,e["n"],points(e["mean"]["D"],signed=True),points(e["mean"]["F"],signed=True),
                           points(e["mean"]["abs_E"]),e["tail"],fraction(screen["miss"],screen["online"]),
                           fraction(screen["reversal"],screen["eligible"])])
    table(["地图与时点 · Map/t","N","D","F","MAE","≥ 5","漏报 · Missed","反向 · Reversed"],groups)

    section("密集检查 · Step-by-step observation")
    dense = result["dense"]
    all_paths = dense["overall"]
    lines = []
    for k,entry in (("all",all_paths),*dense["panels"].items()):
        lines.append([k,entry["n"],entry["ever"],entry["caught"],entry["missed"],
                      percent(entry["capture"]),entry["duration"]["n"],entry["censored"],
                      points(entry["loss_given_tail"].get("mean"))])
    table(["切片 · Group","N","曾达线 · Ever","捕获 · Caught","漏检 · Missed","比例 · Capture",
           "区段 · Spells","右删失 · Open","平均峰值损失 · Peak loss¹"],lines)
    out.extend(["¹ 只在曾达到 5 点的位置平均。Peak loss is averaged over positions ever reaching 5 pp.", "",
                f"四点检出比例的 95% 配对区间 · Paired limits for capture {limits(dense,'capture',ratio=True)} "
                f"({dense['intervals']['capture']['defined']:,} draws).",""])
    lines = []
    for k,title in (("first_high","首次达线 · First step"),("duration","所有区段长度 · All spell lengths"),
                    ("completed","已结束区段 · Finished spells"),("active_steps","每位置达线步数 · Steps"),
                    ("missed_steps","漏检位置达线步数 · Steps on missed paths"),
                    ("missed_peak","漏检峰值 · Missed peak (pp)"),
                    ("loss_given_miss","漏检峰值损失 · Loss on missed paths (pp)")):
        d = all_paths[k]
        factor = 100 if k in ("missed_peak","loss_given_miss") else 1
        cells = [f"{d[key]*factor:.2f}" if d["n"] else "—" for key in ("mean","median","p90","maximum")]
        lines.append([title,d["n"],*cells])
    table(["量 · Quantity","N","均值 · Mean","中位数 · Median","P90","最大 · Max"],lines)

    table(["持续至少 · Steps","区段 · Spells","已知达线 · Known","上界 · Upper bound"],
          [[length,d["n"],d["known"],d["possible"]] for length,d in
           sorted(all_paths["duration_bounds"].items(),key=lambda kv:int(kv[0]))])
    out.extend(["上界包含窗口结束时尚未确定的区段。The upper count includes unresolved open spells.",""])
    profile = result["schedules"]["profile"]
    table(["时距 · h","检出 · Observed","首次检出 · First check","仅此处 · Only check"],
          [[h,profile["checks"][str(h)]["total"],profile["checks"][str(h)]["first"],
            profile["checks"][str(h)]["only"]] for h in (0,16,128,512)])
    out.extend(["相邻步的 1 表示该步达到 5 点。Each bit marks a gap of at least 5 pp at that step.",""])
    table(["127 / 128 / 129","位置 · Positions"],[[k,v] for k,v in sorted(profile["around"].items())])
    out.extend([f"首次达线后回到数值零 · Reached numerical zero after a large error "
                f"{fraction(profile['returned_to_zero'],profile['ever'])}. "
                f"其中再次达线 · Recurred after that return "
                f"{fraction(profile['recurred_after_zero'],profile['returned_to_zero'])}.",""])

    section("补充时距比较 · Supplementary schedule comparison")
    review = result["schedules"]
    schedules = []
    for key in ("registered","even_four","stride_128","stride_64","stride_32","stride_16","stride_8","stride_4","stride_2","stride_1"):
        row = review["grids"][key]
        title = {"registered":"0, 16, 128, 512","even_four":"0, 171, 341, 512"}.get(key,key)
        if key.startswith("stride_"):
            step = key.split("_")[1]
            title = f"每 {step} 步 · Step size {step}"
        schedules.append([title,row["checks"],row["caught"],row["missed"],percent(row["capture"]),
                          points(row["peak_loss"].get("mean"))])
    schedules.append(["两端固定 · Random interior",4,f"{review['expected']:.2f}",
                      f"{review['ever']-review['expected']:.2f}",percent(review["expected_rate"]),"—"])
    table(["时距 · Schedule","次数 · Checks","捕获 · Caught","漏检 · Missed","比例 · Rate",
           "平均峰值损失 · Peak loss"],schedules)
    out.extend(["随机安排的次数为期望值。峰值损失以曾达线位置为分母。[时距定义](replication-inspection.md)。"
                "The random schedule row gives expected counts. Peak losses use positions ever reaching 5 pp.", ""])

    section("换锚点与重抽 · Random anchor and repeated futures")
    anchor = result["anchor"]
    rows = []
    for h in (0,16,128,512):
        x = anchor["tables"][str(h)]
        digits = 7 if h == 128 else 3
        rows.append([h,points(x["primary"],digits),points(x["switched"],digits),points(x["delta"],digits,signed=True),
                     fraction(x["changed"],anchor["n"]),x["gained"],x["lost"],x["online_flip"]])
    table(["h","M 锚 MAE","R 锚 MAE","R − M","变化 · Changed","新增 ≥ 5","消失 ≥ 5","在线反向 · Flip"],rows)
    out.extend([f"{anchor['seeds']} 颗种子 · training seeds, {anchor['n']} 个位置 · positions. "
                f"R − M, h = 128, 95% {limits(anchor['tables']['128'],'delta',places=7)}.",
                "≈0 表示非零值舍入后显示为零。The ≈0 symbol marks a nonzero value below display precision.", ""])
    future = result["future"]
    out.extend([f"{future['seeds']} 颗种子 · training seeds, {future['n']} 个位置 · positions, "
                f"{future['matched']:,} 对未来 · paired futures.",""])
    comparisons = []
    for k, label in (("abs_E","逐次取绝对值 · Matched MAE"),("abs_mean_E","先平均 · Absolute mean error"),
                     ("reverse","异序候选 · Reversed MAE"),("delta","异序减原配对 · Reversed minus matched"),
                     ("unpaired","异编号 · Off-diagonal MAE"),
                     ("independent_delta","异编号减原配对 · Off-diagonal minus matched")):
        comparisons.append([label,points(future["means"][k],signed=k.endswith("delta")),limits(future,k)])
    table(["配对 · Pairing","结果 · Estimate","95%"],comparisons)
    out.extend(["以上对照共用同一首笔写入，按整颗种子重采样。These comparisons share the same paid write "
                "and resample the whole training seed.", ""])
    section("补充分析 · Re-pairing the observed streams")
    span = future["pairing"]
    means = future["means"]
    table(["结果 · Outcome","最小 · Min","原配对 · Matched","最大 · Max","可变化的位置 · Variable positions"],
          [["平均绝对误差 · MAE",points(means["min_abs"]),points(means["abs_E"]),points(means["max_abs"]),
            fraction(span["variable_abs"],future["n"])],
           ["≥ 5 点 · ≥ 5 pp",fraction(span["min_tail"],future["matched"]),
            fraction(future["counts"]["large"],future["matched"]),fraction(span["max_tail"],future["matched"]),
            fraction(span["variable_tail"],future["n"])]])
    out.extend(["每个位置只重排已有两列。两行各自取极值，范围不表示抽样不确定性。"
                "Each row gives attainable extremes for the observed columns, separately. "
                "[Pairing calculation](replication-pairing.md).", "",
                "[Independent reader](../tools/audit_replication.py) · [Compact evidence guide](replication-reproduction.md)"])
    return "\n".join(out)+"\n"


def check(update=False):
    body = checked(ROOT / "config/replication-summary.json")
    dest = ROOT / "docs/replication-tables.md"
    output = tables(body)
    if update:
        atomic(dest,output)
    elif dest.read_bytes() != output.encode("utf-8"):
        raise SystemExit("The replication tables do not match the compact evidence.")
    return body
