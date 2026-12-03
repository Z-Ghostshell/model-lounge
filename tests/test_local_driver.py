"""Tests for the local subprocess deployment driver."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import httpx
import pytest

from model_lounge_app.database.enums import DeploymentStatus
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.serving.drivers.local import LocalDeploymentDriver, reset_local_processes
from model_lounge_app.settings import Settings


@pytest.fixture(autouse=True)
def _clear_local_processes() -> None:
    reset_local_processes()


def _deployment(**overrides: object) -> InferenceDeployment:
    defaults = {
        "id": str(uuid.uuid4()),
        "model_artifact_id": str(uuid.uuid4()),
        "name": "model_base_m1",
        "version": "1",
        "status": DeploymentStatus.DEPLOYING.value,
        "replicas": 1,
        "driver": "local",
        "endpoint_url": "http://api:9001",
        "container_port": 9001,
        "active": True,
    }
    defaults.update(overrides)
    return InferenceDeployment(**defaults)


def test_launch_uses_configured_bind_and_endpoint_hosts() -> None:
    settings = Settings(
        SERVING_LOCAL_BIND_HOST="0.0.0.0",
        SERVING_LOCAL_ENDPOINT_HOST="api",
        MODEL_SERVER_BACKEND_URL="http://127.0.0.1:8031",
    )
    driver = LocalDeploymentDriver(settings)
    deployment = _deployment(endpoint_url=None, container_port=9000)

    with (
        patch("model_lounge_app.serving.drivers.local._free_port", return_value=9123),
        patch("model_lounge_app.serving.drivers.local.subprocess.Popen") as popen,
    ):
        popen.return_value = MagicMock()
        result = driver.launch(deployment, artifact_id="artifact-1")

    assert result.endpoint_url == "http://api:9123"
    assert result.container_port == 9123
    cmd = popen.call_args.args[0]
    assert "--host" in cmd
    assert cmd[cmd.index("--host") + 1] == "0.0.0.0"
    assert cmd[cmd.index("--backend-url") + 1] == "http://127.0.0.1:8031"


def test_read_status_marks_load_error_as_failed() -> None:
    driver = LocalDeploymentDriver()
    deployment = _deployment()

    response = httpx.Response(503, json={"detail": "artifact tarball missing"}, request=httpx.Request("GET", "http://test"))
    with patch("model_lounge_app.serving.drivers.local.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value.get.return_value = response
        status, error = driver.read_status(deployment)

    assert status == DeploymentStatus.FAILED.value
    assert error == "artifact tarball missing"


def test_read_status_promotes_to_ready_when_probe_succeeds_without_process() -> None:
    driver = LocalDeploymentDriver()
    deployment = _deployment()

    response = httpx.Response(200, json={"status": "ready"}, request=httpx.Request("GET", "http://test"))
    with patch("model_lounge_app.serving.drivers.local.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value.get.return_value = response
        status, error = driver.read_status(deployment)

    assert status == DeploymentStatus.READY.value
    assert error is None


def test_needs_restore_false_when_probe_succeeds_without_process() -> None:
    driver = LocalDeploymentDriver()
    deployment = _deployment()

    response = httpx.Response(200, json={"status": "ready"}, request=httpx.Request("GET", "http://test"))
    with patch("model_lounge_app.serving.drivers.local.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value.get.return_value = response
        assert driver.needs_restore(deployment) is False


def test_needs_restore_true_when_probe_fails_without_process() -> None:
    driver = LocalDeploymentDriver()
    deployment = _deployment()

    with patch("model_lounge_app.serving.drivers.local.httpx.Client") as client_cls:
        client_cls.return_value.__enter__.return_value.get.side_effect = httpx.ConnectError("refused")
        assert driver.needs_restore(deployment) is True


def test_needs_restore_false_when_tracked_process_ready() -> None:
    driver = LocalDeploymentDriver()
    deployment = _deployment()
    proc = MagicMock()
    proc.poll.return_value = None

    response = httpx.Response(200, json={"status": "ready"}, request=httpx.Request("GET", "http://test"))
    with (
        patch("model_lounge_app.serving.drivers.local._LOCAL_PROCESSES", {deployment.id: proc}),
        patch("model_lounge_app.serving.drivers.local.httpx.Client") as client_cls,
    ):
        client_cls.return_value.__enter__.return_value.get.return_value = response
        assert driver.needs_restore(deployment) is False


def test_needs_restore_true_when_tracked_process_exited() -> None:
    driver = LocalDeploymentDriver()
    deployment = _deployment()
    proc = MagicMock()
    proc.poll.return_value = 1

    with patch("model_lounge_app.serving.drivers.local._LOCAL_PROCESSES", {deployment.id: proc}):
        assert driver.needs_restore(deployment) is True
