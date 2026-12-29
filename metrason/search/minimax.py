"""Pure, game-agnostic Minimax search (AIMA 4th ed., Fig. 5.3).

Supports exact full-tree search (``max_depth=None``) as well as depth-limited
heuristic Minimax (``H-MINIMAX``, when ``max_depth`` and ``eval_fn`` are given).

Zero game-specific imports or assumptions live in this module.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable, Sequence, TypeVar

from metrason.core.game import Game

S = TypeVar("S")
A = TypeVar("A")
P = TypeVar("P")

EvalFn = Callable[[Game[S, A, P], S, P], float]
MoveOrderFn = Callable[[Game[S, A, P], S, Sequence[A]], Sequence[A]]


@dataclass
class SearchStats:
    """Runtime statistics collected during an adversarial search call."""

    nodes_expanded: int = 0
    leaf_evals: int = 0
    terminal_evals: int = 0
    cutoffs: int = 0
    prunes: int = 0
    max_depth_reached: int = 0
    elapsed_seconds: float = 0.0


def minimax_search(
    game: Game[S, A, P],
    state: S,
    max_depth: int | None = None,
    eval_fn: EvalFn[S, A, P] | None = None,
    stats: SearchStats | None = None,
) -> tuple[float, A | None]:
    """Return ``(value, action)`` using Minimax search from ``state``.

    Directly mirrors Russell & Norvig, AIMA 4th ed. Figure 5.3:

    - ``function MINIMAX-SEARCH(game, state) returns an action``
        ``player <- game.TO-MOVE(state)``
        ``value, move <- MAX-VALUE(game, state)``
        ``return move``
    - When ``max_depth`` is provided, performs ``H-MINIMAX`` by cutting off
      recursion at ``depth >= max_depth`` and evaluating via
      ``eval_fn(game, state, player)`` where ``player`` is the root MAX player.

    Args:
        game: Abstract game definition implementing ``Game[S, A, P]``.
        state: Root game state to search from.
        max_depth: Optional ply cutoff (``None`` searches to terminal states).
        eval_fn: Heuristic evaluation function required when ``max_depth`` is set.
        stats: Optional ``SearchStats`` instance updated in place.

    Returns:
        A tuple ``(value, best_action)``. ``best_action`` is ``None`` if
        ``state`` is terminal or at depth ``0``.
    """
    if max_depth is not None and max_depth < 0:
        raise ValueError(f"max_depth must be >= 0 or None, got {max_depth!r}.")
    if max_depth is not None and eval_fn is None:
        raise ValueError("eval_fn is required when max_depth is not None.")

    start = time.perf_counter()
    active_stats = stats if stats is not None else SearchStats()
    player = game.to_move(state)

    def _max_value(cur_state: S, depth: int) -> tuple[float, A | None]:
        if depth > active_stats.max_depth_reached:
            active_stats.max_depth_reached = depth

        if game.is_terminal(cur_state):
            active_stats.terminal_evals += 1
            active_stats.leaf_evals += 1
            return game.utility(cur_state, player), None

        if max_depth is not None and depth >= max_depth:
            assert eval_fn is not None
            active_stats.cutoffs += 1
            active_stats.leaf_evals += 1
            return eval_fn(game, cur_state, player), None

        active_stats.nodes_expanded += 1
        v = -math.inf
        move: A | None = None
        for a in game.actions(cur_state):
            v2, _ = _min_value(game.result(cur_state, a), depth + 1)
            if v2 > v:
                v, move = v2, a
        return v, move

    def _min_value(cur_state: S, depth: int) -> tuple[float, A | None]:
        if depth > active_stats.max_depth_reached:
            active_stats.max_depth_reached = depth

        if game.is_terminal(cur_state):
            active_stats.terminal_evals += 1
            active_stats.leaf_evals += 1
            return game.utility(cur_state, player), None

        if max_depth is not None and depth >= max_depth:
            assert eval_fn is not None
            active_stats.cutoffs += 1
            active_stats.leaf_evals += 1
            return eval_fn(game, cur_state, player), None

        active_stats.nodes_expanded += 1
        v = math.inf
        move: A | None = None
        for a in game.actions(cur_state):
            v2, _ = _max_value(game.result(cur_state, a), depth + 1)
            if v2 < v:
                v, move = v2, a
        return v, move

    value, action = _max_value(state, 0)
    active_stats.elapsed_seconds += time.perf_counter() - start
    return value, action
