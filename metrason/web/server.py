"""Pure-stdlib ThreadingHTTPServer backend for the Metrason AI web demo."""

from __future__ import annotations

import dataclasses
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from metrason.agents import (
    AlphaBetaAgent,
    MetrasonGreedyAgent,
    RandomAgent,
    heuristic_eval,
    load_ml_eval,
    metrason_move_order,
)
from metrason.games.metrason import (
    CONFIG_PRESETS,
    GameConfig,
    MetrasonGame,
    action_from_dict,
    action_to_dict,
    state_to_dict,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _build_ai_agent(ai_type: str, depth: int, seed: int):
    """Instantiate the requested AI agent cleanly with safe model fallback."""
    t = (ai_type or "ab_heuristic").lower()
    if t == "random":
        return RandomAgent(seed=seed, name="Random")
    if t == "greedy":
        return MetrasonGreedyAgent(strategy="balanced", epsilon=0.0, seed=seed, name="Greedy")
    if t in ("ab_linear", "ab_ridge", "ab_mlp"):
        model_map = {
            "ab_linear": "models/linear_eval_v1.json",
            "ab_ridge": "models/ridge_eval_v1.json",
            "ab_mlp": "models/mlp_eval_v1.json",
        }
        model_path = REPO_ROOT / model_map[t]
        if model_path.exists():
            eval_fn = load_ml_eval(str(model_path))
            return AlphaBetaAgent(
                max_depth=max(1, min(int(depth), 4)),
                eval_fn=eval_fn,
                move_order_fn=metrason_move_order,
                name=f"AlphaBeta ({t[3:].title()}, d={depth})",
            )
    return AlphaBetaAgent(
        max_depth=max(1, min(int(depth), 4)),
        eval_fn=heuristic_eval,
        move_order_fn=metrason_move_order,
        name=f"AlphaBeta (Heuristic, d={depth})",
    )


def _stats_to_dict(agent: Any) -> Optional[Dict[str, Any]]:
    st = getattr(agent, "last_stats", None)
    if st is None:
        return None
    return {
        "nodes_expanded": int(getattr(st, "nodes_expanded", 0)),
        "leaf_evals": int(getattr(st, "leaf_evals", 0)),
        "terminal_evals": int(getattr(st, "terminal_evals", 0)),
        "cutoffs": int(getattr(st, "cutoffs", 0)),
        "prunes": int(getattr(st, "prunes", 0)),
        "max_depth_reached": int(getattr(st, "max_depth_reached", 0)),
        "elapsed_ms": round(1000.0 * float(getattr(st, "elapsed_seconds", 0.0)), 2),
    }


def _player_str(p: Any) -> str:
    s = str(p).lower()
    if "orange" in s or s == "0":
        return "orange"
    if "pink" in s or s == "1":
        return "pink"
    return s


def _parse_first_player(raw: Any) -> int | None:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if s in ("", "random", "none", "auto"):
        return None
    if s in ("orange", "0"):
        return 0
    if s in ("pink", "1"):
        return 1
    return None


class _SessionState:
    """Thread-safe container for the active interactive web game session."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.base_width: int = 15
        self.hat_setup: str = "random"  # Exact PDF default: 3 independent random heights
        self.allow_double_free_hat_win: bool = False  # Exact PDF §5.3 default
        self.first_player_opt: str = "random"  # "random", "orange", "pink"
        self.game_mode: str = "vs_ai"  # "vs_ai", "two_players", "ai_vs_ai"
        self.human_color: str = "orange"  # "orange" or "pink" (used when game_mode == "vs_ai")
        self.human_side: str = "orange"  # Derived: "orange", "pink", "both", "none"
        self.ai_type: str = "ab_ridge"
        self.depth: int = 2
        self.seed: int = 42
        self.ply: int = 0
        self.move_log: List[Dict[str, Any]] = []
        self.last_ai_stats: Optional[Dict[str, Any]] = None
        cfg = GameConfig(
            name="pdf_default",
            base_width=self.base_width,
            num_hats=3,
            hat_setup=self.hat_setup,
            allow_double_free_hat_win=self.allow_double_free_hat_win,
            first_player=None,
        )
        self.game: MetrasonGame = MetrasonGame(cfg)
        self.state: Any = self.game.initial_state(seed=self.seed)
        self.ai_orange = _build_ai_agent(self.ai_type, self.depth, self.seed)
        self.ai_pink = _build_ai_agent(self.ai_type, self.depth, self.seed + 17)

    def _current_ai(self):
        return self.ai_orange if _player_str(self.game.to_move(self.state)) == "orange" else self.ai_pink

    def _is_human_turn(self) -> bool:
        if self.human_side == "none" or self.game.is_terminal(self.state):
            return False
        if self.human_side == "both":
            return True
        return _player_str(self.game.to_move(self.state)) == self.human_side

    def serialize(self) -> Dict[str, Any]:
        is_term = bool(self.game.is_terminal(self.state))
        legal = [] if is_term else [action_to_dict(a) for a in self.game.actions(self.state)]
        winner = None
        reason = None
        if is_term:
            players = list(self.game.players())
            u0 = float(self.game.utility(self.state, players[0]))
            u1 = float(self.game.utility(self.state, players[1]))
            if u0 > u1:
                winner = _player_str(players[0])
            elif u1 > u0:
                winner = _player_str(players[1])
            else:
                winner = "draw"
            reason = str(getattr(self.state, "termination_reason", "")) or None

        return {
            "base_width": self.base_width,
            "hat_setup": self.hat_setup,
            "allow_double_free_hat_win": self.allow_double_free_hat_win,
            "first_player": self.first_player_opt,
            "game_mode": self.game_mode,
            "human_color": self.human_color,
            "human_side": self.human_side,
            "ai_type": self.ai_type,
            "depth": self.depth,
            "ply": self.ply,
            "is_terminal": is_term,
            "winner": winner,
            "termination_reason": reason,
            "to_move": _player_str(self.game.to_move(self.state)),
            "state": state_to_dict(self.state),
            "legal_actions": legal,
            "move_log": self.move_log[-40:],
            "ai_stats": self.last_ai_stats,
        }

    def start_new(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            # Resolve game_mode + human_color (also accepts legacy human_side for backwards compatibility)
            if "game_mode" in payload:
                gm = str(payload.get("game_mode", "vs_ai")).lower()
                if gm not in ("vs_ai", "two_players", "ai_vs_ai"):
                    gm = "vs_ai"
                self.game_mode = gm
                hc = str(payload.get("human_color", self.human_color)).lower()
                self.human_color = hc if hc in ("orange", "pink") else "orange"
                if self.game_mode == "two_players":
                    self.human_side = "both"
                elif self.game_mode == "ai_vs_ai":
                    self.human_side = "none"
                else:
                    self.human_side = self.human_color
            elif "human_side" in payload:
                hs = str(payload.get("human_side", "orange")).lower()
                self.human_side = hs
                if hs == "both":
                    self.game_mode = "two_players"
                elif hs == "none":
                    self.game_mode = "ai_vs_ai"
                else:
                    self.game_mode = "vs_ai"
                    self.human_color = hs if hs in ("orange", "pink") else "orange"

            # Optional legacy preset fallback if explicitly passed
            base_cfg: GameConfig | None = None
            preset_name = payload.get("preset")
            if preset_name and str(preset_name) in CONFIG_PRESETS:
                base_cfg = CONFIG_PRESETS[str(preset_name)]

            raw_bw = payload.get("base_width")
            if raw_bw is not None:
                self.base_width = max(7, min(int(raw_bw), 22))
            elif base_cfg is not None:
                self.base_width = int(base_cfg.base_width)

            raw_hs = payload.get("hat_setup")
            if raw_hs is not None:
                hs_val = str(raw_hs).lower()
                if hs_val in ("random", "symmetric_tiered", "symmetric_center_race"):
                    self.hat_setup = hs_val
            elif base_cfg is not None:
                self.hat_setup = str(base_cfg.hat_setup)

            if "allow_double_free_hat_win" in payload:
                self.allow_double_free_hat_win = bool(payload["allow_double_free_hat_win"])
            elif base_cfg is not None:
                self.allow_double_free_hat_win = bool(base_cfg.allow_double_free_hat_win)

            if "first_player" in payload:
                fp_parsed = _parse_first_player(payload.get("first_player"))
            elif base_cfg is not None:
                fp_parsed = base_cfg.first_player
            else:
                fp_parsed = _parse_first_player(self.first_player_opt)
            self.first_player_opt = "random" if fp_parsed is None else ("orange" if fp_parsed == 0 else "pink")

            self.ai_type = str(payload.get("ai_type", self.ai_type)).lower()
            self.depth = max(1, min(int(payload.get("depth", self.depth)), 4))
            self.seed = int(payload.get("seed", 42))

            cfg = GameConfig(
                name="custom",
                base_width=self.base_width,
                num_hats=3,
                hat_setup=self.hat_setup,
                allow_double_free_hat_win=self.allow_double_free_hat_win,
                first_player=fp_parsed,
                target_row=None,
            )
            self.game = MetrasonGame(cfg)
            self.state = self.game.initial_state(seed=self.seed)
            self.ply = 0
            self.move_log = []
            self.last_ai_stats = None
            self.ai_orange = _build_ai_agent(self.ai_type, self.depth, self.seed)
            self.ai_pink = _build_ai_agent(self.ai_type, self.depth, self.seed + 17)

            # If AI is scheduled to move first (e.g. random coin flip or human picked Pink),
            # automatically take the opening move.
            if self.human_side in ("orange", "pink") and not self._is_human_turn():
                self._apply_ai_move_unlocked()
            return self.serialize()

    def _apply_ai_move_unlocked(self) -> None:
        if self.game.is_terminal(self.state):
            return
        agent = self._current_ai()
        player_name = _player_str(self.game.to_move(self.state))
        action = agent.select_action(self.game, self.state)
        self.state = self.game.result(self.state, action)
        self.ply += 1
        stats = _stats_to_dict(agent)
        self.last_ai_stats = stats
        self.move_log.append(
            {
                "ply": self.ply,
                "player": player_name,
                "actor": "ai",
                "action": action_to_dict(action),
                "stats": stats,
            }
        )

    def apply_human_move(self, action_dict: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            if self.game.is_terminal(self.state):
                return self.serialize()
            if not self._is_human_turn():
                raise ValueError("It is not the human player's turn.")
            action = action_from_dict(action_dict)
            legal = list(self.game.actions(self.state))
            if action not in legal:
                raise ValueError(f"Illegal action: {action_dict}")
            player_name = _player_str(self.game.to_move(self.state))
            self.state = self.game.result(self.state, action)
            self.ply += 1
            self.move_log.append(
                {
                    "ply": self.ply,
                    "player": player_name,
                    "actor": "human",
                    "action": action_to_dict(action),
                }
            )
            if not self.game.is_terminal(self.state) and self.human_side in ("orange", "pink"):
                self._apply_ai_move_unlocked()
            return self.serialize()

    def ai_step(self) -> Dict[str, Any]:
        with self.lock:
            if not self.game.is_terminal(self.state):
                self._apply_ai_move_unlocked()
            return self.serialize()


def _make_handler(session: _SessionState):
    class MetrasonRequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            body = self.rfile.read(length).decode("utf-8")
            return json.loads(body) if body.strip() else {}

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                html_path = STATIC_DIR / "index.html"
                if not html_path.exists():
                    self._send_json(404, {"error": "index.html not found"})
                    return
                raw = html_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if parsed.path == "/api/presets":
                presets = []
                for name, cfg in CONFIG_PRESETS.items():
                    presets.append(
                        {
                            "name": name,
                            "width": int(getattr(cfg, "base_width", 17)),
                            "allow_double_free_hat_win": bool(getattr(cfg, "allow_double_free_hat_win", True)),
                        }
                    )
                self._send_json(200, {"presets": presets})
                return

            self._send_json(404, {"error": f"Unknown route: {parsed.path}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                payload = self._read_json()
                if parsed.path == "/api/new":
                    self._send_json(200, session.start_new(payload))
                    return
                if parsed.path == "/api/move":
                    action_dict = payload.get("action", payload)
                    self._send_json(200, session.apply_human_move(action_dict))
                    return
                if parsed.path == "/api/ai_step":
                    self._send_json(200, session.ai_step())
                    return
                self._send_json(404, {"error": f"Unknown route: {parsed.path}"})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep terminal output crisp
            return

    return MetrasonRequestHandler


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the Metrason AI interactive web server."""
    session = _SessionState()
    handler_cls = _make_handler(session)
    server = ThreadingHTTPServer((host, int(port)), handler_cls)
    print(f"Metrason AI web server running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Metrason AI web server...")
    finally:
        server.server_close()
