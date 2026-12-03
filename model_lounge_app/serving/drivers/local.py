"""Local subprocess deployment driver."""

from __future__ import annotations

import logging
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from model_lounge_app.database.enums import DeploymentStatus
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.serving.drivers.base import DeploymentDriver, DriverLaunchResult
from model_lounge_app.settings import Settings, get_settings

logger = logging.getLogger(__name__)

_LOCAL_PROCESSES: dict[str, subprocess.Popen[bytes]] = {}


def _free_port(bind_host: str) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((bind_host, 0))
        return int(sock.getsockname()[1])


def _local_bind_host(settings: Settings) -> str:
    return (settings.SERVING_LOCAL_BIND_HOST or "127.0.0.1").strip() or "127.0.0.1"


def _local_endpoint_host(settings: Settings) -> str:
    return (settings.SERVING_LOCAL_ENDPOINT_HOST or "127.0.0.1").strip() or "127.0.0.1"


class LocalDeploymentDriver(DeploymentDriver):
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def launch(self, deployment: InferenceDeployment, *, artifact_id: str) -> DriverLaunchResult:
        bind_host = _local_bind_host(self._settings)
        endpoint_host = _local_endpoint_host(self._settings)
        port = _free_port(bind_host)
        backend_url = self._settings.model_server_backend_url()
        cli = _resolve_cli()
        if cli:
            cmd = [
                str(cli),
                "model-server",
                "start",
                "--artifact-id",
                artifact_id,
                "--host",
                bind_host,
                "--port",
                str(port),
                "--backend-url",
                backend_url,
            ]
        else:
            cmd = [
                sys.executable,
                "-m",
                "model_lounge_app.main",
                "model-server",
                "start",
                "--artifact-id",
                artifact_id,
                "--host",
                bind_host,
                "--port",
                str(port),
                "--backend-url",
                backend_url,
            ]
        logger.info("Launching local model server: %s", " ".join(cmd))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _LOCAL_PROCESSES[deployment.id] = proc
        endpoint = f"http://{endpoint_host}:{port}"
        return DriverLaunchResult(
            k8s_deployment_name=None,
            k8s_service_name=None,
            endpoint_url=endpoint,
            container_port=port,
        )

    def scale(self, deployment: InferenceDeployment, replicas: int) -> None:
        if replicas > 1:
            raise ValueError("Local driver supports at most 1 replica")
        if replicas == 0:
            self.stop(deployment)

    def stop(self, deployment: InferenceDeployment) -> None:
        proc = _LOCAL_PROCESSES.pop(deployment.id, None)
        if proc is None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    def needs_restore(self, deployment: InferenceDeployment) -> bool:
        """Return True when this deployment has no live local model-server process."""
        proc = _LOCAL_PROCESSES.get(deployment.id)
        if proc is not None:
            if proc.poll() is not None:
                return True
            ready, _ = self._probe_status(deployment)
            return not ready
        ready, _ = self._probe_status(deployment)
        return not ready

    def read_status(self, deployment: InferenceDeployment) -> tuple[str, str | None]:
        if deployment.status == DeploymentStatus.STOPPED.value:
            return DeploymentStatus.STOPPED.value, None

        proc = _LOCAL_PROCESSES.get(deployment.id)
        if proc is not None:
            code = proc.poll()
            if code is not None:
                return DeploymentStatus.FAILED.value, f"Local process exited with code {code}"
            ready, load_error = self._probe_status(deployment)
            if ready:
                return DeploymentStatus.READY.value, None
            if load_error:
                return DeploymentStatus.FAILED.value, load_error
            return DeploymentStatus.DEPLOYING.value, None

        # Process not tracked in this interpreter (e.g. reconcile runs in a separate
        # poller container from the api that launched the subprocess). Fall back to an
        # HTTP readiness probe, and never downgrade a status we cannot observe.
        ready, load_error = self._probe_status(deployment)
        if ready:
            return DeploymentStatus.READY.value, None
        if load_error:
            return DeploymentStatus.FAILED.value, load_error
        return deployment.status, deployment.error

    def wait_until_ready(self, deployment: InferenceDeployment, timeout: float = 30.0) -> tuple[str, str | None]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            proc = _LOCAL_PROCESSES.get(deployment.id)
            if proc is not None:
                code = proc.poll()
                if code is not None:
                    stderr = b""
                    if proc.stderr is not None:
                        try:
                            stderr = proc.stderr.read() or b""
                        except (OSError, ValueError):
                            stderr = b""
                    detail = stderr.decode(errors="replace").strip()[-500:]
                    return DeploymentStatus.FAILED.value, f"Model server exited with code {code}: {detail}"
            ready, load_error = self._probe_status(deployment)
            if ready:
                return DeploymentStatus.READY.value, None
            if load_error:
                return DeploymentStatus.FAILED.value, load_error
            time.sleep(0.5)
        return DeploymentStatus.DEPLOYING.value, None

    def _probe_status(self, deployment: InferenceDeployment) -> tuple[bool, str | None]:
        if not deployment.endpoint_url:
            return False, None
        url = f"{deployment.endpoint_url.rstrip('/')}/readyz"
        try:
            with httpx.Client(timeout=2.0) as client:
                response = client.get(url)
        except httpx.HTTPError:
            return False, None
        if response.status_code == 200:
            return True, None
        if response.status_code == 503:
            detail = response.text.strip()
            try:
                payload = response.json()
                if isinstance(payload, dict):
                    detail = str(payload.get("detail") or detail)
            except ValueError:
                pass
            if detail and detail != "Model not loaded":
                return False, detail
        return False, None


def _resolve_cli() -> Path | None:
    import shutil

    found = shutil.which("model-lounge")
    if found:
        return Path(found)
    return None


def reset_local_processes() -> None:
    """Test helper to clear tracked subprocesses."""
    for proc in _LOCAL_PROCESSES.values():
        proc.terminate()
    _LOCAL_PROCESSES.clear()
