"""Tests for agents, feature extraction, heuristic eval, and JSON ML eval loader."""

from __future__ import annotations

import json
from pathlib import Path

from metrason.agents import (
    AlphaBetaAgent,
    MetrasonGreedyAgent,
    RandomAgent,
    heuristic_eval,
    load_ml_eval,
    metrason_move_order,
)
from metrason.core import TurnBasedEnv
from metrason.games.metrason import (
    CONFIG_PRESETS,
    FEATURE_NAMES,
    MetrasonFeatureExtractor,
    MetrasonGame,
)


def test_feature_extractor_dimensions_and_symmetry() -> None:
    game = MetrasonGame(CONFIG_PRESETS["proposed_17"])
    state = game.initial_state(seed=42)
    ext = MetrasonFeatureExtractor()
    f0 = ext.extract(state, 0)
    f1 = ext.extract(state, 1)
    assert len(f0) == len(FEATURE_NAMES)
    assert len(f1) == len(FEATURE_NAMES)
    # At empty symmetric start, max_height_diff and owned_hats_diff are 0
    d0 = ext.extract_dict(state, 0)
    assert d0["max_height_diff"] == 0.0
    assert d0["owned_hats_diff"] == 0.0
    assert d0["brick_count_diff"] == 0.0


def test_greedy_vs_random_completes_cleanly() -> None:
    game = MetrasonGame(CONFIG_PRESETS["proposed_17"])
    env = TurnBasedEnv(game)
    ep = env.run_episode(
        {
            0: MetrasonGreedyAgent(strategy="balanced", seed=1),
            1: RandomAgent(seed=2),
        },
        initial_state=game.initial_state(seed=99),
    )
    assert game.is_terminal(ep.final_state)
    assert ep.utilities[0] + ep.utilities[1] == 0.0
    assert ep.num_plies > 0


def test_alpha_beta_with_heuristic_and_move_order() -> None:
    game = MetrasonGame(CONFIG_PRESETS["tiny_6_hats"])
    env = TurnBasedEnv(game)
    ab = AlphaBetaAgent(
        max_depth=2,
        eval_fn=heuristic_eval,
        move_order_fn=metrason_move_order,
        name="AB-d2",
    )
    rnd = RandomAgent(seed=123)
    ep = env.run_episode({0: ab, 1: rnd}, initial_state=game.initial_state(seed=7))
    assert game.is_terminal(ep.final_state)
    assert len(ab.history_stats) > 0
    assert all(s.nodes_expanded > 0 for s in ab.history_stats)


def test_linear_and_mlp_json_eval_loaders(tmp_path: Path) -> None:
    game = MetrasonGame(CONFIG_PRESETS["proposed_17"])
    state = game.initial_state(seed=1)

    n = len(FEATURE_NAMES)
    lin_path = tmp_path / "linear.json"
    lin_path.write_text(
        json.dumps(
            {
                "model_type": "ridge",
                "feature_names": list(FEATURE_NAMES),
                "mean": [0.0] * n,
                "scale": [1.0] * n,
                "weights": [0.05] * n,
                "intercept": 0.1,
            }
        ),
        encoding="utf-8",
    )
    lin_eval = load_ml_eval(lin_path)
    val = lin_eval(game, state, 0)
    assert -0.99 <= val <= 0.99

    mlp_path = tmp_path / "mlp.json"
    mlp_path.write_text(
        json.dumps(
            {
                "model_type": "mlp",
                "feature_names": list(FEATURE_NAMES),
                "mean": [0.0] * n,
                "scale": [1.0] * n,
                "layers": [
                    {"weights": [[0.01] * 4 for _ in range(n)], "bias": [0.0] * 4, "activation": "tanh"},
                    {"weights": [[0.25] for _ in range(4)], "bias": [0.05], "activation": "identity"},
                ],
            }
        ),
        encoding="utf-8",
    )
    mlp_eval = load_ml_eval(mlp_path)
    mval = mlp_eval(game, state, 0)
    assert -0.99 <= mval <= 0.99
