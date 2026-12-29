"""Abstract formalization of a deterministic, turn-based, adversarial game.

Directly mirrors Russell & Norvig, *Artificial Intelligence: A Modern Approach*
(Chapter 5 / Chapter 6, Adversarial Search and Games).

This module contains zero game-specific rules or assumptions.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, Sequence, TypeVar

S = TypeVar("S")
A = TypeVar("A")
P = TypeVar("P")


class Game(ABC, Generic[S, A, P]):
    """Abstract base class defining the formal rules of a game.

    A game problem is fully specified by:
    - ``initial_state()`` -> initial state s_0
    - ``to_move(state)`` -> player whose turn it is in state s
    - ``actions(state)`` -> legal moves available in state s
    - ``result(state, action)`` -> transition model RESULT(s, a)
    - ``is_terminal(state)`` -> terminal test IS-TERMINAL(s)
    - ``utility(state, player)`` -> payoff UTILITY(s, p) at a terminal state
    """

    @abstractmethod
    def initial_state(self) -> S:
        """Return the starting state of a new game."""

    @abstractmethod
    def to_move(self, state: S) -> P:
        """Return the player whose turn it is to move in ``state``."""

    @abstractmethod
    def actions(self, state: S) -> Sequence[A]:
        """Return the sequence of legal actions available in ``state``."""

    @abstractmethod
    def result(self, state: S, action: A) -> S:
        """Return the state resulting from applying ``action`` in ``state``."""

    @abstractmethod
    def is_terminal(self, state: S) -> bool:
        """Return ``True`` if ``state`` is a terminal state of the game."""

    @abstractmethod
    def utility(self, state: S, player: P) -> float:
        """Return the numeric utility of terminal ``state`` for ``player``."""

    def players(self) -> Sequence[P]:
        """Return the ordered list of players in the game (optional override)."""
        raise NotImplementedError("Subclasses may override players().")

    def display(self, state: S) -> str:
        """Return a human-readable string representation of ``state``."""
        return repr(state)
