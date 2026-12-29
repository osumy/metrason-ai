# Installation & Run Guide

The core game engine, AIMA search algorithms, CLI demo, and interactive web UI run on **pure Python 3.10+ standard library** (no third-party packages required to play).

## 1. Clone

```bash
git clone https://github.com/osumy/metrason-ai.git
cd metrason-ai
```

*(Optional — only needed for ML training, benchmarks, charts, GIF generation, and tests)*:

```bash
pip install -r requirements-dev.txt
```

## 2. Play & Run Demos

| Goal | One-Line Command |
|---|---|
| Interactive Web UI (default: `W=15`, 3 random hats, vs AI) | `python -m scripts.demo --mode web --port 8000` |
| Interactive CLI (Human vs Alpha-Beta AI) | `python -m scripts.demo --mode cli-human --preset original_15 --base-width 15 --depth 2` |
| Local 2-Player CLI (Human vs Human) | `python -m scripts.demo --mode human-vs-human --preset original_15 --base-width 15` |
| Alpha-Beta (Ridge ML) vs Greedy | `python -m scripts.demo --mode ab-vs-greedy --depth 2 --eval ridge --seed 42` |
| Alpha-Beta (Heuristic) vs Random | `python -m scripts.demo --mode ab-vs-random --depth 2 --eval heuristic` |
| Alpha-Beta vs Alpha-Beta | `python -m scripts.demo --mode ab-vs-ab --depth 2` |

After launching the web UI, open `http://127.0.0.1:8000` in your browser. Click **How to play** for the animated schematic tutorial, or **Settings** to change game mode (`Play vs AI` / `Two players` / `AI vs AI`), color, AI model & depth, base width (`7–22`), hat layout (`All 3 random` / `Two on same row` / `All 3 on same row`), first player, and optional `Double free-hat win`.

## 3. Reproduce Tests, Training, Benchmarks & Demo GIF

```bash
python -m pytest -q                           # 28 automated tests (decoupling, rules, search, ML)
python -m scripts.run_training --games 1600   # Generate self-play data, train OLS/Ridge/MLP, export JSON
python -m scripts.run_benchmarks              # Run board-size, pruning, ablation & tournament suite
python -m scripts.generate_demo_gif           # Regenerate assets/demo.gif from a played match
```
