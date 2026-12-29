"""Run the Metrason ML evaluation training pipeline and print summary metrics."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from metrason.ml import train_and_evaluate


def main() -> None:
    parser = argparse.ArgumentParser(description="Train ML evaluation models for Metrason AI")
    parser.add_argument("--preset", default="proposed_17", help="Board config preset")
    parser.add_argument("--games", type=int, default=1600, help="Number of self-play games")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--output-dir", default=str(ROOT / "models"), help="Model output directory")
    parser.add_argument("--assets-dir", default=str(ROOT / "assets"), help="Chart output directory")
    args = parser.parse_args()

    summary = train_and_evaluate(
        config_name=args.preset,
        num_games=args.games,
        seed=args.seed,
        output_dir=args.output_dir,
        assets_dir=args.assets_dir,
    )

    print("\n=== ML Evaluation Training Summary (Test Split, Grouped by Game) ===")
    print(
        f"Dataset: {summary['dataset']['num_games']} games | "
        f"{summary['dataset']['num_samples']} samples | "
        f"{summary['dataset']['num_features']} features"
    )
    print(f"{'Model':<22} {'R²':>8} {'MAE':>8} {'RMSE':>8} {'SignAcc':>9} {'AUC':>8}")
    print("-" * 68)
    for label, key in [
        ("Heuristic (proxy)", "heuristic_proxy"),
        ("OLS Linear", "linear_ols"),
        (f"Ridge (a={summary['models']['ridge']['best_alpha']:g})", "ridge"),
        ("MLP (32,16 tanh)", "mlp"),
    ]:
        m = summary["models"][key]["test"]
        print(
            f"{label:<22} {m['r2']:>8.4f} {m['mae']:>8.4f} {m['rmse']:>8.4f} "
            f"{m['sign_accuracy']:>9.4f} {m['auc']:>8.4f}"
        )

    print("\nTop Positive Ridge Weights:")
    for item in summary["top_positive_weights"][:5]:
        print(f"  + {item['feature']:<28} {item['weight']:+.4f}")

    print("\nTop Negative Ridge Weights:")
    for item in summary["top_negative_weights"][:5]:
        print(f"  - {item['feature']:<28} {item['weight']:+.4f}")

    print("\nSaved artifacts:")
    for k, v in summary["artifacts"].items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
