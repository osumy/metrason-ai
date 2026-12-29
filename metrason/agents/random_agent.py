"""Game-agnostic random baseline agent."""

from __future__ import annotations

import random
from typing import TypeVar

from metrason.core.agent import Agent
from metrason.core.game import Game

S = TypeVar("S")
A = TypeVar("A")
P = TypeVar("P")


class RandomAgent(Agent[S, A, P]):
    """Selects a uniformly random legal action using an isolated PRNG."""

    def __init__(self, seed: int | None = None, name: str | None = None) -> None:
        super().__init__(name=name)
        self._rng = random.Random(seed)

    def select_action(self, game: Game[S, A, P], state: S) -> A:
        actions = game.actions(state)
        if not actions:
            raise RuntimeError("No legal actions available in the given state.")
        return self._rng.choice(actions)
