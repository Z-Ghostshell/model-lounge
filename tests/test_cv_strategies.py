"""Tests for LightGBM local CV strategies."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from model_lounge_app.steps.train.lightgbm_local import (
    _expanding_origin_cv,
    _k_fold_cv,
    _leave_group_out_cv,
    _select_expanding_origins,
)


def _sample_frame(*, n_groups: int = 4, rows_per_group: int = 8) -> pd.DataFrame:
    rows = []
    for group in range(n_groups):
        for idx in range(rows_per_group):
            rows.append(
                {
                    "market_cluster": str(group),
                    "property_signal_key": f"prop:{group}",
                    "input_state": "CO" if group % 2 == 0 else "NY",
                    "property_type": "Sample",
                    "input_chain": "upscale",
                    "chain_tier_int": 4.0,
                    "feature_value": 4.0,
                    "log_input_rooms": 5.0,
                    "overall_rating": 4.0,
                    "location_rating": 4.0,
                    "log_reviews_count": 4.0,
                    "amenity_count": 3,
                    "has_pool": 1,
                    "has_spa": 0,
                    "has_golf": 0,
                    "has_fitness": 1,
                    "has_restaurant": 1,
                    "has_parking": 1,
                    "has_resort_fee": 0,
                    "is_luxury": 0,
                    "is_boutique": 0,
                    "is_resort": 0,
                    "is_downtown": 1,
                    "is_beachfront": 0,
                    "is_airport": 0,
                    "is_historic": 0,
                    "is_suite": 0,
                    "latitude": 39.0 + group * 0.01,
                    "longitude": -105.0,
                    "log_rate": 5.3 + group * 0.05 + idx * 0.01,
                }
            )
    return pd.DataFrame.from_records(rows)


FEATURE_COLUMNS = [
    "chain_tier_int",
    "feature_value",
    "log_input_rooms",
    "overall_rating",
    "location_rating",
    "log_reviews_count",
    "amenity_count",
    "has_pool",
    "has_spa",
    "has_golf",
    "has_fitness",
    "has_restaurant",
    "has_parking",
    "has_resort_fee",
    "is_luxury",
    "is_boutique",
    "is_resort",
    "is_downtown",
    "is_beachfront",
    "is_airport",
    "is_historic",
    "is_suite",
    "latitude",
    "longitude",
]
CATEGORICAL_COLUMNS = ["input_chain", "property_type", "input_state", "market_cluster"]


def _month_panel(*, n_properties: int = 3, n_months: int = 18) -> pd.DataFrame:
    """Synthetic month panel spanning enough history for expanding warmup."""
    rows = []
    start = pd.Timestamp("2022-01-01")
    for p in range(n_properties):
        for m in range(n_months):
            period = start + pd.DateOffset(months=m)
            ym = f"{period.year:04d}-{period.month:02d}"
            level = 100.0 + p * 10.0 + m * 0.5
            baseline = level * 1.02
            rows.append(
                {
                    "property_slug": f"prop-{p}",
                    "period_month": ym,
                    "month": int(period.month),
                    "year": int(period.year),
                    "feat_a": float(m + p),
                    "feat_b": float(p),
                    "y": float(np.log(level)),
                    "y_level": level,
                    "baseline_level": baseline,
                }
            )
    return pd.DataFrame.from_records(rows)


def test_k_fold_cv_produces_mdape() -> None:
    frame = _sample_frame()
    _, metrics = _k_fold_cv(
        frame,
        feature_columns=FEATURE_COLUMNS,
        categorical_columns=CATEGORICAL_COLUMNS,
        target_column="log_rate",
        quantiles=[0.5],
        num_leaves=8,
        learning_rate=0.1,
        n_estimators=20,
        min_child_samples=2,
        cv_folds=3,
        cv_n_estimators=20,
        early_stopping_rounds=None,
        rank_corr_group_column="market_cluster",
    )
    assert metrics["cv_folds"] == 3
    assert "mdape" in metrics
    assert not np.isnan(metrics["mdape"])
    assert "rank_corr_within_group" in metrics


def test_leave_group_out_cv_unchanged() -> None:
    frame = _sample_frame(n_groups=3, rows_per_group=6)
    _, metrics = _leave_group_out_cv(
        frame,
        feature_columns=FEATURE_COLUMNS,
        categorical_columns=CATEGORICAL_COLUMNS,
        target_column="log_rate",
        group_column="market_cluster",
        quantiles=[0.5],
        num_leaves=8,
        learning_rate=0.1,
        n_estimators=20,
        min_child_samples=2,
        cv_n_estimators=20,
        early_stopping_rounds=None,
    )
    assert metrics["cv_folds"] == 3
    assert "mdape" in metrics


def test_select_expanding_origins_respects_warmup_and_stride() -> None:
    times = [pd.Timestamp("2022-01-01") + pd.DateOffset(months=i) for i in range(18)]
    selected = _select_expanding_origins(times, stride_days=1, min_train_days=365)
    assert selected[0] >= pd.Timestamp("2023-01-01")
    weekly = _select_expanding_origins(
        [pd.Timestamp("2023-01-01") + pd.Timedelta(days=i) for i in range(30)],
        stride_days=7,
        min_train_days=0,
    )
    gaps = [(weekly[i + 1] - weekly[i]).days for i in range(len(weekly) - 1)]
    assert all(g >= 7 for g in gaps)


def test_expanding_origin_cv_never_trains_on_future() -> None:
    frame = _month_panel()
    eval_frame, metrics = _expanding_origin_cv(
        frame,
        feature_columns=["feat_a", "feat_b", "month", "year"],
        categorical_columns=["property_slug"],
        target_column="y",
        quantiles=[0.5],
        num_leaves=8,
        learning_rate=0.1,
        n_estimators=30,
        min_child_samples=2,
        cv_n_estimators=30,
        early_stopping_rounds=None,
        target_space="log",
        baseline_column="baseline_level",
        level_column="y_level",
        time_column="period_month",
        origin_stride_days=1,
        min_train_days=365,
        rank_corr_group_column="property_slug",
    )
    assert metrics["cv_strategy"] == "expanding"
    assert metrics["cv_origins"] >= 1
    assert metrics["oof_coverage_rows"] > 0
    assert "mdape" in metrics
    assert not np.isnan(metrics["mdape"])

    # Warmup months must remain unscored (NaN pred).
    warmup = eval_frame[eval_frame["period_month"] <= "2022-12"]
    assert warmup["pred_q50"].isna().all()

    # Every scored row's origin has train max time strictly before that origin.
    scored = eval_frame[eval_frame["pred_q50"].notna()]
    assert not scored.empty
    for ym, group in scored.groupby("period_month"):
        origin = pd.Timestamp(f"{ym}-01")
        train_mask = frame["period_month"].map(lambda x, o=origin: pd.Timestamp(f"{x}-01") < o)
        train_times = frame.loc[train_mask, "period_month"]
        assert not train_times.empty
        assert train_times.map(lambda x: pd.Timestamp(f"{x}-01")).max() < origin
        assert (group["period_month"] == ym).all()


def test_expanding_origin_cv_rejects_missing_time_column() -> None:
    frame = _sample_frame()
    with pytest.raises(ValueError, match="expanding CV requires"):
        _expanding_origin_cv(
            frame,
            feature_columns=FEATURE_COLUMNS,
            categorical_columns=CATEGORICAL_COLUMNS,
            target_column="log_rate",
            quantiles=[0.5],
            num_leaves=8,
            learning_rate=0.1,
            n_estimators=10,
            min_child_samples=2,
            early_stopping_rounds=None,
        )
