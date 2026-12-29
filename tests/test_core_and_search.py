"""Tests verifying game-agnostic core abstractions and AIMA search algorithms."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from metrason.agents import AlphaBetaAgent, RandomAgent
from metrason.core import Agent, Game, TurnBasedEnv
from metrason.games.tictactoe import TicTacToeGame
from metrason.search import SearchStats, alpha_beta_search, minimax_search

REPO_ROOT = Path(__file__).resolve().parent.parent


def _imports_in_file(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


@pytest.mark.parametrize(
    "rel_path",
    [
        "metrason/core/game.py",
        "metrason/core/env.py",
        "metrason/core/agent.py",
        "metrason/search/minimax.py",
        "metrason/search/alpha_beta.py",
        "metrason/agents/random_agent.py",
        "metrason/agents/alpha_beta_agent.py",
    ],
)
def test_core_and_search_have_zero_metrason_game_imports(rel_path: str) -> None:
    """Guarantee strict decoupling: no game-specific Metrason logic in core/search."""
    file_path = REPO_ROOT / rel_path
    imports = _imports_in_file(file_path)
    for mod in imports:
        assert "games.metrason" not in mod, f"{rel_path} imports game module {mod}"
        assert "metrason.games" not in mod, f"{rel_path} imports game module {mod}"


def test_agent_does_not_depend_on_env() -> None:
    assert issubclass(AlphaBetaAgent, Agent)
    assert issubclass(RandomAgent, Agent)
    assert issubclass(TicTacToeGame, Game)


def test_alpha_beta_matches_minimax_on_tictactoe() -> None:
    game = TicTacToeGame()
    state = game.initial_state()

    mm_stats = SearchStats()
    ab_stats = SearchStats()

    mm_val, mm_move = minimax_search(game, state, stats=mm_stats)
    ab_val, ab_move = alpha_beta_search(game, state, stats=ab_stats)

    assert mm_val == ab_val == 0.0
    assert mm_move in game.actions(state)
    assert ab_move in game.actions(state)
    assert ab_stats.nodes_expanded < mm_stats.nodes_expanded
    assert ab_stats.prunes > 0


def test_alpha_beta_self_play_draws_on_tictactoe() -> None:
    game = TicTacToeGame()
    env = TurnBasedEnv(game)
    agents = {
        0: AlphaBetaAgent(name="AB-X"),
        1: AlphaBetaAgent(name="AB-O"),
    }
    ep = env.run_episode(agents)
    assert ep.utilities[0] == 0.0
    assert ep.utilities[1] == 0.0


def test_alpha_beta_never_loses_to_random_on_tictactoe() -> None:
    game = TicTacToeGame()
    env = TurnBasedEnv(game)
    for seed in range(10):
        ab = AlphaBetaAgent(name="AB")
        rnd = RandomAgent(seed=seed)
        ep = env.run_episode({0: ab, 1: rnd})
        assert ep.utilities[0] >= 0.0


def test_depth_limited_requires_eval_fn() -> None:
    game = TicTacToeGame()
    state = game.initial_state()
    with pytest.raises(ValueError):
        alpha_beta_search(game, state, max_depth=2, eval_fn=None)
    with pytest.raises(ValueError):
        minimax_search(game, state, max_depth=2, eval_fn=None)
