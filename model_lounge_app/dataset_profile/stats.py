"""Profile flat tabular columns for dataset registration."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

import pandas as pd
from pandas import CategoricalDtype

RARE_CATEGORY_MAX_COUNT = 2


def _is_null(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return bool(pd.isna(value))


def _percentile(sorted_vals: list[float], p: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * p
    floor_k = math.floor(k)
    ceil_k = math.ceil(k)
    if floor_k == ceil_k:
        return sorted_vals[int(k)]
    return sorted_vals[floor_k] + (sorted_vals[ceil_k] - sorted_vals[floor_k]) * (k - floor_k)


def _infer_dtype(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "bool"
    if pd.api.types.is_integer_dtype(series):
        return "int"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if isinstance(series.dtype, CategoricalDtype) or pd.api.types.is_object_dtype(series):
        return "string"
    return "any"


def _numeric_values(series: pd.Series) -> list[float]:
    nums: list[float] = []
    for value in series.tolist():
        if _is_null(value):
            continue
        if isinstance(value, bool):
            nums.append(float(int(value)))
            continue
        if isinstance(value, int | float):
            nums.append(float(value))
    return nums


def _jsonable_key(value: Any) -> str:
    if isinstance(value, dict | list):
        import json

        return json.dumps(value, sort_keys=True, default=str)
    return str(value)


def compute_column_stats(series: pd.Series, *, column_name: str) -> dict[str, Any]:
    values = series.tolist()
    n = len(values)
    nulls = sum(1 for value in values if _is_null(value))
    present_n = n - nulls
    dtype = _infer_dtype(series)
    out: dict[str, Any] = {
        "path": column_name,
        "dtype": dtype,
        "count": n,
        "present": present_n,
        "null_rate": round(nulls / n, 4) if n else 0.0,
    }

    present_non_null = [value for value in values if not _is_null(value)]
    value_counts = Counter(_jsonable_key(value) for value in present_non_null)
    out["cardinality"] = len(value_counts)
    out["top_values"] = [{"value": key, "count": count} for key, count in value_counts.most_common(5)]
    out["top1_share"] = round(value_counts.most_common(1)[0][1] / present_n, 4) if present_n and value_counts else None
    out["is_constant"] = present_n > 0 and len(value_counts) <= 1

    nums = _numeric_values(series)
    sorted_nums = sorted(nums) if nums else []
    if nums:
        out["min"] = sorted_nums[0]
        out["max"] = sorted_nums[-1]
        out["mean"] = round(sum(nums) / len(nums), 6)
        if len(nums) < 2:
            out["std"] = 0.0
        else:
            mean = sum(nums) / len(nums)
            variance = sum((x - mean) ** 2 for x in nums) / (len(nums) - 1)
            out["std"] = round(math.sqrt(variance), 6)
        out["p25"] = _percentile(sorted_nums, 0.25)
        out["p50"] = _percentile(sorted_nums, 0.5)
        out["p75"] = _percentile(sorted_nums, 0.75)
        zeros = sum(1 for value in nums if value == 0.0)
        out["zero_rate"] = round(zeros / len(nums), 4)
        if len(sorted_nums) >= 4:
            q1 = out["p25"]
            q3 = out["p75"]
            if q1 is not None and q3 is not None:
                iqr = q3 - q1
                lo = q1 - 1.5 * iqr
                hi = q3 + 1.5 * iqr
                outliers = sum(1 for value in sorted_nums if value < lo or value > hi)
                out["outlier_rate"] = round(outliers / len(sorted_nums), 4)
            else:
                out["outlier_rate"] = None
        else:
            out["outlier_rate"] = None
    else:
        out["min"] = None
        out["max"] = None
        out["mean"] = None
        out["std"] = None
        out["p25"] = None
        out["p50"] = None
        out["p75"] = None
        out["zero_rate"] = None
        out["outlier_rate"] = None

    if present_n:
        rare_rows = sum(count for count in value_counts.values() if count <= RARE_CATEGORY_MAX_COUNT)
        out["rare_category_rate"] = round(rare_rows / present_n, 4)
    else:
        out["rare_category_rate"] = None

    out["invalid_rate"] = 0.0
    return out


def profile_dataframe(frame: pd.DataFrame) -> dict[str, Any]:
    return {column: compute_column_stats(frame[column], column_name=column) for column in frame.columns}
