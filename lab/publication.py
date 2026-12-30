"""Assemble offline demos and study views exclusively from verified saved records."""
from __future__ import annotations

import csv
import io
from pathlib import Path

from .analysis import AXES, extremes, group, load_run, paired, parameters, require, summary
from .evidence import TAPE_SEED, compare, diagnostic_draws, episodes, policy_at
from .learn import Frozen
from .oracle import Oracle
from .probability import after_actions
from .replay import branch, cases, critical, restore
from .runner import job_path, jobs
from .storage import atomic, canonical, digest, read, write
from .world import ROOT, WON, Board, boards, legal

LEVELS = {"short": "短延迟", "medium": "中延迟", "long": "长延迟"}
MANUAL = {
    "wrong": ("无法挽回 · 选错钥匙", "第 2 步选错钥匙，第 8 步才卡门",
              "门需要 A。把路口的向下改为向上，比较照旧走与重新规划的结局。"),
    "detour": ("可恢复 · 反复绕路", "第 6 步绕远了，第 12 步才来不及",
               "在闸口少走一次弯路，照旧仍会超时。定位关键步，检查最后一次绕路还差几步。"),
    "equal": ("改了也一样 · 等待", "退一步或等一拍，都能抵达",
              "第 2 步后的位置不同，第 3 步又回到同一格。两种走法耗时相同。"),
}
PAIRS = ([("B1", "A"), ("M4", "C4"), ("R4", "M4"), ("R4", "B4")]
         + [(a+str(k), b+str(k) if b != "A" else b)
            for k in (1, 2, 4) for a, b in (("C", "B"), ("C", "A"), ("D", "C"))])


def locate(profile: str, root: Path = ROOT) -> Path | None:
    """Ignore unrelated, partial or historic designs. Never silently merge runs."""
    parent = root / "runs"
    if not parent.is_dir():
        return None
    spec = read(ROOT / "config/lock.json")
    expected = spec["profiles"][profile]
    folders = sorted((p for p in parent.iterdir() if p.name.isdigit() and p.is_dir()),
                     key=lambda p: int(p.name), reverse=True)
    for folder in folders:
        path = folder / "parameters.json"
        if not path.is_file() or read(path).get("config", {}).get("name") != profile:
            continue
        info = parameters(folder)
        if digest(info["config"]) != expected["parameters"] or info["map_hash"] != expected["maps"]:
            continue
        if any(spec["inputs"].get("lab/"+file) != value for file, value in info["code"].items()):
            continue
        if all(job_path(folder, job).is_file() for job in jobs(info)):
            return folder
    return None


def aggregate(cfg: dict, rows: list[dict]) -> dict:
    result = {}
    for axis in AXES:
        result[axis] = {}
        for level in ("all", *cfg["maps"]):
            selected = [r for r in rows if r["axis"] == axis and (level == "all" or r["map"] == level)]
            methods = {name: cells for (name,), cells in group(selected, "method").items()}
            stats = {name: dict(summary(cells), end_reached=sum(
                       r["rate"] >= cfg["threshold"] for r in cells))
                     for name, cells in methods.items()}
            effects = {f"{x}-{y}": paired(methods[x], methods[y]) for x, y in PAIRS
                       if x in methods and y in methods}
            result[axis][level] = dict(rows=stats, pairs=effects)
    return result


def cell(folder, layout, seed, name):
    return read(folder / "cells" / f"{layout}-{seed}-{name}.json")["result"]


def make_manual() -> dict:
    levels = boards()
    uniform = dict(label="未训练的均匀随机策略", data=Frozen("exact", {}).data(), epsilon=1)
    payload = dict(maps={k: b.data() for k, b in levels.items()}, policies={"uniform": uniform},
                   references={k: "uniform" for k in levels}, cases=[], tapeSeed=TAPE_SEED,
                   draws=diagnostic_draws(max(b.limit for b in levels.values())), study=None,
                   initial="wrong", note="手工样例，均匀策略，离线演示")
    for c in cases():
        name, title, intro = MANUAL[c["id"]]
        payload["cases"].append(dict(id=c["id"], name=name, title=title, intro=intro,
            layout="short", origin="手工样例", trace=c["trace"].export(),
            t=c["t"], alt=c["alt"], policy="uniform"))
    return payload


def add_policy(data, record, layout, axis, epsilon):
    key = f"{layout}-{record['seed']}-{record['method']}-{axis}"
    point = record["points"][record["views"][axis][-1]]
    caption = f"冻结 {record['method']}，种子 {record['seed']}，训练 {point['real']:,} 个真实步"
    data["policies"][key] = dict(label=caption, epsilon=epsilon, data=policy_at(record, axis).data())
    return key


def add_learned(data, cfg, record, level, axis, index, trace, failed):
    graph = Oracle(trace.last.board)
    mistake = critical(trace, graph)
    t = mistake or next((i+1 for i,s in enumerate(trace.states[:-1])
                         if trace.last.board.tile(s.pose.x, s.pose.y) == "J"), 1)
    if failed:
        require(mistake is not None, "failure without critical step")
        alternative = graph.plan(trace.states[t-1])[0]
        code, name = "learned-error", "学得策略 · 预算反例"
        title = f"冻结 {record['method']}，第 {t} 步失去成功机会"
    else:
        opts = legal(trace.states[t-1])
        alternative = next((a for a in opts if a != trace.actions[t-1] and
                            a in ("N", "S")), "WAIT")
        code, name = "learned-win", "学得策略 · 成功路径"
        title = f"{record['method']} 用 {len(trace.actions)} 步抵达终点"
    method = record["method"]
    units = "固定总转移" if axis == "total" else "固定真实步"
    intro = (f"{units}，种子 {record['seed']}，冻结评估第 {index+1} 局。"
             + ("这是按面积退步挑选的失败样本。" if failed else "改走另一间钥匙房，检查后续能否挽回。"))
    policy = add_policy(data, record, level, axis, cfg["eval_epsilon"])
    data["cases"].append(dict(id=code, name=name, origin="学得策略", layout=level,
        title=title, intro=intro, t=t, alt=alternative, policy=policy, trace=trace.export(record["seed"]),
        evidence=dict(method=method, axis=axis, episode=index+1, seed=record["seed"],
                      raw=f"cells/{level}-{record['seed']}-{method}.json")))
    return code


def add_examples(data, folder, cfg, rows):
    maps = {k: Board.from_dict(v) for k, v in data["maps"].items()}
    for level in cfg["maps"]:
        r = cell(folder, level, cfg["seeds"][0], "A")
        data["references"][level] = add_policy(data, r, level, "real", cfg["eval_epsilon"])
    for c in data["cases"]:
        c["policy"] = data["references"][c["layout"]]
    by = group([row for row in rows if row["axis"] == "total"], "method")
    ranked = extremes(by["C1",], by["B1",])
    c, b = ranked[0]
    failure = dict(map=c["map"], seed=c["seed"], count=len(ranked), delta=c["auc"]-b["auc"],
                   c_auc=c["auc"], b_auc=b["auc"], cwins=round(c["rate"]*cfg["episodes"]),
                   bwins=round(b["rate"]*cfg["episodes"]), example=None,
                   records=[f"cells/{r['map']}-{r['seed']}-{r['raw_method']}.json" for r in (c,b)])
    for rank, (left, right) in enumerate(ranked, 1):
        if left["rate"] == 1 or right["rate"] == 0:
            continue
        level, seed = left["map"], left["seed"]
        result = cell(folder, level, seed, left["raw_method"])
        traces = episodes(maps[level], result, cfg, "total")
        idx = next(i for i, trace in enumerate(traces) if trace.outcome != WON)
        failure["example"] = add_learned(data, cfg, result, level, "total", idx, traces[idx], True)
        failure["example_rank"] = rank
        break
    for seed in cfg["seeds"]:
        result = cell(folder, "long", seed, "R4")
        samples = episodes(maps["long"], result, cfg, "real")
        idx = next((i for i, trace in enumerate(samples) if trace.outcome == WON), None)
        if idx is not None:
            add_learned(data, cfg, result, "long", "real", idx, samples[idx], False)
            break
    return failure


def supplements(study: dict, root: Path):
    checks, source = [], {}
    for name in ("logged", "clockcheck"):
        folder = locate(name, root)
        if folder is None:
            continue
        info, rows = load_run(folder)
        by = group([r for r in rows if r["axis"] == "real"], "method")
        source[name] = dict(run=folder.name, signature=info["signature"],
                            real={k: summary(v) for (k,), v in by.items()})
        if name == "logged":
            effect = paired(by["M4",], by["C4",])
            shared = paired(by["C1",], by["B1",])
            source[name]["C1-B1"] = shared
            source[name]["M4-C4"] = effect
            online = study["views"]["real"]["all"]["pairs"]["M4-C4"]
            checks.append(f"同为固定真实步，改用 A 的共同输入后，C1 减 B1 的面积差为 {shared['mean']:+.3f}，"
                          f"95% 区间 [{shared['low']:+.3f}, {shared['high']:+.3f}]。"
                          + ("尚不能区分。" if shared['low'] <= 0 <= shared['high'] else ""))
            checks.append(f"固定真实步时，M4 减 C4 的面积差为 {online['mean']:+.3f}。"
                          f"改用 A 采集的同一批真实轨迹后，差值为 {effect['mean']:+.3f}，"
                          f"95% 区间 [{effect['low']:+.3f}, {effect['high']:+.3f}]。")
        else:
            exact = study["views"]["real"]["all"]["rows"]
            pooled = source[name]["real"]
            checks.append("固定真实步，合并不同剩余时间的表项后，"
                          f"A 的面积从 {exact['A']['auc']:.3f} 变为 {pooled['A']['auc']:.3f}，"
                          f"R4 从 {exact['R4']['auc']:.3f} 变为 {pooled['R4']['auc']:.3f}。"
                          "合并时钟是近似表示，不能据此替换主实验。")
    study.update(checks=checks, supplementary=source)


def assemble(folder: Path, root: Path = ROOT) -> dict:
    info, rows = load_run(folder)
    cfg = info["config"]
    payload = make_manual()
    require(info["maps"] == payload["maps"], "saved maps and display maps differ")
    failure = add_examples(payload, folder, cfg, rows)
    study = dict(run=folder.name, config=cfg, signature=info["signature"], views=aggregate(cfg, rows),
                 failure=failure, observations=rows)
    supplements(study, root)
    payload.update(study=study, note=f"独立评测 {folder.name}　{len(cfg['seeds'])} 个配对种子　环境 {info['environment']}")
    return payload


def check_references(payload: dict) -> dict:
    """Freeze both expected branches in Python, independent of the offline JS replay."""
    checks = {}
    for case in payload["cases"]:
        original = restore(case["trace"])
        alternatives = branch(original, case["t"], case["alt"], Oracle(original.last.board))
        checks[case["id"]] = [tr.export(case["trace"]["seed"]) for tr in alternatives]
    return checks


def page(payload: dict, *, panel="", write_link=False) -> str:
    # All script and style dependencies are inlined for ordinary file:// browsing.
    def asset(name):
        return (ROOT / "web" / name).read_text(encoding="utf-8")
    template = asset("template.html")
    scripts = "\n".join(asset(k) for k in ("art.js", "pairs.js", "study.js", "selfcheck.js", "review.js",
                                            "acceptance.js", "report-analysis.js", "report-retest.js",
                                            "report-originals.js", "report-import.js", "app.js"))
    packed = dict(payload, selfCheck=check_references(payload))
    safe = canonical(packed).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    # A second line in the metadata pushes the transport below the 320 × 800 viewport.
    link = ('<a id="writeLink" class="source" href="write.html" title="一次更新的四格对照" '
            'aria-label="四格对照，检查一次已付费的写入" '
            'style="padding-inline:4px;text-decoration:underline;text-underline-offset:3px">四格对照</a>'
            if write_link else "")
    return (template.replace("@@WRITE@@", link).replace("@@STYLE@@", asset("style.css"))
            .replace("@@ENGINE@@", asset("engine.js")).replace("@@APP@@", scripts)
            .replace("@@DIAGNOSTIC@@", panel).replace("@@DATA@@", safe))


def save_table(path: Path, rows):
    buffer = io.StringIO(newline="")
    columns = [k for k in rows[0] if k != "curve"]
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    atomic(path, buffer.getvalue())


def build(root: Path = ROOT, *, target: Path | None = None):
    from . import quota_view, replication_view, screen_view, write_view
    if target is None:
        target = root / "report"
    has_write = (root / "config" / write_view.DISPLAY).is_file()
    has_replication = (root / "config" / replication_view.SUMMARY).is_file()
    has_screen = (root / screen_view.SUMMARY).is_file()
    has_quota = (root / quota_view.SUMMARY).is_file()
    folder = locate("study", root)
    if folder is None:
        if has_write and not (target / "write.html").exists():
            write_view.build(root, target=target)
        if has_replication and not (target / replication_view.REPORT).exists():
            replication_view.build(root, target=target)
        if has_screen and not (target / screen_view.REPORT).exists():
            screen_view.build(root, target=target)
        if has_quota and not (target / quota_view.REPORT).exists():
            quota_view.build(root, target=target)
        index = target / "index.html"
        if index.exists():
            print("No complete locked study. Kept the existing index.html without rebuilding it.")
        else:
            atomic(index, page(make_manual()))
            print("No complete locked study. Generated index.html with three manual examples.")
        return
    payload = assemble(folder, root)
    study = payload["study"]
    from .figures import decision, save as save_figures
    save_figures(target, study)
    write(target / "summary.json", {k:v for k,v in study.items() if k != "observations"}, pretty=True)
    save_table(target / "metrics.csv", study["observations"])
    curves = [dict(axis=r["axis"], map=r["map"], seed=r["seed"], method=r["method"],
                   raw_method=r["raw_method"], budget=i*study["config"]["budget"]//study["config"]["intervals"],
                   wins=round(v*study["config"]["episodes"]), episodes=study["config"]["episodes"])
              for r in study["observations"] for i, v in enumerate(r["curve"])]
    save_table(target / "curves.csv", curves)
    write(target / "failure.json", study["failure"], pretty=True)
    for c in payload["cases"]:
        if c["origin"] == "学得策略":
            write(target / (c["id"]+".json"), c["trace"], pretty=True)
    focus = study["failure"]["example"] or "wrong"
    c = next(c for c in payload["cases"] if c["id"] == focus)
    single = dict(payload, cases=[c], study=None, initial=focus, note="独立回放　仅本机计算")
    tr = restore(c["trace"])
    policy = payload["policies"][c["policy"]]
    proof = compare(tr, c["t"], Oracle(tr.last.board), Frozen.from_data(policy["data"]),
                    policy["epsilon"], payload["draws"])
    exact = after_actions(tr.states[c["t"]-1], Frozen.from_data(policy["data"]), policy["epsilon"])
    if focus == "learned-error":
        from .preview import preview
        for zh, name in ((True,"decision.svg"), (False,"decision.en.svg")):
            atomic(target / name, decision(c, proof, exact, zh))
            atomic(target / name.replace("decision", "fork"), preview(c, zh))
    write(target / "intervention.json", dict(case=c, proof=proof, policy=policy, probabilities=exact,
          seed=TAPE_SEED, samples=len(payload["draws"])), pretty=True)
    atomic(target / "branch.html", page(single))
    if has_write:
        write_view.build(root, target=target)
    if has_replication:
        replication_view.build(root, target=target)
    link = replication_view.entry_link() if has_replication else ""
    if has_screen:
        screen_view.build(root, target=target)
        link += screen_view.entry_link()
    if has_quota:
        quota_view.build(root, target=target)
        link += quota_view.entry_link()
    atomic(target / "index.html", page(payload, panel=link, write_link=has_write))
    print(f"runs/{folder.name} -> {target.name}/index.html | {len(study['observations'])} curves | "
          f"{len(payload['cases'])} cases | checks={len(study['checks'])}")
