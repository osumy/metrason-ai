"""Benchmarking, pruning analysis, board-size analysis, and chart generation."""

from __future__ import annotations

import dataclasses
from pathlib import Path
import random
from time import perf_counter
from typing import Any, Callable, Dict, List, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from metrason.agents import (
    MetrasonGreedyAgent,
    RandomAgent,
    heuristic_eval,
    metrason_move_order,
)
from metrason.core import TurnBasedEnv
from metrason.games.metrason import CONFIG_PRESETS, GameConfig, MetrasonGame
from metrason.search import SearchStats, alpha_beta_search, minimax_search


def _make_config_for_width(width: int) -> GameConfig:
    """Create a symmetric GameConfig for an arbitrary pyramid width."""
    base = CONFIG_PRESETS.get("proposed_17") or next(iter(CONFIG_PRESETS.values()))
    if dataclasses.is_dataclass(base):
        field_names = {f.name for f in dataclasses.fields(base)}
        updates: Dict[str, Any] = {}
        if "name" in field_names:
            updates["name"] = f"width_{width}"
        if "base_width" in field_names:
            updates["base_width"] = int(width)
        return dataclasses.replace(base, **updates)
    return GameConfig(name=f"width_{width}", base_width=int(width))


def _termination_reason(game: MetrasonGame, state: Any) -> str:
    """Extract a readable termination reason string from a terminal state."""
    reason = getattr(state, "termination_reason", None)
    if reason is not None:
        return str(reason)
    if hasattr(game, "termination_reason"):
        try:
            return str(game.termination_reason(state))
        except Exception:
            pass
    return "unknown"


def _sample_midgame_states(
    game: MetrasonGame,
    num_states: int,
    min_plies: int,
    max_plies: int,
    seed: int,
) -> List[Any]:
    """Sample non-terminal states from random/greedy games for search benchmarks."""
    rng = random.Random(seed)
    states: List[Any] = []
    attempts = 0
    max_attempts = max(num_states * 8, 24)

    while len(states) < num_states and attempts < max_attempts:
        attempts += 1
        state = game.initial_state()
        target_ply = rng.randint(min_plies, max_plies)
        for _ in range(target_ply):
            if game.is_terminal(state):
                break
            actions = list(game.actions(state))
            if not actions:
                break
            state = game.result(state, rng.choice(actions))
        if not game.is_terminal(state) and list(game.actions(state)):
            states.append(state)

    if not states:
        states.append(game.initial_state())
    return states


def _call_search(
    search_fn: Callable,
    game: MetrasonGame,
    state: Any,
    max_depth: int | None,
    eval_fn: Callable | None,
    move_order_fn: Callable | None = None,
):
    """Call minimax_search or alpha_beta_search matching common keyword signatures."""
    kwargs: Dict[str, Any] = {}
    if max_depth is not None:
        kwargs["max_depth"] = max_depth
    if eval_fn is not None:
        kwargs["eval_fn"] = eval_fn
    if move_order_fn is not None:
        kwargs["move_order_fn"] = move_order_fn
    stats = SearchStats()
    kwargs["stats"] = stats
    val, act = search_fn(game, state, **kwargs)
    return val, act, stats


def compute_board_size_analysis(
    widths: Sequence[int] = (5, 7, 13, 15, 17, 18, 19, 20),
    samples_per_width: int = 20,
    seed: int = 42,
) -> List[Dict[str, Any]]:
    """Analyze geometry, branching factor, parity, and random balance across widths."""
    results: List[Dict[str, Any]] = []
    rng = random.Random(seed)

    for w in widths:
        w = int(w)
        cfg = _make_config_for_width(w)
        game = MetrasonGame(cfg)
        players = list(game.players())
        p0, p1 = players[0], players[1]
        env = TurnBasedEnv(game)

        total_bricks = w * (w + 1) // 2
        parity = "odd" if (total_bricks % 2 == 1) else "even"
        last_brick_player = "P1 (Orange)" if parity == "odd" else "P2 (Pink)"

        init_state = game.initial_state()
        initial_branching = len(list(game.actions(init_state)))

        p1_wins = 0
        p2_wins = 0
        draws = 0
        total_plies = 0
        midgame_branching_samples: List[int] = []

        for i in range(samples_per_width):
            a0 = RandomAgent(seed=rng.randint(0, 2**31 - 1))
            a1 = RandomAgent(seed=rng.randint(0, 2**31 - 1))
            ep = env.run_episode({p0: a0, p1: a1})
            total_plies += ep.num_plies

            # Sample branching factor at midgame window (30% - 70% of episode)
            n = len(ep.steps)
            if n >= 4:
                lo = max(0, int(0.30 * n))
                hi = min(n - 1, int(0.70 * n))
                for idx in range(lo, hi + 1, max(1, (hi - lo) // 3 or 1)):
                    st = ep.steps[idx].state_after
                    if not game.is_terminal(st):
                        midgame_branching_samples.append(len(list(game.actions(st))))

            u0 = float(ep.utilities.get(p0, 0.0))
            u1 = float(ep.utilities.get(p1, 0.0))
            if u0 > u1:
                p1_wins += 1
            elif u1 > u0:
                p2_wins += 1
            else:
                draws += 1

        avg_plies = total_plies / max(samples_per_width, 1)
        avg_midgame_bf = (
            float(np.mean(midgame_branching_samples)) if midgame_branching_samples else float(initial_branching)
        )
        results.append(
            {
                "width": w,
                "total_bricks": total_bricks,
                "parity": parity,
                "last_brick_player": last_brick_player,
                "initial_branching": initial_branching,
                "avg_midgame_branching": round(avg_midgame_bf, 2),
                "avg_plies": round(avg_plies, 2),
                "p1_win_rate": round(p1_wins / max(samples_per_width, 1), 3),
                "p2_win_rate": round(p2_wins / max(samples_per_width, 1), 3),
                "draw_rate": round(draws / max(samples_per_width, 1), 3),
                "samples": int(samples_per_width),
            }
        )
    return results


def compute_pruning_comparison(
    depths: Sequence[int] = (1, 2, 3),
    num_states: int = 6,
    seed: int = 42,
) -> Dict[str, Any]:
    """Compare Minimax, Alpha-Beta, and Ordered Alpha-Beta on tiny_5 and proposed_17."""
    # 1. Exact verification on tiny_5 from late-midgame states
    tiny_cfg = CONFIG_PRESETS.get("tiny_5") or _make_config_for_width(5)
    tiny_game = MetrasonGame(tiny_cfg)
    tiny_states = _sample_midgame_states(tiny_game, num_states=min(4, num_states), min_plies=9, max_plies=12, seed=seed)

    exact_checks: List[Dict[str, Any]] = []
    exact_totals = {
        "minimax": {"nodes": 0, "time_s": 0.0},
        "alphabeta": {"nodes": 0, "prunes": 0, "time_s": 0.0},
        "alphabeta_ordered": {"nodes": 0, "prunes": 0, "time_s": 0.0},
    }
    all_values_match = True

    for idx, st in enumerate(tiny_states):
        t0 = perf_counter()
        mm_val, mm_act, mm_stats = _call_search(minimax_search, tiny_game, st, max_depth=None, eval_fn=None)
        mm_t = perf_counter() - t0

        t0 = perf_counter()
        ab_val, ab_act, ab_stats = _call_search(alpha_beta_search, tiny_game, st, max_depth=None, eval_fn=None)
        ab_t = perf_counter() - t0

        t0 = perf_counter()
        abo_val, abo_act, abo_stats = _call_search(
            alpha_beta_search,
            tiny_game,
            st,
            max_depth=None,
            eval_fn=None,
            move_order_fn=metrason_move_order,
        )
        abo_t = perf_counter() - t0

        match = (abs(mm_val - ab_val) < 1e-9) and (abs(mm_val - abo_val) < 1e-9)
        if not match:
            all_values_match = False

        exact_totals["minimax"]["nodes"] += mm_stats.nodes_expanded
        exact_totals["minimax"]["time_s"] += mm_t
        exact_totals["alphabeta"]["nodes"] += ab_stats.nodes_expanded
        exact_totals["alphabeta"]["prunes"] += ab_stats.prunes
        exact_totals["alphabeta"]["time_s"] += ab_t
        exact_totals["alphabeta_ordered"]["nodes"] += abo_stats.nodes_expanded
        exact_totals["alphabeta_ordered"]["prunes"] += abo_stats.prunes
        exact_totals["alphabeta_ordered"]["time_s"] += abo_t

        exact_checks.append(
            {
                "state_idx": idx,
                "values_match": match,
                "minimax_value": float(mm_val),
                "alphabeta_value": float(ab_val),
                "alphabeta_ordered_value": float(abo_val),
                "minimax_nodes": int(mm_stats.nodes_expanded),
                "alphabeta_nodes": int(ab_stats.nodes_expanded),
                "alphabeta_ordered_nodes": int(abo_stats.nodes_expanded),
                "alphabeta_prunes": int(ab_stats.prunes),
                "alphabeta_ordered_prunes": int(abo_stats.prunes),
            }
        )

    # 2. Depth-limited comparison on proposed_17
    prop_cfg = CONFIG_PRESETS.get("proposed_17") or _make_config_for_width(17)
    prop_game = MetrasonGame(prop_cfg)
    prop_states = _sample_midgame_states(prop_game, num_states=num_states, min_plies=6, max_plies=24, seed=seed + 17)

    depth_results: List[Dict[str, Any]] = []
    for d in depths:
        d = int(d)
        # On depth >= 3 for wide boards, cap states slightly for snappy runtime
        active_states = prop_states[: min(len(prop_states), 3)] if d >= 3 else prop_states

        mm_nodes, mm_time = 0, 0.0
        ab_nodes, ab_prunes, ab_time = 0, 0, 0.0
        abo_nodes, abo_prunes, abo_time = 0, 0, 0.0
        values_match = True

        for st in active_states:
            t0 = perf_counter()
            mm_val, _, mm_s = _call_search(minimax_search, prop_game, st, max_depth=d, eval_fn=heuristic_eval)
            mm_time += perf_counter() - t0
            mm_nodes += mm_s.nodes_expanded

            t0 = perf_counter()
            ab_val, _, ab_s = _call_search(alpha_beta_search, prop_game, st, max_depth=d, eval_fn=heuristic_eval)
            ab_time += perf_counter() - t0
            ab_nodes += ab_s.nodes_expanded
            ab_prunes += ab_s.prunes

            t0 = perf_counter()
            abo_val, _, abo_s = _call_search(
                alpha_beta_search,
                prop_game,
                st,
                max_depth=d,
                eval_fn=heuristic_eval,
                move_order_fn=metrason_move_order,
            )
            abo_time += perf_counter() - t0
            abo_nodes += abo_s.nodes_expanded
            abo_prunes += abo_s.prunes

            if abs(mm_val - ab_val) > 1e-6 or abs(mm_val - abo_val) > 1e-6:
                values_match = False

        n_s = max(len(active_states), 1)
        speedup_ab = mm_nodes / max(ab_nodes, 1)
        speedup_abo = mm_nodes / max(abo_nodes, 1)
        depth_results.append(
            {
                "depth": d,
                "num_states": len(active_states),
                "values_match": values_match,
                "minimax_avg_nodes": round(mm_nodes / n_s, 1),
                "alphabeta_avg_nodes": round(ab_nodes / n_s, 1),
                "alphabeta_ordered_avg_nodes": round(abo_nodes / n_s, 1),
                "alphabeta_avg_prunes": round(ab_prunes / n_s, 1),
                "alphabeta_ordered_avg_prunes": round(abo_prunes / n_s, 1),
                "minimax_avg_ms": round(1000.0 * mm_time / n_s, 2),
                "alphabeta_avg_ms": round(1000.0 * ab_time / n_s, 2),
                "alphabeta_ordered_avg_ms": round(1000.0 * abo_time / n_s, 2),
                "node_speedup_ab": round(speedup_ab, 2),
                "node_speedup_ordered": round(speedup_abo, 2),
            }
        )

    return {
        "tiny_5_exact": {
            "all_values_match": all_values_match,
            "num_states": len(tiny_states),
            "totals": {
                k: {kk: round(vv, 4) if isinstance(vv, float) else int(vv) for kk, vv in v.items()}
                for k, v in exact_totals.items()
            },
            "states": exact_checks,
        },
        "proposed_17_depth_limited": depth_results,
    }


def run_head_to_head(
    game: MetrasonGame,
    agent_a_fn: Callable[[int], Any],
    agent_b_fn: Callable[[int], Any],
    num_games: int = 20,
    seed: int = 42,
) -> Dict[str, Any]:
    """Run a color-balanced head-to-head match between two agent factories."""
    env = TurnBasedEnv(game)
    players = list(game.players())
    p0, p1 = players[0], players[1]

    a_wins = 0
    b_wins = 0
    draws = 0
    total_plies = 0
    reasons: Dict[str, int] = {}

    a_move_times: List[float] = []
    b_move_times: List[float] = []
    a_nodes: List[int] = []
    b_nodes: List[int] = []

    for i in range(num_games):
        a_is_p0 = (i % 2 == 0)
        game_seed = seed + i * 101
        agent_a = agent_a_fn(game_seed)
        agent_b = agent_b_fn(game_seed + 53)

        mapping = {p0: agent_a, p1: agent_b} if a_is_p0 else {p0: agent_b, p1: agent_a}
        ep = env.run_episode(mapping)
        total_plies += ep.num_plies

        reason = _termination_reason(game, ep.final_state)
        reasons[reason] = reasons.get(reason, 0) + 1

        a_player = p0 if a_is_p0 else p1
        b_player = p1 if a_is_p0 else p0
        ua = float(ep.utilities.get(a_player, 0.0))
        ub = float(ep.utilities.get(b_player, 0.0))
        if ua > ub:
            a_wins += 1
        elif ub > ua:
            b_wins += 1
        else:
            draws += 1

        for step in ep.steps:
            if step.player == a_player:
                a_move_times.append(step.elapsed_seconds)
            else:
                b_move_times.append(step.elapsed_seconds)

        for st in getattr(agent_a, "history_stats", []) or []:
            a_nodes.append(int(st.nodes_expanded))
        for st in getattr(agent_b, "history_stats", []) or []:
            b_nodes.append(int(st.nodes_expanded))

    n = max(num_games, 1)
    return {
        "num_games": int(num_games),
        "a_wins": int(a_wins),
        "b_wins": int(b_wins),
        "draws": int(draws),
        "a_win_rate": round(a_wins / n, 3),
        "b_win_rate": round(b_wins / n, 3),
        "draw_rate": round(draws / n, 3),
        "avg_plies": round(total_plies / n, 2),
        "a_avg_move_ms": round(1000.0 * float(np.mean(a_move_times)), 3) if a_move_times else 0.0,
        "b_avg_move_ms": round(1000.0 * float(np.mean(b_move_times)), 3) if b_move_times else 0.0,
        "a_avg_nodes": round(float(np.mean(a_nodes)), 1) if a_nodes else 0.0,
        "b_avg_nodes": round(float(np.mean(b_nodes)), 1) if b_nodes else 0.0,
        "termination_reasons": reasons,
    }


def run_variant_ablation(num_games: int = 40, seed: int = 42) -> Dict[str, Any]:
    """Compare rule/geometry presets empirically with Random vs Greedy and Greedy vs Greedy."""
    candidate_presets = ["original_15", "proposed_17", "proposed_17_tiered", "proposed_18"]
    results: Dict[str, Any] = {}

    for idx, name in enumerate(candidate_presets):
        if name not in CONFIG_PRESETS:
            continue
        cfg = CONFIG_PRESETS[name]
        game = MetrasonGame(cfg)

        rvg = run_head_to_head(
            game,
            lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=s),
            lambda s: RandomAgent(seed=s),
            num_games=num_games,
            seed=seed + idx * 1000,
        )
        gvg = run_head_to_head(
            game,
            lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.05, seed=s),
            lambda s: MetrasonGreedyAgent(strategy="balanced", epsilon=0.05, seed=s + 7),
            num_games=num_games,
            seed=seed + idx * 1000 + 500,
        )
        results[name] = {
            "width": getattr(cfg, "base_width", None),
            "allow_double_free_hat_win": getattr(cfg, "allow_double_free_hat_win", None),
            "greedy_vs_random": rvg,
            "greedy_vs_greedy": gvg,
        }
    return results


def generate_benchmark_charts(results: Dict[str, Any], assets_dir: str = "assets") -> None:
    """Generate 3 publication-grade PNG charts from benchmark results."""
    out_dir = Path(assets_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.edgecolor": "#cbd5e1",
            "axes.linewidth": 0.9,
        }
    )

    # Chart 1: Board Size Analysis
    bsa = results.get("board_size_analysis", [])
    if bsa:
        widths = [r["width"] for r in bsa]
        avg_bf = [r["avg_midgame_branching"] for r in bsa]
        init_bf = [r["initial_branching"] for r in bsa]
        p1_wr = [100.0 * r["p1_win_rate"] for r in bsa]
        p2_wr = [100.0 * r["p2_win_rate"] for r in bsa]
        dr_wr = [100.0 * r["draw_rate"] for r in bsa]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 4.9), dpi=160)
        fig.patch.set_facecolor("#ffffff")

        ax1.plot(widths, init_bf, marker="o", linewidth=2.0, color="#64748b", label="Initial Branching (W)")
        ax1.plot(widths, avg_bf, marker="s", linewidth=2.2, color="#2563eb", label="Avg Midgame Branching")
        ax1.set_title("Branching Factor by Pyramid Width", fontsize=11.5, fontweight="bold", color="#0f172a", pad=10)
        ax1.set_xlabel("Base Width (W)", fontsize=9.5, color="#334155")
        ax1.set_ylabel("Legal Actions per Turn", fontsize=9.5, color="#334155")
        ax1.set_xticks(widths)
        ax1.grid(True, linestyle="--", alpha=0.4, color="#94a3b8")
        ax1.spines["top"].set_visible(False)
        ax1.spines["right"].set_visible(False)
        ax1.legend(frameon=True, facecolor="#f8fafc", edgecolor="#e2e8f0", fontsize=8.5)

        x = np.arange(len(widths))
        ax2.bar(x, p1_wr, color="#f97316", label="P1 (Orange)", width=0.68)
        ax2.bar(x, p2_wr, bottom=p1_wr, color="#ec4899", label="P2 (Pink)", width=0.68)
        bottom2 = [a + b for a, b in zip(p1_wr, p2_wr)]
        ax2.bar(x, dr_wr, bottom=bottom2, color="#94a3b8", label="Draw", width=0.68)
        ax2.axhline(50.0, color="#0f172a", linestyle="--", linewidth=1.0, alpha=0.7)
        ax2.set_xticks(x)
        ax2.set_xticklabels([str(w) for w in widths], fontsize=8.8)
        ax2.set_ylim(0, 105)
        ax2.set_title("Random vs Random Outcome Balance", fontsize=11.5, fontweight="bold", color="#0f172a", pad=10)
        ax2.set_xlabel("Base Width (W)", fontsize=9.5, color="#334155")
        ax2.set_ylabel("Outcome Share (%)", fontsize=9.5, color="#334155")
        ax2.spines["top"].set_visible(False)
        ax2.spines["right"].set_visible(False)
        ax2.legend(frameon=True, facecolor="#f8fafc", edgecolor="#e2e8f0", fontsize=8.5, loc="upper right")

        plt.tight_layout(pad=2.0)
        fig.savefig(out_dir / "board_size_analysis.png", bbox_inches="tight", facecolor="#ffffff")
        plt.close(fig)

    # Chart 2: Pruning Efficiency
    pruning = results.get("pruning_comparison", {})
    depth_rows = pruning.get("proposed_17_depth_limited", [])
    if depth_rows:
        depths = [r["depth"] for r in depth_rows]
        mm_n = [r["minimax_avg_nodes"] for r in depth_rows]
        ab_n = [r["alphabeta_avg_nodes"] for r in depth_rows]
        abo_n = [r["alphabeta_ordered_avg_nodes"] for r in depth_rows]
        sp_ab = [r["node_speedup_ab"] for r in depth_rows]
        sp_abo = [r["node_speedup_ordered"] for r in depth_rows]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 4.9), dpi=160)
        fig.patch.set_facecolor("#ffffff")

        x = np.arange(len(depths))
        bw = 0.25
        ax1.bar(x - bw, mm_n, width=bw, color="#ef4444", label="Minimax")
        ax1.bar(x, ab_n, width=bw, color="#f59e0b", label="Alpha-Beta")
        ax1.bar(x + bw, abo_n, width=bw, color="#10b981", label="AB + Move Order")
        ax1.set_yscale("log")
        ax1.set_xticks(x)
        ax1.set_xticklabels([f"d = {d}" for d in depths], fontsize=9.5, fontweight="bold")
        ax1.set_ylabel("Avg Nodes Expanded (log scale)", fontsize=9.5, color="#334155")
        ax1.set_title("Search Nodes on proposed_17", fontsize=11.5, fontweight="bold", color="#0f172a", pad=10)
        ax1.grid(axis="y", linestyle="--", alpha=0.4, color="#94a3b8")
        ax1.set_axisbelow(True)
        ax1.spines["top"].set_visible(False)
        ax1.spines["right"].set_visible(False)
        ax1.legend(frameon=True, facecolor="#f8fafc", edgecolor="#e2e8f0", fontsize=8.5)

        ax2.plot(depths, sp_ab, marker="o", linewidth=2.2, color="#f59e0b", label="AB vs Minimax")
        ax2.plot(depths, sp_abo, marker="s", linewidth=2.4, color="#10b981", label="AB+Order vs Minimax")
        top_sp = max(max(sp_abo), max(sp_ab), 1.5)
        ax2.set_ylim(0.7, top_sp * 1.28)
        for d, val in zip(depths, sp_abo):
            ax2.text(d, val + 0.06 * top_sp, f"{val:.1f}×", ha="center", fontsize=8.5, fontweight="bold", color="#047857")
        ax2.set_xticks(depths)
        ax2.set_xticklabels([f"d = {d}" for d in depths], fontsize=9.5, fontweight="bold")
        ax2.set_ylabel("Node Reduction Speedup (×)", fontsize=9.5, color="#334155")
        ax2.set_title("Pruning Speedup Factor", fontsize=11.5, fontweight="bold", color="#0f172a", pad=10)
        ax2.grid(True, linestyle="--", alpha=0.4, color="#94a3b8")
        ax2.spines["top"].set_visible(False)
        ax2.spines["right"].set_visible(False)
        ax2.legend(frameon=True, facecolor="#f8fafc", edgecolor="#e2e8f0", fontsize=8.5)

        plt.tight_layout(pad=2.0)
        fig.savefig(out_dir / "pruning_efficiency.png", bbox_inches="tight", facecolor="#ffffff")
        plt.close(fig)

    # Chart 3: Tournament Win Rates
    tournament = results.get("tournament", [])
    if tournament:
        labels = [m["label"] for m in tournament]
        a_wr = [100.0 * m["result"]["a_win_rate"] for m in tournament]
        dr_wr = [100.0 * m["result"]["draw_rate"] for m in tournament]
        b_wr = [100.0 * m["result"]["b_win_rate"] for m in tournament]

        fig, ax = plt.subplots(figsize=(11.5, max(4.5, 0.56 * len(labels) + 1.4)), dpi=160)
        fig.patch.set_facecolor("#ffffff")
        y = np.arange(len(labels))[::-1]

        ax.barh(y, a_wr, color="#16a34a", height=0.62, label="Agent A Win %")
        ax.barh(y, dr_wr, left=a_wr, color="#94a3b8", height=0.62, label="Draw %")
        left2 = [a + d for a, d in zip(a_wr, dr_wr)]
        ax.barh(y, b_wr, left=left2, color="#dc2626", height=0.62, label="Agent B Win %")

        for yi, aw in zip(y, a_wr):
            if aw >= 10:
                ax.text(aw / 2.0, yi, f"{aw:.0f}%", va="center", ha="center", color="#ffffff", fontsize=8.2, fontweight="bold")

        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=9.2, fontweight="bold", color="#1e293b")
        ax.set_xlim(0, 100)
        ax.set_xlabel("Share of Color-Balanced Games (%)", fontsize=9.5, color="#334155")
        ax.set_title("Head-to-Head Tournament Results (proposed_17)", fontsize=12, fontweight="bold", color="#0f172a", pad=12)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.legend(frameon=True, facecolor="#f8fafc", edgecolor="#e2e8f0", fontsize=8.5, loc="lower center", bbox_to_anchor=(0.5, -0.22), ncol=3)

        plt.tight_layout(pad=2.0)
        fig.savefig(out_dir / "benchmark_winrates.png", bbox_inches="tight", facecolor="#ffffff")
        plt.close(fig)
