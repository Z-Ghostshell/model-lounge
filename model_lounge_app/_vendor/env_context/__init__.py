"""Scoped environment overlays via ContextVar and optional os.environ."""

from model_lounge_app._vendor.env_context.context import (
    env_overlay_scope,
    get_active_name,
    get_active_vars,
    normalize_env_name,
)
from model_lounge_app._vendor.env_context.environ import (
    environ_scope,
    mapped_environ_scope,
)

__version__ = "0.1.0"

__all__ = [
    "env_overlay_scope",
    "environ_scope",
    "get_active_name",
    "get_active_vars",
    "mapped_environ_scope",
    "normalize_env_name",
]
