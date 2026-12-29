"""Self-play dataset generation for Metrason ML evaluation training.

Generates non-leaking, game-grouped feature matrices from diverse self-play
matchups using the exact ``MetrasonFeatureExtractor`` representation.
"""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from metrason.agents import MetrasonGreedyAgent, RandomAgent
from metrason.core import TurnBasedEnv
from metrason.games.metrason import (
    FEATURE_NAMES,
    GameConfig,
    MetrasonFeatureExtractor,
    MetrasonGame,
)

DEFAULT_MIX: Dict[str, float] = {
    "random_vs_random": 0.30,
    "random_vs_greedy": 0.35,
    "greedy_vs_greedy": 0.25,
    "greedy_eps_vs_greedy_eps": 0.10,
}


def _player_int(player) -> int:
    """Normalize a Player enum or int to 0/1."""
    if hasattr(player, "value"):
        return int(player.value)
    return int(player)


def _outcome_for_player(winner, perspective_player: int) -> float:
    """Return +1.0 for win, 0.0 for draw, -1.0 for loss from perspective."""
    if winner is None:
        return 0.0
    w = _player_int(winner)
    return 1.0 if w == perspective_player else -1.0


def _height_margin_for_player(state, perspective_player: int) -> float:
    """Compute final height margin (own - opponent) from perspective."""
    heights = getattr(state, "max_heights", None)
    if heights is not None and len(heights) >= 2:
        return float(heights[perspective_player] - heights[1 - perspective_player])
    # Fallback via max_height method if available
    fn = getattr(state, "player_max_height", None)
    if callable(fn):
        return float(fn(perspective_player) - fn(1 - perspective_player))
    return 0.0


def _build_agents(matchup: str, rng: np.random.Generator):
    """Instantiate a pair of agents for a given matchup type."""
    s0 = int(rng.integers(0, 2**31 - 1))
    s1 = int(rng.integers(0, 2**31 - 1))

    if matchup == "random_vs_random":
        return RandomAgent(seed=s0), RandomAgent(seed=s1)
    if matchup == "random_vs_greedy":
        a_rand = RandomAgent(seed=s0)
        a_greedy = MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s1)
        if rng.random() < 0.5:
            return a_rand, a_greedy
        return a_greedy, a_rand
    if matchup == "greedy_vs_greedy":
        return (
            MetrasonGreedyAgent(strategy="balanced", epsilon=0.05, seed=s0),
            MetrasonGreedyAgent(strategy="balanced", epsilon=0.05, seed=s1),
        )
    if matchup == "greedy_eps_vs_greedy_eps":
        return (
            MetrasonGreedyAgent(strategy="balanced", epsilon=0.25, seed=s0),
            MetrasonGreedyAgent(strategy="balanced", epsilon=0.25, seed=s1),
        )
    raise ValueError(f"Unknown matchup type: {matchup!r}")


def _run_single_episode(env: TurnBasedEnv, game: MetrasonGame, agent0, agent1):
    """Run one episode via TurnBasedEnv, returning (states, final_state, utilities, reason)."""
    players = list(game.players())
    p0, p1 = players[0], players[1]
    episode = env.run_episode({p0: agent0, p1: agent1})
    states = [step.state_after for step in episode.steps]
    final_state = episode.final_state
    utilities = episode.utilities
    reason = getattr(final_state, "termination_reason", None)
    if reason is None and hasattr(game, "termination_reason"):
        try:
            reason = game.termination_reason(final_state)
        except Exception:
            reason = "unknown"
    return states, final_state, utilities, str(reason or "unknown"), players


def generate_self_play_dataset(
    config: GameConfig,
    num_games: int = 2000,
    seed: int = 42,
    sample_every: int = 2,
    mix: Optional[Dict[str, float]] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict]:
    """Generate a game-grouped self-play dataset for evaluation function training.

    Args:
        config: Metrason ``GameConfig`` to simulate.
        num_games: Number of self-play games to run.
        seed: Random seed for reproducible game generation.
        sample_every: Subsample every Nth non-terminal ply per game.
        mix: Mapping of matchup name to sampling probability.

    Returns:
        Tuple ``(X, y_outcome, y_margin, game_ids, metadata)`` where:
        - ``X``: float64 feature matrix of shape ``(N, len(FEATURE_NAMES))``.
        - ``y_outcome``: float64 terminal outcome ``{+1.0, 0.0, -1.0}`` from
          ``state.to_move`` perspective.
        - ``y_margin``: float64 final height margin from ``state.to_move`` perspective.
        - ``game_ids``: int64 game index per row for leak-free grouped splitting.
        - ``metadata``: summary dictionary of dataset composition and timing.
    """
    active_mix = dict(mix if mix is not None else DEFAULT_MIX)
    matchup_names = list(active_mix.keys())
    weights = np.array([float(active_mix[k]) for k in matchup_names], dtype=np.float64)
    total_w = weights.sum()
    if total_w <= 0:
        raise ValueError("mix weights must sum to a positive number")
    probs = weights / total_w

    rng = np.random.default_rng(seed)
    game = MetrasonGame(config)
    env = TurnBasedEnv(game)
    extractor = MetrasonFeatureExtractor()

    features_list: List[List[float]] = []
    outcomes_list: List[float] = []
    margins_list: List[float] = []
    game_ids_list: List[int] = []

    matchup_counts: Dict[str, int] = {k: 0 for k in matchup_names}
    outcome_counts = {"p0_win": 0, "p1_win": 0, "draw": 0}
    reason_counts: Dict[str, int] = {}

    t0 = time.perf_counter()
    step_stride = max(1, int(sample_every))

    for game_id in range(num_games):
        matchup = str(rng.choice(matchup_names, p=probs))
        matchup_counts[matchup] += 1
        agent0, agent1 = _build_agents(matchup, rng)

        states, final_state, utilities, reason, players = _run_single_episode(env, game, agent0, agent1)
        p0, p1 = players[0], players[1]
        u0 = float(utilities.get(p0, 0.0))
        u1 = float(utilities.get(p1, 0.0))

        if u0 > u1:
            outcome_counts["p0_win"] += 1
        elif u1 > u0:
            outcome_counts["p1_win"] += 1
        else:
            outcome_counts["draw"] += 1
        reason_key = str(reason or "unknown")
        reason_counts[reason_key] = reason_counts.get(reason_key, 0) + 1

        # Sample non-terminal states along the trajectory with a game-specific phase offset
        phase_offset = int(rng.integers(0, step_stride)) if step_stride > 1 else 0
        for idx, state in enumerate(states):
            if game.is_terminal(state):
                continue
            if idx % step_stride != phase_offset:
                continue
            perspective_obj = game.to_move(state)
            perspective = _player_int(perspective_obj)
            outcome_val = float(utilities.get(perspective_obj, 0.0))
            feat = extractor.extract(state, perspective_obj)
            features_list.append(feat)
            outcomes_list.append(outcome_val)
            margins_list.append(_height_margin_for_player(final_state, perspective))
            game_ids_list.append(game_id)

        if (game_id + 1) % 250 == 0 or (game_id + 1) == num_games:
            elapsed = time.perf_counter() - t0
            rate = (game_id + 1) / max(elapsed, 1e-6)
            print(
                f"  [dataset] {game_id + 1:>4d}/{num_games} games | "
                f"{len(features_list):>6d} samples | {rate:.1f} games/s | {elapsed:.1f}s"
            )

    X = np.asarray(features_list, dtype=np.float64)
    y_outcome = np.asarray(outcomes_list, dtype=np.float64)
    y_margin = np.asarray(margins_list, dtype=np.float64)
    game_ids = np.asarray(game_ids_list, dtype=np.int64)

    elapsed_total = time.perf_counter() - t0
    metadata = {
        "config_name": getattr(config, "name", "custom"),
        "width": getattr(config, "base_width", None),
        "num_games": int(num_games),
        "num_samples": int(len(X)),
        "num_features": int(X.shape[1]) if X.ndim == 2 else len(FEATURE_NAMES),
        "feature_names": list(FEATURE_NAMES),
        "sample_every": int(step_stride),
        "seed": int(seed),
        "mix": {k: float(v) for k, v in active_mix.items()},
        "matchup_counts": matchup_counts,
        "outcome_counts": outcome_counts,
        "termination_reasons": reason_counts,
        "elapsed_seconds": round(elapsed_total, 3),
    }
    return X, y_outcome, y_margin, game_ids, metadata
