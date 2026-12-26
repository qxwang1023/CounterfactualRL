"""Cross-check every demo action against the offline JavaScript implementation."""
from __future__ import annotations

import os
for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
             "UV_THREADPOOL_SIZE"):
    os.environ[name] = "1"

import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.evidence import compare
from lab.learn import Frozen
from lab.oracle import Oracle
from lab.probability import continuation
from lab.replay import branch, restore
from lab.storage import canonical
from lab.world import ACTIONS, Board, State, legal, step


def payload(path):
    html = path.read_text(encoding="utf-8")
    return json.loads(html.split('<script type="application/json" id="payload">',1)[1].split("</script>",1)[0])


def margins(trace, graph):
    """Compact reference for each observed frame, without extending live traces."""
    result = []
    for state in trace.states:
        distance = graph.distance(state)
        result.append([distance, None if distance is None else state.left - distance, graph.feasible(state)])
    return result


def fixture(data, *, include_layouts=True):
    out = dict(maps=data["maps"], layouts=[], examples=[], draws=data["draws"])
    for saved in data["maps"].values() if include_layouts else ():
        board = Board.from_dict(saved)
        o = Oracle(board)
        states = []
        for pose in o.edges:
            for tick in range(1, board.limit+1):
                s = State(board, pose, tick)
                states.append([s.data(), o.distance(s), legal(s), o.feasible(s)])
        out["layouts"].append(dict(board=saved, expanded=o.expanded, states=states))
    for c in data["cases"]:
        tr = restore(c["trace"])
        graph = Oracle(tr.last.board)
        policy = data["policies"][c["policy"]]
        frozen = Frozen.from_data(policy["data"])
        probability = continuation(frozen,policy["epsilon"])
        steps = []
        for t in range(1, len(tr.actions)+1):
            scores = compare(tr, t, graph, frozen, policy["epsilon"], data["draws"])
            pairs = {a: [dict(actions=r.actions, margins=margins(r, graph))
                         for r in branch(tr, t, a, graph)] for a in ACTIONS}
            exact = {a: probability(step(tr.states[t-1],a).after) for a in ACTIONS}
            steps.append(dict(t=t, proof=scores, substitutions=pairs, exact=exact))
        out["examples"].append(dict(trace=c["trace"], policy=policy, steps=steps))
    return out


if __name__ == "__main__":
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js unavailable; JavaScript mirror not checked")
    page = ROOT / "report/index.html"
    data = payload(page)
    check = fixture(data)
    seen = set()
    def unique(item, policies):
        signature = canonical([item["trace"], policies[item["policy"]]])
        if signature in seen:
            return False
        seen.add(signature)
        return True
    for item in data["cases"]:
        unique(item, data["policies"])
    for name in ("branch", "manual", "drift"):
        path = ROOT / "report" / f"{name}.html"
        if not path.exists():
            continue
        companion = payload(path)
        if data["maps"] != companion["maps"] or data["draws"] != companion["draws"]:
            raise ValueError(f"outdated maps or random tape in {name}")
        companion["cases"] = [case for case in companion["cases"]
                              if unique(case, companion["policies"])]
        check["examples"].extend(fixture(companion, include_layouts=False)["examples"])
    subprocess.run([node, "--single-threaded", "tests/check_engine.js"], cwd=ROOT, check=True,
                   input=canonical(check).encode("utf-8"), timeout=100)
