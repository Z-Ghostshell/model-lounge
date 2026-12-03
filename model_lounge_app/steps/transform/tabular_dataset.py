"""Prepare tabular dataset from exported features."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class TabularDatasetStep(BaseStep):
    step_type = "transform.tabular_dataset"

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        export_path = inputs.get("export_path")
        row_count = inputs.get("row_count", 0)
        target_column = self.params.get("target_column", "rate")
        source_signal_slugs = inputs.get("source_signal_slugs") or []

        return {
            "dataset_ready": True,
            "export_path": export_path,
            "row_count": row_count,
            "target_column": target_column,
            "source_signal_slugs": source_signal_slugs,
        }
