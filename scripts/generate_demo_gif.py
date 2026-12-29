"""Generate an exciting replay JSON and animated demo GIF for Metrason AI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from metrason.agents import (
    AlphaBetaAgent,
    MetrasonGreedyAgent,
    heuristic_eval,
    load_ml_eval,
    metrason_move_order,
)
from metrason.core import TurnBasedEnv
from metrason.eval import render_game_gif
from metrason.games.metrason import CONFIG_PRESETS, MetrasonGame, episode_to_replay_dict


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Metrason animated demo GIF")
    parser.add_argument("--preset", default="original_15")
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--output-gif", default=str(ROOT / "assets" / "demo.gif"))
    parser.add_argument("--output-replay", default=str(ROOT / "results" / "sample_game_replay.json"))
    parser.add_argument("--frame-ms", type=int, default=320)
    args = parser.parse_args()

    ridge_path = ROOT / "models" / "ridge_eval_v1.json"
    if ridge_path.exists():
        eval_fn = load_ml_eval(str(ridge_path))
        eval_label = "ridge"
    else:
        eval_fn = heuristic_eval
        eval_label = "heuristic"

    game = MetrasonGame(CONFIG_PRESETS[args.preset])
    env = TurnBasedEnv(game)
    players = list(game.players())
    p0, p1 = players[0], players[1]

    # Sample a few seeds and pick a lively game with hat captures / pickups and clean visual pacing
    best_ep = None
    best_score = -1.0
    for seed in (7, 19, 42, 77, 101):
        ab = AlphaBetaAgent(
            max_depth=args.depth,
            eval_fn=eval_fn,
            move_order_fn=metrason_move_order,
            name=f"AlphaBeta-{eval_label}(d={args.depth})",
        )
        greedy = MetrasonGreedyAgent(strategy="balanced", epsilon=0.10, seed=seed, name="Greedy")
        ep = env.run_episode({p0: ab, p1: greedy}, initial_state=game.initial_state(seed=seed))
        hat_actions = sum(1 for s in ep.steps if "HAT" in str(s.action).upper() or str(s.action).startswith(("P(", "H(")))
        # Prefer exciting games around 25-65 plies with hat action
        length_bonus = max(0.0, 65.0 - abs(ep.num_plies - 42))
        score = length_bonus + 8.0 * hat_actions
        if score > best_score:
            best_score = score
            best_ep = ep

    assert best_ep is not None
    replay = episode_to_replay_dict(game, best_ep, agent_names={0: f"AlphaBeta-{eval_label}(d={args.depth})", 1: "Greedy"})

    replay_path = Path(args.output_replay)
    replay_path.parent.mkdir(parents=True, exist_ok=True)
    replay_path.write_text(json.dumps(replay, indent=2), encoding="utf-8")

    gif_path = render_game_gif(
        replay_dict=replay,
        output_path=args.output_gif,
        frame_duration_ms=args.frame_ms,
        max_frames=90,
    )
    print(f"Generated replay : {replay_path} ({best_ep.num_plies} plies)")
    print(f"Generated GIF    : {gif_path} ({Path(gif_path).stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
