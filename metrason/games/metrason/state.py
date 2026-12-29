"""Immutable state, action, hat, and geometry definitions for Metrason."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum
from functools import lru_cache


class Player(IntEnum):
    """Two players of Metrason."""

    ORANGE = 0
    PINK = 1

    @property
    def opponent(self) -> Player:
        return Player.PINK if self is Player.ORANGE else Player.ORANGE

    @property
    def label(self) -> str:
        return "Orange" if self is Player.ORANGE else "Pink"


class ActionType(str, Enum):
    """Action kinds in Metrason."""

    PLACE_BRICK = "place_brick"
    PICKUP_HAT = "pickup_hat"
    PLACE_WITH_HAT = "place_with_hat"
    PASS = "pass"


@dataclass(frozen=True, order=True)
class Action:
    """Immutable, hashable, orderable game action."""

    kind: ActionType
    row: int | None = None
    col: int | None = None

    @classmethod
    def place(cls, row: int, col: int) -> Action:
        return cls(kind=ActionType.PLACE_BRICK, row=row, col=col)

    @classmethod
    def pickup(cls, row: int, col: int) -> Action:
        return cls(kind=ActionType.PICKUP_HAT, row=row, col=col)

    @classmethod
    def place_with_hat(cls, row: int, col: int) -> Action:
        return cls(kind=ActionType.PLACE_WITH_HAT, row=row, col=col)

    @classmethod
    def pass_turn(cls) -> Action:
        return cls(kind=ActionType.PASS, row=None, col=None)

    def __str__(self) -> str:
        if self.kind is ActionType.PLACE_BRICK:
            return f"B({self.row},{self.col})"
        if self.kind is ActionType.PICKUP_HAT:
            return f"P({self.row},{self.col})"
        if self.kind is ActionType.PLACE_WITH_HAT:
            return f"H({self.row},{self.col})"
        return "PASS"


@dataclass(frozen=True)
class Hat:
    """Immutable representation of one of the Metrason hats."""

    hat_id: int
    status: str  # "free_inside", "free_margin", "wall", "reserve"
    owner: int | None = None
    row: int | None = None
    col: int | None = None
    side: str | None = None  # "left" or "right" when status == "free_margin"

    @property
    def is_free(self) -> bool:
        return self.status in ("free_inside", "free_margin")

    @property
    def is_on_wall(self) -> bool:
        return self.status == "wall"

    @property
    def is_in_reserve(self) -> bool:
        return self.status == "reserve"


@lru_cache(maxsize=64)
def row_offsets(base_width: int) -> tuple[int, ...]:
    """Cached tuple of length ``base_width + 1`` with row-start indices."""
    offsets = [0]
    acc = 0
    for r in range(base_width):
        acc += base_width - r
        offsets.append(acc)
    return tuple(offsets)


def row_offset(base_width: int, row: int) -> int:
    """Starting flat index for ``row`` in a pyramid of width ``base_width``."""
    return row_offsets(base_width)[row]


def row_width(base_width: int, row: int) -> int:
    """Number of brick slots in ``row``."""
    return base_width - row


def total_cells(base_width: int) -> int:
    """Total number of brick slots in a pyramid of width ``base_width``."""
    return base_width * (base_width + 1) // 2


def cell_index(base_width: int, row: int, col: int) -> int:
    """Flat row-major index of cell ``(row, col)``."""
    return row_offsets(base_width)[row] + col


def index_to_rc(base_width: int, idx: int) -> tuple[int, int]:
    """Convert flat row-major index back to ``(row, col)``."""
    offsets = row_offsets(base_width)
    for r in range(base_width):
        if offsets[r] <= idx < offsets[r + 1]:
            return r, idx - offsets[r]
    raise IndexError(f"Index {idx} out of range for base_width={base_width}.")


@dataclass(frozen=True)
class MetrasonState:
    """Immutable snapshot of a Metrason game state."""

    base_width: int
    bricks: tuple[int, ...]
    hats: tuple[Hat, ...]
    to_move: int
    terminal: bool = False
    winner: int | None = None
    termination_reason: str | None = None
    total_bricks: int = 0
    last_action: Action | None = None

    def brick_at(self, row: int, col: int) -> int:
        """Return brick owner at ``(row, col)``, or ``-1`` if empty."""
        return self.bricks[row_offsets(self.base_width)[row] + col]

    def hat_on_brick(self, row: int, col: int) -> Hat | None:
        """Return the ``wall`` hat sitting on ``(row, col)``, if any."""
        for h in self.hats:
            if h.status == "wall" and h.row == row and h.col == col:
                return h
        return None

    def free_inside_hat_at(self, row: int, col: int) -> Hat | None:
        """Return the ``free_inside`` hat located at ``(row, col)``, if any."""
        for h in self.hats:
            if h.status == "free_inside" and h.row == row and h.col == col:
                return h
        return None

    def free_margin_hats_on_row(self, row: int) -> list[Hat]:
        """Return all ``free_margin`` hats on ``row``."""
        return [h for h in self.hats if h.status == "free_margin" and h.row == row]

    def owned_hats_count(self, player: int) -> int:
        """Return total hats owned by ``player`` (wall + reserve)."""
        count = 0
        for h in self.hats:
            if h.owner == player and h.status in ("wall", "reserve"):
                count += 1
        return count

    def reserve_hats_count(self, player: int) -> int:
        """Return number of hats currently in ``player``'s reserve."""
        count = 0
        for h in self.hats:
            if h.owner == player and h.status == "reserve":
                count += 1
        return count

    def wall_hats_for(self, player: int) -> list[Hat]:
        """Return all wall hats owned by ``player``."""
        return [h for h in self.hats if h.owner == player and h.status == "wall"]

    def highest_row(self) -> int | None:
        """Return the highest row index containing at least one brick, or ``None``."""
        if self.total_bricks == 0:
            return None
        offsets = row_offsets(self.base_width)
        bricks = self.bricks
        for r in range(self.base_width - 1, -1, -1):
            start = offsets[r]
            end = offsets[r + 1]
            for idx in range(start, end):
                if bricks[idx] != -1:
                    return r
        return None

    def player_highest_row(self, player: int) -> int:
        """Return highest row containing a brick owned by ``player``, or ``-1``."""
        offsets = row_offsets(self.base_width)
        bricks = self.bricks
        for r in range(self.base_width - 1, -1, -1):
            start = offsets[r]
            end = offsets[r + 1]
            for idx in range(start, end):
                if bricks[idx] == player:
                    return r
        return -1

    def provisional_winner(self) -> int | None:
        """Return sole color on the highest occupied row, or ``None`` (both/empty)."""
        top = self.highest_row()
        if top is None:
            return None
        offsets = row_offsets(self.base_width)
        has_orange = False
        has_pink = False
        for idx in range(offsets[top], offsets[top + 1]):
            val = self.bricks[idx]
            if val == 0:
                has_orange = True
            elif val == 1:
                has_pink = True
            if has_orange and has_pink:
                return None
        if has_orange:
            return 0
        if has_pink:
            return 1
        return None
