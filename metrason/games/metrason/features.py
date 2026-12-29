"""Domain feature extraction for Metrason evaluation and ML models."""

from __future__ import annotations

from .state import Hat, MetrasonState, row_offsets, total_cells

FEATURE_NAMES: tuple[str, ...] = (
    "max_height_diff",
    "top_row_share_diff",
    "top_row_sole_owner",
    "owned_hats_diff",
    "wall_hats_diff",
    "reserve_hats_diff",
    "brick_count_diff",
    "center_brick_diff",
    "progress_ratio",
    "free_hats_remaining",
    "double_threat_immediate_p",
    "double_threat_immediate_opp",
    "hat_win_progress_p",
    "hat_win_progress_opp",
    "upper_brick_diff",
    "is_to_move",
    "parity_advantage",
    "margin_hat_threat_p",
    "margin_hat_threat_opp",
    "blocked_support_diff",
)


class MetrasonFeatureExtractor:
    """Extracts normalized, perspective-symmetric numeric features from ``MetrasonState``."""

    feature_names: tuple[str, ...] = FEATURE_NAMES

    def extract(self, state: MetrasonState, perspective_player: int) -> list[float]:
        p = perspective_player
        opp = 1 - p
        w = state.base_width
        offsets = row_offsets(w)
        bricks = state.bricks
        tot_cells = total_cells(w)
        tot_bricks = state.total_bricks

        # Single pass over bricks
        h_p = -1
        h_opp = -1
        count_p = 0
        count_opp = 0
        upper_p = 0.0
        upper_opp = 0.0
        center_sum_p = 0.0
        center_sum_opp = 0.0
        top_row = -1
        top_p = 0
        top_opp = 0

        for r in range(w):
            rw = w - r
            start = offsets[r]
            mid = (rw - 1) * 0.5
            denom = mid if mid > 0.0 else 1.0
            row_p = 0
            row_opp = 0
            weight = r + 1.0
            for c in range(rw):
                val = bricks[start + c]
                if val == -1:
                    continue
                prox = 1.0 - abs(c - mid) / denom
                if val == p:
                    count_p += 1
                    row_p += 1
                    h_p = r
                    upper_p += weight
                    center_sum_p += prox * weight
                else:
                    count_opp += 1
                    row_opp += 1
                    h_opp = r
                    upper_opp += weight
                    center_sum_opp += prox * weight
            if row_p or row_opp:
                top_row = r
                top_p = row_p
                top_opp = row_opp

        max_height_diff = (h_p - h_opp) / float(w)
        if top_row >= 0:
            top_total = top_p + top_opp
            top_row_share_diff = (top_p - top_opp) / float(top_total)
            if top_p > 0 and top_opp == 0:
                top_row_sole_owner = 1.0
            elif top_opp > 0 and top_p == 0:
                top_row_sole_owner = -1.0
            else:
                top_row_sole_owner = 0.0
        else:
            top_row_share_diff = 0.0
            top_row_sole_owner = 0.0

        # Hat counts and positions
        wall_p = 0
        wall_opp = 0
        res_p = 0
        res_opp = 0
        num_free = 0
        wall_pos: dict[tuple[int, int], int] = {}
        free_inside: set[tuple[int, int]] = set()
        free_margin_rows: set[int] = set()

        for h in state.hats:
            st = h.status
            if st == "wall":
                if h.owner == p:
                    wall_p += 1
                elif h.owner == opp:
                    wall_opp += 1
                if h.row is not None and h.col is not None and h.owner is not None:
                    wall_pos[(h.row, h.col)] = h.owner
            elif st == "reserve":
                if h.owner == p:
                    res_p += 1
                elif h.owner == opp:
                    res_opp += 1
            elif st == "free_inside":
                num_free += 1
                if h.row is not None and h.col is not None:
                    free_inside.add((h.row, h.col))
            elif st == "free_margin":
                num_free += 1
                if h.row is not None:
                    free_margin_rows.add(h.row)

        owned_p = wall_p + res_p
        owned_opp = wall_opp + res_opp
        owned_hats_diff = (owned_p - owned_opp) / 3.0
        wall_hats_diff = (wall_p - wall_opp) / 3.0
        reserve_hats_diff = (res_p - res_opp) / 3.0
        free_hats_remaining = num_free / 3.0

        brick_count_diff = (count_p - count_opp) / float(max(1, tot_bricks))
        avg_center_p = center_sum_p / upper_p if upper_p > 0.0 else 0.0
        avg_center_opp = center_sum_opp / upper_opp if upper_opp > 0.0 else 0.0
        center_brick_diff = avg_center_p - avg_center_opp

        progress_ratio = tot_bricks / float(tot_cells) if tot_cells > 0 else 0.0
        upper_brick_diff = (upper_p - upper_opp) / float(max(1, tot_cells))

        is_to_move = 1.0 if state.to_move == p else -1.0
        remaining = tot_cells - tot_bricks
        parity_sign = 1.0 if state.to_move == p else -1.0
        parity_advantage = parity_sign if (remaining & 1) == 1 else -parity_sign

        # Tactical immediate threats based on currently legal brick slots
        double_threat = False
        can_reach_free_inside = False
        can_reach_free_margin = False
        blocked_by_p = 0
        blocked_by_opp = 0

        if not state.terminal and (free_inside or free_margin_rows or wall_pos):
            for r in range(w):
                rw = w - r
                off = offsets[r]
                prev_off = offsets[r - 1] if r > 0 else 0
                for c in range(rw):
                    if bricks[off + c] != -1:
                        continue
                    if r > 0 and (bricks[prev_off + c] == -1 or bricks[prev_off + c + 1] == -1):
                        continue
                    # Check wall hat blocking on this supported empty slot
                    blockers: list[int] = []
                    if wall_pos:
                        if r > 0:
                            o = wall_pos.get((r - 1, c))
                            if o is not None:
                                blockers.append(o)
                            o = wall_pos.get((r - 1, c + 1))
                            if o is not None:
                                blockers.append(o)
                        o = wall_pos.get((r, c - 1))
                        if o is not None:
                            blockers.append(o)
                        o = wall_pos.get((r, c + 1))
                        if o is not None:
                            blockers.append(o)
                    if blockers:
                        if p in blockers:
                            blocked_by_p += 1
                        if opp in blockers:
                            blocked_by_opp += 1
                        continue
                    has_in = (r, c) in free_inside
                    has_mg = r in free_margin_rows
                    if has_in and has_mg:
                        double_threat = True
                    if has_in:
                        can_reach_free_inside = True
                    if has_mg:
                        can_reach_free_margin = True

        can_reach_any_free = can_reach_free_inside or can_reach_free_margin
        double_threat_p = 1.0 if (double_threat or (owned_p >= 2 and can_reach_any_free)) and state.to_move == p else 0.0
        double_threat_opp = 1.0 if (double_threat or (owned_opp >= 2 and can_reach_any_free)) and state.to_move == opp else 0.0
        hat_win_progress_p = 1.0 if (owned_p >= 2 and can_reach_any_free) else 0.0
        hat_win_progress_opp = 1.0 if (owned_opp >= 2 and can_reach_any_free) else 0.0
        margin_threat_p = 1.0 if (can_reach_free_margin and state.to_move == p) else 0.0
        margin_threat_opp = 1.0 if (can_reach_free_margin and state.to_move == opp) else 0.0
        blocked_support_diff = (blocked_by_p - blocked_by_opp) / float(max(1, w))

        return [
            max_height_diff,
            top_row_share_diff,
            top_row_sole_owner,
            owned_hats_diff,
            wall_hats_diff,
            reserve_hats_diff,
            brick_count_diff,
            center_brick_diff,
            progress_ratio,
            free_hats_remaining,
            double_threat_p,
            double_threat_opp,
            hat_win_progress_p,
            hat_win_progress_opp,
            upper_brick_diff,
            is_to_move,
            parity_advantage,
            margin_threat_p,
            margin_threat_opp,
            blocked_support_diff,
        ]

    def extract_dict(self, state: MetrasonState, perspective_player: int) -> dict[str, float]:
        vals = self.extract(state, perspective_player)
        return dict(zip(self.feature_names, vals))
