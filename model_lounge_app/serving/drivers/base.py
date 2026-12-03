from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from model_lounge_app.database.models.inference_deployment import InferenceDeployment


@dataclass
class DriverLaunchResult:
    k8s_deployment_name: str | None
    k8s_service_name: str | None
    endpoint_url: str
    container_port: int


class DeploymentDriver(ABC):
    @abstractmethod
    def launch(self, deployment: InferenceDeployment, *, artifact_id: str) -> DriverLaunchResult:
        """Create runtime resources for a deployment."""

    @abstractmethod
    def scale(self, deployment: InferenceDeployment, replicas: int) -> None:
        """Scale the deployment to the requested replica count."""

    @abstractmethod
    def stop(self, deployment: InferenceDeployment) -> None:
        """Tear down runtime resources."""

    @abstractmethod
    def read_status(self, deployment: InferenceDeployment) -> tuple[str, str | None]:
        """Return (status, error_message). Status is a DeploymentStatus value."""

    def wait_until_ready(self, deployment: InferenceDeployment, timeout: float = 30.0) -> tuple[str, str | None]:
        """Optionally block until the deployment is ready.

        Default: do not block (kube reconciles asynchronously via the scheduler).
        Drivers whose workloads are only observable from the launching process
        (e.g. the local subprocess driver) override this to resolve readiness eagerly.
        """
        from model_lounge_app.database.enums import DeploymentStatus

        return DeploymentStatus.DEPLOYING.value, None
