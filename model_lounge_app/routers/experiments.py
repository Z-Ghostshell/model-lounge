"""Experiment CRUD routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from model_lounge_app.database.connection import get_db
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.engine.experiment_service import create_or_update_experiment
from model_lounge_app.engine.parser import parse_experiment_yaml, validate_experiment_definition
from model_lounge_app.experiment_groups import apply_group_filter, experiment_groups_from_db, list_distinct_groups, normalize_groups
from model_lounge_app.experiment_load import load_yaml_content, preview_yaml_content
from model_lounge_app.schemas.experiment import (
    ExperimentCreateRequest,
    ExperimentDetailResponse,
    ExperimentLoadFileResult,
    ExperimentLoadPreviewFile,
    ExperimentLoadPreviewRequest,
    ExperimentLoadPreviewResponse,
    ExperimentLoadRequest,
    ExperimentLoadResponse,
    ExperimentResponse,
    ExperimentUpdateRequest,
)

router = APIRouter(prefix="/api/v1/experiments", tags=["experiments"])


def _experiment_response(e: Experiment) -> ExperimentResponse:
    return ExperimentResponse(
        id=e.id,
        name=e.name,
        description=e.description,
        enabled=e.enabled,
        groups=experiment_groups_from_db(e.groups),
        step_count=len(e.definition.get("nodes", [])),
        edge_count=len(e.definition.get("edges", [])),
        created_at=e.created_at,
        updated_at=e.updated_at,
    )


def _experiment_detail_response(e: Experiment) -> ExperimentDetailResponse:
    return ExperimentDetailResponse(
        **_experiment_response(e).model_dump(),
        definition=e.definition,
        context_schema=e.context_schema,
    )


@router.get("", response_model=list[ExperimentResponse])
def list_experiments(
    group: str | None = Query(default=None),
    enabled: bool | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ExperimentResponse]:
    query = db.query(Experiment).order_by(Experiment.created_at.desc())
    query = apply_group_filter(query, group)
    if enabled is not None:
        query = query.filter(Experiment.enabled == enabled)
    return [_experiment_response(e) for e in query.all()]


@router.get("/groups", response_model=list[str])
def list_experiment_groups(db: Session = Depends(get_db)) -> list[str]:
    return list_distinct_groups(db)


@router.post("/load/preview", response_model=ExperimentLoadPreviewResponse)
def preview_experiment_load(
    req: ExperimentLoadPreviewRequest,
    db: Session = Depends(get_db),
) -> ExperimentLoadPreviewResponse:
    if not req.files:
        raise HTTPException(status_code=422, detail="At least one YAML file is required")
    previews = [ExperimentLoadPreviewFile(**preview_yaml_content(db, f.path, f.content, update=req.update)) for f in req.files]
    return ExperimentLoadPreviewResponse(files=previews)


@router.post("/load", response_model=ExperimentLoadResponse)
def load_experiments(req: ExperimentLoadRequest, db: Session = Depends(get_db)) -> ExperimentLoadResponse:
    if not req.files:
        raise HTTPException(status_code=422, detail="At least one YAML file is required")
    if not req.selected_paths:
        raise HTTPException(status_code=422, detail="At least one file must be selected")

    by_path = {f.path: f for f in req.files}
    missing = [p for p in req.selected_paths if p not in by_path]
    if missing:
        raise HTTPException(status_code=422, detail={"missing_paths": missing})

    created = updated = skipped = failed = 0
    results: list[ExperimentLoadFileResult] = []

    for path in req.selected_paths:
        file = by_path[path]
        preview = preview_yaml_content(db, path, file.content, update=req.update)
        if preview["action"] == "error":
            failed += 1
            results.append(
                ExperimentLoadFileResult(
                    path=path,
                    result="failed",
                    experiment_names=preview["experiment_names"],
                    errors=preview["errors"],
                )
            )
            continue
        if preview["action"] == "skip":
            skipped += 1
            results.append(
                ExperimentLoadFileResult(
                    path=path,
                    result="skipped",
                    experiment_names=preview["experiment_names"],
                )
            )
            continue

        outcome = load_yaml_content(db, path, file.content, update=req.update)
        if outcome == "created":
            db.commit()
            created += 1
            results.append(
                ExperimentLoadFileResult(
                    path=path,
                    result="created",
                    experiment_names=preview["experiment_names"],
                )
            )
        elif outcome == "updated":
            db.commit()
            updated += 1
            results.append(
                ExperimentLoadFileResult(
                    path=path,
                    result="updated",
                    experiment_names=preview["experiment_names"],
                )
            )
        elif outcome == "skipped":
            skipped += 1
            results.append(
                ExperimentLoadFileResult(
                    path=path,
                    result="skipped",
                    experiment_names=preview["experiment_names"],
                )
            )
        else:
            db.rollback()
            failed += 1
            results.append(
                ExperimentLoadFileResult(
                    path=path,
                    result="failed",
                    experiment_names=preview["experiment_names"],
                    errors=["Load failed"],
                )
            )

    return ExperimentLoadResponse(
        created=created,
        updated=updated,
        skipped=skipped,
        failed=failed,
        files=results,
    )


@router.get("/{experiment_id}", response_model=ExperimentDetailResponse)
def get_experiment(experiment_id: str, db: Session = Depends(get_db)) -> ExperimentDetailResponse:
    experiment = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return _experiment_detail_response(experiment)


@router.post("", response_model=ExperimentDetailResponse, status_code=201)
def create_experiment(req: ExperimentCreateRequest, db: Session = Depends(get_db)) -> ExperimentDetailResponse:
    errors = validate_experiment_definition(req.definition)
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})

    definition = parse_experiment_yaml(req.definition)
    experiment = create_or_update_experiment(db, definition)
    db.commit()
    db.refresh(experiment)
    return _experiment_detail_response(experiment)


@router.patch("/{experiment_id}", response_model=ExperimentDetailResponse)
def update_experiment(
    experiment_id: str,
    req: ExperimentUpdateRequest,
    db: Session = Depends(get_db),
) -> ExperimentDetailResponse:
    experiment = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")

    if req.enabled is not None:
        experiment.enabled = req.enabled

    if req.groups is not None:
        experiment.groups = normalize_groups(req.groups)

    if req.definition is not None:
        errors = validate_experiment_definition(req.definition)
        if errors:
            raise HTTPException(status_code=422, detail={"errors": errors})
        definition = parse_experiment_yaml(req.definition)
        experiment = create_or_update_experiment(db, definition)
        db.commit()
        db.refresh(experiment)
        return _experiment_detail_response(experiment)

    db.commit()
    db.refresh(experiment)
    return _experiment_detail_response(experiment)


@router.delete("/{experiment_id}", status_code=204, response_model=None)
def delete_experiment(experiment_id: str, db: Session = Depends(get_db)) -> None:
    experiment = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    db.delete(experiment)
    db.commit()
