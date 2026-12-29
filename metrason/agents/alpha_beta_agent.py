"""Game-agnostic Alpha-Beta search agent."""

from __future__ import annotations

from typing import TypeVar

from metrason.core.agent import Agent
from metrason.core.game import Game
from metrason.search.alpha_beta import alpha_beta_search
from metrason.search.minimax import EvalFn, MoveOrderFn, SearchStats

S = TypeVar("S")
A = TypeVar("A")
P = TypeVar("P")


class AlphaBetaAgent(Agent[S, A, P]):
    """Agent that chooses actions via ``metrason.search.alpha_beta_search``.

    Contains zero game-specific rules or heuristics; optional evaluation and
    move-ordering functions are injected at construction time.
    """

    def __init__(
        self,
        max_depth: int | None = None,
        eval_fn: EvalFn[S, A, P] | None = None,
        move_order_fn: MoveOrderFn[S, A, P] | None = None,
        name: str | None = None,
    ) -> None:
        super().__init__(name=name)
        self.max_depth = max_depth
        self.eval_fn = eval_fn
        self.move_order_fn = move_order_fn
        self.last_stats: SearchStats | None = None
        self.last_value: float | None = None
        self.history_stats: list[SearchStats] = []

    def reset(self) -> None:
        """Clear accumulated search statistics from previous episodes."""
        self.history_stats.clear()
        self.last_stats = None
        self.last_value = None

    def select_action(self, game: Game[S, A, P], state: S) -> A:
        if game.is_terminal(state):
            raise RuntimeError("select_action() called on a terminal state.")

        stats = SearchStats()
        value, action = alpha_beta_search(
            game=game,
            state=state,
            max_depth=self.max_depth,
            eval_fn=self.eval_fn,
            move_order_fn=self.move_order_fn,
            stats=stats,
        )
        self.last_stats = stats
        self.last_value = value
        self.history_stats.append(stats)

        if action is None:
            raise RuntimeError("alpha_beta_search() returned no action for non-terminal state.")
        return action
