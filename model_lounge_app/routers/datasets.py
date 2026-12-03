"""Dataset registry routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from model_lounge_app.database.connection import get_db
from model_lounge_app.database.models.dataset_artifact import DatasetArtifact
from model_lounge_app.dataset_cleanup import delete_dataset_file
from model_lounge_app.deps.admin import require_admin_key
from model_lounge_app.schemas.dataset import (
    DatasetArtifactResponse,
    DatasetBulkDeleteRequest,
    DatasetBulkDeleteResponse,
    DatasetFileDeleteError,
)

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])


def _dataset_response(dataset: DatasetArtifact) -> DatasetArtifactResponse:
    return DatasetArtifactResponse(
        id=dataset.id,
        experiment_id=dataset.experiment_id,
        experiment_run_id=dataset.experiment_run_id,
        step_id=dataset.step_id,
        name=dataset.name,
        uri=dataset.uri,
        format=dataset.format,
        row_count=dataset.row_count,
        feature_columns=dataset.feature_columns or [],
        categorical_columns=dataset.categorical_columns or [],
        target_column=dataset.target_column,
        column_statistics=dataset.column_statistics or {},
        label_statistics=dataset.label_statistics,
        source_signal_slugs=dataset.source_signal_slugs or [],
        created_at=dataset.created_at,
    )


def _delete_datasets(
    db: Session,
    ids: list[str],
    *,
    delete_files: bool,
) -> DatasetBulkDeleteResponse:
    not_found_ids: list[str] = []
    file_delete_errors: list[DatasetFileDeleteError] = []
    deleted_count = 0

    for dataset_id in ids:
        dataset = db.query(DatasetArtifact).filter(DatasetArtifact.id == dataset_id).first()
        if not dataset:
            not_found_ids.append(dataset_id)
            continue

        if delete_files:
            file_error = delete_dataset_file(dataset.id, dataset.uri)
            if file_error is not None:
                file_delete_errors.append(file_error)

        db.delete(dataset)
        deleted_count += 1

    db.commit()
    return DatasetBulkDeleteResponse(
        deleted_count=deleted_count,
        not_found_ids=not_found_ids,
        file_delete_errors=file_delete_errors,
    )


@router.get("", response_model=list[DatasetArtifactResponse])
def list_datasets(
    experiment_id: str | None = Query(default=None),
    run_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[DatasetArtifactResponse]:
    query = db.query(DatasetArtifact).order_by(DatasetArtifact.created_at.desc())
    if experiment_id:
        query = query.filter(DatasetArtifact.experiment_id == experiment_id)
    if run_id:
        query = query.filter(DatasetArtifact.experiment_run_id == run_id)
    return [_dataset_response(dataset) for dataset in query.limit(limit).all()]


@router.post("/bulk-delete", response_model=DatasetBulkDeleteResponse)
def bulk_delete_datasets(
    body: DatasetBulkDeleteRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> DatasetBulkDeleteResponse:
    if not body.ids:
        raise HTTPException(status_code=400, detail="ids must not be empty")
    return _delete_datasets(db, body.ids, delete_files=body.delete_files)


@router.get("/{dataset_id}", response_model=DatasetArtifactResponse)
def get_dataset(dataset_id: str, db: Session = Depends(get_db)) -> DatasetArtifactResponse:
    dataset = db.query(DatasetArtifact).filter(DatasetArtifact.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return _dataset_response(dataset)


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_dataset(
    dataset_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> Response:
    result = _delete_datasets(db, [dataset_id], delete_files=False)
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
