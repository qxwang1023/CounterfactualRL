"""One serial unit is one map and seed. A future-replication unit also specifies a trial block."""
from __future__ import annotations

from .learn import CAPACITY, Learning, Trainer
from .storage import digest
from .world import boards
from .write_fork import Arm, C1, check
from .write_replay import CELLS, EPS, TOL, run_event


def validate_plan(p, study):
    check(p["schema"] == "paid-write/1" and p["method"] == "C1", "wrong study")
    check(p["learning"] == study["learning"] and p["learning"]["clock"] == "exact",
          "different training parameters")
    check(p["maps"] == study["maps"] and p["budget"] == study["budget"] == 2*p["anchor_steps"],
          "different map or budget")
    check(study["eval_epsilon"] == p["epsilon"] == EPS and p["tolerance"] == TOL,
          "frozen evaluation changed")
    check(p["capacity"] == CAPACITY, "ring size changed")
    check(p["secondary"]["replicate_horizon"] == p["primary"], "secondary horizon")
    check(p["horizons"][0] == 0 and p["primary"] in p["horizons"], "time grid")
    pos = p["interventions"] + [p["anchor_steps"]+1]
    check(all(a+p["horizons"][-1] < b for a, b in zip(pos, pos[1:])),
          "insufficient space between interventions")
    seeds = p["development"] + p["timing"] + p["candidates"]
    check(len(set(seeds)) == len(seeds) and
          all(type(x) is int and 0 <= x < 2**32 for x in seeds), "training seed overlap")


def advance(trainer, n, guard):
    check(trainer.real <= n, "prefix already passed")
    guard()
    while trainer.real < n:
        trainer.tick()
        if trainer.real % 64 == 0:
            guard()


def prefix(trainer, n, guard):
    """Never advance the unmodified trainer with a branch's observed actions."""
    advance(trainer, n-1, guard)
    pending = Arm.copy_of(trainer)
    pending.start()
    return pending


def work_counts(real, events, h, horizons, backwards, repeats=1):
    """Actual algorithmic work beyond the factual trajectory. No log-viewer computation."""
    forks = events * repeats
    return dict(anchor_real=real, anchor_sim=real, anchor_updates=2*real,
                snapshot_real=events, snapshot_updates=events, branch_real=2*h*forks,
                branch_sim=2*(1+h)*forks, branch_updates=2*(1+2*h)*forks,
                branch_discarded=forks, branch_replay_writes=forks,
                self_replay_updates=4*h*forks, cross_replay_updates=4*h*forks,
                forward=4*len(horizons)*forks, backward=4*len(horizons)*forks if backwards else 0)


def repeated(pending, name, seed, horizons, trials, guard):
    rows = []
    baseline = None
    for trial in trials:
        check(trial > 0, "trial 0 reserved for the factual path")
        out = run_event(pending, name, seed, horizons, guard, trial=trial)
        first, last = out["points"]
        origin = digest([out["source"], first])
        if baseline is None:
            baseline = origin
        check(origin == baseline, "replication changed the initial write")
        rows.append(dict(i=trial, y=[last[k] for k in CELLS], action=out["first"]["action"]))
    return dict(t=pending.real, origin=baseline, trials=rows)


def run_map(job, p, guard):
    """No training seed or selected outcome affects which events are included."""
    name, seed, role = job["map"], job["seed"], job["role"]
    check(role in ("main", "reverse", "future") and name in p["maps"], "unknown collection")
    horizons = p["horizons"] if role == "main" else [0, p["primary"]]
    train = Trainer(boards()[name], seed, Learning(**p["learning"]), C1)
    backwards = role == "main"
    repeats = job["count"] if role == "future" else 1
    check(repeats > 0, "empty replication")
    events = []
    for t in p["interventions"]:
        pending = prefix(train, t, guard)
        if role == "future":
            trials = range(job["first"], job["first"] + repeats)
            event = repeated(pending, name, seed, horizons, trials, guard)
        else:
            event = run_event(pending, name, seed, horizons, guard, anchor=train,
                              reverse=role == "reverse", backwards=backwards)
        events.append(event)
    if role == "main":
        advance(train, p["anchor_steps"], guard)
    guard()
    check(train.real == train.sim == train.q.updates//2, "unbalanced anchor")
    work = work_counts(train.real, len(events), horizons[-1], horizons, backwards, repeats)
    return dict(events=events, work=work, anchor=dict(counts=train.counts(),
                q=digest(train.q.values()), policy=digest(train.q.freeze().data())))


def job_for(role, seed, name, *, first=None, count=None):
    job = dict(role=role, seed=seed, map=name)
    if role == "future":
        check(first and count and first > 0 and count > 0, "missing replication block")
        job.update(first=first, count=count)
    else:
        check(first is count is None and role in ("main", "reverse"), "unexpected trials")
    return job


def jobs_for(p, selected, role):
    seeds = selected["seeds"]
    if role == "future":
        seeds = seeds[::p["secondary"]["replicate_stride"]]
    for seed in seeds:
        for name in p["maps"]:
            if role == "future":
                n, size = selected["repeats"], selected["block"]
                for first in range(1, n+1, size):
                    yield job_for(role, seed, name, first=first, count=min(size, n-first+1))
            else:
                yield job_for(role, seed, name)


def job_name(job):
    label = "{role}-{seed}-{map}".format(**job)
    if job["role"] == "future":
        label += "-{first:03d}-{count:03d}".format(**job)
    return label
