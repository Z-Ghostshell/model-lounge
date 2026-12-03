"""Experiment run routes."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

from model_lounge_app.artifacts.browser import (
    list_run_artifacts,
    list_step_artifacts,
    read_run_artifact,
    read_step_artifact,
)
from model_lounge_app.database.connection import get_db, get_db_session
from model_lounge_app.database.enums import RunStatus
from model_lounge_app.database.models.dataset_artifact import DatasetArtifact
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.database.models.run_log_line import RunLogLine
from model_lounge_app.database.models.step_execution import StepExecution
from model_lounge_app.engine.executor import ExecutionError, Executor
from model_lounge_app.engine.external_job_poller import poll_run
from model_lounge_app.run_environment import build_run_environment, build_step_environment
from model_lounge_app.schemas.artifact_browser import ArtifactContentResponse, ArtifactListResponse
from model_lounge_app.schemas.dataset import DatasetArtifactResponse
from model_lounge_app.schemas.run import (
    RunDetailResponse,
    RunLogLineResponse,
    RunLogsResponse,
    RunResponse,
    RunTriggerRequest,
    StepExecutionResponse,
)
from model_lounge_app.schemas.run_environment import RunEnvironmentResponse, RunStepEnvironment

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["runs"])


def _last_step_at(run: ExperimentRun) -> datetime | None:
    times = [t for se in run.step_executions if (t := se.finished_at or se.started_at)]
    return max(times) if times else None


def _run_response(run: ExperimentRun, experiment_name: str | None = None) -> RunResponse:
    return RunResponse(
        id=run.id,
        experiment_id=run.experiment_id,
        experiment_name=experiment_name or (run.experiment.name if run.experiment else None),
        status=run.status,
        context=run.context,
        training_env=run.training_env,
        load_env=run.load_env,
        target_step_id=run.target_step_id,
        external_job_id=run.external_job_id,
        external_job_provider=run.external_job_provider,
        started_at=run.started_at,
        finished_at=run.finished_at,
        last_step_at=_last_step_at(run),
        created_at=run.created_at,
    )


@router.post("/experiments/{experiment_id}/runs", response_model=RunResponse, status_code=201)
def trigger_run(
    experiment_id: str,
    req: RunTriggerRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> RunResponse:
    experiment = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")

    executor = Executor(db)
    run = executor.create_run(
        experiment,
        req.context,
        req.target_step_id,
        req.training_env,
        req.load_env,
    )
    db.commit()
    db.refresh(run)

    background_tasks.add_task(_execute_run_background, run.id)
    return _run_response(run, experiment.name)


def _execute_run_background(run_id: str) -> None:
    with get_db_session() as db:
        run = db.query(ExperimentRun).options(selectinload(ExperimentRun.step_executions)).filter(ExperimentRun.id == run_id).first()
        if not run:
            logger.error("Run %s not found for background execution", run_id)
            return
        executor = Executor(db)
        try:
            asyncio.run(executor.execute_run(run))
        except ExecutionError as e:
            logger.error("Run %s execution failed: %s", run_id, e)
            run.status = RunStatus.FAILED.value
            run.finished_at = datetime.now(UTC)
            db.commit()
            return
        db.refresh(run)
        poll_run(db, run)


@router.get("/experiments/{experiment_id}/runs", response_model=list[RunResponse])
def list_runs(experiment_id: str, limit: int = 50, db: Session = Depends(get_db)) -> list[RunResponse]:
    experiment = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")

    runs = (
        db.query(ExperimentRun)
        .options(selectinload(ExperimentRun.step_executions))
        .filter(ExperimentRun.experiment_id == experiment_id)
        .order_by(ExperimentRun.created_at.desc())
        .limit(limit)
        .all()
    )
    return [_run_response(r, experiment.name) for r in runs]


@router.get("/runs", response_model=list[RunResponse])
def list_all_runs(limit: int = 50, db: Session = Depends(get_db)) -> list[RunResponse]:
    runs = db.query(ExperimentRun).options(selectinload(ExperimentRun.step_executions)).order_by(ExperimentRun.created_at.desc()).limit(limit).all()
    return [_run_response(r) for r in runs]


@router.get("/runs/{run_id}", response_model=RunDetailResponse)
def get_run(run_id: str, db: Session = Depends(get_db)) -> RunDetailResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    return RunDetailResponse(
        **_run_response(run).model_dump(),
        step_executions=[
            StepExecutionResponse(
                id=se.id,
                step_id=se.step_id,
                step_type=se.step_type,
                status=se.status,
                error_message=se.error_message,
                artifact_path=se.artifact_path,
                duration_ms=se.duration_ms,
                started_at=se.started_at,
                finished_at=se.finished_at,
            )
            for se in run.step_executions
        ],
    )


@router.get("/runs/{run_id}/datasets", response_model=list[DatasetArtifactResponse])
def list_run_datasets(run_id: str, db: Session = Depends(get_db)) -> list[DatasetArtifactResponse]:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    datasets = db.query(DatasetArtifact).filter(DatasetArtifact.experiment_run_id == run_id).order_by(DatasetArtifact.created_at.desc()).all()
    return [
        DatasetArtifactResponse(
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
        for dataset in datasets
    ]


@router.get("/runs/{run_id}/logs", response_model=RunLogsResponse)
def get_run_logs(
    run_id: str,
    after_seq: int = 0,
    limit: int = 500,
    db: Session = Depends(get_db),
) -> RunLogsResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if after_seq < 0:
        raise HTTPException(status_code=400, detail="after_seq must be >= 0")

    page_limit = min(max(limit, 1), 500)
    rows = db.query(RunLogLine).filter(RunLogLine.run_id == run_id, RunLogLine.id > after_seq).order_by(RunLogLine.id).limit(page_limit + 1).all()
    has_more = len(rows) > page_limit
    if has_more:
        rows = rows[:page_limit]

    lines = [
        RunLogLineResponse(
            seq=row.id,
            ts=row.created_at,
            level=row.level,
            logger=row.logger,
            step_id=row.step_id,
            message=row.message,
        )
        for row in rows
    ]
    next_after_seq = rows[-1].id if rows else after_seq
    return RunLogsResponse(lines=lines, next_after_seq=next_after_seq, has_more=has_more)


@router.get("/runs/{run_id}/environment", response_model=RunEnvironmentResponse)
def get_run_environment(run_id: str, db: Session = Depends(get_db)) -> RunEnvironmentResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return build_run_environment(run, db)


@router.get("/runs/{run_id}/artifacts", response_model=ArtifactListResponse)
def list_run_artifact_files(run_id: str, db: Session = Depends(get_db)) -> ArtifactListResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return list_run_artifacts(experiment_id=run.experiment_id, run_id=run.id)


@router.get("/runs/{run_id}/artifacts/content", response_model=ArtifactContentResponse)
def get_run_artifact_content(
    run_id: str,
    path: str,
    db: Session = Depends(get_db),
) -> ArtifactContentResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    if not path.strip():
        raise HTTPException(status_code=400, detail="path query parameter is required")
    try:
        return read_run_artifact(
            experiment_id=run.experiment_id,
            run_id=run.id,
            relative_path=path,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Artifact file not found") from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


def _find_step_execution(run_id: str, step_id: str, db: Session) -> tuple[ExperimentRun, StepExecution]:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    se = next((s for s in run.step_executions if s.step_id == step_id), None)
    if se is None:
        raise HTTPException(status_code=404, detail="Step not found in this run")
    return run, se


@router.get("/runs/{run_id}/steps/{step_id}", response_model=StepExecutionResponse)
def get_step(run_id: str, step_id: str, db: Session = Depends(get_db)) -> StepExecutionResponse:
    _run, se = _find_step_execution(run_id, step_id, db)
    return StepExecutionResponse(
        id=se.id,
        step_id=se.step_id,
        step_type=se.step_type,
        status=se.status,
        error_message=se.error_message,
        artifact_path=se.artifact_path,
        duration_ms=se.duration_ms,
        started_at=se.started_at,
        finished_at=se.finished_at,
    )


@router.get("/runs/{run_id}/steps/{step_id}/logs", response_model=RunLogsResponse)
def get_step_logs(
    run_id: str,
    step_id: str,
    after_seq: int = 0,
    limit: int = 500,
    db: Session = Depends(get_db),
) -> RunLogsResponse:
    _run, _se = _find_step_execution(run_id, step_id, db)

    if after_seq < 0:
        raise HTTPException(status_code=400, detail="after_seq must be >= 0")

    page_limit = min(max(limit, 1), 500)
    rows = (
        db.query(RunLogLine)
        .filter(RunLogLine.run_id == run_id, RunLogLine.step_id == step_id, RunLogLine.id > after_seq)
        .order_by(RunLogLine.id)
        .limit(page_limit + 1)
        .all()
    )
    has_more = len(rows) > page_limit
    if has_more:
        rows = rows[:page_limit]

    lines = [
        RunLogLineResponse(
            seq=row.id,
            ts=row.created_at,
            level=row.level,
            logger=row.logger,
            step_id=row.step_id,
            message=row.message,
        )
        for row in rows
    ]
    next_after_seq = rows[-1].id if rows else after_seq
    return RunLogsResponse(lines=lines, next_after_seq=next_after_seq, has_more=has_more)


@router.get("/runs/{run_id}/steps/{step_id}/environment", response_model=RunStepEnvironment)
def get_step_environment(run_id: str, step_id: str, db: Session = Depends(get_db)) -> RunStepEnvironment:
    run, _se = _find_step_execution(run_id, step_id, db)
    result = build_step_environment(run, step_id, db)
    if result is None:
        raise HTTPException(status_code=404, detail="Step not found in this run")
    return result


@router.get("/runs/{run_id}/steps/{step_id}/artifacts", response_model=ArtifactListResponse)
def list_step_artifact_files(run_id: str, step_id: str, db: Session = Depends(get_db)) -> ArtifactListResponse:
    run, _se = _find_step_execution(run_id, step_id, db)
    return list_step_artifacts(experiment_id=run.experiment_id, run_id=run.id, step_id=step_id)


@router.get("/runs/{run_id}/steps/{step_id}/artifacts/content", response_model=ArtifactContentResponse)
def get_step_artifact_content(
    run_id: str,
    step_id: str,
    path: str,
    db: Session = Depends(get_db),
) -> ArtifactContentResponse:
    run, _se = _find_step_execution(run_id, step_id, db)
    if not path.strip():
        raise HTTPException(status_code=400, detail="path query parameter is required")
    try:
        return read_step_artifact(
            experiment_id=run.experiment_id,
            run_id=run.id,
            step_id=step_id,
            relative_path=path,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Artifact file not found") from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/runs/{run_id}/steps/{step_id}/cancel", response_model=RunDetailResponse)
def cancel_run_step(run_id: str, step_id: str, db: Session = Depends(get_db)) -> RunDetailResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    executor = Executor(db)
    try:
        executor.request_cancel(run, step_id)
    except ExecutionError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    db.refresh(run)
    return get_run(run_id, db)


@router.post("/runs/{run_id}/steps/{step_id}/restart", response_model=RunDetailResponse)
def restart_run_step(
    run_id: str,
    step_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> RunDetailResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    executor = Executor(db)
    try:
        executor.request_restart(run, step_id)
    except ExecutionError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    db.refresh(run)
    background_tasks.add_task(_execute_run_background, run.id)
    return get_run(run_id, db)


@router.post("/runs/{run_id}/poll", response_model=RunResponse)
def poll_external_job(run_id: str, db: Session = Depends(get_db)) -> RunResponse:
    run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    poll_run(db, run)
    db.refresh(run)
    return _run_response(run)
