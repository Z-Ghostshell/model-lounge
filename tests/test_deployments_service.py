"""Tests for deployment service routing and promotion."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from model_lounge_app.database.enums import DeploymentStatus
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.database.models.model_artifact import ModelArtifact
from model_lounge_app.serving import deployments as deployment_service
from model_lounge_app.serving.drivers.base import DriverLaunchResult
from model_lounge_app.settings import Settings


def _seed_artifact(db_session, *, artifact_id: str, name: str = "model_base_m1", version: str = "1") -> ModelArtifact:
    experiment = Experiment(
        id=f"exp-{artifact_id[:8]}",
        name=f"exp_{artifact_id[:8]}",
        description=None,
        definition={"nodes": [], "edges": []},
        context_schema=None,
        groups=[],
        enabled=True,
    )
    run = ExperimentRun(id=f"run-{artifact_id[:8]}", experiment_id=experiment.id, status="success", context={})
    artifact = ModelArtifact(
        id=artifact_id,
        experiment_id=experiment.id,
        experiment_run_id=run.id,
        name=name,
        version=version,
        uri="/tmp/models",
        format="lightgbm",
        metrics={},
        metadata_={"feature_columns": ["a"], "categorical_columns": [], "quantiles": [0.5]},
        source_signal_slugs=[],
    )
    db_session.add(experiment)
    db_session.add(run)
    db_session.add(artifact)
    db_session.commit()
    return artifact


def test_promote_deactivates_siblings(db_session) -> None:
    artifact_v1 = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()), version="1")
    artifact_v2 = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()), version="2")

    dep_v1 = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact_v1.id,
        name="model_base_m1",
        version="1",
        status=DeploymentStatus.READY.value,
        replicas=1,
        driver="local",
        endpoint_url="http://127.0.0.1:9001",
        container_port=9001,
        active=True,
    )
    dep_v2 = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact_v2.id,
        name="model_base_m1",
        version="2",
        status=DeploymentStatus.READY.value,
        replicas=1,
        driver="local",
        endpoint_url="http://127.0.0.1:9002",
        container_port=9002,
        active=False,
    )
    db_session.add(dep_v1)
    db_session.add(dep_v2)
    db_session.commit()

    promoted = deployment_service.promote_deployment(db_session, dep_v2.id)
    db_session.refresh(dep_v1)

    assert promoted.active is True
    assert dep_v1.active is False


def test_delete_deployment_removes_record(db_session) -> None:
    artifact = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()))
    deployment = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact.id,
        name="model_base_m1",
        version="1",
        status=DeploymentStatus.STOPPED.value,
        replicas=0,
        driver="local",
        endpoint_url="http://127.0.0.1:9001",
        container_port=9001,
        active=False,
    )
    db_session.add(deployment)
    db_session.commit()
    deployment_id = deployment.id

    deployment_service.delete_deployment(db_session, deployment_id)

    assert db_session.query(InferenceDeployment).filter(InferenceDeployment.id == deployment_id).first() is None


def test_delete_deployment_missing_raises(db_session) -> None:
    with pytest.raises(HTTPException) as exc_info:
        deployment_service.delete_deployment(db_session, str(uuid.uuid4()))
    assert exc_info.value.status_code == 404


def test_resolve_endpoint_active_version(db_session) -> None:
    artifact_v1 = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()), version="1")
    artifact_v2 = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()), version="2")
    inactive = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact_v1.id,
        name="model_base_m1",
        version="1",
        status=DeploymentStatus.READY.value,
        replicas=1,
        driver="local",
        endpoint_url="http://127.0.0.1:9001",
        container_port=9001,
        active=False,
    )
    active = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact_v2.id,
        name="model_base_m1",
        version="2",
        status=DeploymentStatus.READY.value,
        replicas=1,
        driver="local",
        endpoint_url="http://127.0.0.1:9002",
        container_port=9002,
        active=True,
    )
    db_session.add(inactive)
    db_session.add(active)
    db_session.commit()

    resolved = deployment_service.resolve_endpoint(db_session, name="model_base_m1")
    assert resolved.version == "2"
    assert resolved.endpoint_url == "http://127.0.0.1:9002"


def test_resolve_endpoint_explicit_version(db_session) -> None:
    artifact = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()), version="1")
    deployment = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact.id,
        name="model_base_m1",
        version="1",
        status=DeploymentStatus.READY.value,
        replicas=1,
        driver="local",
        endpoint_url="http://127.0.0.1:9001",
        container_port=9001,
        active=False,
    )
    db_session.add(deployment)
    db_session.commit()

    resolved = deployment_service.resolve_endpoint(db_session, name="model_base_m1", version="1")
    assert resolved.id == deployment.id


def test_resolve_endpoint_not_ready(db_session) -> None:
    artifact = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()))
    deployment = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact.id,
        name="model_base_m1",
        version="1",
        status=DeploymentStatus.DEPLOYING.value,
        replicas=1,
        driver="local",
        endpoint_url="http://127.0.0.1:9001",
        container_port=9001,
        active=True,
    )
    db_session.add(deployment)
    db_session.commit()

    with pytest.raises(HTTPException) as exc:
        deployment_service.resolve_endpoint(db_session, name="model_base_m1")
    assert exc.value.status_code == 503


def _seed_ready_local_deployment(db_session, *, artifact_id: str | None = None) -> InferenceDeployment:
    artifact_id = artifact_id or str(uuid.uuid4())
    artifact = _seed_artifact(db_session, artifact_id=artifact_id)
    deployment = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact.id,
        name=artifact.name,
        version=artifact.version,
        status=DeploymentStatus.READY.value,
        replicas=1,
        driver="local",
        endpoint_url="http://127.0.0.1:9001",
        container_port=9001,
        active=True,
    )
    db_session.add(deployment)
    db_session.commit()
    return deployment


def test_restore_local_deployments_relaunches_when_needs_restore(db_session, monkeypatch) -> None:
    deployment = _seed_ready_local_deployment(db_session)
    launch_result = DriverLaunchResult(
        k8s_deployment_name=None,
        k8s_service_name=None,
        endpoint_url="http://127.0.0.1:9123",
        container_port=9123,
    )

    class FakeDriver:
        def needs_restore(self, dep: InferenceDeployment) -> bool:
            return dep.id == deployment.id

        def launch(self, dep: InferenceDeployment, *, artifact_id: str):
            assert artifact_id == deployment.model_artifact_id
            return launch_result

        def wait_until_ready(self, dep: InferenceDeployment, timeout: float = 30.0):
            return DeploymentStatus.READY.value, None

    monkeypatch.setattr(
        "model_lounge_app.serving.drivers.local.LocalDeploymentDriver",
        lambda settings: FakeDriver(),
    )

    restored = deployment_service.restore_local_deployments(db_session, Settings(SERVING_MODE="local"))
    db_session.refresh(deployment)

    assert restored == 1
    assert deployment.endpoint_url == "http://127.0.0.1:9123"
    assert deployment.container_port == 9123
    assert deployment.status == DeploymentStatus.READY.value


def test_restore_local_deployments_skips_when_already_serving(db_session, monkeypatch) -> None:
    _seed_ready_local_deployment(db_session)
    launch_called = False

    class FakeDriver:
        def needs_restore(self, _dep: InferenceDeployment) -> bool:
            return False

        def launch(self, *_args, **_kwargs):
            nonlocal launch_called
            launch_called = True
            raise AssertionError("launch should not be called")

    monkeypatch.setattr(
        "model_lounge_app.serving.drivers.local.LocalDeploymentDriver",
        lambda settings: FakeDriver(),
    )

    restored = deployment_service.restore_local_deployments(db_session, Settings(SERVING_MODE="local"))

    assert restored == 0
    assert launch_called is False


def test_restore_local_deployments_noop_in_kube_mode(db_session, monkeypatch) -> None:
    _seed_ready_local_deployment(db_session)
    launch_called = False

    class FakeDriver:
        def needs_restore(self, _dep: InferenceDeployment) -> bool:
            return True

        def launch(self, *_args, **_kwargs):
            nonlocal launch_called
            launch_called = True
            raise AssertionError("launch should not be called")

    monkeypatch.setattr(
        "model_lounge_app.serving.drivers.local.LocalDeploymentDriver",
        lambda settings: FakeDriver(),
    )

    restored = deployment_service.restore_local_deployments(db_session, Settings(SERVING_MODE="kube"))

    assert restored == 0
    assert launch_called is False


def test_restore_local_deployments_skips_stopped_and_failed(db_session, monkeypatch) -> None:
    stopped_artifact = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()))
    failed_artifact = _seed_artifact(db_session, artifact_id=str(uuid.uuid4()))
    stopped = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=stopped_artifact.id,
        name=stopped_artifact.name,
        version=stopped_artifact.version,
        status=DeploymentStatus.STOPPED.value,
        replicas=0,
        driver="local",
        endpoint_url="http://127.0.0.1:9001",
        container_port=9001,
        active=False,
    )
    failed = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=failed_artifact.id,
        name=failed_artifact.name,
        version=failed_artifact.version,
        status=DeploymentStatus.FAILED.value,
        replicas=0,
        driver="local",
        endpoint_url="http://127.0.0.1:9002",
        container_port=9002,
        active=False,
        error="previous launch failed",
    )
    db_session.add(stopped)
    db_session.add(failed)
    db_session.commit()

    launch_called = False

    class FakeDriver:
        def needs_restore(self, _dep: InferenceDeployment) -> bool:
            return True

        def launch(self, *_args, **_kwargs):
            nonlocal launch_called
            launch_called = True
            raise AssertionError("launch should not be called")

    monkeypatch.setattr(
        "model_lounge_app.serving.drivers.local.LocalDeploymentDriver",
        lambda settings: FakeDriver(),
    )

    restored = deployment_service.restore_local_deployments(db_session, Settings(SERVING_MODE="local"))

    assert restored == 0
    assert launch_called is False


def test_restore_local_deployments_retries_failed_with_replicas(db_session, monkeypatch) -> None:
    deployment = _seed_ready_local_deployment(db_session)
    deployment.status = DeploymentStatus.FAILED.value
    deployment.error = "Failed to fetch artifact metadata: timed out"
    db_session.commit()

    launch_result = DriverLaunchResult(
        k8s_deployment_name=None,
        k8s_service_name=None,
        endpoint_url="http://127.0.0.1:9123",
        container_port=9123,
    )

    class FakeDriver:
        def needs_restore(self, _dep: InferenceDeployment) -> bool:
            return True

        def launch(self, dep: InferenceDeployment, *, artifact_id: str):
            return launch_result

        def wait_until_ready(self, dep: InferenceDeployment, timeout: float = 30.0):
            return DeploymentStatus.READY.value, None

    monkeypatch.setattr(
        "model_lounge_app.serving.drivers.local.LocalDeploymentDriver",
        lambda settings: FakeDriver(),
    )

    restored = deployment_service.restore_local_deployments(db_session, Settings(SERVING_MODE="local"))
    db_session.refresh(deployment)

    assert restored == 1
    assert deployment.status == DeploymentStatus.READY.value
    assert deployment.error is None
