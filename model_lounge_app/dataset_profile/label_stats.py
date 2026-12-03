"""Target-column statistics for registered datasets."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from model_lounge_app.dataset_profile.stats import _infer_dtype, _is_null, _percentile


def _histogram(values: list[float], *, bins: int = 10) -> list[dict[str, float | int]]:
    if not values:
        return []
    min_val = min(values)
    max_val = max(values)
    if min_val == max_val:
        return [{"start": min_val, "end": max_val, "count": len(values)}]

    width = (max_val - min_val) / bins
    counts = [0] * bins
    for value in values:
        index = min(int((value - min_val) / width), bins - 1)
        counts[index] += 1

    return [
        {
            "start": round(min_val + index * width, 6),
            "end": round(min_val + (index + 1) * width, 6),
            "count": count,
        }
        for index, count in enumerate(counts)
        if count > 0
    ]


def profile_label(series: pd.Series, *, column_name: str) -> dict[str, Any] | None:
    values = series.tolist()
    present_values = [float(value) for value in values if not _is_null(value) and isinstance(value, int | float)]
    n = len(values)
    nulls = n - len(present_values)
    if not present_values:
        return {
            "column": column_name,
            "dtype": _infer_dtype(series),
            "present": 0,
            "null_rate": round(nulls / n, 4) if n else 0.0,
            "histogram": [],
            "derived": {},
        }

    sorted_vals = sorted(present_values)
    p10 = _percentile(sorted_vals, 0.1)
    p25 = _percentile(sorted_vals, 0.25)
    p50 = _percentile(sorted_vals, 0.5)
    p75 = _percentile(sorted_vals, 0.75)
    p90 = _percentile(sorted_vals, 0.9)
    mean = sum(present_values) / len(present_values)
    variance = sum((value - mean) ** 2 for value in present_values) / max(len(present_values) - 1, 1)
    std = math.sqrt(variance) if len(present_values) > 1 else 0.0

    derived: dict[str, float] = {}
    if column_name.startswith("log_") and p50 is not None:
        derived["rate_p50"] = round(float(np.exp(p50)), 2)
        if p10 is not None:
            derived["rate_p10"] = round(float(np.exp(p10)), 2)
        if p90 is not None:
            derived["rate_p90"] = round(float(np.exp(p90)), 2)

    return {
        "column": column_name,
        "dtype": _infer_dtype(series),
        "present": len(present_values),
        "null_rate": round(nulls / n, 4) if n else 0.0,
        "min": sorted_vals[0],
        "max": sorted_vals[-1],
        "mean": round(mean, 6),
        "std": round(std, 6),
        "p10": p10,
        "p25": p25,
        "p50": p50,
        "p75": p75,
        "p90": p90,
        "histogram": _histogram(present_values),
        "derived": derived,
    }
