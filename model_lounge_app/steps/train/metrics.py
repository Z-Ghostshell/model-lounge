"""Shared evaluation metrics for local training steps."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


def mdape(y_true_log: np.ndarray, y_pred_log: np.ndarray) -> float:
    """Median absolute percentage error for log-space targets."""
    y_true = np.exp(y_true_log)
    y_pred = np.exp(y_pred_log)
    return mdape_level(y_true, y_pred)


def mdape_level(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Median absolute percentage error on level (non-log) values."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = np.isfinite(y_true) & np.isfinite(y_pred) & (np.abs(y_true) > 0)
    if not np.any(mask):
        return float("nan")
    ape = np.abs(y_true[mask] - y_pred[mask]) / np.abs(y_true[mask])
    return float(np.median(ape))


def hard_pool_metrics(
    groups: np.ndarray,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    baseline: np.ndarray,
    *,
    hard_quantile: float = 0.75,
    min_group_rows: int = 3,
) -> dict[str, Any]:
    """Score model vs baseline on properties where baseline MdAPE is in the top quartile.

    Properties need at least ``min_group_rows`` comparable rows. Hard pool =
    properties with per-property baseline MdAPE at or above the ``hard_quantile``
    of those property-level baseline MdAPEs.
    """
    groups = np.asarray(groups)
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    baseline = np.asarray(baseline, dtype=float)

    per_prop_baseline: dict[Any, float] = {}
    for g in pd.unique(groups):
        mask = groups == g
        if int(np.sum(mask)) < min_group_rows:
            continue
        b_mdape = mdape_level(y_true[mask], baseline[mask])
        if math.isfinite(b_mdape):
            per_prop_baseline[g] = b_mdape

    out: dict[str, Any] = {
        "hard_pool_quantile": hard_quantile,
        "hard_pool_eligible_properties": len(per_prop_baseline),
    }
    if len(per_prop_baseline) < 4:
        out["hard_pool_properties"] = 0
        out["hard_pool_rows"] = 0
        return out

    threshold = float(np.quantile(list(per_prop_baseline.values()), hard_quantile))
    hard_props = {g for g, v in per_prop_baseline.items() if v >= threshold}
    hard_mask = np.isin(groups, list(hard_props))
    if not np.any(hard_mask):
        out["hard_pool_threshold_baseline_mdape"] = threshold
        out["hard_pool_properties"] = 0
        out["hard_pool_rows"] = 0
        return out

    model_mdape = mdape_level(y_true[hard_mask], y_pred[hard_mask])
    base_mdape = mdape_level(y_true[hard_mask], baseline[hard_mask])
    out["hard_pool_threshold_baseline_mdape"] = threshold
    out["hard_pool_properties"] = len(hard_props)
    out["hard_pool_rows"] = int(np.sum(hard_mask))
    out["hard_pool_mdape"] = model_mdape
    out["hard_pool_baseline_mdape"] = base_mdape
    if math.isfinite(model_mdape) and math.isfinite(base_mdape):
        out["hard_pool_mdape_delta_vs_baseline"] = float(model_mdape - base_mdape)
        out["hard_pool_beats_baseline"] = bool(model_mdape < base_mdape)
        if base_mdape > 0:
            out["hard_pool_error_reduction"] = float((base_mdape - model_mdape) / base_mdape)

    reductions: list[float] = []
    for g in hard_props:
        mask = groups == g
        m = mdape_level(y_true[mask], y_pred[mask])
        b = per_prop_baseline[g]
        if math.isfinite(m) and math.isfinite(b) and b > 0:
            reductions.append(float((b - m) / b))
    if reductions:
        out["hard_pool_mean_error_reduction"] = float(np.mean(reductions))
    return out


def median_rank_corr_within_group(
    frame: pd.DataFrame,
    *,
    group_column: str,
    target_column: str,
    pred_column: str,
    min_group_size: int = 3,
) -> float:
    correlations: list[float] = []
    for _, group in frame.groupby(group_column, dropna=True):
        if len(group) < min_group_size:
            continue
        if group[target_column].nunique(dropna=True) < 2 or group[pred_column].nunique(dropna=True) < 2:
            continue
        corr, _ = spearmanr(group[target_column], group[pred_column])
        if not math.isnan(corr):
            correlations.append(float(corr))
    if not correlations:
        return float("nan")
    return float(np.median(correlations))
