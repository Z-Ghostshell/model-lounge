"""Register a model artifact in the registry."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from model_lounge_app.database.models.model_artifact import ModelArtifact
from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class ArtifactRegisterStep(BaseStep):
    step_type = "sink.artifact_register"

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        if run.model_artifact is not None:
            return {"artifact_id": run.model_artifact.id, "already_registered": True}

        uri = self.params.get("uri") or inputs.get("artifact_uri") or f"mock://artifacts/{run.id}/model"
        name = self.params.get("name") or f"{ctx.experiment_name}-{run.id[:8]}"
        version = str(self.params.get("version") or "1")
        source_slugs = inputs.get("source_signal_slugs") or self.params.get("source_signal_slugs") or []
        metrics = inputs.get("metrics") or inputs.get("eval_metrics") or self.params.get("metrics")
        metadata = inputs.get("metadata") or self.params.get("metadata")
        artifact_format = inputs.get("format") or self.params.get("format") or "unknown"

        artifact = ModelArtifact(
            id=str(uuid.uuid4()),
            experiment_id=ctx.experiment_id,
            experiment_run_id=run.id,
            name=name,
            version=version,
            uri=str(uri),
            format=str(artifact_format),
            metrics=metrics,
            metadata_=metadata,
            source_signal_slugs=list(source_slugs),
            training_env=run.training_env,
            load_env=run.load_env,
        )
        db.add(artifact)
        db.commit()

        return {"artifact_id": artifact.id, "uri": artifact.uri, "registered": True}
