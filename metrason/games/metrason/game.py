"""Formal rules and transition model for the Metrason board game."""

from __future__ import annotations

import random

from metrason.core.game import Game

from .config import CONFIG_PRESETS, GameConfig
from .state import (
    Action,
    ActionType,
    Hat,
    MetrasonState,
    Player,
    row_offsets,
    total_cells,
)


class MetrasonGame(Game[MetrasonState, Action, int]):
    """Concrete ``Game`` implementation for Metrason."""

    def __init__(self, config: GameConfig | None = None) -> None:
        self.config: GameConfig = config if config is not None else CONFIG_PRESETS["proposed_17"]
        self._w: int = self.config.base_width
        self._offsets: tuple[int, ...] = row_offsets(self._w)
        self._total_cells: int = total_cells(self._w)
        self._empty_bricks: tuple[int, ...] = (-1,) * self._total_cells

    def players(self) -> tuple[int, int]:
        return (int(Player.ORANGE), int(Player.PINK))

    def to_move(self, state: MetrasonState) -> int:
        return state.to_move

    def initial_state(self, seed: int | None = None) -> MetrasonState:
        """Create the starting state according to ``self.config``."""
        effective_seed = seed if seed is not None else self.config.seed
        rng = random.Random(effective_seed) if effective_seed is not None else random.Random()

        first = self.config.first_player
        if first is None:
            first = rng.randrange(2)

        hats = self._create_initial_hats(rng)
        return MetrasonState(
            base_width=self._w,
            bricks=self._empty_bricks,
            hats=hats,
            to_move=first,
            terminal=False,
            winner=None,
            termination_reason=None,
            total_bricks=0,
            last_action=None,
        )

    def _create_initial_hats(self, rng: random.Random) -> tuple[Hat, ...]:
        n = self.config.num_hats
        if n <= 0:
            return ()

        w = self._w
        setup = self.config.hat_setup

        if setup == "symmetric_center_race":
            if self.config.target_row is not None:
                r_t = self.config.target_row
            else:
                lo = max(2, w // 6)
                hi = min(w - 3, max(lo, w // 2))
                candidates = [r for r in range(lo, hi + 1) if (w - r) % 2 == 1]
                r_t = rng.choice(candidates) if candidates else self.config.default_target_row()
            c_mid = (w - r_t) // 2
            hats: list[Hat] = []
            if n == 1:
                hats.append(Hat(hat_id=0, status="free_inside", row=r_t, col=c_mid))
            elif n == 2:
                hats.append(Hat(hat_id=0, status="free_margin", row=r_t, side="left"))
                hats.append(Hat(hat_id=1, status="free_margin", row=r_t, side="right"))
            else:
                hats.append(Hat(hat_id=0, status="free_inside", row=r_t, col=c_mid))
                hats.append(Hat(hat_id=1, status="free_margin", row=r_t, side="left"))
                hats.append(Hat(hat_id=2, status="free_margin", row=r_t, side="right"))
                # If someone ever configures >3 hats, fill extra symmetrically/randomly.
                for hid in range(3, n):
                    r_extra = min(w - 2, r_t + ((hid - 1) // 2))
                    c_extra = (w - r_extra) // 2
                    hats.append(Hat(hat_id=hid, status="free_inside", row=r_extra, col=c_extra))
            return tuple(hats)

        if setup == "symmetric_tiered":
            # Randomly vary BOTH center and margin heights while keeping exact left-right symmetry.
            # Center and margin hats are always separated by at least 2 rows (arch OR inverted-V).
            if self.config.target_row is not None:
                r_margin = max(1, min(w - 4, self.config.target_row))
                center_candidates = [
                    r for r in range(r_margin + 2, min(w - 2, max(r_margin + 2, (3 * w) // 5)) + 1)
                    if (w - r) % 2 == 1
                ]
            else:
                band_lo = max(1, w // 8)
                band_hi = max(band_lo + 2, min(w - 3, (3 * w) // 5))
                odd_rows = [r for r in range(band_lo, band_hi + 1) if (w - r) % 2 == 1]
                r_margin_choices = list(range(band_lo, min(band_hi, max(band_lo + 1, w // 2)) + 1))
                r_center_pick = rng.choice(odd_rows) if odd_rows else self.config.default_target_row()
                separated_margins = [r for r in r_margin_choices if abs(r - r_center_pick) >= 2]
                if separated_margins:
                    r_margin = rng.choice(separated_margins)
                    center_candidates = [r_center_pick]
                else:
                    r_margin = max(1, min(w - 4, w // 5))
                    center_candidates = [r for r in odd_rows if abs(r - r_margin) >= 2]

            if center_candidates:
                r_center = rng.choice(center_candidates)
            else:
                r_center = min(w - 2, max(r_margin + 2, w // 2))
                if (w - r_center) % 2 == 0 and r_center + 1 <= w - 2:
                    r_center += 1
            c_mid_center = (w - r_center) // 2
            hats = []
            if n == 1:
                hats.append(Hat(hat_id=0, status="free_inside", row=r_center, col=c_mid_center))
            elif n == 2:
                hats.append(Hat(hat_id=0, status="free_margin", row=r_margin, side="left"))
                hats.append(Hat(hat_id=1, status="free_margin", row=r_margin, side="right"))
            else:
                hats.append(Hat(hat_id=0, status="free_inside", row=r_center, col=c_mid_center))
                hats.append(Hat(hat_id=1, status="free_margin", row=r_margin, side="left"))
                hats.append(Hat(hat_id=2, status="free_margin", row=r_margin, side="right"))
                for hid in range(3, n):
                    r_extra = min(w - 2, r_center + ((hid - 2) // 2))
                    c_extra = (w - r_extra) // 2
                    hats.append(Hat(hat_id=hid, status="free_inside", row=r_extra, col=c_extra))
            return tuple(hats)

        # "random" setup
        candidates: list[tuple[str, int, int | None, str | None]] = []
        max_row = max(0, w - 2)
        for r in range(0, max_row + 1):
            rw = w - r
            for c in range(rw):
                candidates.append(("free_inside", r, c, None))
            candidates.append(("free_margin", r, None, "left"))
            candidates.append(("free_margin", r, None, "right"))
        k = min(n, len(candidates))
        chosen = rng.sample(candidates, k)
        return tuple(
            Hat(hat_id=i, status=status, owner=None, row=r, col=c, side=side)
            for i, (status, r, c, side) in enumerate(chosen)
        )

    def _wall_positions(self, hats: tuple[Hat, ...]) -> set[tuple[int, int]]:
        wall: set[tuple[int, int]] = set()
        for h in hats:
            if h.status == "wall" and h.row is not None and h.col is not None:
                wall.add((h.row, h.col))
        return wall

    def _legal_slots_fast(
        self, bricks: tuple[int, ...], wall: set[tuple[int, int]]
    ) -> list[tuple[int, int]]:
        w = self._w
        offsets = self._offsets
        slots: list[tuple[int, int]] = []
        has_wall = bool(wall)

        for r in range(w):
            rw = w - r
            off = offsets[r]
            if r == 0:
                if not has_wall:
                    for c in range(rw):
                        if bricks[off + c] == -1:
                            slots.append((0, c))
                else:
                    for c in range(rw):
                        if bricks[off + c] != -1:
                            continue
                        if (0, c - 1) in wall or (0, c + 1) in wall:
                            continue
                        slots.append((0, c))
            else:
                prev_off = offsets[r - 1]
                row_has_brick = False
                if not has_wall:
                    for c in range(rw):
                        if (
                            bricks[off + c] == -1
                            and bricks[prev_off + c] != -1
                            and bricks[prev_off + c + 1] != -1
                        ):
                            slots.append((r, c))
                            row_has_brick = True
                else:
                    for c in range(rw):
                        if bricks[off + c] != -1:
                            continue
                        if bricks[prev_off + c] == -1 or bricks[prev_off + c + 1] == -1:
                            continue
                        if (r - 1, c) in wall or (r - 1, c + 1) in wall:
                            continue
                        if (r, c - 1) in wall or (r, c + 1) in wall:
                            continue
                        slots.append((r, c))
                        row_has_brick = True
                # Early exit: if row r has no empty supported slot and row r-1 had no occupied
                # adjacent pair, no higher row can have a legal slot either.
                if not row_has_brick:
                    # Check if row r is completely empty; if so higher rows cannot be supported.
                    any_occ = False
                    for idx in range(off, offsets[r + 1]):
                        if bricks[idx] != -1:
                            any_occ = True
                            break
                    if not any_occ:
                        break
        return slots

    def _has_any_legal_slot(
        self, bricks: tuple[int, ...], wall: set[tuple[int, int]]
    ) -> bool:
        w = self._w
        offsets = self._offsets
        has_wall = bool(wall)

        for r in range(w):
            rw = w - r
            off = offsets[r]
            if r == 0:
                if not has_wall:
                    for c in range(rw):
                        if bricks[off + c] == -1:
                            return True
                else:
                    for c in range(rw):
                        if bricks[off + c] == -1 and (0, c - 1) not in wall and (0, c + 1) not in wall:
                            return True
            else:
                prev_off = offsets[r - 1]
                any_occ = False
                for c in range(rw):
                    val = bricks[off + c]
                    if val != -1:
                        any_occ = True
                        continue
                    if bricks[prev_off + c] == -1 or bricks[prev_off + c + 1] == -1:
                        continue
                    if has_wall:
                        if (
                            (r - 1, c) in wall
                            or (r - 1, c + 1) in wall
                            or (r, c - 1) in wall
                            or (r, c + 1) in wall
                        ):
                            continue
                    return True
                if not any_occ:
                    break
        return False

    def is_legal_brick_slot(self, state: MetrasonState, row: int, col: int) -> bool:
        """Return True if placing a brick at ``(row, col)`` satisfies all rules."""
        w = self._w
        if not (0 <= row < w and 0 <= col < w - row):
            return False
        offsets = self._offsets
        if state.bricks[offsets[row] + col] != -1:
            return False
        wall = self._wall_positions(state.hats)
        if row > 0:
            prev_off = offsets[row - 1]
            if state.bricks[prev_off + col] == -1 or state.bricks[prev_off + col + 1] == -1:
                return False
            if (row - 1, col) in wall or (row - 1, col + 1) in wall:
                return False
        if (row, col - 1) in wall or (row, col + 1) in wall:
            return False
        return True

    def legal_brick_slots(self, state: MetrasonState) -> list[tuple[int, int]]:
        """Return all currently legal ``(row, col)`` slots for placing a brick."""
        if state.terminal:
            return []
        return self._legal_slots_fast(state.bricks, self._wall_positions(state.hats))

    def actions(self, state: MetrasonState) -> list[Action]:
        """Return all legal actions available to ``state.to_move``."""
        if state.terminal:
            return []

        player = state.to_move
        hats = state.hats
        wall = self._wall_positions(hats)
        slots = self._legal_slots_fast(state.bricks, wall)

        reserve_count = 0
        wall_hats: list[Hat] = []
        free_inside: set[tuple[int, int]] = set()
        free_margin_rows: set[int] = set()
        for h in hats:
            if h.owner == player:
                if h.status == "reserve":
                    reserve_count += 1
                elif h.status == "wall":
                    wall_hats.append(h)
            if h.status == "free_inside" and h.row is not None and h.col is not None:
                free_inside.add((h.row, h.col))
            elif h.status == "free_margin" and h.row is not None:
                free_margin_rows.add(h.row)

        pickup_actions = [
            Action.pickup(h.row, h.col) for h in wall_hats if h.row is not None and h.col is not None
        ]

        if slots:
            brick_actions = [Action.place(r, c) for r, c in slots]
            if reserve_count > 0:
                deploy_actions = [
                    Action.place_with_hat(r, c)
                    for r, c in slots
                    if (r, c) not in free_inside and r not in free_margin_rows
                ]
                return brick_actions + deploy_actions + pickup_actions
            return brick_actions + pickup_actions

        # PDF §8.2 endgame: no legal brick placements exist.
        prov = state.provisional_winner()
        if prov == player or not wall_hats:
            return []
        return pickup_actions + [Action.pass_turn()]

    def _pick_nearest_margin_hat(self, margins: list[Hat], row: int, col: int) -> Hat:
        if len(margins) == 1:
            return margins[0]
        w = self._w
        brick_x = col + 0.5 * row
        left_dist = brick_x - (-1.0)
        right_dist = float(w) - brick_x
        left_hat = next((h for h in margins if h.side == "left"), None)
        right_hat = next((h for h in margins if h.side == "right"), None)
        if left_hat is not None and right_hat is not None:
            # Left-margin tie-break when equidistant.
            return left_hat if left_dist <= right_dist else right_hat
        return margins[0]

    def _provisional_winner_from_bricks(self, bricks: tuple[int, ...], total_bricks: int) -> int | None:
        if total_bricks == 0:
            return None
        offsets = self._offsets
        for r in range(self._w - 1, -1, -1):
            start = offsets[r]
            end = offsets[r + 1]
            has_o = False
            has_p = False
            for idx in range(start, end):
                v = bricks[idx]
                if v == 0:
                    has_o = True
                elif v == 1:
                    has_p = True
                if has_o and has_p:
                    return None
            if has_o:
                return 0
            if has_p:
                return 1
        return None

    def _finalize_turn_state(
        self,
        bricks: tuple[int, ...],
        hats: tuple[Hat, ...],
        mover: int,
        total_bricks: int,
        last_action: Action,
        double_free_hat_win: bool = False,
    ) -> MetrasonState:
        nxt = 1 - mover
        if double_free_hat_win:
            return MetrasonState(
                base_width=self._w,
                bricks=bricks,
                hats=hats,
                to_move=nxt,
                terminal=True,
                winner=mover,
                termination_reason="double_free_hat",
                total_bricks=total_bricks,
                last_action=last_action,
            )

        if self.config.num_hats >= 3:
            owned_mover = 0
            for h in hats:
                if h.owner == mover and h.status in ("wall", "reserve"):
                    owned_mover += 1
            if owned_mover >= self.config.num_hats:
                return MetrasonState(
                    base_width=self._w,
                    bricks=bricks,
                    hats=hats,
                    to_move=nxt,
                    terminal=True,
                    winner=mover,
                    termination_reason="all_hats",
                    total_bricks=total_bricks,
                    last_action=last_action,
                )

        wall = self._wall_positions(hats)
        if not self._has_any_legal_slot(bricks, wall):
            prov = self._provisional_winner_from_bricks(bricks, total_bricks)
            nxt_can_reopen = prov != nxt and any(h.owner == nxt and h.status == "wall" for h in hats)
            mover_can_reopen = prov != mover and any(h.owner == mover and h.status == "wall" for h in hats)

            if nxt_can_reopen:
                turn_player = nxt
            elif mover_can_reopen:
                # Fallback: if the next player cannot reopen (e.g. has no wall hats or is already leading),
                # return the turn to the other player if they are trailing/tied and hold a wall hat.
                turn_player = mover
            else:
                reason = "draw_highest_row" if prov is None else "highest_row"
                return MetrasonState(
                    base_width=self._w,
                    bricks=bricks,
                    hats=hats,
                    to_move=nxt,
                    terminal=True,
                    winner=prov,
                    termination_reason=reason,
                    total_bricks=total_bricks,
                    last_action=last_action,
                )

            return MetrasonState(
                base_width=self._w,
                bricks=bricks,
                hats=hats,
                to_move=turn_player,
                terminal=False,
                winner=None,
                termination_reason=None,
                total_bricks=total_bricks,
                last_action=last_action,
            )

        return MetrasonState(
            base_width=self._w,
            bricks=bricks,
            hats=hats,
            to_move=nxt,
            terminal=False,
            winner=None,
            termination_reason=None,
            total_bricks=total_bricks,
            last_action=last_action,
        )

    def result(self, state: MetrasonState, action: Action) -> MetrasonState:
        """Apply ``action`` to ``state`` and return the resulting successor state."""
        if state.terminal:
            raise ValueError("Cannot apply an action to a terminal state.")

        mover = state.to_move
        kind = action.kind

        if kind is ActionType.PASS:
            prov = state.provisional_winner()
            reason = "pass_draw" if prov is None else "pass_highest_row"
            return MetrasonState(
                base_width=self._w,
                bricks=state.bricks,
                hats=state.hats,
                to_move=1 - mover,
                terminal=True,
                winner=prov,
                termination_reason=reason,
                total_bricks=state.total_bricks,
                last_action=action,
            )

        assert action.row is not None and action.col is not None
        r, c = action.row, action.col

        if kind is ActionType.PICKUP_HAT:
            new_hats = []
            picked = False
            for h in state.hats:
                if not picked and h.status == "wall" and h.owner == mover and h.row == r and h.col == c:
                    new_hats.append(
                        Hat(hat_id=h.hat_id, status="reserve", owner=mover, row=None, col=None, side=None)
                    )
                    picked = True
                else:
                    new_hats.append(h)
            if not picked:
                raise ValueError(f"No wall hat owned by player {mover} at ({r}, {c}).")
            return self._finalize_turn_state(
                bricks=state.bricks,
                hats=tuple(new_hats),
                mover=mover,
                total_bricks=state.total_bricks,
                last_action=action,
            )

        idx = self._offsets[r] + c
        if state.bricks[idx] != -1:
            raise ValueError(f"Cell ({r}, {c}) is already occupied.")
        bricks_list = list(state.bricks)
        bricks_list[idx] = mover
        new_bricks = tuple(bricks_list)
        new_total = state.total_bricks + 1

        if kind is ActionType.PLACE_WITH_HAT:
            if state.free_inside_hat_at(r, c) is not None or state.free_margin_hats_on_row(r):
                raise ValueError(
                    f"Cannot deploy a reserve hat onto ({r}, {c}) where a free hat can be captured."
                )
            new_hats = []
            deployed = False
            for h in state.hats:
                if not deployed and h.status == "reserve" and h.owner == mover:
                    new_hats.append(
                        Hat(hat_id=h.hat_id, status="wall", owner=mover, row=r, col=c, side=None)
                    )
                    deployed = True
                else:
                    new_hats.append(h)
            if not deployed:
                raise ValueError(f"Player {mover} has no reserve hat to deploy.")
            return self._finalize_turn_state(
                bricks=new_bricks,
                hats=tuple(new_hats),
                mover=mover,
                total_bricks=new_total,
                last_action=action,
            )

        if kind is ActionType.PLACE_BRICK:
            inside_hat: Hat | None = None
            margins: list[Hat] = []
            for h in state.hats:
                if h.status == "free_inside" and h.row == r and h.col == c:
                    inside_hat = h
                elif h.status == "free_margin" and h.row == r:
                    margins.append(h)

            capture_ids: set[int] = set()
            double_win = False
            if inside_hat is not None and margins:
                if self.config.allow_double_free_hat_win:
                    nearest = self._pick_nearest_margin_hat(margins, r, c)
                    capture_ids.add(inside_hat.hat_id)
                    capture_ids.add(nearest.hat_id)
                    double_win = True
                else:
                    capture_ids.add(inside_hat.hat_id)
            elif inside_hat is not None:
                capture_ids.add(inside_hat.hat_id)
            elif margins:
                nearest = self._pick_nearest_margin_hat(margins, r, c)
                capture_ids.add(nearest.hat_id)

            if capture_ids:
                new_hats_t = tuple(
                    Hat(hat_id=h.hat_id, status="wall", owner=mover, row=r, col=c, side=None)
                    if h.hat_id in capture_ids
                    else h
                    for h in state.hats
                )
            else:
                new_hats_t = state.hats

            return self._finalize_turn_state(
                bricks=new_bricks,
                hats=new_hats_t,
                mover=mover,
                total_bricks=new_total,
                last_action=action,
                double_free_hat_win=double_win,
            )

        raise ValueError(f"Unsupported action kind: {kind!r}.")

    def is_terminal(self, state: MetrasonState) -> bool:
        return state.terminal

    def utility(self, state: MetrasonState, player: int) -> float:
        if not state.terminal:
            raise ValueError("utility() called on a non-terminal state.")
        if state.winner is None:
            return 0.0
        return 1.0 if state.winner == player else -1.0

    def display(self, state: MetrasonState) -> str:
        from .renderer import render_ascii

        return render_ascii(state)
