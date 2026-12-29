"""Benchmarking, analysis, and animated visualization tools for Metrason AI."""

from .metrics import (
    compute_board_size_analysis,
    compute_pruning_comparison,
    generate_benchmark_charts,
    run_head_to_head,
    run_variant_ablation,
)
from .render_gif import render_game_gif

__all__ = [
    "compute_board_size_analysis",
    "compute_pruning_comparison",
    "run_head_to_head",
    "run_variant_ablation",
    "generate_benchmark_charts",
    "render_game_gif",
]
