"""Tests for Env lifecycle, replay serialization, and ASCII rendering."""

from __future__ import annotations

import pytest

from metrason.agents import RandomAgent
from metrason.core import TurnBasedEnv
from metrason.games.metrason import (
    CONFIG_PRESETS,
    Action,
    MetrasonGame,
    action_from_dict,
    action_to_dict,
    episode_to_replay_dict,
    render_ascii,
    state_to_dict,
)


def test_env_rejects_illegal_action() -> None:
    game = MetrasonGame(CONFIG_PRESETS["proposed_17"])
    env = TurnBasedEnv(game)
    env.reset(game.initial_state(seed=1))
    with pytest.raises(ValueError):
        env.step(Action.place(5, 0))  # No support bricks on row 4!


def test_action_and_replay_roundtrip() -> None:
    for act in (
        Action.place(2, 4),
        Action.pickup(1, 3),
        Action.place_with_hat(0, 7),
        Action.pass_turn(),
    ):
        assert action_from_dict(action_to_dict(act)) == act

    game = MetrasonGame(CONFIG_PRESETS["tiny_6_hats"])
    env = TurnBasedEnv(game)
    ep = env.run_episode(
        {0: RandomAgent(seed=1), 1: RandomAgent(seed=2)},
        initial_state=game.initial_state(seed=3),
    )
    replay = episode_to_replay_dict(game, ep, agent_names={0: "R0", 1: "R1"})
    assert replay["config"]["base_width"] == 6
    assert len(replay["steps"]) == ep.num_plies
    assert isinstance(state_to_dict(ep.final_state), dict)
    board_str = render_ascii(ep.final_state)
    assert "Orange" in board_str or "O" in board_str
