"""Pure, game-agnostic Alpha-Beta pruning search (AIMA 4th ed., Fig. 5.7).

Supports exact full-tree search (``max_depth=None``) as well as depth-limited
heuristic Alpha-Beta search when ``max_depth`` and ``eval_fn`` are provided.
An optional ``move_order_fn`` can be injected for move ordering without adding
any game-specific logic to this module.

Zero game-specific imports or assumptions live in this module.
"""

from __future__ import annotations

import math
import time
from typing import TypeVar

from metrason.core.game import Game

from .minimax import EvalFn, MoveOrderFn, SearchStats

S = TypeVar("S")
A = TypeVar("A")
P = TypeVar("P")


def alpha_beta_search(
    game: Game[S, A, P],
    state: S,
    max_depth: int | None = None,
    eval_fn: EvalFn[S, A, P] | None = None,
    move_order_fn: MoveOrderFn[S, A, P] | None = None,
    stats: SearchStats | None = None,
) -> tuple[float, A | None]:
    """Return ``(value, action)`` using Alpha-Beta pruning from ``state``.

    Direct line-by-line correspondence with Russell & Norvig, AIMA 4th ed.
    Figure 5.7::

        function ALPHA-BETA-SEARCH(game, state) returns an action
            player <- game.TO-MOVE(state)
            value, move <- MAX-VALUE(game, state, -inf, +inf)
            return move

        function MAX-VALUE(game, state, alpha, beta) returns a (utility, move) pair
            if game.IS-TERMINAL(state) then return game.UTILITY(state, player), null
            v <- -inf
            for each a in game.ACTIONS(state) do
                v2, a2 <- MIN-VALUE(game, game.RESULT(state, a), alpha, beta)
                if v2 > v then
                    v, move <- v2, a
                    alpha <- MAX(alpha, v)
                if v >= beta then return v, move
            return v, move

        function MIN-VALUE(game, state, alpha, beta) returns a (utility, move) pair
            if game.IS-TERMINAL(state) then return game.UTILITY(state, player), null
            v <- +inf
            for each a in game.ACTIONS(state) do
                v2, a2 <- MAX-VALUE(game, game.RESULT(state, a), alpha, beta)
                if v2 < v then
                    v, move <- v2, a
                    beta <- MIN(beta, v)
                if v <= alpha then return v, move
            return v, move

    When ``max_depth`` is not ``None``, an additional depth-cutoff check
    evaluates ``eval_fn(game, state, player)`` where ``player`` is ALWAYS the
    root MAX player (``game.to_move(state)``).

    Args:
        game: Abstract game definition implementing ``Game[S, A, P]``.
        state: Root game state to search from.
        max_depth: Optional ply cutoff (``None`` searches to terminal states).
        eval_fn: Heuristic evaluation function required when ``max_depth`` is set.
        move_order_fn: Optional callback ``(game, state, actions) -> ordered_actions``.
            Defaults to ``None`` (use raw ``game.actions(state)`` order).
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
    # player <- game.TO-MOVE(state)
    player = game.to_move(state)

    def _ordered_actions(cur_state: S):
        actions = game.actions(cur_state)
        if move_order_fn is not None:
            return move_order_fn(game, cur_state, actions)
        return actions

    def _max_value(
        cur_state: S, alpha: float, beta: float, depth: int
    ) -> tuple[float, A | None]:
        if depth > active_stats.max_depth_reached:
            active_stats.max_depth_reached = depth

        # if game.IS-TERMINAL(state) then return game.UTILITY(state, player), null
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
        # v <- -inf
        v = -math.inf
        move: A | None = None
        # for each a in game.ACTIONS(state) do
        for a in _ordered_actions(cur_state):
            # v2, a2 <- MIN-VALUE(game, game.RESULT(state, a), alpha, beta)
            v2, _ = _min_value(game.result(cur_state, a), alpha, beta, depth + 1)
            # if v2 > v then
            if v2 > v:
                # v, move <- v2, a
                v, move = v2, a
                # alpha <- MAX(alpha, v)
                alpha = max(alpha, v)
            # if v >= beta then return v, move
            if v >= beta:
                active_stats.prunes += 1
                return v, move
        # return v, move
        return v, move

    def _min_value(
        cur_state: S, alpha: float, beta: float, depth: int
    ) -> tuple[float, A | None]:
        if depth > active_stats.max_depth_reached:
            active_stats.max_depth_reached = depth

        # if game.IS-TERMINAL(state) then return game.UTILITY(state, player), null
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
        # v <- +inf
        v = math.inf
        move: A | None = None
        # for each a in game.ACTIONS(state) do
        for a in _ordered_actions(cur_state):
            # v2, a2 <- MAX-VALUE(game, game.RESULT(state, a), alpha, beta)
            v2, _ = _max_value(game.result(cur_state, a), alpha, beta, depth + 1)
            # if v2 < v then
            if v2 < v:
                # v, move <- v2, a
                v, move = v2, a
                # beta <- MIN(beta, v)
                beta = min(beta, v)
            # if v <= alpha then return v, move
            if v <= alpha:
                active_stats.prunes += 1
                return v, move
        # return v, move
        return v, move

    # value, move <- MAX-VALUE(game, state, -inf, +inf)
    if game.is_terminal(state):
        active_stats.terminal_evals += 1
        active_stats.leaf_evals += 1
        value = game.utility(state, player)
        action: A | None = None
    else:
        value, action = _max_value(state, -math.inf, math.inf, 0)

    active_stats.elapsed_seconds += time.perf_counter() - start
    # return value, move
    return value, action
