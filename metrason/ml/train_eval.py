"""Training, evaluation, and pure-JSON export of Metrason ML evaluation models.

Trains OLS Linear Regression, tuned Ridge Regression, and an MLP Regressor on
game-grouped self-play splits (70/15/15) with zero leakage. Models are saved as
human-readable JSON files (never pickle).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

from metrason.agents import heuristic_eval
from metrason.agents.heuristic_eval import HEURISTIC_WEIGHTS
from metrason.games.metrason import (
    CONFIG_PRESETS,
    FEATURE_NAMES,
    MetrasonGame,
)

from .dataset import generate_self_play_dataset


def _compute_regression_and_sign_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Compute regression and win/loss classification proxy metrics."""
    r2 = float(r2_score(y_true, y_pred))
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))

    # Exclude draws (y == 0) for binary sign accuracy and ROC-AUC
    non_draw = y_true != 0.0
    if np.any(non_draw):
        yt = y_true[non_draw]
        yp = y_pred[non_draw]
        sign_acc = float(np.mean(np.sign(yp) == np.sign(yt)))
        y_bin = (yt > 0.0).astype(int)
        if len(np.unique(y_bin)) == 2:
            auc = float(roc_auc_score(y_bin, yp))
        else:
            auc = 0.5
    else:
        sign_acc = 0.0
        auc = 0.5

    return {
        "r2": round(r2, 5),
        "mae": round(mae, 5),
        "rmse": round(rmse, 5),
        "sign_accuracy": round(sign_acc, 5),
        "auc": round(auc, 5),
    }


def export_linear_model_json(
    path: str | Path,
    model_type: str,
    feature_names: Sequence[str],
    mean: Sequence[float] | np.ndarray,
    scale: Sequence[float] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    intercept: float,
    metrics: Dict[str, Any],
) -> Path:
    """Export a standardized linear/ridge regression model to pure JSON."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": "metrason_eval_v1",
        "model_type": str(model_type),
        "feature_names": [str(f) for f in feature_names],
        "mean": [float(v) for v in mean],
        "scale": [float(v) if float(v) != 0.0 else 1.0 for v in scale],
        "weights": [float(v) for v in weights],
        "intercept": float(intercept),
        "metrics": metrics,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


def export_mlp_model_json(
    path: str | Path,
    feature_names: Sequence[str],
    mean: Sequence[float] | np.ndarray,
    scale: Sequence[float] | np.ndarray,
    coefs: Sequence[np.ndarray],
    intercepts: Sequence[np.ndarray],
    activation: str,
    metrics: Dict[str, Any],
) -> Path:
    """Export a standardized MLPRegressor model to pure JSON."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    layers = []
    num_layers = len(coefs)
    for i, (coef, bias) in enumerate(zip(coefs, intercepts)):
        layer_act = str(activation) if i < num_layers - 1 else "identity"
        # sklearn stores weights as (n_in, n_out); LinearModelEval expects (n_out, n_in).
        weights_out_in = [[float(x) for x in row] for row in np.asarray(coef).T]
        layers.append(
            {
                "weights": weights_out_in,
                "bias": [float(b) for b in bias],
                "activation": layer_act,
            }
        )
    payload = {
        "format": "metrason_eval_v1",
        "model_type": "mlp",
        "feature_names": [str(f) for f in feature_names],
        "mean": [float(v) for v in mean],
        "scale": [float(v) if float(v) != 0.0 else 1.0 for v in scale],
        "layers": layers,
        "metrics": metrics,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


def _plot_model_comparison(
    model_metrics: Dict[str, Dict[str, float]],
    feature_names: Sequence[str],
    ridge_weights: np.ndarray,
    output_path: Path,
) -> Path:
    """Generate publication-quality 2-panel ML model comparison chart."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.edgecolor": "#cbd5e1",
            "axes.linewidth": 0.9,
        }
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.2), dpi=160)
    fig.patch.set_facecolor("#ffffff")

    # Left panel: Test metrics grouped bar chart
    labels = list(model_metrics.keys())
    x = np.arange(len(labels))
    bar_w = 0.24

    r2_vals = [model_metrics[k]["r2"] for k in labels]
    mae_vals = [model_metrics[k]["mae"] for k in labels]
    acc_vals = [model_metrics[k]["sign_accuracy"] for k in labels]

    b1 = ax1.bar(x - bar_w, r2_vals, width=bar_w, label="R² (↑)", color="#2563eb", edgecolor="none")
    b2 = ax1.bar(x, mae_vals, width=bar_w, label="MAE (↓)", color="#f97316", edgecolor="none")
    b3 = ax1.bar(x + bar_w, acc_vals, width=bar_w, label="Sign Acc. (↑)", color="#10b981", edgecolor="none")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            va = "bottom" if h >= 0 else "top"
            offset = 0.015 if h >= 0 else -0.02
            ax1.text(
                bar.get_x() + bar.get_width() / 2.0,
                h + offset,
                f"{h:.2f}",
                ha="center",
                va=va,
                fontsize=7.2,
                color="#334155",
                fontweight="bold",
            )

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9, fontweight="bold", color="#1e293b")
    ax1.set_title("Test-Set Evaluation Accuracy (Grouped Split)", fontsize=11.5, fontweight="bold", color="#0f172a", pad=12)
    ax1.set_ylabel("Metric Value", fontsize=9.5, color="#334155")
    ax1.axhline(0.0, color="#64748b", linewidth=0.8)
    ax1.grid(axis="y", linestyle="--", alpha=0.4, color="#94a3b8")
    ax1.set_axisbelow(True)
    ax1.set_ylim(-0.08, 1.02)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(
        frameon=True,
        facecolor="#f8fafc",
        edgecolor="#e2e8f0",
        fontsize=8.3,
        loc="upper right",
        ncol=3,
    )

    # Right panel: Top 12 standardized Ridge feature weights
    order = np.argsort(np.abs(ridge_weights))[::-1][:12][::-1]
    top_names = [feature_names[i] for i in order]
    top_vals = [float(ridge_weights[i]) for i in order]
    colors = ["#16a34a" if v >= 0 else "#dc2626" for v in top_vals]

    y_pos = np.arange(len(top_names))
    ax2.barh(y_pos, top_vals, color=colors, height=0.68, alpha=0.92)
    ax2.axvline(0.0, color="#475569", linewidth=0.9)
    for idx, val in enumerate(top_vals):
        pad = 0.008 if val >= 0 else -0.008
        ha = "left" if val >= 0 else "right"
        ax2.text(val + pad, idx, f"{val:+.3f}", va="center", ha=ha, fontsize=7.6, color="#1e293b")

    min_w = min(top_vals)
    max_w = max(top_vals)
    ax2.set_xlim(min(-0.05, min_w * 1.38), max(0.05, max_w * 1.24))
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(top_names, fontsize=8.4, color="#1e293b")
    ax2.set_xlabel("Standardized Ridge Weight", fontsize=9.5, color="#334155")
    ax2.set_title("Top 12 Learned Feature Weights (Ridge)", fontsize=11.5, fontweight="bold", color="#0f172a", pad=12)
    ax2.grid(axis="x", linestyle="--", alpha=0.4, color="#94a3b8")
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout(pad=2.0)
    fig.savefig(output_path, bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)
    return output_path


def _evaluate_heuristic_baseline(
    X_test: np.ndarray,
    y_test: np.ndarray,
    feature_names: Sequence[str],
) -> Dict[str, float]:
    """Evaluate the exact hand-crafted heuristic_eval formula on the test feature matrix."""
    weights = np.asarray(HEURISTIC_WEIGHTS, dtype=np.float64)
    if weights.shape[0] != X_test.shape[1]:
        raise ValueError(
            f"HEURISTIC_WEIGHTS length ({weights.shape[0]}) != feature count ({X_test.shape[1]})."
        )
    raw = X_test @ weights
    y_pred = 0.99 * np.tanh(raw * 0.75)
    return _compute_regression_and_sign_metrics(y_test, y_pred)


def train_and_evaluate(
    config_name: str = "proposed_17",
    num_games: int = 1600,
    seed: int = 42,
    output_dir: str = "models",
    assets_dir: str = "assets",
) -> dict:
    """Generate self-play data, train OLS/Ridge/MLP evaluators, and export JSON + charts."""
    if config_name not in CONFIG_PRESETS:
        raise ValueError(f"Unknown config_name {config_name!r}; expected one of {list(CONFIG_PRESETS.keys())}")

    config = CONFIG_PRESETS[config_name]
    print(f"Generating self-play dataset for '{config_name}' ({num_games} games, seed={seed})...")
    X, y_outcome, y_margin, game_ids, data_meta = generate_self_play_dataset(
        config=config,
        num_games=num_games,
        seed=seed,
        sample_every=2,
    )

    if len(X) < 50:
        raise RuntimeError(f"Too few samples generated ({len(X)}); increase num_games.")

    # 70% train / 15% val / 15% test grouped by game_id (zero data leakage)
    gss_outer = GroupShuffleSplit(n_splits=1, test_size=0.30, random_state=seed)
    train_idx, temp_idx = next(gss_outer.split(X, y_outcome, groups=game_ids))

    gss_inner = GroupShuffleSplit(n_splits=1, test_size=0.50, random_state=seed + 1)
    val_rel, test_rel = next(gss_inner.split(X[temp_idx], y_outcome[temp_idx], groups=game_ids[temp_idx]))
    val_idx = temp_idx[val_rel]
    test_idx = temp_idx[test_rel]

    # Verify zero game overlap
    train_games = set(game_ids[train_idx].tolist())
    val_games = set(game_ids[val_idx].tolist())
    test_games = set(game_ids[test_idx].tolist())
    assert train_games.isdisjoint(val_games), "Data leakage between train and val!"
    assert train_games.isdisjoint(test_games), "Data leakage between train and test!"
    assert val_games.isdisjoint(test_games), "Data leakage between val and test!"

    # Fit StandardScaler strictly on train split
    scaler = StandardScaler()
    X_train = scaler.fit_transform(X[train_idx])
    X_val = scaler.transform(X[val_idx])
    X_test = scaler.transform(X[test_idx])

    y_train, y_val, y_test = y_outcome[train_idx], y_outcome[val_idx], y_outcome[test_idx]
    ym_train, ym_test = y_margin[train_idx], y_margin[test_idx]

    # 1. Ordinary Least Squares (LinearRegression)
    ols = LinearRegression()
    ols.fit(X_train, y_train)
    ols_val_metrics = _compute_regression_and_sign_metrics(y_val, ols.predict(X_val))
    ols_test_metrics = _compute_regression_and_sign_metrics(y_test, ols.predict(X_test))

    # Optional comparison: OLS trained on height_margin target
    ols_margin = LinearRegression()
    ols_margin.fit(X_train, ym_train)
    ols_margin_vs_margin = _compute_regression_and_sign_metrics(ym_test, ols_margin.predict(X_test))

    # 2. Ridge Regression (tune alpha on validation split across log grid)
    candidate_alphas = [round(float(a), 2) for a in np.logspace(0, 4, 9)]
    best_alpha = 10.0
    best_val_r2 = -float("inf")
    ridge_tuning: Dict[str, Dict[str, float]] = {}
    best_ridge: Ridge | None = None

    for alpha in candidate_alphas:
        model = Ridge(alpha=alpha, random_state=seed)
        model.fit(X_train, y_train)
        val_m = _compute_regression_and_sign_metrics(y_val, model.predict(X_val))
        ridge_tuning[str(alpha)] = val_m
        if val_m["r2"] > best_val_r2:
            best_val_r2 = val_m["r2"]
            best_alpha = alpha
            best_ridge = model

    assert best_ridge is not None
    ridge_val_metrics = _compute_regression_and_sign_metrics(y_val, best_ridge.predict(X_val))
    ridge_test_metrics = _compute_regression_and_sign_metrics(y_test, best_ridge.predict(X_test))

    # 3. Deeper nonlinear comparison: MLPRegressor
    mlp = MLPRegressor(
        hidden_layer_sizes=(32, 16),
        activation="tanh",
        max_iter=300,
        early_stopping=True,
        random_state=seed,
    )
    mlp.fit(X_train, y_train)
    mlp_val_metrics = _compute_regression_and_sign_metrics(y_val, mlp.predict(X_val))
    mlp_test_metrics = _compute_regression_and_sign_metrics(y_test, mlp.predict(X_test))

    # 4. Heuristic baseline reference on test split (kept callable import verified)
    _ = heuristic_eval
    heur_test_metrics = _evaluate_heuristic_baseline(X[test_idx], y_test, FEATURE_NAMES)

    # Export pure-JSON models
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    export_linear_model_json(
        out_dir / "linear_eval_v1.json",
        model_type="linear",
        feature_names=FEATURE_NAMES,
        mean=scaler.mean_,
        scale=scaler.scale_,
        weights=ols.coef_,
        intercept=float(ols.intercept_),
        metrics={"val": ols_val_metrics, "test": ols_test_metrics},
    )
    export_linear_model_json(
        out_dir / "ridge_eval_v1.json",
        model_type="ridge",
        feature_names=FEATURE_NAMES,
        mean=scaler.mean_,
        scale=scaler.scale_,
        weights=best_ridge.coef_,
        intercept=float(best_ridge.intercept_),
        metrics={
            "alpha": best_alpha,
            "val": ridge_val_metrics,
            "test": ridge_test_metrics,
            "alpha_tuning": ridge_tuning,
        },
    )
    export_mlp_model_json(
        out_dir / "mlp_eval_v1.json",
        feature_names=FEATURE_NAMES,
        mean=scaler.mean_,
        scale=scaler.scale_,
        coefs=mlp.coefs_,
        intercepts=mlp.intercepts_,
        activation="tanh",
        metrics={"val": mlp_val_metrics, "test": mlp_test_metrics, "n_iter": int(mlp.n_iter_)},
    )

    # Rank top positive / negative feature weights (Ridge)
    weight_pairs = [
        {"feature": str(name), "weight": round(float(w), 5)}
        for name, w in zip(FEATURE_NAMES, best_ridge.coef_)
    ]
    top_positive = sorted(weight_pairs, key=lambda d: d["weight"], reverse=True)[:8]
    top_negative = sorted(weight_pairs, key=lambda d: d["weight"])[:8]

    # Generate comparison chart
    chart_path = _plot_model_comparison(
        model_metrics={
            "Heuristic\n(proxy)": heur_test_metrics,
            "OLS\nLinear": ols_test_metrics,
            f"Ridge\n(α={best_alpha:g})": ridge_test_metrics,
            "MLP\n(32,16)": mlp_test_metrics,
        },
        feature_names=FEATURE_NAMES,
        ridge_weights=best_ridge.coef_,
        output_path=Path(assets_dir) / "eval_model_comparison.png",
    )

    summary = {
        "config_name": config_name,
        "dataset": data_meta,
        "splits": {
            "train_samples": int(len(train_idx)),
            "val_samples": int(len(val_idx)),
            "test_samples": int(len(test_idx)),
            "train_games": int(len(train_games)),
            "val_games": int(len(val_games)),
            "test_games": int(len(test_games)),
        },
        "models": {
            "heuristic_proxy": {"test": heur_test_metrics},
            "linear_ols": {"val": ols_val_metrics, "test": ols_test_metrics},
            "ridge": {
                "best_alpha": best_alpha,
                "alpha_tuning": ridge_tuning,
                "val": ridge_val_metrics,
                "test": ridge_test_metrics,
            },
            "mlp": {
                "hidden_layer_sizes": [32, 16],
                "activation": "tanh",
                "n_iter": int(mlp.n_iter_),
                "val": mlp_val_metrics,
                "test": mlp_test_metrics,
            },
            "ols_height_margin_target": {"test_on_margin": ols_margin_vs_margin},
        },
        "top_positive_weights": top_positive,
        "top_negative_weights": top_negative,
        "artifacts": {
            "linear_model": str(out_dir / "linear_eval_v1.json"),
            "ridge_model": str(out_dir / "ridge_eval_v1.json"),
            "mlp_model": str(out_dir / "mlp_eval_v1.json"),
            "chart": str(chart_path),
        },
    }

    summary_path = out_dir / "ml_training_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
