"""List Data Concierge signal entities."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from model_lounge_app.dc_client.client import DataConciergeClient
from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class DcSignalListStep(BaseStep):
    step_type = "source.dc_signal_list"

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        client = DataConciergeClient()
        entities = await client.list_signal_entities()
        return {"entities": entities, "count": len(entities)}
