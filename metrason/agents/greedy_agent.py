"""Rule-based greedy agent for Metrason."""

from __future__ import annotations

import random

from metrason.core.agent import Agent
from metrason.core.game import Game
from metrason.games.metrason.state import Action, ActionType, MetrasonState


class MetrasonGreedyAgent(Agent[MetrasonState, Action, int]):
    """Greedy heuristic player with configurable strategy and optional exploration.

    Supported strategies:
    - ``"balanced"``: balances immediate wins, hat captures, height, and center control.
    - ``"height"``: prioritizes climbing to the highest legal row and center proximity.
    - ``"hat_hunter"``: aggressively prioritizes capturing free hats and deploying wall hats.
    """

    def __init__(
        self,
        strategy: str = "balanced",
        epsilon: float = 0.0,
        seed: int | None = None,
        name: str | None = None,
    ) -> None:
        if strategy not in ("balanced", "height", "hat_hunter"):
            raise ValueError(
                f"Unknown strategy {strategy!r}; expected 'balanced', 'height', or 'hat_hunter'."
            )
        if not (0.0 <= epsilon <= 1.0):
            raise ValueError(f"epsilon must be in [0.0, 1.0], got {epsilon}.")
        super().__init__(name=name or f"Greedy({strategy})")
        self.strategy = strategy
        self.epsilon = epsilon
        self._rng = random.Random(seed)

    def _center_score(self, base_width: int, row: int, col: int) -> float:
        rw = base_width - row
        mid = (rw - 1) * 0.5
        denom = mid if mid > 0.0 else 1.0
        return 1.0 - abs(col - mid) / denom

    def _score_action(
        self,
        game: Game[MetrasonState, Action, int],
        state: MetrasonState,
        action: Action,
        player: int,
    ) -> float:
        nxt = game.result(state, action)
        if nxt.terminal:
            util = game.utility(nxt, player)
            if util > 0.0:
                return 1000.0
            if util == 0.0:
                return 0.0
            return -1000.0

        w = state.base_width
        owned_before = state.owned_hats_count(player)
        owned_after = nxt.owned_hats_count(player)
        gained_hat = owned_after - owned_before

        if action.kind is ActionType.PASS:
            return -500.0

        if action.kind is ActionType.PICKUP_HAT:
            prov = state.provisional_winner()
            assert action.row is not None
            lowness = (w - action.row) / float(w)
            # Only enthusiastic about picking up when losing or blocked.
            if prov is not None and prov != player:
                return 5.0 + 2.0 * lowness
            return -15.0 + 1.5 * lowness

        assert action.row is not None and action.col is not None
        r, c = action.row, action.col
        row_norm = r / float(max(1, w - 1))
        center = self._center_score(w, r, c)

        if self.strategy == "hat_hunter":
            score = 120.0 * gained_hat + 6.0 * row_norm + 3.0 * center
            if action.kind is ActionType.PLACE_WITH_HAT:
                score += 8.0 + 4.0 * row_norm
        elif self.strategy == "height":
            score = 25.0 * gained_hat + 20.0 * row_norm + 6.0 * center
            if action.kind is ActionType.PLACE_WITH_HAT:
                score += 4.0 * row_norm
        else:  # balanced
            score = 80.0 * gained_hat + 14.0 * row_norm + 5.0 * center
            if action.kind is ActionType.PLACE_WITH_HAT:
                score += 5.0 + 3.0 * row_norm

        # Slight bonus if move gives player sole control of the highest row
        if nxt.provisional_winner() == player:
            score += 4.0
        return score

    def select_action(
        self, game: Game[MetrasonState, Action, int], state: MetrasonState
    ) -> Action:
        actions = list(game.actions(state))
        if not actions:
            raise RuntimeError("No legal actions available in non-terminal state.")
        if len(actions) == 1:
            return actions[0]
        if self.epsilon > 0.0 and self._rng.random() < self.epsilon:
            return self._rng.choice(actions)

        player = game.to_move(state)
        best_score = float("-inf")
        best_actions: list[Action] = []
        for action in actions:
            score = self._score_action(game, state, action, player)
            if score > best_score + 1e-12:
                best_score = score
                best_actions = [action]
            elif abs(score - best_score) <= 1e-12:
                best_actions.append(action)

        return self._rng.choice(best_actions)
