"""Model registry routes."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, selectinload

from model_lounge_app.database.connection import get_db
from model_lounge_app.database.models.model_artifact import ModelArtifact
from model_lounge_app.schemas.artifact import ModelArtifactResponse
from model_lounge_app.serving.fetcher import pack_artifact_dir

router = APIRouter(prefix="/api/v1/artifacts", tags=["artifacts"])


def _artifact_response(a: ModelArtifact) -> ModelArtifactResponse:
    return ModelArtifactResponse(
        id=a.id,
        experiment_id=a.experiment_id,
        experiment_run_id=a.experiment_run_id,
        name=a.name,
        version=a.version,
        uri=a.uri,
        format=a.format,
        metrics=a.metrics,
        metadata=a.metadata_,
        source_signal_slugs=a.source_signal_slugs or [],
        training_env=a.training_env,
        load_env=a.load_env,
        experiment_name=a.experiment.name if a.experiment else None,
        created_at=a.created_at,
    )


@router.get("", response_model=list[ModelArtifactResponse])
def list_artifacts(
    experiment_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[ModelArtifactResponse]:
    query = db.query(ModelArtifact).options(selectinload(ModelArtifact.experiment)).order_by(ModelArtifact.created_at.desc())
    if experiment_id:
        query = query.filter(ModelArtifact.experiment_id == experiment_id)
    return [_artifact_response(a) for a in query.limit(limit).all()]


@router.get("/{artifact_id}", response_model=ModelArtifactResponse)
def get_artifact(artifact_id: str, db: Session = Depends(get_db)) -> ModelArtifactResponse:
    artifact = db.query(ModelArtifact).options(selectinload(ModelArtifact.experiment)).filter(ModelArtifact.id == artifact_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return _artifact_response(artifact)


@router.get("/{artifact_id}/download")
def download_artifact(artifact_id: str, db: Session = Depends(get_db)) -> StreamingResponse:
    artifact = db.query(ModelArtifact).filter(ModelArtifact.id == artifact_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    source = Path(artifact.uri)
    if not source.is_dir():
        raise HTTPException(status_code=404, detail=f"Artifact path not found: {artifact.uri}")
    try:
        archive_bytes = pack_artifact_dir(source)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return StreamingResponse(
        io.BytesIO(archive_bytes),
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="{artifact.name}-v{artifact.version}.tar.gz"'},
    )
