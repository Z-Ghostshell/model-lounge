"""Kubernetes Deployment + Service driver."""

from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from typing import Any

from kubernetes import client, config
from kubernetes.client.rest import ApiException

from model_lounge_app.database.enums import DeploymentStatus
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.serving.drivers.base import DeploymentDriver, DriverLaunchResult
from model_lounge_app.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class KubeDeploymentError(Exception):
    pass


def _sanitize_k8s_name(value: str) -> str:
    safe = re.sub(r"[^a-z0-9-]", "-", value.lower())
    return safe.strip("-")[:63]


def deployment_resource_name(deployment_id: str) -> str:
    short = deployment_id.replace("-", "")[:12]
    return f"ml-model-{short}"[:63].rstrip("-")


def service_resource_name(deployment_id: str) -> str:
    return f"{deployment_resource_name(deployment_id)}-svc"[:63].rstrip("-")


@lru_cache(maxsize=1)
def _apps_api() -> client.AppsV1Api:
    _load_kube_config()
    return client.AppsV1Api()


@lru_cache(maxsize=1)
def _core_api() -> client.CoreV1Api:
    _load_kube_config()
    return client.CoreV1Api()


def _load_kube_config() -> None:
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()


class KubeDeploymentDriver(DeploymentDriver):
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def launch(self, deployment: InferenceDeployment, *, artifact_id: str) -> DriverLaunchResult:
        namespace = self._kube_namespace()
        deploy_name = deployment_resource_name(deployment.id)
        svc_name = service_resource_name(deployment.id)
        port = self._settings.SERVING_CONTAINER_PORT
        image = self._kube_image()
        backend_url = self._settings.model_server_backend_url()

        labels = {
            "app.kubernetes.io/component": "model-server",
            "model-lounge/deployment-id": deployment.id,
            "model-lounge/artifact-id": artifact_id,
            "model-lounge/model-name": _sanitize_k8s_name(deployment.name),
        }

        pull_policy = self._settings.SERVING_KUBE_IMAGE_PULL_POLICY.strip() or "IfNotPresent"
        container = client.V1Container(
            name="model-server",
            image=image,
            image_pull_policy=pull_policy,
            command=["model-lounge"],
            args=[
                "model-server",
                "start",
                "--artifact-id",
                artifact_id,
                "--host",
                "0.0.0.0",
                "--port",
                str(port),
                "--backend-url",
                backend_url,
            ],
            ports=[client.V1ContainerPort(container_port=port, name="http")],
            # Startup probe gates liveness/readiness until the artifact has loaded
            # (large models can take a while to fetch + load).
            startup_probe=client.V1Probe(
                http_get=client.V1HTTPGetAction(path="/readyz", port=port),
                period_seconds=5,
                timeout_seconds=3,
                failure_threshold=60,
            ),
            readiness_probe=client.V1Probe(
                http_get=client.V1HTTPGetAction(path="/readyz", port=port),
                period_seconds=10,
                timeout_seconds=5,
                failure_threshold=6,
            ),
            # Tolerant liveness: inference is CPU-bound and can briefly delay the
            # health endpoint under concurrent load. A tight probe would kill a
            # busy-but-healthy server mid-request, surfacing as upstream 502s.
            liveness_probe=client.V1Probe(
                http_get=client.V1HTTPGetAction(path="/healthz", port=port),
                period_seconds=15,
                timeout_seconds=5,
                failure_threshold=6,
            ),
        )

        pod_spec_kwargs: dict[str, Any] = {
            "containers": [container],
        }
        sa = self._settings.SERVING_KUBE_SERVICE_ACCOUNT.strip()
        if sa:
            pod_spec_kwargs["service_account_name"] = sa
        pull_secret = self._settings.SERVING_KUBE_IMAGE_PULL_SECRET.strip()
        if pull_secret:
            pod_spec_kwargs["image_pull_secrets"] = [client.V1LocalObjectReference(name=pull_secret)]

        deploy_body = client.V1Deployment(
            api_version="apps/v1",
            kind="Deployment",
            metadata=client.V1ObjectMeta(name=deploy_name, namespace=namespace, labels=labels),
            spec=client.V1DeploymentSpec(
                replicas=deployment.replicas,
                selector=client.V1LabelSelector(match_labels={"model-lounge/deployment-id": deployment.id}),
                template=client.V1PodTemplateSpec(
                    metadata=client.V1ObjectMeta(labels=labels),
                    spec=client.V1PodSpec(**pod_spec_kwargs),
                ),
            ),
        )

        svc_body = client.V1Service(
            api_version="v1",
            kind="Service",
            metadata=client.V1ObjectMeta(name=svc_name, namespace=namespace, labels=labels),
            spec=client.V1ServiceSpec(
                type="ClusterIP",
                selector={"model-lounge/deployment-id": deployment.id},
                ports=[client.V1ServicePort(port=port, target_port=port, name="http")],
            ),
        )

        apps = _apps_api()
        core = _core_api()
        try:
            core.create_namespaced_service(namespace=namespace, body=svc_body)
        except ApiException as exc:
            if exc.status != 409:
                raise KubeDeploymentError(f"Failed to create Service {svc_name}: {exc}") from exc

        try:
            apps.create_namespaced_deployment(namespace=namespace, body=deploy_body)
        except ApiException as exc:
            if exc.status == 409:
                apps.patch_namespaced_deployment(name=deploy_name, namespace=namespace, body=deploy_body)
            else:
                raise KubeDeploymentError(f"Failed to create Deployment {deploy_name}: {exc}") from exc

        endpoint = f"http://{svc_name}.{namespace}.svc.cluster.local:{port}"
        return DriverLaunchResult(
            k8s_deployment_name=deploy_name,
            k8s_service_name=svc_name,
            endpoint_url=endpoint,
            container_port=port,
        )

    def scale(self, deployment: InferenceDeployment, replicas: int) -> None:
        if not deployment.k8s_deployment_name:
            raise KubeDeploymentError("Deployment has no k8s_deployment_name")
        namespace = self._kube_namespace()
        body = {"spec": {"replicas": replicas}}
        try:
            _apps_api().patch_namespaced_deployment(
                name=deployment.k8s_deployment_name,
                namespace=namespace,
                body=body,
            )
        except ApiException as exc:
            raise KubeDeploymentError(f"Failed to scale {deployment.k8s_deployment_name}: {exc}") from exc

    def stop(self, deployment: InferenceDeployment) -> None:
        namespace = self._kube_namespace()
        if deployment.k8s_deployment_name:
            try:
                _apps_api().delete_namespaced_deployment(
                    name=deployment.k8s_deployment_name,
                    namespace=namespace,
                    body=client.V1DeleteOptions(propagation_policy="Foreground"),
                )
            except ApiException as exc:
                if exc.status != 404:
                    raise KubeDeploymentError(f"Failed to delete Deployment: {exc}") from exc
        if deployment.k8s_service_name:
            try:
                _core_api().delete_namespaced_service(name=deployment.k8s_service_name, namespace=namespace)
            except ApiException as exc:
                if exc.status != 404:
                    raise KubeDeploymentError(f"Failed to delete Service: {exc}") from exc

    def read_status(self, deployment: InferenceDeployment) -> tuple[str, str | None]:
        if not deployment.k8s_deployment_name:
            return DeploymentStatus.FAILED.value, "Missing k8s_deployment_name"
        namespace = self._kube_namespace()
        try:
            deploy = _apps_api().read_namespaced_deployment(name=deployment.k8s_deployment_name, namespace=namespace)
        except ApiException as exc:
            if exc.status == 404:
                return DeploymentStatus.FAILED.value, "Deployment not found"
            return DeploymentStatus.DEPLOYING.value, None

        status = deploy.status
        if status is None:
            return DeploymentStatus.DEPLOYING.value, None
        desired = deploy.spec.replicas if deploy.spec else deployment.replicas
        ready = status.ready_replicas or 0
        if desired == 0:
            return DeploymentStatus.STOPPED.value, None
        if ready >= desired:
            return DeploymentStatus.READY.value, None
        if status.unavailable_replicas and not ready:
            return DeploymentStatus.DEPLOYING.value, None
        return DeploymentStatus.DEPLOYING.value, None

    def _kube_namespace(self) -> str:
        if self._settings.SERVING_KUBE_NAMESPACE.strip():
            return self._settings.SERVING_KUBE_NAMESPACE.strip()
        return os.environ.get("SERVING_KUBE_NAMESPACE", "default").strip() or "default"

    def _kube_image(self) -> str:
        if self._settings.SERVING_KUBE_IMAGE.strip():
            return self._settings.SERVING_KUBE_IMAGE.strip()
        for key in ("SERVING_KUBE_IMAGE", "MODEL_LOUNGE_IMAGE"):
            value = os.environ.get(key, "").strip()
            if value:
                return value
        raise KubeDeploymentError("SERVING_KUBE_IMAGE is not configured")
