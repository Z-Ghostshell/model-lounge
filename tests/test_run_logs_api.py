from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from model_lounge_app.app import create_app
from model_lounge_app.database.connection import get_db
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.database.models.run_log_line import RunLogLine


def _seed_logs(db: Session) -> None:
    experiment = Experiment(
        id="exp-1",
        name="test-experiment",
        definition={"nodes": [], "edges": []},
        enabled=True,
    )
    run = ExperimentRun(id="run-1", experiment_id=experiment.id, status="success")
    db.add(experiment)
    db.add(run)
    for i in range(1, 4):
        db.add(
            RunLogLine(
                run_id="run-1",
                created_at=datetime(2026, 6, 13, 12, 0, i, tzinfo=UTC),
                level="INFO",
                logger="model_lounge_app.test",
                step_id="step-1",
                message=f"line {i}",
            )
        )
    db.commit()


def test_get_run_logs_cursor_pagination(db_session: Session) -> None:
    _seed_logs(db_session)
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    resp = client.get("/api/v1/runs/run-1/logs?after_seq=0&limit=2")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["lines"]) == 2
    assert body["has_more"] is True
    assert body["lines"][0]["message"] == "line 1"
    assert body["lines"][1]["message"] == "line 2"

    resp2 = client.get(f"/api/v1/runs/run-1/logs?after_seq={body['next_after_seq']}&limit=2")
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert len(body2["lines"]) == 1
    assert body2["has_more"] is False
    assert body2["lines"][0]["message"] == "line 3"


def test_get_run_logs_not_found(db_session: Session) -> None:
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    resp = client.get("/api/v1/runs/missing/logs")
    assert resp.status_code == 404


def _seed_step_logs(db: Session) -> None:
    experiment = Experiment(
        id="exp-2",
        name="test-experiment-2",
        definition={"nodes": [{"id": "s1", "type": "t1", "params": {}}, {"id": "s2", "type": "t2", "params": {}}], "edges": []},
        enabled=True,
    )
    run = ExperimentRun(id="run-2", experiment_id=experiment.id, status="success")
    db.add(experiment)
    db.add(run)

    from model_lounge_app.database.models.step_execution import StepExecution

    db.add(StepExecution(id="se-1", run_id="run-2", step_id="s1", step_type="t1", status="success"))
    db.add(StepExecution(id="se-2", run_id="run-2", step_id="s2", step_type="t2", status="success"))

    for i in range(1, 4):
        db.add(
            RunLogLine(
                run_id="run-2",
                created_at=datetime(2026, 6, 13, 12, 0, i, tzinfo=UTC),
                level="INFO",
                logger="model_lounge_app.test",
                step_id="s1",
                message=f"s1 line {i}",
            )
        )
    db.add(
        RunLogLine(
            run_id="run-2",
            created_at=datetime(2026, 6, 13, 12, 0, 10, tzinfo=UTC),
            level="INFO",
            logger="model_lounge_app.test",
            step_id="s2",
            message="s2 line 1",
        )
    )
    db.commit()


def test_get_step_logs_filtered(db_session: Session) -> None:
    _seed_step_logs(db_session)
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    resp = client.get("/api/v1/runs/run-2/steps/s1/logs")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["lines"]) == 3
    assert all(line["step_id"] == "s1" for line in body["lines"])

    resp2 = client.get("/api/v1/runs/run-2/steps/s2/logs")
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert len(body2["lines"]) == 1
    assert body2["lines"][0]["message"] == "s2 line 1"


def test_get_step_logs_not_found(db_session: Session) -> None:
    _seed_step_logs(db_session)
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    resp = client.get("/api/v1/runs/run-2/steps/no-such-step/logs")
    assert resp.status_code == 404


def test_get_step_detail(db_session: Session) -> None:
    _seed_step_logs(db_session)
    app = create_app()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    resp = client.get("/api/v1/runs/run-2/steps/s1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["step_id"] == "s1"
    assert body["step_type"] == "t1"
    assert body["status"] == "success"

    resp2 = client.get("/api/v1/runs/run-2/steps/nope")
    assert resp2.status_code == 404
