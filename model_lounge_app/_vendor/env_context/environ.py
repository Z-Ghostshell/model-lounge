"""Temporary os.environ overlays with restore on exit."""

from __future__ import annotations

import os
from collections.abc import Callable, Collection, Generator, Mapping
from contextlib import contextmanager
from typing import Any

SavedEnv = dict[str, str | None]


def _filter_vars(
    vars_map: Mapping[str, str],
    allowlist: Collection[str] | None,
) -> dict[str, str]:
    if allowlist is None:
        return {k: v for k, v in vars_map.items() if v.strip()}
    allowed = set(allowlist)
    return {k: v for k, v in vars_map.items() if k in allowed and v.strip()}


def _apply_to_environ(values: Mapping[str, str]) -> SavedEnv:
    saved: SavedEnv = {}
    for key, value in values.items():
        saved[key] = os.environ.get(key)
        os.environ[key] = value
    return saved


def _restore_environ(saved: SavedEnv) -> None:
    for key, prev in saved.items():
        if prev is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = prev


@contextmanager
def environ_scope(
    vars_map: Mapping[str, str],
    *,
    allowlist: Collection[str] | None = None,
    on_apply: Callable[[Mapping[str, str]], Any] | None = None,
    on_restore: Callable[[], Any] | None = None,
) -> Generator[None, None, None]:
    """Apply non-empty values to os.environ for the duration of the block."""
    filtered = _filter_vars(vars_map, allowlist)
    if not filtered:
        yield
        return

    saved = _apply_to_environ(filtered)
    if on_apply is not None:
        on_apply(filtered)
    try:
        yield
    finally:
        _restore_environ(saved)
        if on_restore is not None:
            on_restore()


@contextmanager
def mapped_environ_scope(
    vars_map: Mapping[str, str],
    key_map: Mapping[str, str],
    *,
    allowlist: Collection[str] | None = None,
    on_apply: Callable[[Mapping[str, str]], Any] | None = None,
    on_restore: Callable[[], Any] | None = None,
) -> Generator[None, None, None]:
    """Map source keys from vars_map to target os.environ keys (e.g. OPENAI_* -> LLM_*)."""
    filtered = _filter_vars(vars_map, allowlist)
    if not filtered:
        yield
        return

    targets: dict[str, str] = {}
    for source_key, target_key in key_map.items():
        value = filtered.get(source_key, "").strip()
        if value:
            targets[target_key] = value

    if not targets:
        yield
        return

    saved = _apply_to_environ(targets)
    if on_apply is not None:
        on_apply(filtered)
    try:
        yield
    finally:
        _restore_environ(saved)
        if on_restore is not None:
            on_restore()
