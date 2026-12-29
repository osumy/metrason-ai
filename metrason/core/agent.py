"""Abstract agent interface independent of any simulation environment.

An ``Agent`` interacts strictly through a ``Game`` specification and a ``state``
snapshot. It never holds a reference to an ``Env``, enforcing strict decoupling
between decision-making algorithms and environment execution.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from .game import Game

S = TypeVar("S")
A = TypeVar("A")
P = TypeVar("P")


class Agent(ABC, Generic[S, A, P]):
    """Abstract decision-making agent for any ``Game[S, A, P]``."""

    def __init__(self, name: str | None = None) -> None:
        self.name = name or self.__class__.__name__

    @abstractmethod
    def select_action(self, game: Game[S, A, P], state: S) -> A:
        """Choose and return a legal action for ``game.to_move(state)``."""

    def reset(self) -> None:
        """Reset any internal per-episode statistics or state (optional)."""
        return None
