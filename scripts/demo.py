"""CLI demo entry point for Metrason AI.

Supports:
  --mode cli-human | ab-vs-random | ab-vs-greedy | ab-vs-ab | web
"""

from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from metrason.agents import (
    AlphaBetaAgent,
    HumanAgent,
    MetrasonGreedyAgent,
    RandomAgent,
    heuristic_eval,
    load_ml_eval,
    metrason_move_order,
)
from metrason.core import TurnBasedEnv
from metrason.games.metrason import (
    CONFIG_PRESETS,
    MetrasonGame,
    episode_to_replay_dict,
    render_ascii,
)
from metrason.web import run_server


def _resolve_eval(eval_name: str):
    """Resolve evaluation callable from CLI flag with clean fallback."""
    key = eval_name.lower()
    if key == "auto":
        ridge_path = ROOT / "models" / "ridge_eval_v1.json"
        if ridge_path.exists():
            return load_ml_eval(str(ridge_path)), "ridge"
        return heuristic_eval, "heuristic"
    if key == "heuristic":
        return heuristic_eval, "heuristic"
    model_map = {
        "linear": ROOT / "models" / "linear_eval_v1.json",
        "ridge": ROOT / "models" / "ridge_eval_v1.json",
        "mlp": ROOT / "models" / "mlp_eval_v1.json",
    }
    path = model_map.get(key)
    if path is not None and path.exists():
        return load_ml_eval(str(path)), key
    print(f"[warn] Model '{key}' not found at {path}; falling back to heuristic_eval.")
    return heuristic_eval, "heuristic"


def _summarize_agent_stats(agent: Any) -> dict:
    hist = getattr(agent, "history_stats", None) or []
    if not hist:
        return {"avg_nodes": 0.0, "avg_prunes": 0.0, "avg_ms": 0.0, "moves": 0}
    return {
        "moves": len(hist),
        "avg_nodes": round(float(np.mean([s.nodes_expanded for s in hist])), 1),
        "avg_prunes": round(float(np.mean([s.prunes for s in hist])), 1),
        "avg_ms": round(1000.0 * float(np.mean([s.elapsed_seconds for s in hist])), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Metrason AI interactive & automated demo")
    parser.add_argument(
        "--mode",
        choices=["cli-human", "human-vs-human", "ab-vs-random", "ab-vs-greedy", "ab-vs-ab", "web"],
        default="ab-vs-greedy",
        help="Demo execution mode (default: ab-vs-greedy)",
    )
    parser.add_argument("--preset", default="default_15", help="GameConfig preset name")
    parser.add_argument(
        "--base-width",
        type=int,
        default=None,
        help="Optional override for pyramid base width (e.g., 13, 15, 17, 18, 20)",
    )
    parser.add_argument("--depth", type=int, default=2, help="Alpha-Beta search depth")
    parser.add_argument(
        "--eval",
        dest="eval_name",
        choices=["auto", "heuristic", "linear", "ridge", "mlp"],
        default="auto",
        help="Evaluation function for Alpha-Beta agent",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port for web mode")
    parser.add_argument("--save-replay", default="", help="Optional JSON path to save replay")
    args = parser.parse_args()

    if args.mode == "web":
        run_server(host="127.0.0.1", port=args.port)
        return

    if args.preset not in CONFIG_PRESETS:
        raise SystemExit(f"Unknown preset {args.preset!r}. Available: {list(CONFIG_PRESETS.keys())}")

    eval_fn, resolved_eval = _resolve_eval(args.eval_name)
    cfg = CONFIG_PRESETS[args.preset]
    if args.base_width is not None:
        if args.base_width < 3:
            raise SystemExit("--base-width must be >= 3")
        cfg = dataclasses.replace(cfg, base_width=args.base_width, target_row=None)
    game = MetrasonGame(cfg)
    env = TurnBasedEnv(game)
    players = list(game.players())
    p0, p1 = players[0], players[1]

    ab0 = AlphaBetaAgent(
        max_depth=args.depth,
        eval_fn=eval_fn,
        move_order_fn=metrason_move_order,
        name=f"AlphaBeta-{resolved_eval}(d={args.depth})",
    )

    if args.mode == "cli-human":
        a0 = HumanAgent(name="Human")
        a1 = ab0
    elif args.mode == "human-vs-human":
        a0 = HumanAgent(name="Orange (Human)")
        a1 = HumanAgent(name="Pink (Human)")
    elif args.mode == "ab-vs-random":
        a0 = ab0
        a1 = RandomAgent(seed=args.seed, name="Random")
    elif args.mode == "ab-vs-greedy":
        a0 = ab0
        a1 = MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=args.seed, name="Greedy")
    else:  # ab-vs-ab
        a0 = ab0
        a1 = AlphaBetaAgent(
            max_depth=args.depth,
            eval_fn=heuristic_eval,
            move_order_fn=metrason_move_order,
            name=f"AlphaBeta-heuristic(d={args.depth})",
        )

    print(f"=== Metrason AI Demo | mode={args.mode} | preset={args.preset} | eval={resolved_eval} | depth={args.depth} ===")
    print(f"  Orange (P1): {getattr(a0, 'name', type(a0).__name__)}")
    print(f"  Pink   (P2): {getattr(a1, 'name', type(a1).__name__)}")

    def _on_step(step, g):
        if args.mode == "cli-human":
            print(f"\n--- Ply {step.ply} | {step.player} played {step.action} ({step.elapsed_seconds*1000:.1f} ms) ---")
            print(render_ascii(step.state_after))

    episode = env.run_episode({p0: a0, p1: a1}, on_step=_on_step)

    u0 = float(episode.utilities.get(p0, 0.0))
    u1 = float(episode.utilities.get(p1, 0.0))
    winner = str(p0) if u0 > u1 else (str(p1) if u1 > u0 else "DRAW")
    reason = str(getattr(episode.final_state, "termination_reason", "unknown"))

    s0 = _summarize_agent_stats(a0)
    s1 = _summarize_agent_stats(a1)

    print("\n--- Final Board ---")
    print(render_ascii(episode.final_state))
    print("\n--- Match Summary ---")
    print(f"  Winner             : {winner}")
    print(f"  Termination Reason : {reason}")
    print(f"  Total Plies        : {episode.num_plies}")
    print(f"  P1 Search Stats    : avg_nodes={s0['avg_nodes']}, avg_prunes={s0['avg_prunes']}, avg_time={s0['avg_ms']} ms")
    print(f"  P2 Search Stats    : avg_nodes={s1['avg_nodes']}, avg_prunes={s1['avg_prunes']}, avg_time={s1['avg_ms']} ms")

    if args.save_replay:
        out_path = Path(args.save_replay)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        replay = episode_to_replay_dict(game, episode, agent_names={0: getattr(a0, "name", "P1"), 1: getattr(a1, "name", "P2")})
        out_path.write_text(json.dumps(replay, indent=2), encoding="utf-8")
        print(f"  Replay saved to    : {out_path}")


if __name__ == "__main__":
    main()
