# Metrason AI

Game-agnostic **Russell & Norvig (AIMA)** Alpha-Beta search, an abstract simulation environment (`TurnBasedEnv`), the **Metrason** running-bond pyramid game (original & proposed symmetric variant), machine-learned evaluation functions exported to pure JSON, and a handcrafted sunlit sky-and-origami playable web demo.

![Metrason AI Demo](assets/demo.gif)

---

## Highlights

- **Strict AIMA Decoupling**: `metrason/core/{game,env,agent}.py` and `metrason/search/{minimax,alpha_beta}.py` contain **zero Metrason-specific imports or rules** (enforced by an automated AST test). The exact same `AlphaBetaAgent` solves `TicTacToeGame` to optimality out of the box.
- **Faithful Alpha-Beta Search**: Mirrors Russell & Norvig (4th ed. Fig. 5.7) line by line, with optional depth cutoff (`H-MINIMAX`) and pluggable game-agnostic `eval_fn` / `move_order_fn` hooks (`3.31×` fewer nodes at depth 3 on `proposed_17`).
- **Complete Rule Engine + Proposed Variant**: Supports `original_15`, `prototype_13`, `proposed_17` (default), `proposed_17_tiered`, `proposed_18`, `proposed_19`, `proposed_20`, plus tiny exact-verification boards. Includes exact wall-hat blocking & non-support enforcement, reserve-hat restrictions, PDF §8.2 endgame `PICKUP_HAT`/`PASS`, and configurable **Double Free-Hat Capture Win**.
- **Pure-JSON ML Evaluation Functions**: Trained on **45,650** self-play samples across **1,600** games with leak-free game-grouped splits (`OLS Linear`, `Ridge α=1000`, `MLP (32,16)`), achieving **100% win rate (16–0–0)** vs `Greedy` and matching `scikit-learn` within `1.11e-15` using pure Python stdlib.
- **Handcrafted Playable Web UI**: Full-bleed sunlit daylight sky, sage meadow hills, kiln-fired terracotta & rose-clay bricks, folded origami paper hats, gold double-hat tension line, subtle drop-in/dust/confetti motion, procedural Web Audio sounds, and a collapsible match & telemetry drawer — zero build step, zero external CDN dependencies.

---

## Quickstart

Requires **Python 3.10+**. The core game engine, search algorithms, CLI demo, and web UI use **pure Python standard library only** (no third-party packages required to play).

```bash
git clone https://github.com/osumy/metrason-ai.git
cd metrason-ai

# Optional: install dependencies for ML training, benchmarks, charts, GIF & tests
pip install -r requirements-dev.txt
```

### Play & Run Demos

```bash
# Play interactively in the browser (sunlit sky & origami Canvas UI)
# Defaults to exact PDF rules: base width 15, 3 random-height hats, double-hat win OFF, Play vs AI.
# Customize base width (7-22), hat layout (3 random / 2 same row / all 3 same row), game mode, color, and AI model in Settings.
python -m scripts.demo --mode web --port 8000

# Play interactively in the terminal (vs AI or local 2-player)
python -m scripts.demo --mode cli-human --preset original_15 --base-width 15 --depth 2
python -m scripts.demo --mode human-vs-human --preset original_15 --base-width 15

# Watch Alpha-Beta (Ridge ML eval) vs Greedy
python -m scripts.demo --mode ab-vs-greedy --depth 2 --eval ridge --seed 42

# Watch Alpha-Beta vs Random
python -m scripts.demo --mode ab-vs-random --depth 2 --eval heuristic

# Watch Alpha-Beta vs Alpha-Beta
python -m scripts.demo --mode ab-vs-ab --depth 2
```

### Reproduce Training, Benchmarks, GIF & Tests

```bash
python -m pytest -q                              # Run 28 unit & AST decoupling tests
python -m scripts.run_training --games 1600      # Generate data, train OLS/Ridge/MLP, export JSON
python -m scripts.run_benchmarks                 # Run size, pruning, ablation & tournament suite
python -m scripts.generate_demo_gif              # Regenerate assets/demo.gif from a real match
```

---

## Key Results

| Metric | Value |
|---|---|
| Test Suite | **28 / 28 passing** (AST decoupling, Tic-Tac-Toe optimality, all Metrason rules) |
| ML Dataset | **1,600 games · 45,650 samples · 20 antisymmetric features** (grouped split) |
| Test R² / AUC | Heuristic `0.050 / 0.739` · OLS `0.205 / 0.769` · Ridge **`0.205 / 0.770`** · MLP `0.204 / 0.766` |
| Pure-JSON Parity | `≤ 1.11e-15` max error vs `scikit-learn` across all 3 exported models |
| Pruning (`proposed_17`, `d=3`) | **`3.31×` fewer nodes** (`138.0 → 41.7`) & **`7.9×` faster** (`130.3 → 16.5 ms`) |
| `AB-Ridge (d=2)` vs `Greedy` | **16 – 0 – 0 (100.0%)** in avg `15.5` plies (`4.32 ms/move`) |
| `AB-Linear (d=2)` vs `Greedy` | **16 – 0 – 0 (100.0%)** in avg `15.6` plies (`3.80 ms/move`) |
| `AB-MLP (d=2)` vs `Greedy` | **16 – 0 – 0 (100.0%)** in avg `16.4` plies (`11.44 ms/move`) |

See [`docs/performance-report.md`](docs/performance-report.md) and [`docs/ml-eval-design.md`](docs/ml-eval-design.md) for full tables, charts, ablation analysis, and an honest discussion of offline-vs-online distribution shift.

---

## Repository Structure (Deliverables Map)

```text
metrason-ai/
├── metrason/
│   ├── core/          # Abstract Game, TurnBasedEnv, Agent (100% game-agnostic)
│   ├── search/        # AIMA Minimax & Alpha-Beta Search + SearchStats
│   ├── games/         # MetrasonGame, GameConfig presets, features, ASCII renderer + TicTacToeGame
│   ├── agents/        # AlphaBetaAgent, RandomAgent, GreedyAgent, HumanAgent, heuristic & JSON ML eval
│   ├── ml/            # Self-play dataset generator & OLS / Ridge / MLP trainer
│   ├── eval/          # Board-size analysis, pruning benchmarks, tournament runner, GIF renderer
│   └── web/           # Pure-stdlib HTTP server + handcrafted HTML5 Canvas frontend
├── models/            # Pure-JSON exported OLS, Ridge, MLP weights & training summary
├── results/           # benchmark_results.json & sample_game_replay.json
├── assets/            # demo.gif + publication-quality benchmark & ML charts
├── scripts/           # demo.py, run_training.py, run_benchmarks.py, generate_demo_gif.py, export_chat_transcript.py
├── tests/             # 28 automated tests verifying decoupling, rules, search, ML & serialization
└── docs/
    ├── problem-statement.md    # Original (PDF + lecture) & proposed rules, parity math & termination proof
    ├── architecture.md         # Component diagram & decoupling guarantees
    ├── ml-eval-design.md       # Features, grouped split, tuning, interpretability & distribution shift
    ├── performance-report.md   # Full empirical results, pruning proof & double-free-hat ablation
    ├── run-guide.md            # Quick installation & one-line run commands
    └── chat-transcript.md      # Exported vibe-coding session transcript
```

---

## License

Released under the [MIT License](LICENSE).
