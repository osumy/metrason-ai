"""Pure-JSON evaluator for trained linear, ridge, and MLP value models."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from metrason.core.game import Game
from metrason.games.metrason.features import FEATURE_NAMES, MetrasonFeatureExtractor
from metrason.games.metrason.state import Action, MetrasonState


class LinearModelEval:
    """Loads pure-JSON weights (linear/ridge or MLP) with zero external dependencies."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self.model_type: str = str(payload.get("model_type", "linear")).lower()
        self.feature_names: tuple[str, ...] = tuple(payload.get("feature_names", FEATURE_NAMES))
        if self.feature_names != FEATURE_NAMES:
            # Map by name so slightly reordered or subset JSON models still work cleanly.
            self._feature_index: dict[str, int] = {
                name: i for i, name in enumerate(FEATURE_NAMES)
            }
            self._indices: list[int] = [self._feature_index[name] for name in self.feature_names]
        else:
            self._indices = list(range(len(FEATURE_NAMES)))

        n = len(self.feature_names)
        self.mean: list[float] = [float(x) for x in payload.get("mean", [0.0] * n)]
        raw_scale = payload.get("scale", [1.0] * n)
        self.scale: list[float] = [float(x) if float(x) != 0.0 else 1.0 for x in raw_scale]

        if self.model_type in ("linear", "ridge"):
            self.weights: list[float] = [float(w) for w in payload["weights"]]
            self.intercept: float = float(payload.get("intercept", 0.0))
            self.layers: list[dict[str, Any]] = []
        elif self.model_type == "mlp":
            self.weights = []
            self.intercept = 0.0
            self.layers = [
                {
                    "weights": [[float(v) for v in row] for row in layer["weights"]],
                    "bias": [float(b) for b in layer["bias"]],
                    "activation": str(layer.get("activation", "identity")).lower(),
                }
                for layer in payload["layers"]
            ]
        else:
            raise ValueError(
                f"Unsupported model_type {self.model_type!r}; expected 'linear', 'ridge', or 'mlp'."
            )

        self._extractor = MetrasonFeatureExtractor()

    @classmethod
    def from_json_file(cls, path: str | Path) -> LinearModelEval:
        with Path(path).open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        return cls(payload)

    def _standardize(self, features: list[float]) -> list[float]:
        return [
            (features[idx] - self.mean[i]) / self.scale[i]
            for i, idx in enumerate(self._indices)
        ]

    def _forward(self, x: list[float]) -> float:
        if self.model_type in ("linear", "ridge"):
            return self.intercept + sum(w * v for w, v in zip(self.weights, x))

        vec = x
        for layer in self.layers:
            weights: list[list[float]] = layer["weights"]
            bias: list[float] = layer["bias"]
            act: str = layer["activation"]
            out: list[float] = []
            for row, b in zip(weights, bias):
                z = b + sum(w * v for w, v in zip(row, vec))
                if act == "relu":
                    z = z if z > 0.0 else 0.0
                elif act == "tanh":
                    z = math.tanh(z)
                out.append(z)
            vec = out
        return vec[0] if vec else 0.0

    def __call__(
        self, game: Game[MetrasonState, Action, int], state: MetrasonState, player: int
    ) -> float:
        if game.is_terminal(state):
            return game.utility(state, player)

        feats = self._extractor.extract(state, player)
        x = self._standardize(feats)
        pred = self._forward(x)
        # Clip strictly inside (-0.99, 0.99) so terminal +/-1.0 always dominate estimates.
        if pred > 0.99:
            return 0.99
        if pred < -0.99:
            return -0.99
        return pred


def load_ml_eval(path: str | Path) -> LinearModelEval:
    """Load a pure-JSON model evaluator from ``path``."""
    return LinearModelEval.from_json_file(path)
