"""High-craft animated GIF renderer for Metrason game replays using Pillow."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

# Palette matching the sunlit clay-and-origami workshop UI
COLOR_SKY_TOP = (184, 214, 237)
COLOR_SKY_BOTTOM = (242, 235, 215)
COLOR_GRASS_TOP = (111, 150, 97)
COLOR_GRASS_BOTTOM = (78, 111, 69)
COLOR_CARD_BG = (247, 243, 234)
COLOR_CARD_BORDER = (196, 190, 176)
COLOR_TEXT_DARK = (36, 48, 43)
COLOR_TEXT_MUTED = (79, 95, 88)

COLOR_ORANGE = (217, 101, 47)      # terracotta orange
COLOR_ORANGE_DARK = (177, 72, 26)
COLOR_ORANGE_LIGHT = (238, 138, 82)

COLOR_PINK = (194, 77, 120)        # rose clay pink
COLOR_PINK_DARK = (147, 50, 86)
COLOR_PINK_LIGHT = (224, 115, 156)

COLOR_EMPTY_FILL = (244, 241, 232)
COLOR_EMPTY_BORDER = (192, 196, 188)

COLOR_FREE_HAT = (97, 114, 122)    # crisp folded slate paper
COLOR_FREE_HAT_FILL = (248, 246, 239)


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Safely load a crisp TrueType font on Windows/Linux/macOS with fallback."""
    candidates = (
        ["arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
        if bold
        else ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _player_idx(val: Any) -> Optional[int]:
    if val is None:
        return None
    if isinstance(val, int):
        return val
    s = str(val).lower()
    if "orange" in s or s == "0":
        return 0
    if "pink" in s or s == "1":
        return 1
    return None


def _draw_gradient_bg(width: int, height: int) -> Image.Image:
    """Create a subtle warm sky-to-grass gradient background."""
    img = Image.new("RGB", (width, height), COLOR_SKY_TOP)
    draw = ImageDraw.Draw(img)
    grass_y = int(height * 0.87)

    for y in range(grass_y):
        t = y / max(grass_y - 1, 1)
        r = int(COLOR_SKY_TOP[0] + (COLOR_SKY_BOTTOM[0] - COLOR_SKY_TOP[0]) * t)
        g = int(COLOR_SKY_TOP[1] + (COLOR_SKY_BOTTOM[1] - COLOR_SKY_TOP[1]) * t)
        b = int(COLOR_SKY_TOP[2] + (COLOR_SKY_BOTTOM[2] - COLOR_SKY_TOP[2]) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Layered distant sage hills + crisp meadow line
    draw.pieslice([-120, grass_y - 68, int(width * 0.62), grass_y + 72], 180, 360, fill=(169, 195, 155))
    draw.pieslice([int(width * 0.36), grass_y - 52, width + 140, grass_y + 66], 180, 360, fill=(133, 170, 118))

    for y in range(grass_y, height):
        t = (y - grass_y) / max(height - grass_y - 1, 1)
        r = int(COLOR_GRASS_TOP[0] + (COLOR_GRASS_BOTTOM[0] - COLOR_GRASS_TOP[0]) * t)
        g = int(COLOR_GRASS_TOP[1] + (COLOR_GRASS_BOTTOM[1] - COLOR_GRASS_TOP[1]) * t)
        b = int(COLOR_GRASS_TOP[2] + (COLOR_GRASS_BOTTOM[2] - COLOR_GRASS_TOP[2]) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Subtle stone plinth horizon line
    draw.line([(0, grass_y), (width, grass_y)], fill=(96, 128, 84), width=2)
    return img


def _draw_origami_hat(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    owner: Optional[int],
    free: bool = False,
) -> None:
    """Draw a classic folded-newspaper mason's paper hat with ruled ribs and flared brim."""
    w_half = size * 0.96
    crown_w = size * 0.64
    peak_h = size * 0.66
    cuff_top = cy + size * 0.04
    cuff_bot = cy + size * 0.34
    v_lift = size * 0.09

    if free or owner is None:
        fill_l = (250, 248, 241)
        fill_r = (224, 222, 214)
        cuff_l = (242, 239, 230)
        cuff_r = (212, 211, 204)
        outline = (75, 85, 90)
        fiber = (150, 158, 162)
    elif owner == 0:
        fill_l = (248, 173, 120)
        fill_r = (217, 101, 47)
        cuff_l = (239, 139, 79)
        cuff_r = (194, 82, 30)
        outline = (94, 34, 8)
        fiber = (166, 68, 22)
    else:
        fill_l = (240, 153, 187)
        fill_r = (194, 77, 120)
        cuff_l = (229, 122, 164)
        cuff_r = (176, 62, 104)
        outline = (79, 21, 42)
        fiber = (146, 46, 82)

    # Crown panels (sunlit left, shaded right)
    draw.polygon([(cx - crown_w, cuff_top), (cx, cy - peak_h), (cx, cuff_top - v_lift)], fill=fill_l, outline=outline)
    draw.polygon([(cx, cy - peak_h), (cx + crown_w, cuff_top), (cx, cuff_top - v_lift)], fill=fill_r, outline=outline)

    # Subtle vertical paper fold ribs on the crown
    for frac in (-0.65, -0.35, 0.35, 0.65):
        rx = cx + crown_w * frac
        top_y = (cy - peak_h) + abs(frac) * (cuff_top - (cy - peak_h))
        draw.line([(rx, top_y + 1), (rx, cuff_top - 1)], fill=fiber, width=1)

    # Flared folded brim cuff (left & right wings)
    draw.polygon(
        [
            (cx - w_half, cuff_top),
            (cx, cuff_top - v_lift),
            (cx, cuff_bot - v_lift * 0.5),
            (cx - w_half * 0.96, cuff_bot),
        ],
        fill=cuff_l,
        outline=outline,
    )
    draw.polygon(
        [
            (cx, cuff_top - v_lift),
            (cx + w_half, cuff_top),
            (cx + w_half * 0.96, cuff_bot),
            (cx, cuff_bot - v_lift * 0.5),
        ],
        fill=cuff_r,
        outline=outline,
    )
    # Horizontal ruled line on cuff
    mid_y = (cuff_top + cuff_bot) * 0.5 - v_lift * 0.35
    draw.line([(cx - w_half * 0.92, mid_y), (cx + w_half * 0.92, mid_y)], fill=fiber, width=1)
    # Center vertical crease
    draw.line([(cx, cy - peak_h), (cx, cuff_bot - v_lift * 0.5)], fill=outline, width=1)


def _extract_board_info(state_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize state dictionary fields gracefully across serialization formats."""
    width = int(state_dict.get("width", state_dict.get("base_width", 17)))
    bricks = state_dict.get("bricks", {})
    # Support dict {"r,c": owner}, nested list of rows, OR flat row-major pyramid list
    brick_map: Dict[Tuple[int, int], int] = {}
    if isinstance(bricks, dict):
        for k, v in bricks.items():
            owner = _player_idx(v)
            if owner is None:
                continue
            if isinstance(k, str) and "," in k:
                r_s, c_s = k.split(",", 1)
                brick_map[(int(r_s.strip(" ()")), int(c_s.strip(" ()")))] = owner
    elif isinstance(bricks, list):
        if bricks and isinstance(bricks[0], list):
            for r, row in enumerate(bricks):
                for c, cell in enumerate(row):
                    owner = _player_idx(cell)
                    if owner is not None:
                        brick_map[(r, c)] = owner
        else:
            idx = 0
            for r in range(width):
                rw = width - r
                for c in range(rw):
                    if idx >= len(bricks):
                        break
                    val = bricks[idx]
                    idx += 1
                    if val in (0, 1):
                        brick_map[(r, c)] = int(val)

    # Parse hats
    wall_hats: List[Tuple[int, int, Optional[int]]] = []
    free_hats: List[Tuple[int, int]] = []
    margin_hats: List[Tuple[str, int]] = []
    reserve_counts = [0, 0]

    raw_hats = state_dict.get("hats", state_dict.get("wall_hats", []))
    if isinstance(raw_hats, dict):
        for k, v in raw_hats.items():
            if isinstance(k, str) and "," in k:
                r_s, c_s = k.split(",", 1)
                r, c = int(r_s.strip(" ()")), int(c_s.strip(" ()"))
                owner = _player_idx(v) if not isinstance(v, dict) else _player_idx(v.get("owner"))
                if owner is None or (isinstance(v, dict) and v.get("free")):
                    free_hats.append((r, c))
                else:
                    wall_hats.append((r, c, owner))
    elif isinstance(raw_hats, list):
        for item in raw_hats:
            if not isinstance(item, dict):
                continue
            status = str(item.get("status", "")).lower()
            owner = _player_idx(item.get("owner"))
            row = item.get("row", item.get("r"))
            col = item.get("col", item.get("c"))
            side = item.get("side")

            if status == "reserve":
                if owner in (0, 1):
                    reserve_counts[owner] += 1
                continue
            if status == "free_margin":
                if row is not None:
                    margin_hats.append((str(side or "left").lower(), int(row)))
                continue
            if status == "free_inside":
                if row is not None and col is not None:
                    free_hats.append((int(row), int(col)))
                continue
            if status == "wall":
                if row is not None and col is not None and owner in (0, 1):
                    wall_hats.append((int(row), int(col), owner))
                continue
            # Generic fallback
            if row is not None and col is not None:
                if owner is None or item.get("free"):
                    free_hats.append((int(row), int(col)))
                else:
                    wall_hats.append((int(row), int(col), owner))

    for item in state_dict.get("free_hats", []) or []:
        if isinstance(item, dict) and item.get("row", item.get("r")) is not None:
            free_hats.append((int(item.get("row", item.get("r"))), int(item.get("col", item.get("c", 0)))))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            free_hats.append((int(item[0]), int(item[1])))

    for item in state_dict.get("margin_hats", []) or []:
        if isinstance(item, dict) and item.get("row", item.get("r")) is not None:
            side = str(item.get("side", "left")).lower()
            row = int(item.get("row", item.get("r")))
            margin_hats.append((side, row))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            margin_hats.append((str(item[0]).lower(), int(item[1])))

    # Derive exact max heights from bricks if not provided
    mh = [0, 0]
    for (r, _c), owner in brick_map.items():
        if owner in (0, 1) and r + 1 > mh[owner]:
            mh[owner] = r + 1
    if "max_heights" in state_dict:
        max_heights = state_dict["max_heights"]
        if isinstance(max_heights, dict):
            mh = [
                int(max_heights.get("orange", max_heights.get("0", mh[0]))),
                int(max_heights.get("pink", max_heights.get("1", mh[1]))),
            ]
        elif isinstance(max_heights, (list, tuple)) and len(max_heights) >= 2:
            mh = [int(max_heights[0]), int(max_heights[1])]

    if "reserve_hats" in state_dict:
        reserve = state_dict["reserve_hats"]
        if isinstance(reserve, dict):
            reserve_counts = [
                int(reserve.get("orange", reserve.get("0", reserve_counts[0]))),
                int(reserve.get("pink", reserve.get("1", reserve_counts[1]))),
            ]
        elif isinstance(reserve, (list, tuple)) and len(reserve) >= 2:
            reserve_counts = [int(reserve[0]), int(reserve[1])]

    to_move = _player_idx(state_dict.get("to_move", 0))
    if to_move is None:
        to_move = 0

    return {
        "width": width,
        "bricks": brick_map,
        "wall_hats": wall_hats,
        "free_hats": free_hats,
        "margin_hats": margin_hats,
        "max_heights": mh,
        "reserve_hats": reserve_counts,
        "to_move": to_move,
        "wall_hat_counts": [
            sum(1 for _, _, o in wall_hats if o == 0),
            sum(1 for _, _, o in wall_hats if o == 1),
        ],
    }


def _render_frame(
    base_bg: Image.Image,
    state_dict: Dict[str, Any],
    ply: int,
    total_plies: int,
    move_label: str,
    banner_text: Optional[str],
    fonts: Dict[str, ImageFont.ImageFont],
) -> Image.Image:
    """Render one crisp 900x540 frame."""
    W, H = base_bg.size
    frame = base_bg.copy()
    draw = ImageDraw.Draw(frame)
    info = _extract_board_info(state_dict)

    # Top HUD bar
    draw.rounded_rectangle([18, 12, W - 18, 72], radius=12, fill=COLOR_CARD_BG, outline=COLOR_CARD_BORDER, width=2)

    # Orange badge (left)
    draw.rounded_rectangle([30, 22, 275, 62], radius=8, fill=(255, 247, 237), outline=COLOR_ORANGE, width=2)
    draw.text((42, 28), "ORANGE", fill=COLOR_ORANGE_DARK, font=fonts["bold_sm"])
    o_txt = f"H:{info['max_heights'][0]}  W:{info['wall_hat_counts'][0]}  R:{info['reserve_hats'][0]}"
    draw.text((120, 29), o_txt, fill=COLOR_TEXT_DARK, font=fonts["reg_sm"])

    # Center turn & ply
    turn_name = "ORANGE" if info["to_move"] == 0 else "PINK"
    turn_color = COLOR_ORANGE if info["to_move"] == 0 else COLOR_PINK
    draw.text((W // 2, 22), f"METRASON  •  PLY {ply}/{total_plies}", fill=COLOR_TEXT_DARK, font=fonts["bold_md"], anchor="mt")
    draw.text((W // 2, 46), f"Turn: {turn_name}   |   {move_label}", fill=turn_color if move_label else COLOR_TEXT_MUTED, font=fonts["reg_xs"], anchor="mt")

    # Pink badge (right)
    draw.rounded_rectangle([W - 275, 22, W - 30, 62], radius=8, fill=(253, 242, 248), outline=COLOR_PINK, width=2)
    draw.text((W - 262, 28), "PINK", fill=COLOR_PINK_DARK, font=fonts["bold_sm"])
    p_txt = f"H:{info['max_heights'][1]}  W:{info['wall_hat_counts'][1]}  R:{info['reserve_hats'][1]}"
    draw.text((W - 196, 29), p_txt, fill=COLOR_TEXT_DARK, font=fonts["reg_sm"])

    # Pyramid geometry
    board_w = info["width"]
    avail_w = W - 180
    avail_h = int(H * 0.87) - 102
    brick_w = min(avail_w / max(board_w, 1), (avail_h / max(board_w, 1)) * 2.05)
    brick_h = min(brick_w * 0.48, avail_h / max(board_w, 1))
    gap = 1.6

    pyramid_pixel_w = board_w * brick_w
    origin_x = (W - pyramid_pixel_w) / 2.0
    base_y = int(H * 0.87) - 4

    def _slot_rect(r: int, c: int) -> Tuple[float, float, float, float]:
        row_offset = r * (brick_w / 2.0)
        x0 = origin_x + row_offset + c * brick_w + gap / 2.0
        y1 = base_y - r * brick_h - gap / 2.0
        y0 = y1 - brick_h + gap
        x1 = x0 + brick_w - gap
        return x0, y0, x1, y1

    # Draw empty + filled bricks
    for r in range(board_w):
        row_len = board_w - r
        for c in range(row_len):
            x0, y0, x1, y1 = _slot_rect(r, c)
            owner = info["bricks"].get((r, c))
            if owner is None:
                draw.rounded_rectangle([x0, y0, x1, y1], radius=2, fill=COLOR_EMPTY_FILL, outline=COLOR_EMPTY_BORDER, width=1)
            else:
                fill = COLOR_ORANGE if owner == 0 else COLOR_PINK
                dark = COLOR_ORANGE_DARK if owner == 0 else COLOR_PINK_DARK
                light = COLOR_ORANGE_LIGHT if owner == 0 else COLOR_PINK_LIGHT
                draw.rounded_rectangle([x0, y0, x1, y1], radius=2, fill=fill, outline=dark, width=1)
                # Subtle top highlight for crisp depth
                draw.line([(x0 + 2, y0 + 1.5), (x1 - 2, y0 + 1.5)], fill=light, width=1)

    hat_sz = max(7.5, min(brick_h * 0.56, 15.0))
    # Draw free inside hats
    for r, c in info["free_hats"]:
        if 0 <= r < board_w and 0 <= c < board_w - r:
            x0, y0, x1, y1 = _slot_rect(r, c)
            _draw_origami_hat(draw, (x0 + x1) / 2.0, (y0 + y1) / 2.0, hat_sz, owner=None, free=True)

    # Draw wall hats (owned)
    for r, c, owner in info["wall_hats"]:
        if 0 <= r < board_w and 0 <= c < board_w - r:
            x0, y0, x1, y1 = _slot_rect(r, c)
            _draw_origami_hat(draw, (x0 + x1) / 2.0, y0 - hat_sz * 0.12, hat_sz, owner=owner, free=False)

    # Draw margin hats floating left/right at exact row height
    for side, r in info["margin_hats"]:
        y_mid = base_y - (r + 0.5) * brick_h
        if "left" in side:
            cx = origin_x + r * (brick_w / 2.0) - max(22.0, brick_w * 0.65)
        else:
            cx = origin_x + r * (brick_w / 2.0) + (board_w - r) * brick_w + max(22.0, brick_w * 0.65)
        _draw_origami_hat(draw, cx, y_mid, hat_sz * 1.05, owner=None, free=True)

    # Draw meadow reserve (rest) pedestals for Orange (left) & Pink (right)
    res_o, res_p = info["reserve_hats"][0], info["reserve_hats"][1]
    shelf_w, shelf_h = 122, 8
    shelf_y = base_y + 24
    for sx, label, owner, cnt, border_col in (
        (36, "Orange rest", 0, res_o, COLOR_ORANGE),
        (W - 36 - shelf_w, "Pink rest", 1, res_p, COLOR_PINK),
    ):
        draw.rounded_rectangle([sx, shelf_y, sx + shelf_w, shelf_y + shelf_h], radius=3, fill=COLOR_CARD_BG, outline=border_col, width=1)
        lbl = f"{label} ({cnt})" if cnt > 0 else label
        draw.text((sx + shelf_w / 2, shelf_y + shelf_h + 10), lbl, fill=(247, 243, 234), font=fonts["reg_xs"], anchor="mm")
        if cnt > 0:
            spacing = min(30.0, (shelf_w - 20.0) / max(1, cnt))
            start_x = sx + shelf_w / 2.0 - ((cnt - 1) * spacing) / 2.0
            for i in range(cnt):
                _draw_origami_hat(draw, start_x + i * spacing, shelf_y - 6, 12.5, owner=owner, free=False)

    # Victory banner on final frame
    if banner_text:
        bw, bh = 520, 68
        bx0, by0 = (W - bw) // 2, H // 2 - bh // 2 - 18
        draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=14, fill=(36, 48, 43), outline=(232, 180, 74), width=3)
        draw.text((W // 2, by0 + bh // 2), banner_text, fill=(247, 243, 234), font=fonts["bold_lg"], anchor="mm")

    return frame


def render_game_gif(
    replay_dict: dict,
    output_path: str = "assets/demo.gif",
    frame_duration_ms: int = 320,
    max_frames: int = 90,
) -> str:
    """Render a Metrason replay dictionary into a compact, high-clarity animated GIF."""
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Collect frame states from common replay structures
    raw_frames: List[Tuple[Dict[str, Any], int, str]] = []
    if "initial_state" in replay_dict and isinstance(replay_dict["initial_state"], dict):
        raw_frames.append((replay_dict["initial_state"], 0, "Initial Board"))

    steps = replay_dict.get("steps", []) or []
    total_plies = len(steps)
    for i, step in enumerate(steps, start=1):
        st = step.get("state_after", step.get("state"))
        if not isinstance(st, dict):
            continue
        act = step.get("action", {})
        if isinstance(act, dict):
            if act.get("label"):
                move_label = str(act["label"])
            else:
                a_type = str(act.get("kind", act.get("type", act.get("action_type", "MOVE"))))
                r, c = act.get("row", act.get("r")), act.get("col", act.get("c"))
                move_label = f"{a_type} ({r},{c})" if (r is not None and c is not None) else a_type
        else:
            move_label = str(act)
        raw_frames.append((st, i, move_label))

    if not raw_frames:
        raise ValueError("replay_dict contains no renderable states.")

    # Subsample evenly if game exceeds max_frames (always preserve first & last frame)
    if len(raw_frames) > max_frames:
        indices = sorted(
            set(
                [0, len(raw_frames) - 1]
                + [int(round(i * (len(raw_frames) - 1) / (max_frames - 1))) for i in range(max_frames)]
            )
        )
        sampled = [raw_frames[idx] for idx in indices]
    else:
        sampled = raw_frames

    # Determine victory banner text (check top-level OR final_state from episode_to_replay_dict)
    final_state = replay_dict.get("final_state") if isinstance(replay_dict.get("final_state"), dict) else {}
    winner = replay_dict.get("winner")
    if winner is None:
        winner = final_state.get("winner")
    raw_reason = replay_dict.get("termination_reason") or final_state.get("termination_reason") or ""
    reason = str(raw_reason).replace("_", " ").title()
    w_idx = _player_idx(winner)
    if w_idx == 0:
        banner = f"ORANGE WINS! ({reason})" if reason else "ORANGE WINS!"
    elif w_idx == 1:
        banner = f"PINK WINS! ({reason})" if reason else "PINK WINS!"
    else:
        banner = f"DRAW! ({reason})" if reason else "DRAW!"

    base_bg = _draw_gradient_bg(900, 540)
    fonts = {
        "bold_lg": _load_font(22, bold=True),
        "bold_md": _load_font(17, bold=True),
        "bold_sm": _load_font(14, bold=True),
        "reg_sm": _load_font(14, bold=False),
        "reg_xs": _load_font(13, bold=False),
    }

    images: List[Image.Image] = []
    durations: List[int] = []

    last_idx = len(sampled) - 1
    for idx, (st_dict, ply, move_label) in enumerate(sampled):
        is_last = idx == last_idx
        img = _render_frame(
            base_bg=base_bg,
            state_dict=st_dict,
            ply=ply,
            total_plies=total_plies,
            move_label=move_label,
            banner_text=banner if is_last else None,
            fonts=fonts,
        )
        # Convert to adaptive 128-color palette for compact README-friendly GIFs
        images.append(img.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))
        durations.append(2500 if is_last else (750 if idx == 0 else int(frame_duration_ms)))

    images[0].save(
        out_path,
        save_all=True,
        append_images=images[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    return str(out_path)
