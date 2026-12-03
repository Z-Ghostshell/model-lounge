from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from model_lounge_app.app import create_app
from model_lounge_app.database.connection import get_db
from model_lounge_app.database.enums import RunStatus, StepExecutionStatus
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.database.models.step_execution import StepExecution
from model_lounge_app.engine.executor import Executor


def _seed_cancelled_run(db: Session) -> ExperimentRun:
    experiment = Experiment(
        id="exp-restart",
        name="restart-test",
        definition={
            "nodes": [
                {"id": "a", "type": "noop"},
                {"id": "b", "type": "noop"},
                {"id": "c", "type": "noop"},
            ],
            "edges": [
                {"from": "a", "to": "b"},
                {"from": "b", "to": "c"},
            ],
        },
        enabled=True,
    )
    run = ExperimentRun(
        id="run-restart",
        experiment_id=experiment.id,
        status=RunStatus.CANCELLED.value,
        started_at=datetime.now(UTC),
        finished_at=datetime.now(UTC),
        cancel_from_step_id="b",
    )
    db.add(experiment)
    db.add(run)
    for step_id, step_status in [
        ("a", StepExecutionStatus.SUCCESS.value),
        ("b", StepExecutionStatus.CANCELLED.value),
        ("c", StepExecutionStatus.CANCELLED.value),
    ]:
        db.add(
            StepExecution(
                id=f"se-{step_id}",
                run_id=run.id,
                step_id=step_id,
                step_type="noop",
                status=step_status,
            )
        )
    db.commit()
    db.refresh(run)
    return run


def test_restart_resets_downstream_to_pending(db_session: Session) -> None:
    run = _seed_cancelled_run(db_session)
    executor = Executor(db_session)
    executor.request_restart(run, "b")
    db_session.refresh(run)

    statuses = {se.step_id: se.status for se in run.step_executions}
    assert statuses["a"] == "success"
    assert statuses["b"] == "pending"
    assert statuses["c"] == "pending"
    assert run.status == RunStatus.PENDING.value
    assert run.cancel_from_step_id is None
    assert run.finished_at is None


def test_restart_api(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed_cancelled_run(db_session)
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db

    from model_lounge_app.routers import runs as runs_mod

    monkeypatch.setattr(runs_mod, "_execute_run_background", lambda _run_id: None)
    client = TestClient(app)

    resp = client.post("/api/v1/runs/run-restart/steps/b/restart")
    assert resp.status_code == 200
    body = resp.json()
    statuses = {se["step_id"]: se["status"] for se in body["step_executions"]}
    assert statuses["b"] == "pending"
    assert statuses["c"] == "pending"
    assert body["status"] == "pending"


def test_restart_rejects_active_run(db_session: Session) -> None:
    experiment = Experiment(
        id="exp-active",
        name="active",
        definition={"nodes": [{"id": "a", "type": "noop"}], "edges": []},
        enabled=True,
    )
    run = ExperimentRun(
        id="run-active",
        experiment_id=experiment.id,
        status=RunStatus.RUNNING.value,
    )
    db_session.add(experiment)
    db_session.add(run)
    db_session.add(
        StepExecution(
            id="se-a",
            run_id=run.id,
            step_id="a",
            step_type="noop",
            status=StepExecutionStatus.RUNNING.value,
        )
    )
    db_session.commit()

    executor = Executor(db_session)
    with pytest.raises(Exception, match="cannot be restarted"):
        executor.request_restart(run, "a")
