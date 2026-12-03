"""API tests for deployments and artifact download."""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path

import httpx
import lightgbm as lgb
import pandas as pd
import pytest
import uvicorn
from fastapi.testclient import TestClient

from model_lounge_app.app import create_app
from model_lounge_app.database.connection import get_db
from model_lounge_app.database.enums import DeploymentStatus
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.database.models.model_artifact import ModelArtifact
from model_lounge_app.serving.drivers.base import DeploymentDriver, DriverLaunchResult
from model_lounge_app.serving.loaders.lightgbm import LightGBMLoader


class _FakeDriver(DeploymentDriver):
    def __init__(self, endpoint_url: str) -> None:
        self._endpoint_url = endpoint_url

    def launch(self, deployment, *, artifact_id: str) -> DriverLaunchResult:
        return DriverLaunchResult(
            k8s_deployment_name=None,
            k8s_service_name=None,
            endpoint_url=self._endpoint_url,
            container_port=9000,
        )

    def scale(self, deployment, replicas: int) -> None:
        pass

    def stop(self, deployment) -> None:
        pass

    def read_status(self, deployment) -> tuple[str, str | None]:
        return DeploymentStatus.READY.value, None


def _train_tiny_booster(path: Path, quantile: float) -> None:
    frame = pd.DataFrame(
        {
            "input_chain": ["upscale", "luxury"],
            "chain_tier_int": [4.0, 6.0],
            "log_input_rooms": [5.0, 6.0],
            "input_state": ["CA", "NY"],
            "log_rate": [5.1, 6.2],
        }
    )
    frame["input_chain"] = frame["input_chain"].astype("category")
    frame["input_state"] = frame["input_state"].astype("category")
    features = ["input_chain", "chain_tier_int", "log_input_rooms", "input_state"]
    model = lgb.LGBMRegressor(objective="quantile", alpha=quantile, n_estimators=5, verbose=-1)
    model.fit(frame[features], frame["log_rate"], categorical_feature=["input_chain", "input_state"])
    model.booster_.save_model(str(path))


@pytest.fixture()
def artifact_tree(tmp_path: Path) -> Path:
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    _train_tiny_booster(model_dir / "model_q10.txt", 0.1)
    _train_tiny_booster(model_dir / "model_q50.txt", 0.5)
    _train_tiny_booster(model_dir / "model_q90.txt", 0.9)
    return model_dir


def _seed(db_session, artifact_dir: Path) -> ModelArtifact:
    artifact_id = str(uuid.uuid4())
    experiment = Experiment(
        id="exp-api-dep",
        name="dep_test_exp",
        description=None,
        definition={"nodes": [], "edges": []},
        context_schema=None,
        groups=[],
        enabled=True,
    )
    run = ExperimentRun(id="run-api-dep", experiment_id=experiment.id, status="success", context={})
    artifact = ModelArtifact(
        id=artifact_id,
        experiment_id=experiment.id,
        experiment_run_id=run.id,
        name="model_base_m1",
        version="1",
        uri=str(artifact_dir),
        format="lightgbm",
        metrics={},
        metadata_={
            "feature_columns": ["input_chain", "chain_tier_int", "log_input_rooms", "input_state"],
            "categorical_columns": ["input_chain", "input_state"],
            "quantiles": [0.1, 0.5, 0.9],
            "conformal_correction": 0.02,
        },
        source_signal_slugs=["sample_entity"],
    )
    db_session.add(experiment)
    db_session.add(run)
    db_session.add(artifact)
    db_session.commit()
    return artifact


def test_artifact_download_endpoint(db_session, artifact_tree: Path) -> None:
    artifact = _seed(db_session, artifact_tree)
    app = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    response = client.get(f"/api/v1/artifacts/{artifact.id}/download")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/gzip"
    assert len(response.content) > 0


def test_predict_proxy_round_trip(db_session, artifact_tree: Path, monkeypatch) -> None:
    artifact = _seed(db_session, artifact_tree)
    metadata = artifact.metadata_ or {}
    loader = LightGBMLoader()
    loader.load(str(artifact_tree), metadata)

    # In-process model server (skip artifact fetch lifecycle)
    from fastapi import FastAPI

    model_app = FastAPI()

    @model_app.post("/predict")
    def predict(body: dict):
        return {"predictions": loader.predict(body["instances"])}

    @model_app.get("/readyz")
    def readyz():
        return {"status": "ready"}

    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    endpoint = f"http://127.0.0.1:{port}"

    server = uvicorn.Server(uvicorn.Config(model_app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    for _ in range(50):
        try:
            with httpx.Client() as probe:
                if probe.get(f"{endpoint}/readyz", timeout=0.2).status_code == 200:
                    break
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    else:
        pytest.fail("Model server did not become ready")

    deployment = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact.id,
        name=artifact.name,
        version=artifact.version,
        status=DeploymentStatus.READY.value,
        replicas=1,
        driver="local",
        endpoint_url=endpoint,
        container_port=port,
        active=True,
    )
    db_session.add(deployment)
    db_session.commit()

    app = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    response = client.post(
        "/api/v1/deployments/by-name/model_base_m1/predict",
        json={
            "instances": [
                {
                    "input_chain": "upscale",
                    "chain_tier_int": 4.0,
                    "log_input_rooms": 5.2,
                    "input_state": "CA",
                }
            ]
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert "predictions" in payload
    assert "rate_p50" in payload["predictions"][0]


def test_create_deployment_with_fake_driver(db_session, artifact_tree: Path, monkeypatch) -> None:
    monkeypatch.setenv("MODEL_LOUNGE_ADMIN_API_KEY", "test-admin-key")
    from model_lounge_app.settings import get_settings

    get_settings.cache_clear()

    artifact = _seed(db_session, artifact_tree)

    def fake_driver_factory(settings=None):
        return _FakeDriver("http://127.0.0.1:19000")

    monkeypatch.setattr("model_lounge_app.serving.deployments.get_deployment_driver", fake_driver_factory)

    app = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    response = client.post(
        "/api/v1/deployments",
        json={"model_artifact_id": artifact.id, "replicas": 1, "set_active": True},
        headers={"X-Model-Lounge-Admin-Key": "test-admin-key"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "model_base_m1"
    assert body["status"] == DeploymentStatus.DEPLOYING.value
    assert body["active"] is True
    assert body["endpoint_url"] == "http://127.0.0.1:19000"
