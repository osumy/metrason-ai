"""Comprehensive rule tests for the Metrason game engine."""

from __future__ import annotations

import pytest

from metrason.games.metrason import (
    CONFIG_PRESETS,
    Action,
    ActionType,
    GameConfig,
    Hat,
    MetrasonGame,
    MetrasonState,
    Player,
)
from metrason.games.metrason.state import cell_index, total_cells
from metrason.search import alpha_beta_search, minimax_search


def _make_state(
    width: int,
    bricks: dict[tuple[int, int], int] | None = None,
    hats: tuple[Hat, ...] = (),
    to_move: int = Player.ORANGE,
) -> MetrasonState:
    arr = [-1] * total_cells(width)
    count = 0
    for (r, c), owner in (bricks or {}).items():
        arr[cell_index(width, r, c)] = owner
        count += 1
    return MetrasonState(
        base_width=width,
        bricks=tuple(arr),
        hats=hats,
        to_move=to_move,
        total_bricks=count,
    )


def test_config_presets_and_parity() -> None:
    assert CONFIG_PRESETS["prototype_13"].total_bricks == 91
    assert CONFIG_PRESETS["original_15"].total_bricks == 120
    assert CONFIG_PRESETS["proposed_17"].total_bricks == 153
    assert CONFIG_PRESETS["proposed_18"].total_bricks == 171
    assert CONFIG_PRESETS["proposed_19"].total_bricks == 190
    assert CONFIG_PRESETS["proposed_20"].total_bricks == 210

    assert CONFIG_PRESETS["proposed_17"].is_total_bricks_odd is True
    assert CONFIG_PRESETS["original_15"].is_total_bricks_odd is False


def test_brick_support_rule() -> None:
    cfg = GameConfig(name="t", base_width=5, num_hats=0, first_player=0)
    game = MetrasonGame(cfg)
    s0 = game.initial_state()
    assert game.legal_brick_slots(s0) == [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4)]

    s1 = game.result(s0, Action.place(0, 1))
    assert (1, 0) not in game.legal_brick_slots(s1)
    assert (1, 1) not in game.legal_brick_slots(s1)

    s2 = game.result(s1, Action.place(0, 2))
    assert (1, 1) in game.legal_brick_slots(s2)
    assert (1, 0) not in game.legal_brick_slots(s2)


def test_wall_hat_blocks_neighbors_and_support() -> None:
    cfg = GameConfig(name="t", base_width=5, num_hats=3, hat_setup="random", first_player=0)
    game = MetrasonGame(cfg)
    hats = (
        Hat(hat_id=0, status="wall", owner=0, row=0, col=2),
        Hat(hat_id=1, status="free_inside", owner=None, row=3, col=0),
        Hat(hat_id=2, status="free_margin", owner=None, row=2, col=None, side="right"),
    )
    state = _make_state(5, bricks={(0, 2): 0, (0, 3): 1}, hats=hats, to_move=1)

    slots = game.legal_brick_slots(state)
    # Left neighbor (0, 1) is blocked by wall hat on (0, 2)
    assert (0, 1) not in slots
    # Even though both (0, 2) and (0, 3) exist, (0, 2) has a hat so (1, 2) is forbidden!
    assert (1, 2) not in slots
    # (0, 4) is at distance 2 from hat on (0, 2) so it IS legal
    assert (0, 4) in slots

    # After Orange picks up the hat, (0, 1) and (1, 2) become legal again
    state_o = _make_state(5, bricks={(0, 2): 0, (0, 3): 1}, hats=hats, to_move=0)
    after_pickup = game.result(state_o, Action.pickup(0, 2))
    assert after_pickup.hat_on_brick(0, 2) is None
    assert after_pickup.reserve_hats_count(0) == 1
    assert (0, 1) in game.legal_brick_slots(after_pickup)
    assert (1, 2) in game.legal_brick_slots(after_pickup)


def test_inside_and_margin_capture_and_simultaneous_original_vs_proposed() -> None:
    hats = (
        Hat(hat_id=0, status="free_inside", owner=None, row=0, col=2),
        Hat(hat_id=1, status="free_margin", owner=None, row=0, col=None, side="left"),
        Hat(hat_id=2, status="free_margin", owner=None, row=3, col=None, side="right"),
    )

    # Original rules: ONLY inside hat captured, margin hat stays free, game continues
    cfg_orig = GameConfig(
        name="orig", base_width=5, num_hats=3, allow_double_free_hat_win=False, first_player=0
    )
    game_orig = MetrasonGame(cfg_orig)
    s_orig = _make_state(5, hats=hats, to_move=0)
    n_orig = game_orig.result(s_orig, Action.place(0, 2))
    assert n_orig.terminal is False
    assert n_orig.owned_hats_count(0) == 1
    assert len(n_orig.free_margin_hats_on_row(0)) == 1

    # Proposed rules: BOTH free hats trigger instant double_free_hat win!
    cfg_prop = GameConfig(
        name="prop", base_width=5, num_hats=3, allow_double_free_hat_win=True, first_player=0
    )
    game_prop = MetrasonGame(cfg_prop)
    s_prop = _make_state(5, hats=hats, to_move=0)
    n_prop = game_prop.result(s_prop, Action.place(0, 2))
    assert n_prop.terminal is True
    assert n_prop.winner == 0
    assert n_prop.termination_reason == "double_free_hat"
    assert game_prop.utility(n_prop, 0) == 1.0
    assert game_prop.utility(n_prop, 1) == -1.0


def test_place_with_reserve_hat_cannot_trigger_free_hat_capture() -> None:
    cfg = GameConfig(
        name="prop", base_width=5, num_hats=3, allow_double_free_hat_win=True, first_player=0
    )
    game = MetrasonGame(cfg)
    hats = (
        Hat(hat_id=0, status="reserve", owner=0),
        Hat(hat_id=1, status="free_inside", owner=None, row=0, col=2),
        Hat(hat_id=2, status="free_margin", owner=None, row=1, col=None, side="right"),
    )
    state = _make_state(5, hats=hats, to_move=0)
    actions = game.actions(state)
    # Cannot place reserve hat on (0, 2) where a free inside hat sits
    assert Action.place_with_hat(0, 2) not in actions
    # CAN place reserve hat on empty non-free-hat slot (0, 0)
    assert Action.place_with_hat(0, 0) in actions


def test_three_hats_win_immediately() -> None:
    cfg = GameConfig(name="t", base_width=5, num_hats=3, first_player=0)
    game = MetrasonGame(cfg)
    hats = (
        Hat(hat_id=0, status="reserve", owner=0),
        Hat(hat_id=1, status="wall", owner=0, row=0, col=0),
        Hat(hat_id=2, status="free_inside", owner=None, row=0, col=4),
    )
    state = _make_state(5, bricks={(0, 0): 0}, hats=hats, to_move=0)
    nxt = game.result(state, Action.place(0, 4))
    assert nxt.terminal is True
    assert nxt.winner == 0
    assert nxt.termination_reason == "all_hats"


def test_endgame_pass_and_unblock_rule() -> None:
    """When blocked player is losing and holds a wall hat, they may PICKUP or PASS."""
    cfg = GameConfig(name="t", base_width=3, num_hats=3, first_player=0)
    game = MetrasonGame(cfg)
    # Row 0 full: (0,0)=P(1), (0,1)=O(0), (0,2)=P(1); row 1: (1,0)=P(1)
    # Wait: put Orange hat on (0, 2) so (1, 1) is blocked and no brick is legal.
    hats = (
        Hat(hat_id=0, status="wall", owner=0, row=0, col=2),
        Hat(hat_id=1, status="reserve", owner=1),
        Hat(hat_id=2, status="reserve", owner=1),
    )
    bricks = {(0, 0): 1, (0, 1): 0, (0, 2): 1, (1, 0): 1}
    state = _make_state(3, bricks=bricks, hats=hats, to_move=0)
    assert game.legal_brick_slots(state) == []
    assert state.provisional_winner() == 1  # Pink owns highest row (row 1)

    actions = game.actions(state)
    assert Action.pickup(0, 2) in actions
    assert Action.pass_turn() in actions

    # Choosing PASS ends the game with Pink winning
    ended = game.result(state, Action.pass_turn())
    assert ended.terminal is True
    assert ended.winner == 1
    assert ended.termination_reason == "pass_highest_row"

    # Choosing PICKUP reopens (1, 1) so the game continues!
    continued = game.result(state, Action.pickup(0, 2))
    assert continued.terminal is False
    assert (1, 1) in game.legal_brick_slots(continued)


def test_symmetric_initial_hat_placements() -> None:
    for preset_name in ("proposed_17", "proposed_17_tiered", "proposed_18", "proposed_19", "proposed_20"):
        cfg = CONFIG_PRESETS[preset_name]
        game = MetrasonGame(cfg)
        state = game.initial_state(seed=7)
        assert len(state.hats) == 3
        inside = [h for h in state.hats if h.status == "free_inside"]
        margins = [h for h in state.hats if h.status == "free_margin"]
        assert len(inside) == 1
        assert len(margins) == 2
        # Verify exact horizontal symmetry
        in_hat = inside[0]
        row_w = cfg.base_width - in_hat.row  # type: ignore[operator]
        assert row_w % 2 == 1, f"{preset_name}: center row width {row_w} is not odd"
        assert in_hat.col == row_w // 2
        assert {m.side for m in margins} == {"left", "right"}
        assert margins[0].row == margins[1].row


def test_exact_minimax_vs_alpha_beta_on_tiny_metrason() -> None:
    cfg = GameConfig(name="tiny_3", base_width=3, num_hats=0, first_player=0)
    game = MetrasonGame(cfg)
    state = game.initial_state()
    mm_val, _ = minimax_search(game, state)
    ab_val, _ = alpha_beta_search(game, state)
    # T(3) = 6 (even) -> second player takes last apex brick!
    assert mm_val == ab_val == -1.0
