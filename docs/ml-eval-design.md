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

## 3. Feature Engineering & Hand-Crafted Heuristic Baseline

All 20 features (`metrason/games/metrason/features.py`) are normalized, divide-by-zero-safe, and **antisymmetric** with respect to the perspective player `p` (verified automatically in the Rules & Algorithm audit).

We use these **exact same 20 features** in two distinct evaluation functions:
1. **Hand-crafted Heuristic Baseline (`heuristic_eval` in `metrason/agents/heuristic_eval.py`)**: weights chosen manually from domain intuition (no regression) as an interpretable baseline. Terminal states bypass the formula and return exact `game.utility(state, player)` (`+1.0`, `0.0`, or `-1.0`).
2. **Learned Regression Models (`metrason/ml/train_eval.py`)**: `OLS Linear`, `Ridge (α = 1000.0)`, and `MLP (32, 16, tanh)` trained on 45,650 standardized self-play samples to predict the terminal outcome `y ∈ {-1, 0, +1}`.

Hand-crafted formula for non-terminal states:

$$h(s, p) = 0.99 \cdot \tanh\left(0.75 \sum_{i=1}^{20} w_i \cdot \phi_i(s, p)\right)$$

### Complete Feature & Weight Table (Hand-Crafted vs. Learned Regression)

| Feature (`φ_i`) | Definition (from perspective `p` vs `opp = 1 - p`) | Hand-Crafted `w_i` | Learned `OLS` (std.) | Learned `Ridge` (std.) |
|---|---|---:|---:|---:|
| `max_height_diff` | `(h_p - h_opp) / W` | `+0.80` | `+0.08425` | `+0.06559` |
| `top_row_share_diff` | Share of bricks on highest non-empty row belonging to `p` minus `opp` | `+0.45` | `+0.17492` | `+0.06849` |
| `top_row_sole_owner` | `+1` if only `p` occupies highest row, `-1` if only `opp`, else `0` | `+0.35` | `-0.17325` | `-0.04815` |
| `owned_hats_diff` | `(owned_p - owned_opp) / 3` (wall + reserve) | `+1.25` | `+0.02991` | `+0.02947` |
| `wall_hats_diff` | `(wall_p - wall_opp) / 3` | `+0.15` | `+0.02247` | `+0.02124` |
| `reserve_hats_diff` | `(reserve_p - reserve_opp) / 3` | `+0.20` | `+0.01349` | `+0.01489` |
| `brick_count_diff` | `(bricks_p - bricks_opp) / max(1, total_bricks)` | `+0.12` | `-0.07761` | `-0.07264` |
| `center_brick_diff` | Average horizontal center proximity difference in upper rows | `+0.28` | `+0.21588` | `+0.20771` |
| `progress_ratio` | `total_bricks / T(W)` (symmetric game-phase indicator) | `0.00` | `-0.02393` | `-0.01824` |
| `free_hats_remaining` | `num_free_hats / 3` (symmetric phase indicator) | `0.00` | `-0.02192` | `-0.01579` |
| `double_threat_immediate_p` | `1.0` if `p` has a legal immediate 3-hat or double-free-hat win | `+1.40` | `+0.05217` | `+0.04997` |
| `double_threat_immediate_opp` | Symmetric immediate-win indicator for `opp` | `-1.40` | `0.00000` | `0.00000` |
| `hat_win_progress_p` | `1.0` if `p` owns 2 hats and a free hat is immediately reachable | `+0.85` | `-0.00551` | `-0.00435` |
| `hat_win_progress_opp` | Symmetric 2-hat threat indicator for `opp` | `-0.85` | `-0.01180` | `-0.01178` |
| `upper_brick_diff` | Sum of `(row + 1)` weighted brick advantage, normalized by `T(W)` | `+0.40` | `+0.10579` | `+0.10658` |
| `is_to_move` | `+1.0` if `state.to_move == p`, else `-1.0` | `+0.05` | `0.00000` | `0.00000` |
| `parity_advantage` | Approximate parity `(T(W) - total_bricks) mod 2` signed by `is_to_move` | `+0.08` | `-0.01631` | `-0.01554` |
| `margin_hat_threat_p` | `1.0` if `p` can immediately capture a free margin hat | `+0.35` | `+0.00566` | `+0.00520` |
| `margin_hat_threat_opp` | Symmetric margin-capture threat for `opp` | `-0.35` | `0.00000` | `0.00000` |
| `blocked_support_diff` | Upper candidate slots blocked by `p`'s hats minus `opp`'s hats | `+0.22` | `-0.02147` | `-0.01585` |

*Intercepts: OLS = `-0.02751`, Ridge (`α = 1000.0`) = `-0.02751`.*

> **Why three opponent/turn features learned `0.00000` in OLS/Ridge**: Training rows in `metrason/ml/dataset.py` are sampled from the **side-to-move** perspective (`p = state.to_move`), so `is_to_move` is always `+1.0` (zero variance), and immediate move flags for `opp` are always `0.0` while it is `p`'s turn. In contrast, the hand-crafted heuristic keeps non-zero weights on them because it can also be queried from a fixed root MAX perspective during search.

### Move Ordering Heuristic (`metrason_move_order`)
Outside the game-agnostic search loop (`metrason/agents/heuristic_eval.py`), candidate actions are sorted before Alpha-Beta expands them so cutoffs trigger earlier:
1. Immediate double free-hat capture (`+50.0`, only when `allow_double_free_hat_win=True`)
2. Free inside-hat capture (`+30.0`)
3. Free margin-hat capture (`+20.0`)
4. Deploy reserve hat with new brick (`+3.0`)
5. Regular brick placement (higher `row` and closer to row center first)
6. Pick up own wall hat (`-5.0`, lower row first)
7. `PASS` (`-100.0`)

At depth 3 on `proposed_17`, this external move-ordering hook cuts expanded nodes by **3.31×** and runtime by **7.9×** without modifying a single line inside `metrason/search/alpha_beta.py`.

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
