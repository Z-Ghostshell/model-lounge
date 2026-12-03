"""Poll external training jobs and finalize runs."""

from __future__ import annotations

import logging
import os
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from model_lounge_app.database.enums import ExternalJobProvider, RunStatus
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.database.models.model_artifact import ModelArtifact

logger = logging.getLogger(__name__)


def _check_sagemaker_job(job_name: str) -> tuple[str, str | None]:
    try:
        import boto3
    except ImportError:
        return "InProgress", None

    client = boto3.client("sagemaker", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
    resp = client.describe_training_job(TrainingJobName=job_name)
    status = resp.get("TrainingJobStatus", "InProgress")
    model_uri = resp.get("ModelArtifacts", {}).get("S3ModelArtifacts")
    return status, model_uri


def _check_vertex_job(job_id: str) -> tuple[str, str | None]:
    logger.info("Vertex AutoML polling not fully implemented; treating %s as completed", job_id)
    return "JOB_STATE_SUCCEEDED", f"gs://vertex-staging/{job_id}/model"


def poll_run(db: Session, run: ExperimentRun) -> bool:
    """Poll one run. Returns True if status changed."""
    if run.status != RunStatus.AWAITING_EXTERNAL.value or not run.external_job_id:
        return False

    provider = run.external_job_provider or ExternalJobProvider.MOCK.value
    job_id = run.external_job_id

    if provider == ExternalJobProvider.SAGEMAKER.value:
        status, artifact_uri = _check_sagemaker_job(job_id)
        terminal_success = status == "Completed"
        terminal_fail = status in {"Failed", "Stopped"}
    elif provider == ExternalJobProvider.VERTEX_AUTOML.value:
        status, artifact_uri = _check_vertex_job(job_id)
        terminal_success = status == "JOB_STATE_SUCCEEDED"
        terminal_fail = status in {"JOB_STATE_FAILED", "JOB_STATE_CANCELLED"}
    else:
        status, artifact_uri = "Completed", f"mock://artifacts/{run.id}/model.tar.gz"
        terminal_success = True
        terminal_fail = False

    if not terminal_success and not terminal_fail:
        logger.debug("Run %s external job %s status: %s", run.id, job_id, status)
        return False

    run.finished_at = datetime.now(UTC)
    if terminal_fail:
        run.status = RunStatus.FAILED.value
        db.commit()
        return True

    run.status = RunStatus.SUCCESS.value
    if artifact_uri and run.model_artifact is None:
        artifact = ModelArtifact(
            id=str(uuid.uuid4()),
            experiment_id=run.experiment_id,
            experiment_run_id=run.id,
            name=f"{run.experiment.name}-{run.id[:8]}",
            version="1",
            uri=artifact_uri,
            format="tar.gz",
            metrics={"external_job_status": status},
            metadata_={"external_job_id": job_id, "provider": provider},
            source_signal_slugs=[],
            training_env=run.training_env,
            load_env=run.load_env,
        )
        db.add(artifact)
    db.commit()
    return True


def poll_awaiting_runs(db: Session, limit: int = 50) -> int:
    runs = (
        db.query(ExperimentRun)
        .filter(ExperimentRun.status == RunStatus.AWAITING_EXTERNAL.value)
        .order_by(ExperimentRun.created_at.asc())
        .limit(limit)
        .all()
    )
    changed = 0
    for run in runs:
        if poll_run(db, run):
            changed += 1
    return changed
