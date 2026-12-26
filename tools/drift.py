"""Reconstruct an exploratory adjacent-checkpoint diagnostic from one saved run."""
from __future__ import annotations

import os
for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

from math import isclose
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.analysis import parameters, require
from lab.design import Method
from lab.figures import drift
from lab.learn import Frozen, Learning, QTable, Trainer, greedy, key, observe
from lab.measure import evaluate, rollout, uniforms
from lab.oracle import Oracle
from lab.probability import continuation, terminal_mass
from lab.publication import locate, make_manual, page
from lab.replay import critical, play
from lab.runner import job_path, jobs, manifest, remaining, verify_record
from lab.storage import atomic, digest, read, write
from lab.world import WON, Board, initial

LAYOUT, SEED, METHOD = "long", 106, "B2T"


class UpdateLog(QTable):
    """Observe the last interval without changing the Q update or drawing random numbers."""

    def __init__(self, params):
        super().__init__(params)
        self.entries = []
        self.tick = 0
        self.first = True

    def begin_tick(self, real):
        self.tick = real
        self.first = True

    def update(self, sample):
        if not self.tick:
            return super().update(sample)
        view = observe(sample.state)
        k = key(view, self.params.clock)
        before = self.rows.get(k, dict.fromkeys(view.actions, 0.0)).copy()
        td = super().update(sample)
        after = self.rows[k].copy()
        record = dict(real=self.tick, update=self.updates, source="real" if self.first else "replay",
                      action=sample.action, error=td, before=before, after=after,
                      old=list(greedy(before, view.actions)), new=list(greedy(after, view.actions)))
        self.entries.append((k, record))
        self.first = False
        return td


def switches(entries, earlier, later, selected_key, s0, epsilon, stop):
    """Evaluate the policy after each update. Reuse the value if no preference changed."""
    current = dict(earlier.preferences)
    frozen = Frozen(earlier.clock, current)
    local = []
    curve = [terminal_mass(s0, frozen, epsilon)[WON]]
    for k, record in entries:
        if len(curve) % 64 == 0 and ((ROOT / "STOP_REQUESTED").exists() or perf_counter() >= stop):
            raise SystemExit("diagnostic stopped without writing output")
        changed = record["old"] != record["new"]
        current[k] = tuple(record["new"])
        probability = terminal_mass(s0, frozen, epsilon)[WON] if changed else curve[-1]
        if k == selected_key:
            local.append(record)
            if changed:
                record["p_before"], record["p_after"] = curve[-1], probability
        curve.append(probability)
    require(frozen.data() == later.data(), "logged updates did not recover the final policy")
    return local, curve


def first_difference(earlier, later):
    """Return the first differing decision on a matched evaluation tape."""
    for i, (a, b) in enumerate(zip(earlier.actions, later.actions)):
        if a != b:
            require(earlier.states[:i+1] == later.states[:i+1], "prefix mismatch")
            return i+1
    raise ValueError("different outcomes must diverge before either trajectory ends")


def restore_preference(earlier, later, s):
    """Copy the earlier argmax set at exactly one state without modifying either table."""
    require(earlier.clock == later.clock == "exact", "the intervention requires exact time")
    view = observe(s)
    k = key(view, earlier.clock)
    preferences = dict(later.preferences)
    preferences[k] = earlier.preferences.get(k, view.actions)
    return Frozen(later.clock, preferences)


def inspect():
    stop = perf_counter() + min(165, remaining(ROOT, 3))
    folder = locate("study")
    if folder is None:
        raise SystemExit("need the complete study")
    info = parameters(folder)
    cfg = info["config"]
    require(manifest(cfg) == info, "need the original code, maps and Python minor version")
    job = next(j for j in jobs(info) if (j["map"], j["seed"], j["method"]) == (LAYOUT, SEED, METHOD))
    record = read(job_path(folder, job))
    verify_record(record, job)
    result = record["result"]
    board = Board.from_dict(info["maps"][LAYOUT])
    graph = Oracle(board)
    s0 = initial(board)
    epsilon = cfg["eval_epsilon"]
    tapes = uniforms(SEED, cfg["episodes"], board.limit)
    trainer = Trainer(board, SEED, Learning(**cfg["learning"]), Method.parse(METHOD))
    trainer.q = UpdateLog(trainer.params)
    points, policies, paths, values = [], [], [], []
    for idx in result["views"]["total"][-2:]:
        saved = result["points"][idx]
        while trainer.real < saved["real"]:
            if trainer.real % 128 == 0 and ((ROOT / "STOP_REQUESTED").exists() or perf_counter() >= stop):
                raise SystemExit("diagnostic stopped without writing output")
            if points:
                trainer.q.begin_tick(trainer.real + 1)
            trainer.tick()
        policy = trainer.q.freeze()
        sampled = evaluate(board, policy, epsilon, tapes, graph)
        require({**trainer.counts(), **sampled} == saved, "checkpoint mismatch")
        mass = terminal_mass(s0, policy, epsilon)
        require(isclose(mass[WON], continuation(policy, epsilon)(s0), abs_tol=1e-14, rel_tol=1e-12),
                "forward and backward probabilities differ")
        points.append(dict(real=saved["real"], replayed=saved["replayed"], sampled=sampled,
                           probability=mass, q_hash=digest(trainer.q.values())))
        policies.append(policy)
        paths.append([play(s0, rollout(s0, policy, epsilon, tape)) for tape in tapes])
        values.append({k: row.copy() for k, row in trainer.q.rows.items()})
    require(points[-1]["q_hash"] == result["q_hash"] and policies[-1].data() == result["policy"],
            "reconstruction disagrees with endpoint")
    changed = [i for i, (a, b) in enumerate(zip(*paths, strict=True))
               if a.outcome == WON and b.outcome != WON]
    require(changed, "no paired win to loss change")
    episode = changed[0]
    traces = [group[episode] for group in paths]
    t = first_difference(*traces)
    s = traces[0].states[t-1]
    k = key(observe(s), "exact")
    for j, trace in enumerate(traces):
        points[j].update(critical=critical(trace, graph), outcome=trace.outcome, action=trace.actions[t-1],
                         preferred=list(policies[j].preferences.get(k, observe(s).actions)),
                         q_row=values[j].get(k), trace=trace.export(SEED))
    edited = restore_preference(*policies, s)
    changes, curve = switches(trainer.q.entries, *policies, k, s0, epsilon, stop)
    expected = sum(points[1][n]-points[0][n] for n in ("real", "replayed"))
    require(len(trainer.q.entries) == expected, "missing Q update")
    require(curve[0] == points[0]["probability"][WON] and curve[-1] == points[1]["probability"][WON],
            "probability curve failed endpoint check")
    mass = terminal_mass(s0, edited, epsilon)
    require(isclose(mass[WON], continuation(edited, epsilon)(s0), abs_tol=1e-14, rel_tol=1e-12),
            "edited probability mismatch")
    evidence = dict(run=folder.name, signature=info["signature"], job=job, epsilon=epsilon,
                    win_to_loss=len(changed), episode=episode+1, first_divergence=t,
                    before=s.data(), checkpoints=points, restored_preference=mass,
                    updates_scanned=expected, row_updates=changes, probability_by_update=curve,
                    change_from_later=mass[WON]-points[1]["probability"][WON])
    return evidence, policies


def standalone(evidence, policies):
    data = make_manual()
    data.update(cases=[], initial="later", note="独立回放　相邻检查点复核")
    t = evidence["first_divergence"]
    rows = evidence["checkpoints"]
    for i, code in enumerate(("earlier", "later")):
        row = rows[i]
        label = f"B2，长图种子 {SEED}，训练 {row['real']:,} 个真实步"
        data["policies"][code] = dict(label=label, epsilon=evidence["epsilon"], data=policies[i].data())
        data["cases"].append(dict(id=code, layout=LAYOUT, name=f"B2 · {row['real']:,} 步",
            title=f"同一组随机数，第 {t} 步首次分歧", origin="学得策略", policy=code,
            intro=f"事后复核。第 {evidence['episode']} 局。该检查点成功 {row['sampled']['wins']}/"
                  f"{row['sampled']['episodes']}，从起点递推的胜率为 {row['probability'][WON]:.4%}。"
                  "替代动作取自另一个检查点。切换案例可查看对应原轨迹。",
            t=t, alt=rows[1-i]["action"], trace=row["trace"]))
    data["references"][LAYOUT] = "later"
    flips = [r for r in evidence["row_updates"] if "p_before" in r]
    names = {"N":"向上", "S":"向下", "W":"向左", "E":"向右", "WAIT":"等待"}
    def display(actions):
        return "、".join(names[a] for a in actions)
    def event(r):
        source = "真实" if r["source"] == "real" else "回放"
        return (f'<tr><td>{r["update"]:,}</td><td>{r["real"]:,}</td><td>{source}</td>'
                f'<td>{display(r["old"])} → {display(r["new"])}</td>'
                f'<td>{r["p_before"]:.4%}</td><td>{r["p_after"]:.4%}</td></tr>')
    panel = f"""
    <div class="lower-heading"><div><h2>训练期间，路口首选怎样变化</h2>
    <p>长图 B2，种子 {SEED}。这里固定第 {t} 步动作前的状态。上方换动作不会改动这份训练记录。</p></div></div>
    <div class="tablebox drift">{drift(evidence, True)}</div>
    <p class="footnote">每次更新后都从起点计入所有后续动作概率。若将末端策略在这个状态的首选还原，
    其余表项不变，整局胜率为 {evidence["restored_preference"][WON]:.2%}。上方的单步替换从分叉前快照出发，
    两种干预的起点和随机性不同。</p>
    <details><summary>逐次查看 {len(flips)} 次首选变化</summary>
    <div class="tablebox"><table><caption class="sr">每次路口首选变化前后的整局胜率</caption>
    <thead><tr><th>Q 更新序号</th><th>真实步</th><th>来源</th><th>首选变化</th><th>变化前</th><th>变化后</th>
    </tr></thead><tbody>{''.join(event(r) for r in flips)}</tbody></table></div></details>"""
    return page(data, panel=panel)


def main(target=ROOT / "report"):
    evidence, policies = inspect()
    html = standalone(evidence, policies)
    write(target / "drift.json", evidence, pretty=True)
    for zh, suffix in ((True, ""), (False, ".en")):
        atomic(target / f"drift{suffix}.svg", drift(evidence, zh))
    atomic(target / "drift.html", html)
    return evidence


if __name__ == "__main__":
    evidence = main()
    for row in evidence["checkpoints"]:
        print(row["real"], row["sampled"]["wins"], row["probability"], row["action"],
              "critical", row["critical"], row["q_row"])
    print("first divergence", evidence["first_divergence"], evidence["before"])
    print("restored one preferred set", evidence["restored_preference"])
    print("row updates", len(evidence["row_updates"]), "of", evidence["updates_scanned"])
    for r in evidence["row_updates"]:
        if "p_after" in r:
            print(r["real"], r["update"], r["source"], r["action"], r["old"], r["new"],
                  r["p_before"], r["p_after"])
