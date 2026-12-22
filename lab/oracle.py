"""Diagnostic reachability on the finite graph of inventory, latch and door states."""
from __future__ import annotations

from collections import defaultdict, deque
from .world import Board, JAM, LIVE, WON, Pose, State, initial, legal, step


class Oracle:
    """Reverse BFS once per map. The remaining budget is tested separately."""

    def __init__(self, board: Board):
        self.board = board
        start = initial(board).pose
        self.edges = {}
        parents = defaultdict(list)
        goals = set()
        todo = deque([start])
        seen = {start}
        while todo:
            pose = todo.popleft()
            # Two ticks avoid artificial timeouts on a single physical edge.
            s = State(board, pose, 2)
            outgoing = []
            for action in legal(s):
                after = step(s, action).after
                if after.status == JAM:
                    continue
                nxt = after.pose
                parents[nxt].append(pose)
                outgoing.append((action, nxt))
                if after.status == WON:
                    goals.add(nxt)
                elif nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
            self.edges[pose] = tuple(outgoing)
        self.dist: dict[Pose, int] = {g: 0 for g in goals}
        todo = deque(goals)
        while todo:
            nxt = todo.popleft()
            for parent in parents[nxt]:
                if parent not in self.dist:
                    self.dist[parent] = self.dist[nxt] + 1
                    todo.append(parent)
        self.expanded = len(self.edges) + len(self.dist)

    def distance(self, s: State) -> int | None:
        """Minimum physical cost ignoring the clock, None for a structural dead end."""
        if s.board != self.board:
            raise ValueError("oracle map mismatch")
        if s.status == JAM:
            return None
        if s.status == WON:
            return 0
        return self.dist.get(s.pose)

    def feasible(self, s: State) -> bool:
        dist = self.distance(s)
        return s.status == WON or (s.status == LIVE and dist is not None and dist <= s.left)

    def plan(self, s: State) -> tuple[str, ...] | None:
        if not self.feasible(s):
            return None
        pose, result = s.pose, []
        while self.dist[pose]:
            action, pose = next((a, q) for a, q in self.edges[pose]
                                if self.dist.get(q) == self.dist[pose] - 1)
            result.append(action)
        return tuple(result)
