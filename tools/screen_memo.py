"""Optional, process-local reuse of identical floating forecasts for study 040.

The default cold reader and all registered sources are left intact. Only
the deterministic forward/backward floating check in the supplemental
trainer uses this context. Integer mass, online paths, replay, action
selection and the table updates never use this cache.
"""
from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
from functools import lru_cache

from lab import probability, write_replay
from tools.write_reference import require

FORECAST = write_replay.forecast
TRANSITION = probability.step
LIMIT = 64


def identity(start, frozen, backwards, epsilon):
    """Store the complete policy, including the order of all tied actions."""
    return start, frozen.clock, tuple(frozen.preferences.items()), backwards, epsilon.hex()


class Forecasts:
    def __init__(self):
        self.tables = OrderedDict()
        self.edges = lru_cache(maxsize=8192)(TRANSITION)
        self.calls = self.hits = 0

    def evaluate(self, table, start, *, backwards):
        policy = table.freeze()
        key = identity(start, policy, backwards, write_replay.EPS)
        self.calls += 1
        if key in self.tables:
            self.hits += 1
            self.tables.move_to_end(key)
            return self.tables[key]
        result = FORECAST(table, start, backwards=backwards)
        self.tables[key] = result
        if len(self.tables) > LIMIT:
            self.tables.popitem(last=False)
        return result

    def reset(self):
        stats = self.edges.cache_info()
        record = dict(calls=self.calls, reused=self.hits, step_calls=stats.hits+stats.misses,
                      step_reused=stats.hits)
        self.tables.clear()
        self.edges.cache_clear()
        self.calls = self.hits = 0
        return record


@contextmanager
def reuse():
    """Install only in a single-purpose, serial process. Restore both bindings on exit."""
    require(write_replay.forecast is FORECAST and probability.step is TRANSITION,
            "forecast reuse already active")
    cache = Forecasts()
    try:
        write_replay.forecast = cache.evaluate
        probability.step = cache.edges
        yield cache
    finally:
        write_replay.forecast = FORECAST
        probability.step = TRANSITION
        cache.reset()
