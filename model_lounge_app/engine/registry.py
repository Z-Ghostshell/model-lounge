"""Step type registry."""

from __future__ import annotations

import importlib
import inspect
import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from model_lounge_app.steps.base import BaseStep

logger = logging.getLogger(__name__)

_registry: StepRegistry | None = None


def _step_docstring(cls: type[BaseStep]) -> str:
    own_doc = cls.__dict__.get("__doc__")
    if own_doc:
        return inspect.cleandoc(own_doc)
    module = importlib.import_module(cls.__module__)
    return (inspect.getdoc(module) or "").strip()


class StepRegistry:
    def __init__(self) -> None:
        self._types: dict[str, type[BaseStep]] = {}

    def register(self, step_type: str, cls: type[BaseStep]) -> None:
        if step_type in self._types:
            existing = self._types[step_type]
            if existing is not cls:
                logger.warning("Overriding step type %s: %s -> %s", step_type, existing, cls)
        self._types[step_type] = cls
        logger.debug("Registered step type: %s -> %s", step_type, cls.__name__)

    def get(self, step_type: str) -> type[BaseStep] | None:
        return self._types.get(step_type)

    def list_types(self) -> list[dict[str, Any]]:
        result = []
        for type_name, cls in sorted(self._types.items()):
            result.append(
                {
                    "type": type_name,
                    "class": cls.__name__,
                    "module": cls.__module__,
                    "doc": _step_docstring(cls),
                }
            )
        return result

    def ensure_loaded(self) -> None:
        import model_lounge_app.steps  # noqa: F401


def get_registry() -> StepRegistry:
    global _registry
    if _registry is None:
        _registry = StepRegistry()
    return _registry
