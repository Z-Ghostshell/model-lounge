"""Train LightGBM quantile regressors locally for tabular datasets."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.model_selection import KFold

from model_lounge_app.engine.cancel import RunCancelled, is_step_cancel_requested
from model_lounge_app.engine.context import RunContext
from model_lounge_app.settings import get_settings
from model_lounge_app.steps.base import BaseStep
from model_lounge_app.steps.train.metrics import hard_pool_metrics as _hard_pool_metrics
from model_lounge_app.steps.train.metrics import mdape_level as _mdape_level
from model_lounge_app.steps.train.metrics import median_rank_corr_within_group as _median_rank_corr_within_group

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun

logger = logging.getLogger(__name__)


def _as_float_list(value: Any, default: list[float]) -> list[float]:
    if value is None:
        return default
    if isinstance(value, list | tuple):
        return [float(item) for item in value]
    return default


def _pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, quantile: float) -> float:
    errors = y_true - y_pred
    return float(np.mean(np.maximum(quantile * errors, (quantile - 1.0) * errors)))


def _conformal_correction(
    y_true: np.ndarray,
    pred_lo: np.ndarray,
    pred_hi: np.ndarray,
    target_coverage: float = 0.80,
) -> float:
    """CQR-style conformal correction: find Q s.t. [pred_lo - Q, pred_hi + Q] covers target_coverage."""
    conformity_scores = np.maximum(pred_lo - y_true, y_true - pred_hi)
    quantile_level = target_coverage * (1.0 + 1.0 / len(conformity_scores))
    quantile_level = min(quantile_level, 1.0)
    return float(np.quantile(conformity_scores, quantile_level))


def _prepare_features(frame: pd.DataFrame, categorical_columns: list[str]) -> pd.DataFrame:
    prepared = frame.copy()
    for column in categorical_columns:
        if column in prepared.columns:
            prepared[column] = prepared[column].astype("category")
    return prepared


def _make_lgb_progress_callback(label: str, *, period: int = 50) -> Callable[..., None]:
    def _callback(env: Any) -> None:
        iteration = env.iteration
        total = env.end_iteration
        if iteration % period != 0 and iteration != total - 1:
            return
        if not env.evaluation_result_list:
            return
        metrics = ", ".join(f"{eval_name}={result:.4f}" for _dataset, eval_name, result, _higher_better in env.evaluation_result_list)
        logger.info("%s: iteration %d/%d — %s", label, iteration + 1, total, metrics)

    return _callback


def _fit_quantile_model(
    train_df: pd.DataFrame,
    *,
    feature_columns: list[str],
    categorical_columns: list[str],
    target_column: str,
    quantile: float,
    num_leaves: int,
    learning_rate: float,
    n_estimators: int,
    min_child_samples: int,
    early_stopping_rounds: int | None = 30,
    progress_label: str | None = None,
    log_iterations: bool = False,
) -> lgb.LGBMRegressor:
    model = lgb.LGBMRegressor(
        objective="quantile",
        alpha=quantile,
        num_leaves=num_leaves,
        learning_rate=learning_rate,
        n_estimators=n_estimators,
        min_child_samples=min_child_samples,
        random_state=42,
        verbose=-1,
    )
    train_features = _prepare_features(train_df, categorical_columns)
    feature_frame = train_features[feature_columns]
    target = train_features[target_column]
    cat_features = [col for col in categorical_columns if col in feature_columns]

    fit_callbacks: list[Any] = []
    if early_stopping_rounds and len(train_df) > 50:
        holdout = train_features.sample(frac=0.1, random_state=42)
        fit_mask = ~train_features.index.isin(holdout.index)
        fit_callbacks.append(lgb.early_stopping(stopping_rounds=early_stopping_rounds, verbose=False))
        if log_iterations and progress_label:
            fit_callbacks.append(_make_lgb_progress_callback(progress_label))
        model.fit(
            feature_frame.loc[fit_mask],
            target.loc[fit_mask],
            eval_set=[(feature_frame.loc[holdout.index], target.loc[holdout.index])],
            categorical_feature=cat_features,
            callbacks=fit_callbacks,
        )
    else:
        if progress_label:
            logger.info("%s: fitting on %d rows (no holdout eval)", progress_label, len(train_df))
        model.fit(feature_frame, target, categorical_feature=cat_features)
    return model


def _to_level(values: np.ndarray, *, target_space: str) -> np.ndarray:
    if target_space == "level":
        return values
    return np.exp(values)


def _pred_to_level(
    preds: np.ndarray,
    *,
    target_space: str,
    baseline_level: np.ndarray | None = None,
) -> np.ndarray:
    space = (target_space or "log").strip().lower()
    if space == "level":
        return preds
    if space == "residual_log":
        if baseline_level is None:
            raise ValueError("baseline_level is required for residual_log predictions")
        return baseline_level * np.exp(preds)
    return np.exp(preds)


def _compute_cv_metrics(
    eval_frame: pd.DataFrame,
    *,
    target_column: str,
    quantiles: list[float],
    rank_corr_group_column: str | None,
    cv_folds: int,
    target_space: str = "log",
    baseline_column: str | None = None,
    level_column: str = "y_level",
) -> dict[str, Any]:
    space = (target_space or "log").strip().lower()
    if space not in {"log", "level", "residual_log"}:
        raise ValueError("target_space must be 'log', 'level', or 'residual_log'")

    y_true = eval_frame[target_column].to_numpy()
    metrics: dict[str, Any] = {"cv_folds": cv_folds, "target_space": space}

    p50_column = "pred_q50"
    rank_column = rank_corr_group_column or ""
    if p50_column in eval_frame.columns:
        y_pred_p50 = eval_frame[p50_column].to_numpy()
        mask = ~np.isnan(y_pred_p50)
        baseline_all = None
        if baseline_column and baseline_column in eval_frame.columns:
            baseline_all = eval_frame.loc[mask, baseline_column].to_numpy(dtype=float)
        if space == "residual_log":
            if level_column not in eval_frame.columns:
                raise ValueError(f"level_column {level_column!r} required for residual_log eval")
            if baseline_all is None:
                raise ValueError("baseline_column is required for residual_log eval")
            y_true_level = eval_frame.loc[mask, level_column].to_numpy(dtype=float)
            y_pred_level = _pred_to_level(y_pred_p50[mask], target_space=space, baseline_level=baseline_all)
        else:
            y_true_level = _to_level(y_true[mask], target_space=space)
            y_pred_level = _to_level(y_pred_p50[mask], target_space=space)
        metrics["mdape"] = _mdape_level(y_true_level, y_pred_level)
        if rank_column and rank_column in eval_frame.columns:
            if space == "residual_log":
                rank_frame = eval_frame.loc[mask].copy()
                rank_frame["_pred_level"] = y_pred_level
                rank_frame["_y_level"] = y_true_level
                metrics["rank_corr_within_group"] = _median_rank_corr_within_group(
                    rank_frame,
                    group_column=rank_column,
                    target_column="_y_level",
                    pred_column="_pred_level",
                )
            else:
                metrics["rank_corr_within_group"] = _median_rank_corr_within_group(
                    eval_frame.loc[mask],
                    group_column=rank_column,
                    target_column=target_column,
                    pred_column=p50_column,
                )
        if baseline_column and baseline_column in eval_frame.columns:
            baseline_level = eval_frame.loc[mask, baseline_column].to_numpy(dtype=float)
            # Apples-to-apples vs Spire/Budget: ignore missing/zero vintages (|x| <= 1).
            comparable = (
                np.isfinite(y_true_level)
                & np.isfinite(y_pred_level)
                & np.isfinite(baseline_level)
                & (np.abs(y_true_level) > 1.0)
                & (np.abs(baseline_level) > 1.0)
            )
            if np.any(comparable):
                model_mdape_cmp = _mdape_level(y_true_level[comparable], y_pred_level[comparable])
                baseline_mdape = _mdape_level(y_true_level[comparable], baseline_level[comparable])
                metrics["mdape_on_baseline_rows"] = model_mdape_cmp
                metrics["baseline_mdape"] = baseline_mdape
                metrics["baseline_comparable_rows"] = int(np.sum(comparable))
                if math.isfinite(model_mdape_cmp) and math.isfinite(baseline_mdape):
                    metrics["mdape_delta_vs_baseline"] = float(model_mdape_cmp - baseline_mdape)
                    metrics["beats_baseline"] = bool(model_mdape_cmp < baseline_mdape)
                if rank_column and rank_column in eval_frame.columns:
                    groups_cmp = eval_frame.loc[mask, rank_column].to_numpy()[comparable]
                    metrics.update(
                        _hard_pool_metrics(
                            groups_cmp,
                            y_true_level[comparable],
                            y_pred_level[comparable],
                            baseline_level[comparable],
                        )
                    )
            else:
                metrics["baseline_mdape"] = float("nan")
                metrics["baseline_comparable_rows"] = 0
                metrics["beats_baseline"] = False

    pinball: dict[str, float] = {}
    for quantile in quantiles:
        pred_column = f"pred_q{int(quantile * 100)}"
        mask = ~np.isnan(eval_frame[pred_column].to_numpy())
        if np.any(mask):
            pinball[str(quantile)] = _pinball_loss(
                y_true[mask],
                eval_frame.loc[mask, pred_column].to_numpy(),
                quantile,
            )
    metrics["pinball_loss"] = pinball

    if "pred_q10" in eval_frame.columns and "pred_q90" in eval_frame.columns:
        mask = ~(eval_frame["pred_q10"].isna() | eval_frame["pred_q90"].isna())
        if mask.any():
            y_masked = eval_frame.loc[mask, target_column].to_numpy()
            q10_masked = eval_frame.loc[mask, "pred_q10"].to_numpy()
            q90_masked = eval_frame.loc[mask, "pred_q90"].to_numpy()

            covered = (y_masked >= q10_masked) & (y_masked <= q90_masked)
            metrics["p10_p90_coverage_raw"] = float(covered.mean())

            correction = _conformal_correction(y_masked, q10_masked, q90_masked, target_coverage=0.80)
            metrics["conformal_correction"] = correction

            calibrated_lo = q10_masked - correction
            calibrated_hi = q90_masked + correction
            covered_cal = (y_masked >= calibrated_lo) & (y_masked <= calibrated_hi)
            metrics["p10_p90_coverage"] = float(covered_cal.mean())

    gates = {
        "mdape_le_20pct": bool(metrics.get("mdape", float("inf")) <= 0.20),
        "rank_corr_ge_0_8": bool(metrics.get("rank_corr_within_group", -1.0) >= 0.8),
        "coverage_75_85pct": bool(0.75 <= metrics.get("p10_p90_coverage", 0.0) <= 0.85),
    }
    if "beats_baseline" in metrics:
        gates["beats_baseline"] = bool(metrics["beats_baseline"])
    metrics["gates"] = gates
    return metrics


def _resolve_cv_time_column(frame: pd.DataFrame, time_column: str | None) -> str:
    if time_column:
        col = str(time_column).strip()
        if col not in frame.columns:
            raise ValueError(f"cv_time_column {col!r} missing from training dataset")
        return col
    for candidate in ("period_month", "business_date"):
        if candidate in frame.columns:
            return candidate
    raise ValueError("expanding CV requires cv_time_column or a period_month / business_date column")


def _parse_cv_timestamps(series: pd.Series) -> pd.Series:
    """Parse period_month (YYYY-MM) or ISO dates to timezone-naive timestamps."""
    text = series.astype(str).str.strip()
    # Month grain: YYYY-MM → first of month
    month_mask = text.str.fullmatch(r"\d{4}-\d{2}")
    out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    if month_mask.any():
        out.loc[month_mask] = pd.to_datetime(text.loc[month_mask] + "-01", errors="coerce")
    if (~month_mask).any():
        out.loc[~month_mask] = pd.to_datetime(text.loc[~month_mask], errors="coerce")
    return out


def _select_expanding_origins(
    unique_times: list[pd.Timestamp],
    *,
    stride_days: int,
    min_train_days: int,
) -> list[pd.Timestamp]:
    if not unique_times:
        return []
    first = unique_times[0]
    earliest_test = first + pd.Timedelta(days=max(min_train_days, 0))
    candidates = [t for t in unique_times if t >= earliest_test]
    if not candidates:
        return []
    if stride_days <= 1:
        return candidates
    selected: list[pd.Timestamp] = []
    next_allowed = candidates[0]
    for t in candidates:
        if t >= next_allowed:
            selected.append(t)
            next_allowed = t + pd.Timedelta(days=stride_days)
    return selected


def _expanding_origin_cv(
    frame: pd.DataFrame,
    *,
    feature_columns: list[str],
    categorical_columns: list[str],
    target_column: str,
    quantiles: list[float],
    num_leaves: int,
    learning_rate: float,
    n_estimators: int,
    min_child_samples: int,
    cv_n_estimators: int | None = None,
    early_stopping_rounds: int | None = 30,
    cancel_check: Any | None = None,
    target_space: str = "log",
    baseline_column: str | None = None,
    level_column: str = "y_level",
    time_column: str | None = None,
    origin_stride_days: int = 1,
    min_train_days: int | None = None,
    rank_corr_group_column: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Walk-forward CV: train on all rows with time < T, score time == T.

    Never trains on any property's future relative to origin T.
    """
    eval_frame = frame.copy()
    resolved_time_col = _resolve_cv_time_column(eval_frame, time_column)
    timestamps = _parse_cv_timestamps(eval_frame[resolved_time_col])
    if timestamps.isna().all():
        raise ValueError(f"Could not parse timestamps from {resolved_time_col!r}")
    eval_frame["_cv_time"] = timestamps

    # Default warmup: 12 months for month grain, 180 days for day grain.
    if min_train_days is None:
        sample = eval_frame[resolved_time_col].astype(str).str.strip()
        looks_month = bool(sample.str.fullmatch(r"\d{4}-\d{2}").mean() > 0.8)
        min_train_days = 365 if looks_month else 180

    unique_times = sorted(t for t in eval_frame["_cv_time"].dropna().unique().tolist())
    origins = _select_expanding_origins(
        unique_times,
        stride_days=max(int(origin_stride_days), 1),
        min_train_days=int(min_train_days),
    )
    if not origins:
        raise ValueError(f"expanding CV found no origins after warmup (min_train_days={min_train_days}, times={len(unique_times)})")

    for quantile in quantiles:
        pred_column = f"pred_q{int(quantile * 100)}"
        eval_frame[pred_column] = np.nan

    fold_estimators = cv_n_estimators or min(n_estimators, 200)
    completed_folds = 0
    oof_rows = 0

    logger.info(
        "Starting expanding-origin CV: %d origins, time=%s, stride_days=%d, min_train_days=%d, quantiles=%s, up to %d estimators/fold",
        len(origins),
        resolved_time_col,
        max(int(origin_stride_days), 1),
        min_train_days,
        quantiles,
        fold_estimators,
    )

    for origin in origins:
        if cancel_check and cancel_check():
            raise RunCancelled()
        train_mask = eval_frame["_cv_time"] < origin
        test_mask = eval_frame["_cv_time"] == origin
        if train_mask.sum() == 0 or test_mask.sum() == 0:
            logger.info("CV origin skipped for %s (empty train or test split)", origin.date())
            continue

        completed_folds += 1
        fold_start = time.monotonic()
        train_df = eval_frame.loc[train_mask]
        test_df = eval_frame.loc[test_mask]
        # Guard: train must not include origin or later.
        if train_df["_cv_time"].max() >= origin:
            raise RuntimeError(f"expanding CV leak: train max time >= origin {origin}")

        logger.info(
            "CV origin %d/%d (%s): train=%d rows, test=%d rows",
            completed_folds,
            len(origins),
            origin.date(),
            len(train_df),
            len(test_df),
        )

        for quantile in quantiles:
            model = _fit_quantile_model(
                train_df,
                feature_columns=feature_columns,
                categorical_columns=categorical_columns,
                target_column=target_column,
                quantile=quantile,
                num_leaves=num_leaves,
                learning_rate=learning_rate,
                n_estimators=fold_estimators,
                min_child_samples=min_child_samples,
                early_stopping_rounds=early_stopping_rounds,
            )
            test_features = _prepare_features(test_df, categorical_columns)
            pred_column = f"pred_q{int(quantile * 100)}"
            eval_frame.loc[test_mask, pred_column] = model.predict(test_features[feature_columns])

        oof_rows += int(test_mask.sum())
        logger.info(
            "CV origin %d/%d (%s) complete in %.1fs",
            completed_folds,
            len(origins),
            origin.date(),
            time.monotonic() - fold_start,
        )

    metrics = _compute_cv_metrics(
        eval_frame,
        target_column=target_column,
        quantiles=quantiles,
        rank_corr_group_column=rank_corr_group_column,
        cv_folds=completed_folds,
        target_space=target_space,
        baseline_column=baseline_column,
        level_column=level_column,
    )
    metrics["cv_strategy"] = "expanding"
    metrics["cv_time_column"] = resolved_time_col
    metrics["cv_origin_stride_days"] = max(int(origin_stride_days), 1)
    metrics["cv_min_train_days"] = int(min_train_days)
    metrics["cv_origins"] = completed_folds
    metrics["oof_coverage_rows"] = oof_rows

    logger.info(
        "Expanding CV complete (%d origins): mdape=%.3f, oof_rows=%d",
        completed_folds,
        metrics.get("mdape", float("nan")),
        oof_rows,
    )
    eval_frame = eval_frame.drop(columns=["_cv_time"])
    return eval_frame, metrics


def _leave_group_out_cv(
    frame: pd.DataFrame,
    *,
    feature_columns: list[str],
    categorical_columns: list[str],
    target_column: str,
    group_column: str,
    quantiles: list[float],
    num_leaves: int,
    learning_rate: float,
    n_estimators: int,
    min_child_samples: int,
    cv_n_estimators: int | None = None,
    early_stopping_rounds: int | None = 30,
    cancel_check: Any | None = None,
    target_space: str = "log",
    baseline_column: str | None = None,
    level_column: str = "y_level",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    eval_frame = frame.copy()
    groups = [group for group in eval_frame[group_column].dropna().unique().tolist() if str(group).strip()]

    for quantile in quantiles:
        pred_column = f"pred_q{int(quantile * 100)}"
        eval_frame[pred_column] = np.nan

    if not groups:
        raise ValueError(f"No usable groups found in column {group_column!r}")

    fold_estimators = cv_n_estimators or min(n_estimators, 200)
    total_groups = len(groups)
    completed_folds = 0

    logger.info(
        "Starting leave-group-out CV: %d groups, quantiles=%s, up to %d estimators/fold",
        total_groups,
        quantiles,
        fold_estimators,
    )

    for group in groups:
        if cancel_check and cancel_check():
            raise RunCancelled()
        test_mask = eval_frame[group_column] == group
        train_mask = ~test_mask
        if train_mask.sum() == 0 or test_mask.sum() == 0:
            logger.info("CV fold skipped for group %r (empty train or test split)", group)
            continue

        completed_folds += 1
        fold_start = time.monotonic()
        train_df = eval_frame.loc[train_mask]
        test_df = eval_frame.loc[test_mask]
        logger.info(
            "CV fold %d/%d (group=%r): train=%d rows, test=%d rows",
            completed_folds,
            total_groups,
            group,
            len(train_df),
            len(test_df),
        )

        for quantile in quantiles:
            model = _fit_quantile_model(
                train_df,
                feature_columns=feature_columns,
                categorical_columns=categorical_columns,
                target_column=target_column,
                quantile=quantile,
                num_leaves=num_leaves,
                learning_rate=learning_rate,
                n_estimators=fold_estimators,
                min_child_samples=min_child_samples,
                early_stopping_rounds=early_stopping_rounds,
            )
            test_features = _prepare_features(test_df, categorical_columns)
            pred_column = f"pred_q{int(quantile * 100)}"
            eval_frame.loc[test_mask, pred_column] = model.predict(test_features[feature_columns])

        fold_elapsed = time.monotonic() - fold_start
        logger.info("CV fold %d/%d (group=%r) complete in %.1fs", completed_folds, total_groups, group, fold_elapsed)

    metrics = _compute_cv_metrics(
        eval_frame,
        target_column=target_column,
        quantiles=quantiles,
        rank_corr_group_column=group_column,
        cv_folds=completed_folds,
        target_space=target_space,
        baseline_column=baseline_column,
        level_column=level_column,
    )

    logger.info(
        "CV complete (%d folds): mdape=%.3f, rank_corr=%.3f, p10-p90 coverage=%.3f",
        completed_folds,
        metrics.get("mdape", float("nan")),
        metrics.get("rank_corr_within_group", float("nan")),
        metrics.get("p10_p90_coverage", float("nan")),
    )

    return eval_frame, metrics


def _k_fold_cv(
    frame: pd.DataFrame,
    *,
    feature_columns: list[str],
    categorical_columns: list[str],
    target_column: str,
    quantiles: list[float],
    num_leaves: int,
    learning_rate: float,
    n_estimators: int,
    min_child_samples: int,
    cv_folds: int = 5,
    cv_n_estimators: int | None = None,
    early_stopping_rounds: int | None = 30,
    rank_corr_group_column: str | None = None,
    cancel_check: Any | None = None,
    target_space: str = "log",
    baseline_column: str | None = None,
    level_column: str = "y_level",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    eval_frame = frame.copy()
    for quantile in quantiles:
        pred_column = f"pred_q{int(quantile * 100)}"
        eval_frame[pred_column] = np.nan

    n_splits = min(cv_folds, len(eval_frame))
    if n_splits < 2:
        raise ValueError(f"k-fold CV requires at least 2 rows, got {len(eval_frame)}")

    fold_estimators = cv_n_estimators or min(n_estimators, 200)
    kfold = KFold(n_splits=n_splits, shuffle=True, random_state=42)
    completed_folds = 0

    logger.info(
        "Starting k-fold CV: %d folds, quantiles=%s, up to %d estimators/fold",
        n_splits,
        quantiles,
        fold_estimators,
    )

    for fold_idx, (train_idx, test_idx) in enumerate(kfold.split(eval_frame), start=1):
        if cancel_check and cancel_check():
            raise RunCancelled()
        train_df = eval_frame.iloc[train_idx]
        test_df = eval_frame.iloc[test_idx]
        if train_df.empty or test_df.empty:
            continue
        completed_folds += 1
        fold_start = time.monotonic()
        logger.info(
            "CV fold %d/%d: train=%d rows, test=%d rows",
            fold_idx,
            n_splits,
            len(train_df),
            len(test_df),
        )

        test_mask = eval_frame.index.isin(test_df.index)
        for quantile in quantiles:
            model = _fit_quantile_model(
                train_df,
                feature_columns=feature_columns,
                categorical_columns=categorical_columns,
                target_column=target_column,
                quantile=quantile,
                num_leaves=num_leaves,
                learning_rate=learning_rate,
                n_estimators=fold_estimators,
                min_child_samples=min_child_samples,
                early_stopping_rounds=early_stopping_rounds,
            )
            test_features = _prepare_features(test_df, categorical_columns)
            pred_column = f"pred_q{int(quantile * 100)}"
            eval_frame.loc[test_mask, pred_column] = model.predict(test_features[feature_columns])

        logger.info("CV fold %d/%d complete in %.1fs", fold_idx, n_splits, time.monotonic() - fold_start)

    metrics = _compute_cv_metrics(
        eval_frame,
        target_column=target_column,
        quantiles=quantiles,
        rank_corr_group_column=rank_corr_group_column,
        cv_folds=completed_folds,
        target_space=target_space,
        baseline_column=baseline_column,
        level_column=level_column,
    )

    logger.info(
        "CV complete (%d folds): mdape=%.3f, rank_corr=%.3f, p10-p90 coverage=%.3f",
        completed_folds,
        metrics.get("mdape", float("nan")),
        metrics.get("rank_corr_within_group", float("nan")),
        metrics.get("p10_p90_coverage", float("nan")),
    )

    return eval_frame, metrics


class LightGBMLocalStep(BaseStep):
    step_type = "train.lightgbm_local"

    def validate_params(self, params: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        quantiles = params.get("quantiles")
        if quantiles is not None and not isinstance(quantiles, list | tuple):
            errors.append("quantiles must be a list when provided")
        return errors

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self._execute_sync, ctx, inputs, run)

    def _execute_sync(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        run: ExperimentRun,
    ) -> dict[str, Any]:
        def cancel_check() -> bool:
            if not ctx.step_id:
                return False
            return is_step_cancel_requested(ctx.run_id, ctx.step_id)

        train_path = self.params.get("train_path") or inputs.get("train_path")
        if not train_path:
            raise ValueError("train_path is required (from params or upstream step)")

        feature_columns = self.params.get("feature_columns") or inputs.get("feature_columns")
        categorical_columns = self.params.get("categorical_columns") or inputs.get("categorical_columns") or []
        target_column = self.params.get("target_column") or inputs.get("target_column") or "log_rate"
        target_space = str(self.params.get("target_space") or inputs.get("target_space") or "log").strip().lower()
        if target_space not in {"log", "level", "residual_log"}:
            raise ValueError("target_space must be 'log', 'level', or 'residual_log'")
        baseline_column = self.params.get("baseline_column") or inputs.get("baseline_column")
        baseline_column = str(baseline_column).strip() if baseline_column else None
        level_column = str(self.params.get("level_column") or inputs.get("level_column") or "y_level").strip()
        if target_space == "residual_log" and not baseline_column:
            raise ValueError("baseline_column is required when target_space is residual_log")
        cv_strategy = str(self.params.get("cv_strategy") or inputs.get("cv_strategy") or "group").strip().lower()
        group_column = self.params.get("cv_group_column") or inputs.get("cv_group_column") or "input_state"
        rank_corr_group_column = self.params.get("cv_rank_corr_group_column") or inputs.get("cv_rank_corr_group_column")
        cv_folds = int(self.params.get("cv_folds") or inputs.get("cv_folds") or 5)
        cv_time_column = self.params.get("cv_time_column") or inputs.get("cv_time_column")
        cv_time_column = str(cv_time_column).strip() if cv_time_column else None
        cv_origin_stride_days = int(self.params.get("cv_origin_stride_days") or inputs.get("cv_origin_stride_days") or 1)
        cv_min_train_days_raw = self.params.get("cv_min_train_days") or inputs.get("cv_min_train_days")
        cv_min_train_days = int(cv_min_train_days_raw) if cv_min_train_days_raw is not None else None

        if not feature_columns:
            raise ValueError("feature_columns is required (from params or upstream step)")

        quantiles = _as_float_list(self.params.get("quantiles"), [0.1, 0.5, 0.9])
        num_leaves = int(self.params.get("num_leaves") or 31)
        learning_rate = float(self.params.get("learning_rate") or 0.05)
        n_estimators = int(self.params.get("n_estimators") or 500)
        min_child_samples = int(self.params.get("min_child_samples") or 10)
        cv_n_estimators = self.params.get("cv_n_estimators")
        cv_n_estimators = int(cv_n_estimators) if cv_n_estimators is not None else None
        early_stopping_rounds = self.params.get("early_stopping_rounds")
        early_stopping_rounds = int(early_stopping_rounds) if early_stopping_rounds is not None else 30

        train_df = pd.read_parquet(train_path)
        if train_df.empty:
            raise ValueError(f"Training dataset is empty: {train_path}")
        if target_column not in train_df.columns:
            raise ValueError(f"Target column {target_column!r} missing from training dataset")
        if baseline_column and baseline_column not in train_df.columns:
            raise ValueError(f"Baseline column {baseline_column!r} missing from training dataset")
        if target_space == "residual_log" and level_column not in train_df.columns:
            raise ValueError(f"Level column {level_column!r} missing from training dataset")

        oof_frame: pd.DataFrame | None = None
        if cv_strategy == "expanding":
            logger.info(
                "Loaded training data: %d rows, %d features, cv_strategy=expanding (stride_days=%d, min_train_days=%s), target=%r space=%s",
                len(train_df),
                len(feature_columns),
                cv_origin_stride_days,
                cv_min_train_days if cv_min_train_days is not None else "auto",
                target_column,
                target_space,
            )
            rank_col = str(rank_corr_group_column).strip() if rank_corr_group_column else None
            if not rank_col and group_column in train_df.columns:
                rank_col = str(group_column)
            oof_frame, eval_metrics = _expanding_origin_cv(
                train_df,
                feature_columns=list(feature_columns),
                categorical_columns=list(categorical_columns),
                target_column=target_column,
                quantiles=quantiles,
                num_leaves=num_leaves,
                learning_rate=learning_rate,
                n_estimators=n_estimators,
                min_child_samples=min_child_samples,
                cv_n_estimators=cv_n_estimators,
                early_stopping_rounds=early_stopping_rounds,
                cancel_check=cancel_check,
                target_space=target_space,
                baseline_column=baseline_column,
                level_column=level_column,
                time_column=cv_time_column,
                origin_stride_days=cv_origin_stride_days,
                min_train_days=cv_min_train_days,
                rank_corr_group_column=rank_col,
            )
        elif cv_strategy == "kfold":
            logger.info(
                "Loaded training data: %d rows, %d features, cv_strategy=kfold (%d folds), target=%r space=%s",
                len(train_df),
                len(feature_columns),
                cv_folds,
                target_column,
                target_space,
            )
            oof_frame, eval_metrics = _k_fold_cv(
                train_df,
                feature_columns=list(feature_columns),
                categorical_columns=list(categorical_columns),
                target_column=target_column,
                quantiles=quantiles,
                num_leaves=num_leaves,
                learning_rate=learning_rate,
                n_estimators=n_estimators,
                min_child_samples=min_child_samples,
                cv_folds=cv_folds,
                cv_n_estimators=cv_n_estimators,
                early_stopping_rounds=early_stopping_rounds,
                rank_corr_group_column=str(rank_corr_group_column).strip() if rank_corr_group_column else None,
                cancel_check=cancel_check,
                target_space=target_space,
                baseline_column=baseline_column,
                level_column=level_column,
            )
        else:
            if group_column not in train_df.columns:
                raise ValueError(f"CV group column {group_column!r} missing from training dataset")
            n_groups = train_df[group_column].dropna().nunique()
            logger.info(
                "Loaded training data: %d rows, %d features, %d CV groups, target=%r space=%s",
                len(train_df),
                len(feature_columns),
                n_groups,
                target_column,
                target_space,
            )
            oof_frame, eval_metrics = _leave_group_out_cv(
                train_df,
                feature_columns=list(feature_columns),
                categorical_columns=list(categorical_columns),
                target_column=target_column,
                group_column=group_column,
                quantiles=quantiles,
                num_leaves=num_leaves,
                learning_rate=learning_rate,
                n_estimators=n_estimators,
                min_child_samples=min_child_samples,
                cv_n_estimators=cv_n_estimators,
                early_stopping_rounds=early_stopping_rounds,
                cancel_check=cancel_check,
                target_space=target_space,
                baseline_column=baseline_column,
                level_column=level_column,
            )

        if cancel_check():
            raise RunCancelled()

        settings = get_settings()
        model_dir = Path(settings.ARTIFACT_LOCAL_ROOT) / ctx.experiment_id / ctx.run_id / "models"
        model_dir.mkdir(parents=True, exist_ok=True)

        oof_path: str | None = None
        if oof_frame is not None and not oof_frame.empty and "pred_q50" in oof_frame.columns:
            oof_out = model_dir / "oof_predictions.parquet"
            oof_frame.to_parquet(oof_out, index=False)
            oof_path = str(oof_out)
            logger.info("Wrote OOF predictions to %s (%d rows)", oof_path, len(oof_frame))

        model_paths: dict[str, str] = {}
        final_models: dict[float, lgb.LGBMRegressor] = {}
        logger.info("Training %d final quantile models on full dataset (%d rows)", len(quantiles), len(train_df))
        for quantile in quantiles:
            if cancel_check():
                raise RunCancelled()
            quantile_label = f"q{int(quantile * 100)}"
            logger.info("Training final %s model (n_estimators=%d)", quantile_label, n_estimators)
            train_start = time.monotonic()
            model = _fit_quantile_model(
                train_df,
                feature_columns=list(feature_columns),
                categorical_columns=list(categorical_columns),
                target_column=target_column,
                quantile=quantile,
                num_leaves=num_leaves,
                learning_rate=learning_rate,
                n_estimators=n_estimators,
                min_child_samples=min_child_samples,
                early_stopping_rounds=early_stopping_rounds,
                progress_label=f"final {quantile_label}",
                log_iterations=True,
            )
            best_iteration = getattr(model, "best_iteration_", None)
            logger.info(
                "Final %s model complete in %.1fs (best_iteration=%s)",
                quantile_label,
                time.monotonic() - train_start,
                best_iteration if best_iteration is not None else n_estimators,
            )
            final_models[quantile] = model
            model_path = model_dir / f"model_q{int(quantile * 100)}.txt"
            model.booster_.save_model(str(model_path))
            model_paths[str(quantile)] = str(model_path)

        eval_path = model_dir / "eval.json"
        with eval_path.open("w") as handle:
            json.dump(eval_metrics, handle, indent=2)

        serving_sidecar = inputs.get("property_offsets_path")
        if serving_sidecar:
            sidecar_src = Path(str(serving_sidecar))
            if sidecar_src.is_file():
                shutil.copy(sidecar_src, model_dir / "property_serving.json")

        conformal_q = eval_metrics.get("conformal_correction", 0.0)

        scored_path: str | None = None
        score_path = self.params.get("score_path") or inputs.get("score_path")
        if score_path and Path(score_path).exists():
            score_df = pd.read_parquet(score_path)
            if not score_df.empty:
                logger.info("Scoring %d rows from %s (conformal_correction=%.4f)", len(score_df), score_path, conformal_q)
                score_features = _prepare_features(score_df, list(categorical_columns))
                for quantile in quantiles:
                    model = final_models[quantile]
                    preds = model.predict(score_features[list(feature_columns)])
                    if target_space == "level":
                        if quantile < 0.5:
                            score_df[f"pred_p{int(quantile * 100)}"] = preds - conformal_q
                        elif quantile > 0.5:
                            score_df[f"pred_p{int(quantile * 100)}"] = preds + conformal_q
                        else:
                            score_df[f"pred_p{int(quantile * 100)}"] = preds
                    elif target_space == "residual_log":
                        if not baseline_column or baseline_column not in score_df.columns:
                            raise ValueError(f"baseline_column {baseline_column!r} required to score residual_log models")
                        baseline = score_df[baseline_column].to_numpy(dtype=float)
                        if quantile < 0.5:
                            score_df[f"rate_p{int(quantile * 100)}"] = baseline * np.exp(preds - conformal_q)
                        elif quantile > 0.5:
                            score_df[f"rate_p{int(quantile * 100)}"] = baseline * np.exp(preds + conformal_q)
                        else:
                            score_df[f"rate_p{int(quantile * 100)}"] = baseline * np.exp(preds)
                    elif quantile < 0.5:
                        score_df[f"rate_p{int(quantile * 100)}"] = np.exp(preds - conformal_q)
                    elif quantile > 0.5:
                        score_df[f"rate_p{int(quantile * 100)}"] = np.exp(preds + conformal_q)
                    else:
                        score_df[f"rate_p{int(quantile * 100)}"] = np.exp(preds)
                scored_out = model_dir / "score_predictions.parquet"
                score_df.to_parquet(scored_out, index=False)
                scored_path = str(scored_out)
                logger.info("Wrote score predictions to %s", scored_path)

        logger.info("Training complete; models saved to %s", model_dir)
        source_signal_slugs = inputs.get("source_signal_slugs") or self.params.get("source_signal_slugs") or []

        return {
            "artifact_uri": str(model_dir),
            "model_paths": model_paths,
            "eval_path": str(eval_path),
            "eval_metrics": eval_metrics,
            "scored_path": scored_path,
            "oof_path": oof_path,
            "format": "lightgbm",
            "metrics": eval_metrics,
            "metadata": {
                "quantiles": quantiles,
                "feature_columns": list(feature_columns),
                "categorical_columns": list(categorical_columns),
                "target_column": target_column,
                "target_space": target_space,
                "output_transform": "identity" if target_space == "level" else "exp",
                "baseline_column": baseline_column,
                "cv_strategy": cv_strategy,
                "cv_group_column": group_column if cv_strategy == "group" else None,
                "cv_rank_corr_group_column": rank_corr_group_column,
                "cv_time_column": cv_time_column if cv_strategy == "expanding" else None,
                "cv_origin_stride_days": cv_origin_stride_days if cv_strategy == "expanding" else None,
                "cv_min_train_days": cv_min_train_days if cv_strategy == "expanding" else None,
                "conformal_correction": conformal_q,
                **(
                    {
                        "model_family": inputs.get("model_family"),
                        "property_serving_file": "property_serving.json",
                    }
                    if inputs.get("model_family")
                    else {}
                ),
            },
            "source_signal_slugs": list(source_signal_slugs),
        }
