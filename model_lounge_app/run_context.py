"""Merge run context with experiment context_schema defaults."""

from __future__ import annotations

from typing import Any


def merge_run_context(context_schema: dict | None, run_context: dict[str, Any]) -> dict[str, Any]:
    merged = dict(run_context or {})
    if not context_schema:
        return merged

    for key, spec in context_schema.items():
        if key in merged:
            continue
        if isinstance(spec, dict) and "default" in spec:
            merged[key] = spec["default"]
    return merged
