"""Configuration presets and ruleset parameters for Metrason."""

from __future__ import annotations

from dataclasses import dataclass

VALID_HAT_SETUPS: tuple[str, ...] = (
    "random",
    "symmetric_tiered",
    "symmetric_center_race",
)


@dataclass(frozen=True)
class GameConfig:
    """Immutable configuration for a Metrason game instance."""

    name: str = "default_15"
    base_width: int = 15
    num_hats: int = 3
    hat_setup: str = "symmetric_tiered"
    allow_double_free_hat_win: bool = True
    first_player: int | None = 0  # 0=ORANGE, 1=PINK, None=random coin flip
    seed: int | None = None
    target_row: int | None = None

    def __post_init__(self) -> None:
        if self.base_width < 3:
            raise ValueError(f"base_width must be >= 3, got {self.base_width}.")
        if self.num_hats < 0:
            raise ValueError(f"num_hats must be >= 0, got {self.num_hats}.")
        if self.hat_setup not in VALID_HAT_SETUPS:
            raise ValueError(
                f"Invalid hat_setup {self.hat_setup!r}; expected one of {VALID_HAT_SETUPS}."
            )
        if self.first_player is not None and self.first_player not in (0, 1):
            raise ValueError(
                f"first_player must be 0, 1, or None; got {self.first_player!r}."
            )
        if self.target_row is not None and not (0 <= self.target_row < self.base_width):
            raise ValueError(
                f"target_row must be in [0, {self.base_width - 1}], got {self.target_row}."
            )

    @property
    def total_bricks(self) -> int:
        """Total number of brick slots in the triangular pyramid."""
        return self.base_width * (self.base_width + 1) // 2

    @property
    def is_total_bricks_odd(self) -> bool:
        """True when total brick slots is odd (exact parity tie-breaker property)."""
        return (self.total_bricks & 1) == 1

    def default_target_row(self) -> int:
        """Return target row index where ``base_width - r`` is odd (exact center column)."""
        if self.target_row is not None:
            return self.target_row
        w = self.base_width
        r = max(1, w // 4)
        r = min(r, w - 2)
        if (w - r) % 2 == 0:
            if r + 1 <= w - 2:
                r += 1
            elif r - 1 >= 0:
                r -= 1
        return r


CONFIG_PRESETS: dict[str, GameConfig] = {
    "default_15": GameConfig(
        name="default_15",
        base_width=15,
        num_hats=3,
        hat_setup="symmetric_tiered",
        allow_double_free_hat_win=True,
        first_player=None,
    ),
    "original_15": GameConfig(
        name="original_15",
        base_width=15,
        num_hats=3,
        hat_setup="random",
        allow_double_free_hat_win=False,
        first_player=0,
    ),
    "prototype_13": GameConfig(
        name="prototype_13",
        base_width=13,
        num_hats=3,
        hat_setup="random",
        allow_double_free_hat_win=False,
        first_player=0,
    ),
    "proposed_17": GameConfig(
        name="proposed_17",
        base_width=17,
        num_hats=3,
        hat_setup="symmetric_tiered",
        allow_double_free_hat_win=True,
        first_player=None,
    ),
    "proposed_17_center_race": GameConfig(
        name="proposed_17_center_race",
        base_width=17,
        num_hats=3,
        hat_setup="symmetric_center_race",
        allow_double_free_hat_win=True,
        first_player=None,
    ),
    "proposed_17_tiered": GameConfig(
        name="proposed_17_tiered",
        base_width=17,
        num_hats=3,
        hat_setup="symmetric_tiered",
        allow_double_free_hat_win=False,
        first_player=None,
    ),
    "proposed_18": GameConfig(
        name="proposed_18",
        base_width=18,
        num_hats=3,
        hat_setup="symmetric_center_race",
        allow_double_free_hat_win=True,
        first_player=None,
    ),
    "proposed_19": GameConfig(
        name="proposed_19",
        base_width=19,
        num_hats=3,
        hat_setup="symmetric_center_race",
        allow_double_free_hat_win=True,
        first_player=None,
    ),
    "proposed_20": GameConfig(
        name="proposed_20",
        base_width=20,
        num_hats=3,
        hat_setup="symmetric_center_race",
        allow_double_free_hat_win=True,
        first_player=None,
    ),
    "tiny_5": GameConfig(
        name="tiny_5",
        base_width=5,
        num_hats=0,
        hat_setup="random",
        allow_double_free_hat_win=False,
        first_player=0,
    ),
    "tiny_6_hats": GameConfig(
        name="tiny_6_hats",
        base_width=6,
        num_hats=3,
        hat_setup="symmetric_center_race",
        allow_double_free_hat_win=True,
        first_player=0,
    ),
}
