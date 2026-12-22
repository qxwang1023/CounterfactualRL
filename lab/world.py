"""Pure, fully observed grid dynamics. No planner, policy or random generator."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "keys/1"
MOVES = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
ACTIONS = (*MOVES, "PICK", "OPEN", "WAIT")
LIVE, WON, JAM, OUT = "live", "won", "jammed", "timeout"
STEP_COST = 0.01


@dataclass(frozen=True, slots=True)
class Board:
    grid: tuple[str, ...]
    target: str
    limit: int

    def __post_init__(self):
        if (type(self.grid) is not tuple or not 1 <= len(self.grid) <= 32
                or any(type(r) is not str for r in self.grid)
                or len({len(r) for r in self.grid}) != 1
                or not 1 <= len(self.grid[0]) <= 32):
            raise ValueError("expected a rectangular grid up to 32 by 32")
        cells = "".join(self.grid)
        if (set(cells) - set("#.SJABDTG") or cells.count("S") != 1
                or cells.count("G") != 1 or any(cells.count(c) > 1 for c in "JABD")):
            raise ValueError("unknown or duplicate tile, missing start or goal")
        if self.target not in ("A", "B") or type(self.limit) is not int or not 1 <= self.limit <= 500:
            raise ValueError("invalid target key or horizon")

    @classmethod
    def from_dict(cls, obj: dict) -> Board:
        if set(obj) != {"grid", "target", "limit"} or type(obj["grid"]) is not list:
            raise ValueError("invalid map")
        return cls(tuple(obj["grid"]), obj["target"], obj["limit"])

    def data(self) -> dict:
        return dict(grid=list(self.grid), target=self.target, limit=self.limit)

    def tile(self, x: int, y: int) -> str:
        if 0 <= y < len(self.grid) and 0 <= x < len(self.grid[0]):
            return self.grid[y][x]
        return "#"


def boards() -> dict[str, Board]:
    data = json.loads((ROOT / "config" / "maps.json").read_text(encoding="utf-8"))
    return {name: Board.from_dict(obj) for name, obj in data.items()}


@dataclass(frozen=True, slots=True)
class Pose:
    x: int
    y: int
    key: str = ""
    door: bool = False
    latch: str = ""


@dataclass(frozen=True, slots=True)
class State:
    board: Board
    pose: Pose
    left: int
    status: str = LIVE

    @property
    def ended(self) -> bool:
        return self.status != LIVE

    def data(self) -> dict:
        # The enclosing trace stores the board once. No environmental RNG exists.
        return dict(**asdict(self.pose), left=self.left, status=self.status)


def initial(board: Board) -> State:
    for y, row in enumerate(board.grid):
        if "S" in row:
            return State(board, Pose(row.index("S"), y), board.limit)
    raise ValueError("no start")


@lru_cache(maxsize=8192)
def _effect(board: Board, p: Pose, action: str) -> tuple[Pose, str, str]:
    """Physical change, status and event before applying the deadline."""
    if action in MOVES:
        dx, dy = MOVES[action]
        x, y = p.x + dx, p.y + dy
        tile = board.tile(x, y)
        if (tile == "#" or (tile == "D" and not p.door) or (tile == "T" and not p.key)
                or (p.latch and tile in "JAB")
                or (p.latch and not p.key)):
            return p, LIVE, "invalid"
        latch = tile if tile in "AB" else p.latch
        nxt = Pose(x, y, p.key, p.door, latch)
        if tile == "G":
            return nxt, WON, "goal"
        return nxt, LIVE, "commit" if latch != p.latch else "move"
    if action == "PICK":
        if not p.key and board.tile(p.x, p.y) in "AB":
            return Pose(p.x, p.y, p.latch, p.door, p.latch), LIVE, "pick"
        return p, LIVE, "invalid"
    if action == "OPEN":
        nearby = any(board.tile(p.x + dx, p.y + dy) == "D" for dx, dy in MOVES.values())
        if not nearby or not p.key or p.door:
            return p, LIVE, "invalid"
        if p.key != board.target:
            return p, JAM, "jam"
        return Pose(p.x, p.y, p.key, True, p.latch), LIVE, "unlock"
    if action == "WAIT":
        return p, LIVE, "wait"
    raise ValueError(f"unknown action {action!r}")


@lru_cache(maxsize=2048)
def _options(board: Board, pose: Pose) -> tuple[str, ...]:
    return tuple(a for a in ACTIONS if _effect(board, pose, a)[2] != "invalid")


def legal(s: State) -> tuple[str, ...]:
    """WAIT and trying the wrong key are legal. Blocked moves are excluded."""
    return () if s.ended else _options(s.board, s.pose)


@dataclass(frozen=True, slots=True)
class Transition:
    after: State
    reward: float
    event: str


def step(s: State, action: str) -> Transition:
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}")
    if s.ended:
        return Transition(s, 0.0, "absorbed")
    pose, status, event = _effect(s.board, s.pose, action)
    left = s.left - 1
    if left == 0 and status == LIVE:
        status = OUT
    bonus = 1.0 if status == WON else -1.0 if status == JAM else 0.0
    return Transition(State(s.board, pose, left, status), bonus - STEP_COST, event)
