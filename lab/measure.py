"""Evaluation is a read-only consumer of frozen preferences and fresh episodes."""
from __future__ import annotations

from time import perf_counter

from .design import Method
from .learn import Frozen, Learning, Trainer, observe, stream
from .oracle import Oracle
from .storage import digest
from .world import ACTIONS, JAM, WON, Board, State, initial, step


def uniforms(seed: int, count: int, horizon: int, name="evaluation"):
    rng = stream(seed, name)
    return tuple(tuple((rng.random(), rng.random()) for _ in range(horizon)) for _ in range(count))


def rollout(s: State, policy: Frozen, epsilon: float, draws) -> tuple[str, ...]:
    actions = []
    for u, tie in draws:
        if s.ended:
            break
        a = policy.act(observe(s), epsilon, u, tie)
        actions.append(a)
        s = step(s, a).after
    return tuple(actions)


def evaluate(board: Board, policy: Frozen, epsilon: float, draws, oracle: Oracle | None) -> dict:
    """A critical error is one crossing from feasible to infeasible.

    A feasible live pre-state has a legal first action on a successful path.
    If the actual action loses feasibility that first action must differ.
    """
    wins = jams = steps = risk = mistakes = wrong_key = 0
    for noise in draws:
        s = initial(board)
        feasible = oracle is not None and oracle.feasible(s)
        for u, tie in noise:
            a = policy.act(observe(s), epsilon, u, tie)
            nxt = step(s, a).after
            steps += 1
            if feasible:
                risk += 1
                feasible = oracle.feasible(nxt)
                if not feasible:
                    mistakes += 1
                    wrong_key += bool(nxt.pose.latch and nxt.pose.latch != board.target)
            s = nxt
            if s.ended:
                break
        if not s.ended:
            raise ValueError("evaluation random tape too short")
        wins += s.status == WON
        jams += s.status == JAM
    answer = dict(episodes=len(draws), wins=wins, jams=jams,
                  timeouts=len(draws)-wins-jams, evaluation_steps=steps)
    if oracle is not None:
        answer.update(at_risk=risk, critical=mistakes, wrong_key=wrong_key)
    return answer


def run_cell(board: Board, seed: int, config: dict, method: str, *,
             diagnostics=True, guard=lambda: None, behavior: str | None = None) -> dict:
    spec = Method.parse(method)
    if spec.family not in ("A", "B", "C", "D", "M", "R"):
        raise ValueError("method not implemented")
    ticks, views = spec.schedule(config["budget"], config["intervals"])
    shared = config.get("shared", False)
    if shared and method != "A":
        if (not isinstance(behavior, str) or len(behavior) != ticks[-1]
                or any(c not in "0123456" for c in behavior)):
            raise ValueError("missing or corrupt shared behavior log")
    elif behavior is not None:
        raise ValueError("unexpected shared behavior log")
    logged = []
    t0 = perf_counter()
    oracle = Oracle(board) if diagnostics else None
    oracle_time = perf_counter() - t0
    draws = uniforms(seed, config["episodes"], board.limit)
    trainer = Trainer(board, seed, Learning(**config["learning"]), spec)
    points = []
    endpoints = {}
    training, evaluation = [], []
    train_time = 0.0
    for target in ticks:
        guard()
        stamp = perf_counter()
        while trainer.real < target:
            if behavior is None:
                action = trainer.tick()
                if shared:
                    logged.append(str(ACTIONS.index(action)))
            else:
                trainer.tick(ACTIONS[int(behavior[trainer.real])])
            if trainer.real % 128 == 0:
                guard()
        train_time += perf_counter() - stamp
        training.append(train_time)
        stamp = perf_counter()
        frozen = trainer.q.freeze()
        score = evaluate(board, frozen, config["eval_epsilon"], draws, oracle)
        if any(indices[-1] == len(points) for indices in views.values()):
            endpoints[str(target)] = frozen.data()
        points.append({**trainer.counts(), **score})
        evaluation.append(perf_counter() - stamp)
    meta = {}
    if shared:
        if method == "A":
            behavior = "".join(logged)
            meta["behavior"] = behavior
        meta["behavior_hash"] = digest(behavior)
    return dict(**meta, method=method, seed=seed, points=points, views=views, q_hash=digest(trainer.q.values()),
                policy=endpoints.pop(str(ticks[-1])), other_endpoints=endpoints,
                nodes=oracle.expanded if oracle else 0,
                seconds=dict(training=training, evaluation=evaluation, search=oracle_time))


def run_baseline(board: Board, seed: int, config: dict, diagnostics=True) -> dict:
    return run_cell(board, seed, config, "A", diagnostics=diagnostics)
