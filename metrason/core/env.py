"""Abstract turn-based simulation environment decoupled from game rules and agents.

``TurnBasedEnv`` manages the episode lifecycle: state resets, player turn
dispatch, legality verification, step transitions, termination checks, and
history recording. It never inspects game-specific state fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter
from typing import Callable, Generic, Mapping, TypeVar

from .agent import Agent
from .game import Game

S = TypeVar("S")
A = TypeVar("A")
P = TypeVar("P")


@dataclass
class StepRecord(Generic[S, A, P]):
    """Immutable record of a single turn taken inside the environment."""

    ply: int
    player: P
    action: A
    state_after: S
    elapsed_seconds: float


@dataclass
class EpisodeRecord(Generic[S, A, P]):
    """Complete trace of one simulated episode."""

    initial_state: S
    final_state: S
    utilities: dict[P, float]
    steps: list[StepRecord[S, A, P]] = field(default_factory=list)

    @property
    def num_plies(self) -> int:
        return len(self.steps)


class TurnBasedEnv(Generic[S, A, P]):
    """Game-agnostic simulation loop for any ``Game[S, A, P]``."""

    def __init__(self, game: Game[S, A, P]) -> None:
        self.game = game
        self.state: S | None = None
        self.history: list[StepRecord[S, A, P]] = []

    def reset(self, initial_state: S | None = None) -> S:
        """Start a new episode and return its initial state."""
        self.state = initial_state if initial_state is not None else self.game.initial_state()
        self.history = []
        return self.state

    @property
    def current_player(self) -> P:
        """Return the player whose turn it is in the current state."""
        if self.state is None:
            raise RuntimeError("Environment has not been reset.")
        return self.game.to_move(self.state)

    def legal_actions(self) -> list[A]:
        """Return all legal actions for the current state."""
        if self.state is None:
            raise RuntimeError("Environment has not been reset.")
        return list(self.game.actions(self.state))

    def is_terminal(self) -> bool:
        """Return whether the current state is terminal."""
        if self.state is None:
            raise RuntimeError("Environment has not been reset.")
        return self.game.is_terminal(self.state)

    def step(self, action: A, elapsed_seconds: float = 0.0) -> tuple[S, bool, dict[P, float]]:
        """Apply ``action`` to the current state, enforcing legality.

        Returns ``(next_state, done, utilities)`` where ``utilities`` is empty
        until a terminal state is reached.
        """
        if self.state is None:
            raise RuntimeError("Environment has not been reset.")
        if self.game.is_terminal(self.state):
            raise RuntimeError("Cannot step in a terminal state.")

        legal = self.game.actions(self.state)
        if action not in legal:
            raise ValueError(f"Illegal action {action!r} for player {self.current_player!r}.")

        player = self.game.to_move(self.state)
        next_state = self.game.result(self.state, action)
        ply = len(self.history) + 1
        self.history.append(
            StepRecord(
                ply=ply,
                player=player,
                action=action,
                state_after=next_state,
                elapsed_seconds=elapsed_seconds,
            )
        )
        self.state = next_state
        done = self.game.is_terminal(self.state)
        utilities: dict[P, float] = {}
        if done:
            utilities = self._compute_utilities(self.state)
        return next_state, done, utilities

    def _compute_utilities(self, state: S) -> dict[P, float]:
        try:
            players = self.game.players()
        except NotImplementedError:
            seen: list[P] = [step.player for step in self.history]
            players = list(dict.fromkeys(seen))
        return {p: self.game.utility(state, p) for p in players}

    def run_episode(
        self,
        agents: Mapping[P, Agent[S, A, P]],
        *,
        initial_state: S | None = None,
        on_step: Callable[[StepRecord[S, A, P], Game[S, A, P]], None] | None = None,
        max_plies: int | None = None,
    ) -> EpisodeRecord[S, A, P]:
        """Play a complete episode between the supplied agents."""
        for agent in set(agents.values()):
            agent.reset()

        init_state = self.reset(initial_state=initial_state)

        while not self.game.is_terminal(self.state):  # type: ignore[arg-type]
            if max_plies is not None and len(self.history) >= max_plies:
                raise RuntimeError(f"Episode exceeded max_plies={max_plies}.")
            player = self.game.to_move(self.state)  # type: ignore[arg-type]
            agent = agents[player]
            t0 = perf_counter()
            action = agent.select_action(self.game, self.state)  # type: ignore[arg-type]
            elapsed = perf_counter() - t0
            self.step(action, elapsed_seconds=elapsed)
            if on_step is not None:
                on_step(self.history[-1], self.game)

        assert self.state is not None
        utilities = self._compute_utilities(self.state)
        return EpisodeRecord(
            initial_state=init_state,
            final_state=self.state,
            utilities=utilities,
            steps=list(self.history),
        )
