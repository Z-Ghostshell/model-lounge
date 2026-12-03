"""ContextVar-backed active environment (safe for concurrent async tasks)."""

from __future__ import annotations

from collections.abc import Generator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar

_active_name: ContextVar[str | None] = ContextVar("env_context_active_name", default=None)
_active_vars: ContextVar[dict[str, str] | None] = ContextVar("env_context_active_vars", default=None)


def normalize_env_name(name: str | None) -> str | None:
    if name is None:
        return None
    stripped = name.strip()
    return stripped or None


def get_active_name() -> str | None:
    return _active_name.get()


def get_active_vars() -> dict[str, str] | None:
    return _active_vars.get()


@contextmanager
def env_overlay_scope(
    vars_map: Mapping[str, str] | None,
    *,
    name: str | None = None,
) -> Generator[None, None, None]:
    """Set active env vars for this context (does not modify os.environ)."""
    if not vars_map:
        yield
        return

    cleaned = {k: v for k, v in vars_map.items() if v.strip()}
    if not cleaned:
        yield
        return

    token_name = _active_name.set(normalize_env_name(name))
    token_vars = _active_vars.set(cleaned)
    try:
        yield
    finally:
        _active_name.reset(token_name)
        _active_vars.reset(token_vars)
