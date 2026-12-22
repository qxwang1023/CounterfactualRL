"""Budget schedules. A model step counts once even if it matches an old observation."""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True, slots=True)
class Method:
    family: str
    k: int = 0
    total_replay: bool = False

    @classmethod
    def parse(cls, name: str) -> Method:
        if name == "A":
            return cls("A")
        if not re.fullmatch(r"B[124]T?|[CD][124]|[MR]4", name):
            raise ValueError(f"unknown method {name!r}")
        return cls(name[0], int(name[1]), name.endswith("T"))

    @property
    def label(self):
        return self.family + (str(self.k) if self.k else "")

    @property
    def model(self):
        return self.family not in ("A", "B")

    def extra(self, real: int) -> int:
        """Cumulative extra updates. Replay matches simulation under either design."""
        if self.total_replay:
            return real * self.k // (1 + self.k)
        return real * self.k

    def schedule(self, budget: int, intervals: int) -> tuple[list[int], dict[str, list[int]]]:
        if budget % intervals or (self.k and (budget // intervals) % (self.k+1)):
            raise ValueError("checkpoint spacing must be divisible by 1 + k")
        axis = list(range(0, budget+1, budget // intervals))
        targets = {}
        if not self.total_replay:
            targets["real"] = axis
        if self.family != "B" or self.total_replay:
            factor = 1 + self.k if self.model else 1
            targets["total"] = [n // factor for n in axis]
        ticks = sorted(set().union(*targets.values()))
        loc = {n: i for i, n in enumerate(ticks)}
        return ticks, {view: [loc[t] for t in times] for view, times in targets.items()}
