"""LightGBM quantile model loader for inference."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from model_lounge_app.serving.loaders.base import ModelLoader

_QUANTILE_FILE_RE = re.compile(r"q(\d+)\.txt$", re.IGNORECASE)
_LOG_RATE_TARGET = "log_rate"
_LOG_RATE_MULTIPLIER_TARGET = "log_rate_multiplier"


def _as_float_list(value: Any, default: list[float]) -> list[float]:
    if value is None:
        return default
    if isinstance(value, list | tuple):
        return [float(item) for item in value]
    return default


def _prepare_features(frame: pd.DataFrame, categorical_columns: list[str]) -> pd.DataFrame:
    prepared = frame.copy()
    for column in categorical_columns:
        if column in prepared.columns:
            prepared[column] = prepared[column].astype("category")
    return prepared


class LightGBMLoader(ModelLoader):
    def __init__(self) -> None:
        self._models: dict[float, lgb.Booster] = {}
        self._feature_columns: list[str] = []
        self._categorical_columns: list[str] = []
        self._quantiles: list[float] = []
        self._conformal_correction: float = 0.0
        self._target_column: str = _LOG_RATE_TARGET
        self._output_transform: str = "exp"

    @property
    def ready(self) -> bool:
        return bool(self._models and self._feature_columns)

    def load(self, artifact_dir: str, metadata: dict[str, Any] | None) -> None:
        metadata = metadata or {}
        self._feature_columns = list(metadata.get("feature_columns") or [])
        self._categorical_columns = list(metadata.get("categorical_columns") or [])
        self._quantiles = _as_float_list(metadata.get("quantiles"), [0.1, 0.5, 0.9])
        self._conformal_correction = float(metadata.get("conformal_correction") or 0.0)
        self._target_column = str(metadata.get("target_column") or _LOG_RATE_TARGET)
        explicit = str(metadata.get("output_transform") or "").strip().lower()
        if explicit in {"exp", "identity"}:
            self._output_transform = explicit
        else:
            self._output_transform = "exp" if self._target_column.startswith("log_") else "identity"

        if not self._feature_columns:
            raise ValueError("LightGBM artifact metadata missing feature_columns")

        model_dir = Path(artifact_dir)
        if not model_dir.is_dir():
            raise ValueError(f"Artifact directory not found: {artifact_dir}")

        models: dict[float, lgb.Booster] = {}
        for path in sorted(model_dir.glob("*.txt")):
            match = _QUANTILE_FILE_RE.search(path.name)
            if not match:
                continue
            quantile = int(match.group(1)) / 100.0
            models[quantile] = lgb.Booster(model_file=str(path))

        if not models:
            raise ValueError(f"No LightGBM model files found in {artifact_dir}")

        self._models = models
        if not self._quantiles:
            self._quantiles = sorted(models.keys())

    def predict(self, instances: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.ready:
            raise RuntimeError("Model is not loaded")

        frame = pd.DataFrame(instances)
        missing = [col for col in self._feature_columns if col not in frame.columns]
        if missing:
            raise ValueError(f"Missing feature columns: {missing}")

        features = _prepare_features(frame, self._categorical_columns)
        feature_frame = features[self._feature_columns]
        # JSON transport delivers missing numeric features as null, which pandas
        # types as object; LightGBM only accepts int/float/bool. Coerce
        # non-categorical columns so null -> NaN float (how missing values
        # appeared at train time and which LightGBM handles natively).
        numeric_columns = [col for col in self._feature_columns if col not in self._categorical_columns]
        if numeric_columns:
            feature_frame = feature_frame.copy()
            feature_frame[numeric_columns] = feature_frame[numeric_columns].apply(pd.to_numeric, errors="coerce")
        conformal_q = self._conformal_correction

        predictions: list[dict[str, Any]] = []
        for row_idx in range(len(feature_frame)):
            row_features = feature_frame.iloc[[row_idx]]
            row_pred: dict[str, Any] = {}
            for quantile in self._quantiles:
                model = self._models.get(quantile)
                if model is None:
                    continue
                pred_log = float(model.predict(row_features)[0])
                pct = int(quantile * 100)
                if self._output_transform == "identity":
                    adjusted = pred_log
                    if quantile < 0.5:
                        adjusted = pred_log - conformal_q
                    elif quantile > 0.5:
                        adjusted = pred_log + conformal_q
                    row_pred[f"pred_p{pct}"] = float(adjusted)
                    continue
                if self._target_column == _LOG_RATE_MULTIPLIER_TARGET:
                    # Model predicts log(rate / base); exp(pred) is the calendar multiplier.
                    if quantile < 0.5:
                        row_pred[f"rate_mult_p{pct}"] = float(np.exp(pred_log - conformal_q))
                    elif quantile > 0.5:
                        row_pred[f"rate_mult_p{pct}"] = float(np.exp(pred_log + conformal_q))
                    else:
                        row_pred[f"rate_mult_p{pct}"] = float(np.exp(pred_log))
                elif quantile < 0.5:
                    row_pred[f"rate_p{pct}"] = float(np.exp(pred_log - conformal_q))
                elif quantile > 0.5:
                    row_pred[f"rate_p{pct}"] = float(np.exp(pred_log + conformal_q))
                else:
                    row_pred[f"rate_p{pct}"] = float(np.exp(pred_log))
            predictions.append(row_pred)
        return predictions
