from __future__ import annotations

from model_lounge_app.database.enums import ServingDriver
from model_lounge_app.serving.drivers.base import DeploymentDriver
from model_lounge_app.serving.drivers.kube import KubeDeploymentDriver
from model_lounge_app.serving.drivers.local import LocalDeploymentDriver
from model_lounge_app.settings import Settings, get_settings


def get_deployment_driver(settings: Settings | None = None) -> DeploymentDriver:
    settings = settings or get_settings()
    mode = (settings.SERVING_MODE or ServingDriver.LOCAL.value).strip().lower()
    if mode == ServingDriver.KUBE.value:
        return KubeDeploymentDriver(settings)
    return LocalDeploymentDriver(settings)
