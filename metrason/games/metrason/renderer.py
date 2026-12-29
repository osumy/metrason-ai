"""ASCII rendering and JSON serialization helpers for Metrason."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .state import Action, ActionType, MetrasonState, Player, row_offsets

if TYPE_CHECKING:
    from metrason.core.env import EpisodeRecord

    from .game import MetrasonGame


def _colorize(text: str, code: str, use_color: bool) -> str:
    if not use_color:
        return text
    return f"\033[{code}m{text}\033[0m"


def render_ascii(state: MetrasonState, use_color: bool = False) -> str:
    """Render a crisp staggered ASCII pyramid representation of ``state``."""
    w = state.base_width
    offsets = row_offsets(w)

    wall_map: dict[tuple[int, int], int] = {}
    free_inside: set[tuple[int, int]] = set()
    left_margin_rows: set[int] = set()
    right_margin_rows: set[int] = set()

    for h in state.hats:
        if h.status == "wall" and h.row is not None and h.col is not None and h.owner is not None:
            wall_map[(h.row, h.col)] = h.owner
        elif h.status == "free_inside" and h.row is not None and h.col is not None:
            free_inside.add((h.row, h.col))
        elif h.status == "free_margin" and h.row is not None:
            if h.side == "left":
                left_margin_rows.add(h.row)
            elif h.side == "right":
                right_margin_rows.add(h.row)

    h_o = state.player_highest_row(0)
    h_p = state.player_highest_row(1)
    own_o = state.owned_hats_count(0)
    own_p = state.owned_hats_count(1)
    res_o = state.reserve_hats_count(0)
    res_p = state.reserve_hats_count(1)
    turn_label = Player(state.to_move).label

    lines: list[str] = []
    lines.append(
        f"Metrason W={w} | Bricks={state.total_bricks} | "
        f"O: h={h_o} hats={own_o}(res={res_o}) | "
        f"P: h={h_p} hats={own_p}(res={res_p})"
    )
    if state.terminal:
        win_str = "Draw" if state.winner is None else Player(state.winner).label
        lines.append(f"TERMINAL: Winner={win_str} ({state.termination_reason})")
    else:
        last_str = f" | Last={state.last_action}" if state.last_action is not None else ""
        lines.append(f"Turn: {turn_label}{last_str}")

    lines.append("")
    # Render pyramid top-down so apex is at the top.
    for r in range(w - 1, -1, -1):
        rw = w - r
        off = offsets[r]
        indent = " " * r
        row_label = f"{r:>2} "
        left_tag = _colorize("L", "33;1", use_color) if r in left_margin_rows else " "
        right_tag = _colorize("R", "33;1", use_color) if r in right_margin_rows else " "

        cells: list[str] = []
        for c in range(rw):
            val = state.bricks[off + c]
            if val == 0:
                if (r, c) in wall_map:
                    cells.append(_colorize("o", "38;5;208;1", use_color))
                else:
                    cells.append(_colorize("O", "38;5;208", use_color))
            elif val == 1:
                if (r, c) in wall_map:
                    cells.append(_colorize("p", "35;1", use_color))
                else:
                    cells.append(_colorize("P", "35", use_color))
            else:
                if (r, c) in free_inside:
                    cells.append(_colorize("*", "33;1", use_color))
                else:
                    cells.append(".")

        lines.append(f"{row_label}{left_tag} {indent}{' '.join(cells)}{indent} {right_tag}")

    col_nums = " ".join(str(c % 10) for c in range(w))
    lines.append(f"     {col_nums}")
    lines.append("Legend: O/P=brick, o/p=brick+wall hat, *=free inside hat, L/R=free margin hat")
    return "\n".join(lines)


def action_to_dict(action: Action) -> dict[str, Any]:
    """Serialize an ``Action`` into a JSON-compatible dictionary."""
    return {
        "kind": action.kind.value,
        "row": action.row,
        "col": action.col,
        "label": str(action),
    }


def action_from_dict(data: dict[str, Any]) -> Action:
    """Deserialize an ``Action`` from a dictionary created by ``action_to_dict``."""
    kind = ActionType(data["kind"])
    return Action(kind=kind, row=data.get("row"), col=data.get("col"))


def state_to_dict(state: MetrasonState) -> dict[str, Any]:
    """Serialize a ``MetrasonState`` into a JSON-compatible dictionary."""
    return {
        "base_width": state.base_width,
        "bricks": list(state.bricks),
        "hats": [
            {
                "hat_id": h.hat_id,
                "status": h.status,
                "owner": h.owner,
                "row": h.row,
                "col": h.col,
                "side": h.side,
            }
            for h in state.hats
        ],
        "to_move": state.to_move,
        "terminal": state.terminal,
        "winner": state.winner,
        "termination_reason": state.termination_reason,
        "total_bricks": state.total_bricks,
        "last_action": action_to_dict(state.last_action) if state.last_action is not None else None,
    }


def episode_to_replay_dict(
    game: MetrasonGame,
    episode: EpisodeRecord[MetrasonState, Action, int],
    agent_names: dict[int, str] | None = None,
) -> dict[str, Any]:
    """Serialize a completed ``EpisodeRecord`` into a replay dictionary."""
    cfg = game.config
    return {
        "config": {
            "name": cfg.name,
            "base_width": cfg.base_width,
            "num_hats": cfg.num_hats,
            "hat_setup": cfg.hat_setup,
            "allow_double_free_hat_win": cfg.allow_double_free_hat_win,
            "first_player": cfg.first_player,
            "seed": cfg.seed,
            "target_row": cfg.target_row,
        },
        "agents": {str(k): v for k, v in (agent_names or {}).items()},
        "initial_state": state_to_dict(episode.initial_state),
        "final_state": state_to_dict(episode.final_state),
        "utilities": {str(k): v for k, v in episode.utilities.items()},
        "num_plies": episode.num_plies,
        "steps": [
            {
                "ply": step.ply,
                "player": step.player,
                "action": action_to_dict(step.action),
                "elapsed_seconds": round(step.elapsed_seconds, 6),
                "state_after": state_to_dict(step.state_after),
            }
            for step in episode.steps
        ],
    }
