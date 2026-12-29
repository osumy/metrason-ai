"""Run the full Metrason AI benchmark suite and generate publication-grade charts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from metrason.agents import (
    AlphaBetaAgent,
    MetrasonGreedyAgent,
    RandomAgent,
    heuristic_eval,
    load_ml_eval,
    metrason_move_order,
)
from metrason.eval import (
    compute_board_size_analysis,
    compute_pruning_comparison,
    generate_benchmark_charts,
    run_head_to_head,
    run_variant_ablation,
)
from metrason.games.metrason import CONFIG_PRESETS, MetrasonGame


def _safe_ml_eval(filename: str):
    path = ROOT / "models" / filename
    if path.exists():
        return load_ml_eval(str(path)), True
    return heuristic_eval, False


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Metrason AI benchmark suite")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--samples-per-width", type=int, default=16)
    parser.add_argument("--ablation-games", type=int, default=24)
    parser.add_argument("--tourney-games", type=int, default=16)
    parser.add_argument("--output", default=str(ROOT / "results" / "benchmark_results.json"))
    parser.add_argument("--assets-dir", default=str(ROOT / "assets"))
    args = parser.parse_args()

    t0 = time.perf_counter()

    print("1/4 Running board-size analysis (W=5,7,13,15,17,18,19,20)...")
    board_analysis = compute_board_size_analysis(
        widths=(5, 7, 13, 15, 17, 18, 19, 20),
        samples_per_width=args.samples_per_width,
        seed=args.seed,
    )

    print("2/4 Running exact & depth-limited pruning comparison...")
    pruning = compute_pruning_comparison(depths=(1, 2, 3), num_states=5, seed=args.seed)

    print("3/4 Running rule/geometry variant ablation...")
    ablation = run_variant_ablation(num_games=args.ablation_games, seed=args.seed)

    print("4/4 Running color-balanced head-to-head tournament on proposed_17...")
    game = MetrasonGame(CONFIG_PRESETS["proposed_17"])
    lin_eval, has_lin = _safe_ml_eval("linear_eval_v1.json")
    ridge_eval, has_ridge = _safe_ml_eval("ridge_eval_v1.json")
    mlp_eval, has_mlp = _safe_ml_eval("mlp_eval_v1.json")

    matchups = [
        (
            "Greedy vs Random",
            lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s),
            lambda s: RandomAgent(seed=s),
            args.tourney_games,
        ),
        (
            "AB-Heuristic (d=2) vs Random",
            lambda s: AlphaBetaAgent(max_depth=2, eval_fn=heuristic_eval, move_order_fn=metrason_move_order),
            lambda s: RandomAgent(seed=s),
            max(8, args.tourney_games // 2),
        ),
        (
            "AB-Heuristic (d=2) vs Greedy",
            lambda s: AlphaBetaAgent(max_depth=2, eval_fn=heuristic_eval, move_order_fn=metrason_move_order),
            lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s),
            args.tourney_games,
        ),
    ]
    if has_lin:
        matchups.append(
            (
                "AB-Linear (d=2) vs Greedy",
                lambda s: AlphaBetaAgent(max_depth=2, eval_fn=lin_eval, move_order_fn=metrason_move_order),
                lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s),
                args.tourney_games,
            )
        )
    if has_ridge:
        matchups.append(
            (
                "AB-Ridge (d=2) vs Greedy",
                lambda s: AlphaBetaAgent(max_depth=2, eval_fn=ridge_eval, move_order_fn=metrason_move_order),
                lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s),
                args.tourney_games,
            )
        )
        matchups.append(
            (
                "AB-Ridge (d=2) vs AB-Heuristic (d=2)",
                lambda s: AlphaBetaAgent(max_depth=2, eval_fn=ridge_eval, move_order_fn=metrason_move_order),
                lambda s: AlphaBetaAgent(max_depth=2, eval_fn=heuristic_eval, move_order_fn=metrason_move_order),
                max(8, args.tourney_games // 2),
            )
        )
    if has_mlp:
        matchups.append(
            (
                "AB-MLP (d=2) vs Greedy",
                lambda s: AlphaBetaAgent(max_depth=2, eval_fn=mlp_eval, move_order_fn=metrason_move_order),
                lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s),
                args.tourney_games,
            )
        )
    matchups.append(
        (
            "AB-Ordered (d=3) vs Greedy",
            lambda s: AlphaBetaAgent(max_depth=3, eval_fn=heuristic_eval, move_order_fn=metrason_move_order),
            lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s),
            6,
        )
    )

    tournament = []
    for idx, (label, fn_a, fn_b, n_games) in enumerate(matchups):
        print(f"    - {label} ({n_games} games)...")
        res = run_head_to_head(game, fn_a, fn_b, num_games=n_games, seed=args.seed + idx * 307)
        tournament.append({"label": label, "result": res})
        print(
            f"      W/D/L = {res['a_wins']}/{res['draws']}/{res['b_wins']} "
            f"(A win {100*res['a_win_rate']:.1f}%, avg {res['avg_plies']:.1f} plies, "
            f"A nodes={res['a_avg_nodes']:.0f})"
        )

    elapsed = time.perf_counter() - t0
    results = {
        "seed": args.seed,
        "elapsed_seconds": round(elapsed, 2),
        "board_size_analysis": board_analysis,
        "pruning_comparison": pruning,
        "variant_ablation": ablation,
        "tournament": tournament,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    generate_benchmark_charts(results, assets_dir=args.assets_dir)
    print(f"\nBenchmark suite completed in {elapsed:.1f}s.")
    print(f"  JSON saved : {out_path}")
    print(f"  Charts dir : {args.assets_dir}")


if __name__ == "__main__":
    main()
