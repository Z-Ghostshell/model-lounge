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
from model_lounge_app.engine.dag import get_cancel_step_ids, get_downstream_step_ids
from model_lounge_app.engine.executor import Executor
from model_lounge_app.schemas.experiment import EdgeDefinition, StepDefinition


def _linear_definition() -> tuple[list[StepDefinition], list[EdgeDefinition]]:
    nodes = [
        StepDefinition(id="a", type="noop"),
        StepDefinition(id="b", type="noop"),
        StepDefinition(id="c", type="noop"),
    ]
    edges = [
        EdgeDefinition(**{"from": "a", "to": "b"}),
        EdgeDefinition(**{"from": "b", "to": "c"}),
    ]
    return nodes, edges


def test_get_downstream_step_ids() -> None:
    nodes, edges = _linear_definition()
    assert get_downstream_step_ids(nodes, edges, "a", ["a", "b", "c"]) == {"b", "c"}
    assert get_downstream_step_ids(nodes, edges, "b", ["a", "b", "c"]) == {"c"}
    assert get_downstream_step_ids(nodes, edges, "c", ["a", "b", "c"]) == set()
    assert get_cancel_step_ids(nodes, edges, "b", ["a", "b", "c"]) == {"b", "c"}


def _seed_run(db: Session, *, status: str = RunStatus.RUNNING.value) -> ExperimentRun:
    experiment = Experiment(
        id="exp-1",
        name="test-experiment",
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
        id="run-1",
        experiment_id=experiment.id,
        status=status,
        started_at=datetime.now(UTC),
    )
    db.add(experiment)
    db.add(run)
    for step_id, step_status in [
        ("a", StepExecutionStatus.SUCCESS.value),
        ("b", StepExecutionStatus.PENDING.value),
        ("c", StepExecutionStatus.PENDING.value),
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


def test_cancel_run_step_marks_downstream(db_session: Session) -> None:
    _seed_run(db_session)
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    resp = client.post("/api/v1/runs/run-1/steps/b/cancel")
    assert resp.status_code == 200
    body = resp.json()
    statuses = {se["step_id"]: se["status"] for se in body["step_executions"]}
    assert statuses["a"] == "success"
    assert statuses["b"] == "cancelled"
    assert statuses["c"] == "cancelled"
    assert body["status"] == "cancelled"


def test_cancel_running_step_marks_run_cancelled(db_session: Session) -> None:
    experiment = Experiment(
        id="exp-2",
        name="running-cancel",
        definition={
            "nodes": [{"id": "train", "type": "noop"}],
            "edges": [],
        },
        enabled=True,
    )
    run = ExperimentRun(
        id="run-2",
        experiment_id=experiment.id,
        status=RunStatus.RUNNING.value,
        started_at=datetime.now(UTC),
    )
    db_session.add(experiment)
    db_session.add(run)
    db_session.add(
        StepExecution(
            id="se-train",
            run_id=run.id,
            step_id="train",
            step_type="noop",
            status=StepExecutionStatus.RUNNING.value,
            started_at=datetime.now(UTC),
        )
    )
    db_session.commit()

    executor = Executor(db_session)
    executor.request_cancel(run, "train")
    db_session.refresh(run)

    assert run.status == RunStatus.CANCELLED.value
    assert run.step_executions[0].status == StepExecutionStatus.CANCELLED.value


def test_request_cancel_rejects_finished_step(db_session: Session) -> None:
    run = _seed_run(db_session, status=RunStatus.SUCCESS.value)
    executor = Executor(db_session)
    with pytest.raises(Exception, match="cannot be cancelled"):
        executor.request_cancel(run, "b")


def test_cancel_run_step_not_found(db_session: Session) -> None:
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    resp = client.post("/api/v1/runs/missing/steps/b/cancel")
    assert resp.status_code == 404
