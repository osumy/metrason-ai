# Machine-Learning Evaluation Function Design (`Eval`)

This document describes the design, training pipeline, validation methodology, feature engineering, and empirical interpretation of the learned value functions used by depth-limited Alpha-Beta search (`H-MINIMAX`) on `proposed_17`.

---

## 1. Motivation

On a base-`17` pyramid (`T(17) = 153` brick slots), exhaustive Minimax/Alpha-Beta search to terminal states is computationally infeasible. Following the course methodology (Russell & Norvig §5.4.2 + regression-based value approximation), we:

1. Generate thousands of self-play games between diverse fast agents (`Random`, `Greedy`, `Epsilon-Greedy`).
2. Extract a **perspective-symmetric** 20-dimensional feature vector `φ(s, p)` from sampled midgame and endgame states.
3. Fit an **OLS Linear Regression** model (primary course method), a tuned **Ridge Regression** model, and a compact **MLP `(32, 16, tanh)`** regressor to predict terminal game outcome `y ∈ {-1, 0, +1}`.
4. Export weights to **pure JSON** (`models/*.json`) so the search agent runs with zero runtime dependency on `numpy` or `scikit-learn` (and zero `pickle` security risk).

---

## 2. Dataset Generation & Leakage-Free Splitting

Generated via `python -m scripts.run_training --games 1600` (`metrason/ml/dataset.py`):

| Property | Value |
|---|---|
| Config preset | `proposed_17` (`W=17`, 3 hats, symmetric center-race) |
| Total games | **1,600** (generated in **25.13 s**, ~63.9 games/s) |
| Total sampled states | **45,650** (sampled every 2 plies) |
| Matchup mix | Random vs Random (497), Random vs Greedy (536), Greedy vs Greedy (395), Greedy-ε vs Greedy-ε (172) |
| Outcome balance | Player 0 wins: **727** (45.4%), Player 1 wins: **713** (44.6%), Draws: **160** (10.0%) |
| Termination breakdown | `double_free_hat`: 941, `highest_row`: 281, `pass_draw`: 153, `pass_highest_row`: 113, `all_hats`: 105, `draw_highest_row`: 7 |

### Grouped Train / Validation / Test Split
Because consecutive states from the same game share strongly correlated boards and identical terminal labels, a naive random row split would cause severe **data leakage**. We split strictly by `game_id` using `GroupShuffleSplit`:

- **Train**: 1,120 games (**32,315** samples) — `StandardScaler` fit **exclusively** on this split.
- **Validation**: 240 games (**6,675** samples) — used for Ridge `α` selection and MLP early stopping.
- **Test**: 240 games (**6,660** samples) — held out for final reporting.

---

## 3. Feature Engineering (`metrason/games/metrason/features.py`)

All 20 features are normalized, divide-by-zero-safe, and **antisymmetric** with respect to the perspective player `p` (verified automatically in the Rules & Algorithm audit).

| Feature | Definition (from perspective `p` vs `opp = 1 - p`) |
|---|---|
| `max_height_diff` | `(h_p - h_opp) / W` |
| `top_row_share_diff` | Share of bricks on highest non-empty row belonging to `p` minus `opp` |
| `top_row_sole_owner` | `+1` if only `p` occupies highest row, `-1` if only `opp`, else `0` |
| `owned_hats_diff` | `(owned_p - owned_opp) / 3` (wall + reserve) |
| `wall_hats_diff` | `(wall_p - wall_opp) / 3` |
| `reserve_hats_diff` | `(reserve_p - reserve_opp) / 3` |
| `brick_count_diff` | `(bricks_p - bricks_opp) / max(1, total_bricks)` |
| `center_brick_diff` | Average horizontal center proximity difference in upper rows |
| `progress_ratio` | `total_bricks / T(W)` (symmetric game-phase indicator) |
| `free_hats_remaining` | `num_free_hats / 3` (symmetric phase indicator) |
| `double_threat_immediate_p` | `1.0` if `p` has a legal immediate 3-hat or double-free-hat win |
| `double_threat_immediate_opp` | Symmetric immediate-win indicator for `opp` |
| `hat_win_progress_p` | `1.0` if `p` owns 2 hats and a free hat is immediately reachable |
| `hat_win_progress_opp` | Symmetric 2-hat threat indicator for `opp` |
| `upper_brick_diff` | Sum of `(row + 1)` weighted brick advantage, normalized by `T(W)` |
| `is_to_move` | `+1.0` if `state.to_move == p`, else `-1.0` |
| `parity_advantage` | Approximate parity `(T(W) - total_bricks) mod 2` signed by `is_to_move` |
| `margin_hat_threat_p` | `1.0` if `p` can immediately capture a free margin hat |
| `margin_hat_threat_opp` | Symmetric margin-capture threat for `opp` |
| `blocked_support_diff` | Upper candidate slots blocked by `p`'s hats minus `opp`'s hats |

---

## 4. Model Comparison (Held-Out Test Split)

All models output values clipped to `[-0.99, 0.99]` during search so exact terminal payoffs (`±1.0`) always dominate heuristic estimates.

| Model | Test R² (↑) | Test MAE (↓) | Test RMSE (↓) | Sign Acc. (↑) | ROC-AUC (↑) |
|---|---:|---:|---:|---:|---:|
| **Heuristic (`HEURISTIC_WEIGHTS`, exact)** | `0.04992` | `0.71618` | `0.87024` | `65.75%` | `0.73908` |
| **OLS Linear Regression** | **`0.20535`** | `0.69967` | **`0.79588`** | `65.86%` | `0.76869` |
| **Ridge Regression (`α = 1000.0`)** | `0.20491` | `0.70180` | `0.79610` | `66.09%` | **`0.76964`** |
| **MLP `(32, 16, tanh)`** | `0.20398` | **`0.67784`** | `0.79656` | **`67.78%`** | `0.76594` |

> **Ridge Regularization Grid**: Tuned over `np.logspace(0, 4, 9)` (`1.0` to `10000.0`) on the validation split. Validation R² peaked at **`α = 1000.0`** (`val R² = 0.11762`), cleanly differentiating Ridge from OLS.

![Model Comparison and Top Learned Ridge Weights](../assets/eval_model_comparison.png)

---

## 5. Weight Interpretability & Key Finding

Top standardized Ridge weights (`models/ridge_eval_v1.json`):

- **Strongest positive predictors**:
  - `center_brick_diff`: **`+0.2077`** (controlling the center pyramid column dominates winning odds under `symmetric_center_race`!)
  - `upper_brick_diff`: **`+0.1066`** (higher weighted brick mass builds climb momentum)
  - `top_row_share_diff`: **`+0.0685`** & `max_height_diff`: **`+0.0656`**
  - `double_threat_immediate_p`: **`+0.0500`**
  - `owned_hats_diff`: **`+0.0295`**, `wall_hats_diff`: **`+0.0212`**, `reserve_hats_diff`: **`+0.0149`**
- **Notable negative coefficients**:
  - `brick_count_diff`: **`-0.0726`** (classic collinearity artifact with `upper_brick_diff` + `center_brick_diff`: holding raw extra bricks low on the ground row without central/upper presence signals weaker tempo)
  - `top_row_sole_owner`: **`-0.0482`** (partial collinearity offset with `top_row_share_diff` and `max_height_diff`)

### Distribution Shift Lesson (Offline Fit vs. Online Play)
Although OLS/Ridge/MLP beat the hand-crafted heuristic on **offline test R², MAE, RMSE, Sign Accuracy, and ROC-AUC** — and all three crush `Greedy` **16–0–0 (100%)** inside Alpha-Beta search — the hand-crafted heuristic outperformed `AB-Ridge (d=2)` in direct 116-ply head-to-head play (**5–0–3**). This illustrates a classic game-AI phenomenon: **self-play distribution shift**. Random/Greedy training games end early via the center-race bomb (`941 / 1600` games), so the regression assigns strong weight to `center_brick_diff` and modest weight to rare late-game `owned_hats_diff` and blocking features that decide deep Alpha-Beta-vs-Alpha-Beta endgames.

A natural next iteration (DAgger / iterated self-play) would generate additional training episodes from `AB(d=2)` vs `AB(d=2)` self-play and re-fit the regression weights.

---

## 6. Pure-JSON Verification

Numerical parity between `scikit-learn` predictions and our pure-stdlib `LinearModelEval` (`metrason/agents/ml_eval.py`) was verified across 500 random unclipped feature vectors:

| Exported Model | Max Absolute Error vs. `scikit-learn` |
|---|---:|
| `models/linear_eval_v1.json` | `8.882e-16` |
| `models/ridge_eval_v1.json` | `8.882e-16` |
| `models/mlp_eval_v1.json` | `1.110e-15` |

All three match to IEEE-754 float64 machine precision.
