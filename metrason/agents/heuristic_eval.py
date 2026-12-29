"""Hand-crafted heuristic evaluator and move ordering for Metrason."""

from __future__ import annotations

import math
from typing import Sequence

from metrason.core.game import Game
from metrason.games.metrason.features import MetrasonFeatureExtractor
from metrason.games.metrason.state import Action, ActionType, MetrasonState

_EXTRACTOR = MetrasonFeatureExtractor()

# Feature weights aligned with FEATURE_NAMES in metrason/games/metrason/features.py
HEURISTIC_WEIGHTS: tuple[float, ...] = (
    0.80,   # max_height_diff
    0.45,   # top_row_share_diff
    0.35,   # top_row_sole_owner
    1.25,   # owned_hats_diff
    0.15,   # wall_hats_diff
    0.20,   # reserve_hats_diff
    0.12,   # brick_count_diff
    0.28,   # center_brick_diff
    0.00,   # progress_ratio (symmetric context)
    0.00,   # free_hats_remaining (symmetric context)
    1.40,   # double_threat_immediate_p
    -1.40,  # double_threat_immediate_opp
    0.85,   # hat_win_progress_p
    -0.85,  # hat_win_progress_opp
    0.40,   # upper_brick_diff
    0.05,   # is_to_move
    0.08,   # parity_advantage
    0.35,   # margin_hat_threat_p
    -0.35,  # margin_hat_threat_opp
    0.22,   # blocked_support_diff
)


def heuristic_eval(
    game: Game[MetrasonState, Action, int], state: MetrasonState, player: int
) -> float:
    """Evaluate ``state`` for ``player`` in ``[-1.0, 1.0]``.

    Returns exact ``game.utility(state, player)`` for terminal states and a
    ``tanh``-bounded score strictly inside ``(-0.99, 0.99)`` for non-terminal states.
    """
    if game.is_terminal(state):
        return game.utility(state, player)

    feats = _EXTRACTOR.extract(state, player)
    raw = sum(w * x for w, x in zip(HEURISTIC_WEIGHTS, feats))
    return 0.99 * math.tanh(raw * 0.75)


def metrason_move_order(
    game: Game[MetrasonState, Action, int],
    state: MetrasonState,
    actions: Sequence[Action],
) -> list[Action]:
    """Order legal Metrason actions to maximize Alpha-Beta pruning.

    Prioritizes immediate free-hat captures (especially double-free-hat slots),
    higher rows, center columns, hat deployments, pickups, and finally passes.
    """
    if len(actions) <= 1:
        return list(actions)

    w = state.base_width
    free_inside: set[tuple[int, int]] = set()
    free_margin_rows: set[int] = set()
    for h in state.hats:
        if h.status == "free_inside" and h.row is not None and h.col is not None:
            free_inside.add((h.row, h.col))
        elif h.status == "free_margin" and h.row is not None:
            free_margin_rows.add(h.row)

    allow_double_win = bool(
        getattr(getattr(game, "config", None), "allow_double_free_hat_win", True)
    )

    def key(action: Action) -> tuple[float, ...]:
        kind = action.kind
        if kind is ActionType.PASS:
            return (-100.0, 0.0, 0.0)
        assert action.row is not None and action.col is not None
        r, c = action.row, action.col
        rw = w - r
        mid = (rw - 1) * 0.5
        center = -abs(c - mid)

        if kind is ActionType.PICKUP_HAT:
            return (-5.0, float(-r), center)

        capture = 0.0
        if kind is ActionType.PLACE_BRICK:
            has_in = (r, c) in free_inside
            has_mg = r in free_margin_rows
            if has_in and has_mg and allow_double_win:
                capture = 50.0
            elif has_in:
                capture = 30.0
            elif has_mg:
                capture = 20.0
        elif kind is ActionType.PLACE_WITH_HAT:
            capture = 3.0

        return (capture, float(r), center)

    return sorted(actions, key=key, reverse=True)
