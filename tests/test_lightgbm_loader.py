"""Tests for LightGBM inference loader."""

from __future__ import annotations

import math
from pathlib import Path

import lightgbm as lgb
import pandas as pd
import pytest

from model_lounge_app.serving.loaders.lightgbm import LightGBMLoader


def _train_tiny_booster(path: Path, quantile: float) -> None:
    frame = pd.DataFrame(
        {
            "input_chain": ["upscale", "luxury", "midscale"],
            "chain_tier_int": [4.0, 6.0, 2.0],
            "log_input_rooms": [5.0, 6.0, 4.5],
            "input_state": ["CA", "NY", "TX"],
            "log_rate": [5.1, 6.2, 4.8],
        }
    )
    frame["input_chain"] = frame["input_chain"].astype("category")
    frame["input_state"] = frame["input_state"].astype("category")
    features = ["input_chain", "chain_tier_int", "log_input_rooms", "input_state"]
    model = lgb.LGBMRegressor(objective="quantile", alpha=quantile, n_estimators=5, verbose=-1)
    model.fit(frame[features], frame["log_rate"], categorical_feature=["input_chain", "input_state"])
    model.booster_.save_model(str(path))


def test_lightgbm_loader_predicts_quantiles(tmp_path: Path) -> None:
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    _train_tiny_booster(model_dir / "model_q10.txt", 0.1)
    _train_tiny_booster(model_dir / "model_q50.txt", 0.5)
    _train_tiny_booster(model_dir / "model_q90.txt", 0.9)

    metadata = {
        "feature_columns": ["input_chain", "chain_tier_int", "log_input_rooms", "input_state"],
        "categorical_columns": ["input_chain", "input_state"],
        "quantiles": [0.1, 0.5, 0.9],
        "conformal_correction": 0.05,
    }
    loader = LightGBMLoader()
    loader.load(str(model_dir), metadata)

    instances = [
        {
            "input_chain": "upscale",
            "chain_tier_int": 4.0,
            "log_input_rooms": 5.2,
            "input_state": "CA",
        }
    ]
    predictions = loader.predict(instances)
    assert len(predictions) == 1
    assert "rate_p10" in predictions[0]
    assert "rate_p50" in predictions[0]
    assert "rate_p90" in predictions[0]
    assert predictions[0]["rate_p10"] <= predictions[0]["rate_p50"] <= predictions[0]["rate_p90"]


def test_lightgbm_loader_calendar_multiplier(tmp_path: Path) -> None:
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    frame = pd.DataFrame({"feature_a": [1.0]})
    model = lgb.LGBMRegressor(objective="quantile", alpha=0.5, n_estimators=5, verbose=-1)
    model.fit(frame, [0.1])
    model.booster_.save_model(str(model_dir / "calendar_index_q50.txt"))

    loader = LightGBMLoader()
    loader.load(
        str(model_dir),
        {
            "feature_columns": ["feature_a"],
            "categorical_columns": [],
            "quantiles": [0.5],
            "target_column": "log_rate_multiplier",
        },
    )
    predictions = loader.predict([{"feature_a": 1.0}])
    assert predictions[0]["rate_mult_p50"] == pytest.approx(math.exp(0.1), rel=1e-3)
    assert "rate_p50" not in predictions[0]


def test_lightgbm_loader_requires_features(tmp_path: Path) -> None:
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    _train_tiny_booster(model_dir / "model_q50.txt", 0.5)
    loader = LightGBMLoader()
    loader.load(
        str(model_dir),
        {
            "feature_columns": ["input_chain", "chain_tier_int"],
            "categorical_columns": ["input_chain"],
            "quantiles": [0.5],
        },
    )
    with pytest.raises(ValueError, match="Missing feature columns"):
        loader.predict([{"input_chain": "upscale"}])
