# Execution & Performance Evaluation Report

All results below are reproduced by `python -m scripts.run_benchmarks` (seed `42`, total runtime **14.76 s**) and saved in [`results/benchmark_results.json`](../results/benchmark_results.json).

---

## 1. Board Size & Parity Analysis (`W = 5` to `20`)

Measured across 16 Random-vs-Random episodes per width (`compute_board_size_analysis`):

| Base Width `W` | Total Bricks `T(W)` | Parity | Hatless Last-Brick Winner | Initial Branching | Avg Midgame Branching | Avg Plies | P1 Win % | P2 Win % | Draw % |
|---:|---:|---|---|---:|---:|---:|---:|---:|---:|
| 5 | 15 | Odd | P1 (Orange) | 5 | 2.45 | 11.50 | 18.8% | 31.2% | 50.0% |
| 7 | 28 | Even | P2 (Pink) | 7 | 3.59 | 17.69 | 12.5% | 62.5% | 25.0% |
| 13 | 91 | Odd | P1 (Orange) | 13 | 6.48 | 61.38 | 37.5% | 43.8% | 18.8% |
| 15 | 120 | Even | P2 (Pink) | 15 | 7.56 | 76.19 | 56.2% | 43.8% | 0.0% |
| **17** | **153** | **Odd** | **P1 (Orange)** | **17** | **8.19** | **110.44** | **43.8%** | **31.2%** | **25.0%** |
| 18 | 171 | Odd | P1 (Orange) | 18 | 8.42 | 119.19 | 50.0% | 43.8% | 6.2% |
| 19 | 190 | Even | P2 (Pink) | 19 | 9.62 | 123.12 | 37.5% | 50.0% | 12.5% |
| 20 | 210 | Even | P2 (Pink) | 20 | 9.12 | 162.69 | 43.8% | 37.5% | 18.8% |

**Takeaway**: Midgame branching factor grows smoothly with `W` (from `2.45` at `W=5` to `8.19` at `W=17` and `9.12` at `W=20`), while full episode length grows from `11.5` to `110.4`–`162.7` plies. `W = 17` hits the sweet spot inside the recommended `17–20` range: deep enough to necessitate cutoff search + `eval_fn`, yet fast enough for high-throughput self-play training.

![Board Size Analysis](../assets/board_size_analysis.png)

---

## 2. Exact Verification & Pruning Efficiency

### 2.1 Exact Search Equivalence on `tiny_5` (4 late-midgame states)
All three algorithms returned **identical minimax values** (`all_values_match = true`):

| Algorithm | Total Nodes Expanded | Total Cutoff Events | Total Time (ms) |
|---|---:|---:|---:|
| Exact Minimax | 96 | 0 | 2.3 |
| Alpha-Beta (raw order) | 65 | 27 | 1.7 |
| Alpha-Beta + Move Ordering | **57** | 23 | **1.6** |

*(Note: `SearchStats.prunes` records cutoff events `v >= beta` / `v <= alpha`, not individual skipped sibling branches.)*

### 2.2 Depth-Limited Search on `proposed_17`
Across sampled midgame states (`values_match = true` at every depth):

| Depth `d` | Minimax Avg Nodes | Alpha-Beta Avg Nodes | AB + Move Order Avg Nodes | Node Speedup (AB+Order) | Minimax Avg Time | AB+Order Avg Time |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1.0 | 1.0 | 1.0 | `1.00×` | 0.91 ms | 0.96 ms |
| 2 | 11.6 | 11.6 | 11.6 | `1.00×` | 9.96 ms | **2.63 ms** |
| **3** | **138.0** | **127.7** | **41.7** | **`3.31×`** | **130.30 ms** | **16.50 ms** |

At depth 3, game-agnostic Alpha-Beta paired with the external domain move-ordering callback (`metrason_move_order`) reduces expanded nodes by **69.8%** (`3.31×` fewer nodes) and cuts wall-clock latency by **7.9×** (`130.30 ms → 16.50 ms`).

![Pruning Efficiency](../assets/pruning_efficiency.png)

---

## 3. Rule & Geometry Variant Ablation

Testing the professor's central design question — *does formalizing the Double Free-Hat Capture win break the game or enrich it?* — across 24 color-balanced games per matchup:

| Preset | `allow_double_free_hat_win` | Greedy vs Random (avg plies) | Greedy vs Greedy Draw % | Greedy vs Greedy Avg Plies | Double-Free-Hat Finishes (GvG) |
|---|---:|---:|---:|---:|---:|
| `original_15` (random hats) | `False` | 83.3% (83.7) | **75.0%** | 91.8 | 0 / 24 |
| `proposed_17_tiered` | `False` | 95.8% (98.4) | **58.3%** | 118.9 | 0 / 24 |
| **`proposed_17` (center race)** | **`True`** | **95.8% (56.7)** | **4.2%** | **19.8** | **23 / 24** |
| `proposed_18` (center race) | `True` | 83.3% (72.3) | 12.5% | 35.3 | 21 / 24 |

**Key Insight**:
- Under `original_15` and `proposed_17_tiered`, symmetric Greedy-vs-Greedy play ends in a draw **58–75%** of the time.
- Under `proposed_17` with `symmetric_center_race` + `allow_double_free_hat_win=True`, naive players who ignore the center race lose swiftly (`double_free_hat` in ~19.8 plies).
- **Crucially**, when two lookahead agents (`AB-Ridge d=2` vs `AB-Heuristic d=2`) face each other on the exact same `proposed_17` rules, **0 of 8 games end via `double_free_hat`** — both players immediately recognize the threat, **defuse the row-4 margin hat or block the triangle**, and contest a rich **116.1-ply** pyramid endgame!

---

## 4. Color-Balanced Head-to-Head Tournament (`proposed_17`)

Every matchup alternates starting color 50/50 (Orange/Pink) to eliminate first-player bias. Search node counts are averaged across the agent's full `history_stats`.

| Matchup (A vs B) | Games | W / D / L (A) | A Win % | Avg Plies | A Avg Nodes | A Avg Time (ms) | Main Ending |
|---|---:|---|---:|---:|---:|---:|---|
| Greedy vs Random | 16 | 15 / 0 / 1 | **93.8%** | 36.4 | 0.0 | 0.36 | `double_free_hat` (13) |
| AB-Heuristic (`d=2`) vs Random | 8 | 8 / 0 / 0 | **100.0%** | 74.5 | 9.7 | 3.11 | `all_hats` (4), `highest_row` (3) |
| AB-Heuristic (`d=2`) vs Greedy | 16 | 16 / 0 / 0 | **100.0%** | 15.6 | 15.3 | 3.44 | `double_free_hat` (16) |
| AB-Linear (`d=2`) vs Greedy | 16 | 16 / 0 / 0 | **100.0%** | 15.6 | 15.3 | 3.80 | `double_free_hat` (16) |
| AB-Ridge (`d=2`) vs Greedy | 16 | 16 / 0 / 0 | **100.0%** | 15.5 | 15.3 | 4.32 | `double_free_hat` (16) |
| AB-MLP (`d=2`) vs Greedy | 16 | 16 / 0 / 0 | **100.0%** | 16.4 | 14.4 | 11.44 | `double_free_hat` (16) |
| AB-Ordered (`d=3`) vs Greedy | 6 | 6 / 0 / 0 | **100.0%** | 15.7 | 47.5 | 23.47 | `double_free_hat` (6) |
| AB-Ridge (`d=2`) vs AB-Heuristic (`d=2`) | 8 | 0 / 3 / 5 | 0.0% | 116.1 | 8.6 | 3.80 | `highest_row` (5), `pass_draw` (3) |

![Tournament Win Rates](../assets/benchmark_winrates.png)

---

## 5. Verification Summary

- **Automated tests**: `python -m pytest -q` → **28 passed** (decoupling AST check, Tic-Tac-Toe exact Alpha-Beta optimality, all Metrason rules including endgame reopen fallback, feature symmetry, JSON model loaders, Env legality & replay serialization).
- **End-to-end CLI demo**: `python -m scripts.demo --mode ab-vs-greedy --depth 2 --seed 42` → Orange (`AlphaBeta-ridge(d=2)`) defeats Pink (`Greedy`) in 15 plies (`double_free_hat`), averaging `15.5` nodes, `13.4` cutoffs, and `2.81 ms` per move.
- **ML numerical parity**: Pure-Python `LinearModelEval` matches `scikit-learn` within `1.11e-15` max absolute error across all 3 exported JSON models.
