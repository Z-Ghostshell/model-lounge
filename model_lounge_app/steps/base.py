"""Base class for all experiment steps."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, ClassVar

from model_lounge_app.engine.context import RunContext

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class BaseStep(ABC):
    step_type: ClassVar[str]
    params: dict[str, Any] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if hasattr(cls, "step_type") and cls.step_type:
            from model_lounge_app.engine.registry import get_registry

            get_registry().register(cls.step_type, cls)

    @abstractmethod
    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]: ...

    def validate_params(self, params: dict[str, Any]) -> list[str]:
        return []
