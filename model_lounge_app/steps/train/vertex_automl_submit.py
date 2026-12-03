"""Submit a Vertex AutoML training job (stub)."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from model_lounge_app.database.enums import ExternalJobProvider
from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class VertexAutoMLSubmitStep(BaseStep):
    step_type = "train.vertex_automl_submit"

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        job_id = f"vertex-{uuid.uuid4().hex[:12]}"
        return {
            "external_job_id": job_id,
            "external_job_provider": ExternalJobProvider.VERTEX_AUTOML.value,
            "awaiting_external": True,
            "source_signal_slugs": inputs.get("source_signal_slugs") or [],
        }
