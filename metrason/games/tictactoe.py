"""Minimal Tic-Tac-Toe implementation used to verify game-agnosticity.

Proves that ``core.TurnBasedEnv``, ``core.Agent``, ``search.minimax_search``,
and ``search.alpha_beta_search`` run unmodified on a completely different game.
"""

from __future__ import annotations

from dataclasses import dataclass

from metrason.core.game import Game

_WIN_LINES: tuple[tuple[int, int, int], ...] = (
    (0, 1, 2),
    (3, 4, 5),
    (6, 7, 8),
    (0, 3, 6),
    (1, 4, 7),
    (2, 5, 8),
    (0, 4, 8),
    (2, 4, 6),
)

_SYMBOLS = {-1: ".", 0: "X", 1: "O"}


@dataclass(frozen=True)
class TicTacToeState:
    """Immutable Tic-Tac-Toe state.

    ``board`` has length 9 with ``-1`` for empty, ``0`` for X, and ``1`` for O.
    ``to_move`` is ``0`` (X) or ``1`` (O).
    """

    board: tuple[int, ...] = (-1,) * 9
    to_move: int = 0


def _winner(board: tuple[int, ...]) -> int | None:
    """Return ``0`` or ``1`` if a player has three in a row, else ``None``."""
    for a, b, c in _WIN_LINES:
        cell = board[a]
        if cell != -1 and cell == board[b] == board[c]:
            return cell
    return None


class TicTacToeGame(Game[TicTacToeState, int, int]):
    """Standard 3x3 Tic-Tac-Toe as a ``Game[TicTacToeState, int, int]``."""

    def initial_state(self) -> TicTacToeState:
        return TicTacToeState()

    def to_move(self, state: TicTacToeState) -> int:
        return state.to_move

    def actions(self, state: TicTacToeState) -> list[int]:
        if self.is_terminal(state):
            return []
        return [idx for idx, cell in enumerate(state.board) if cell == -1]

    def result(self, state: TicTacToeState, action: int) -> TicTacToeState:
        if action < 0 or action >= 9:
            raise ValueError(f"Invalid action index {action}; expected 0..8.")
        if state.board[action] != -1:
            raise ValueError(f"Cell {action} is already occupied.")
        if self.is_terminal(state):
            raise ValueError("Cannot apply action to a terminal state.")

        board = list(state.board)
        board[action] = state.to_move
        return TicTacToeState(board=tuple(board), to_move=1 - state.to_move)

    def is_terminal(self, state: TicTacToeState) -> bool:
        return _winner(state.board) is not None or (-1 not in state.board)

    def utility(self, state: TicTacToeState, player: int) -> float:
        win = _winner(state.board)
        if win is None:
            if -1 in state.board:
                raise ValueError("utility() called on a non-terminal state.")
            return 0.0
        return 1.0 if win == player else -1.0

    def players(self) -> tuple[int, int]:
        return (0, 1)

    def display(self, state: TicTacToeState) -> str:
        rows = []
        for r in range(3):
            row = " ".join(_SYMBOLS[state.board[3 * r + c]] for c in range(3))
            rows.append(row)
        turn = _SYMBOLS[state.to_move]
        return f"To move: {turn}\n" + "\n".join(rows)
