from __future__ import annotations

import logging
import math
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload

from model_lounge_app.database.enums import DeploymentStatus, ServingDriver
from model_lounge_app.database.models.dataset_artifact import DatasetArtifact
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.database.models.model_artifact import ModelArtifact
from model_lounge_app.serving import dependencies as dependency_module
from model_lounge_app.serving.drivers import get_deployment_driver
from model_lounge_app.serving.drivers.base import DeploymentDriver
from model_lounge_app.settings import Settings, get_settings

logger = logging.getLogger(__name__)

_TERMINAL_STATUSES = frozenset({DeploymentStatus.STOPPED.value, DeploymentStatus.FAILED.value})


def _now() -> datetime:
    return datetime.now(UTC)


def _deployment_driver_for(deployment: InferenceDeployment, settings: Settings | None = None) -> DeploymentDriver:
    settings = settings or get_settings()
    driver = deployment.driver
    if driver == ServingDriver.KUBE.value:
        from model_lounge_app.serving.drivers.kube import KubeDeploymentDriver

        return KubeDeploymentDriver(settings)
    from model_lounge_app.serving.drivers.local import LocalDeploymentDriver

    return LocalDeploymentDriver(settings)


def create_deployment(
    db: Session,
    *,
    model_artifact_id: str,
    replicas: int | None = None,
    set_active: bool = True,
    dependencies: list[dict] | None = None,
    settings: Settings | None = None,
) -> InferenceDeployment:
    settings = settings or get_settings()
    artifact = db.query(ModelArtifact).filter(ModelArtifact.id == model_artifact_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    existing = db.query(InferenceDeployment).filter(InferenceDeployment.model_artifact_id == model_artifact_id).first()
    if existing and existing.status not in _TERMINAL_STATUSES:
        raise HTTPException(status_code=409, detail=f"Deployment already exists: {existing.id}")

    if existing and existing.status in _TERMINAL_STATUSES:
        db.delete(existing)
        db.flush()

    driver_name = (settings.SERVING_MODE or ServingDriver.LOCAL.value).strip().lower()
    replica_count = replicas if replicas is not None else settings.SERVING_DEFAULT_REPLICAS

    deployment = InferenceDeployment(
        id=str(uuid.uuid4()),
        model_artifact_id=artifact.id,
        name=artifact.name,
        version=artifact.version,
        status=DeploymentStatus.PENDING.value,
        replicas=replica_count,
        driver=driver_name,
        container_port=settings.SERVING_CONTAINER_PORT,
        active=False,
        dependencies=dependency_module.normalize_dependencies(dependencies) or None,
    )
    db.add(deployment)
    db.flush()

    if set_active:
        _deactivate_siblings(db, deployment.name, exclude_id=deployment.id)
        deployment.active = True

    driver = get_deployment_driver(settings)
    try:
        launch = driver.launch(deployment, artifact_id=artifact.id)
        deployment.k8s_deployment_name = launch.k8s_deployment_name
        deployment.k8s_service_name = launch.k8s_service_name
        deployment.endpoint_url = launch.endpoint_url
        deployment.container_port = launch.container_port
        deployment.status = DeploymentStatus.DEPLOYING.value
        deployment.error = None
        # Drivers whose workloads are only observable from the launching process
        # (local subprocess) resolve readiness eagerly; kube returns DEPLOYING and
        # is reconciled asynchronously by the scheduler.
        status, error = driver.wait_until_ready(deployment)
        deployment.status = status
        deployment.error = error
    except Exception as exc:
        logger.exception("Failed to launch deployment %s", deployment.id)
        deployment.status = DeploymentStatus.FAILED.value
        deployment.error = str(exc)
    deployment.updated_at = _now()
    db.commit()
    db.refresh(deployment)
    return deployment


def update_dependencies(db: Session, deployment_id: str, dependencies: list[dict]) -> InferenceDeployment:
    deployment = _get_deployment(db, deployment_id)
    normalized = dependency_module.normalize_dependencies(dependencies)
    roles = [dep["role"] for dep in normalized]
    if len(roles) != len(set(roles)):
        raise HTTPException(status_code=400, detail="Duplicate dependency role")
    deployment.dependencies = normalized or None
    deployment.updated_at = _now()
    db.commit()
    db.refresh(deployment)
    return deployment


def promote_deployment(db: Session, deployment_id: str) -> InferenceDeployment:
    deployment = _get_deployment(db, deployment_id)
    if deployment.status != DeploymentStatus.READY.value:
        raise HTTPException(status_code=400, detail="Only ready deployments can be promoted")
    _deactivate_siblings(db, deployment.name, exclude_id=deployment.id)
    deployment.active = True
    deployment.updated_at = _now()
    db.commit()
    db.refresh(deployment)
    return deployment


def scale_deployment(db: Session, deployment_id: str, replicas: int) -> InferenceDeployment:
    deployment = _get_deployment(db, deployment_id)
    if deployment.status in _TERMINAL_STATUSES:
        raise HTTPException(status_code=400, detail="Cannot scale a stopped or failed deployment")
    driver = _deployment_driver_for(deployment)
    try:
        driver.scale(deployment, replicas)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    deployment.replicas = replicas
    if replicas == 0:
        deployment.status = DeploymentStatus.STOPPED.value
    else:
        deployment.status = DeploymentStatus.UPDATING.value
    deployment.updated_at = _now()
    db.commit()
    db.refresh(deployment)
    return deployment


def stop_deployment(db: Session, deployment_id: str) -> InferenceDeployment:
    deployment = _get_deployment(db, deployment_id)
    driver = _deployment_driver_for(deployment)
    try:
        driver.stop(deployment)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    deployment.status = DeploymentStatus.STOPPED.value
    deployment.active = False
    deployment.replicas = 0
    deployment.updated_at = _now()
    db.commit()
    db.refresh(deployment)
    return deployment


def delete_deployment(db: Session, deployment_id: str) -> None:
    deployment = _get_deployment(db, deployment_id)
    if deployment.status not in _TERMINAL_STATUSES:
        driver = _deployment_driver_for(deployment)
        try:
            driver.stop(deployment)
        except Exception:
            logger.exception("Failed to stop deployment %s before delete; removing record anyway", deployment_id)
    db.delete(deployment)
    db.commit()


def restore_local_deployments(db: Session, settings: Settings | None = None) -> int:
    """Relaunch local subprocess deployments after API restart."""
    settings = settings or get_settings()
    mode = (settings.SERVING_MODE or ServingDriver.LOCAL.value).strip().lower()
    if mode != ServingDriver.LOCAL.value:
        return 0

    from model_lounge_app.serving.drivers.local import LocalDeploymentDriver

    driver = LocalDeploymentDriver(settings)
    active_statuses = [
        DeploymentStatus.PENDING.value,
        DeploymentStatus.DEPLOYING.value,
        DeploymentStatus.UPDATING.value,
        DeploymentStatus.READY.value,
        DeploymentStatus.FAILED.value,
    ]
    deployments = (
        db.query(InferenceDeployment)
        .filter(
            InferenceDeployment.driver == ServingDriver.LOCAL.value,
            InferenceDeployment.status.in_(active_statuses),
            InferenceDeployment.replicas > 0,
        )
        .all()
    )

    restored = 0
    for deployment in deployments:
        if not driver.needs_restore(deployment):
            continue
        try:
            launch = driver.launch(deployment, artifact_id=deployment.model_artifact_id)
            deployment.endpoint_url = launch.endpoint_url
            deployment.container_port = launch.container_port
            deployment.status = DeploymentStatus.DEPLOYING.value
            deployment.error = None
            status, error = driver.wait_until_ready(deployment, timeout=90.0)
            deployment.status = status
            deployment.error = error
            restored += 1
        except Exception as exc:
            logger.exception("Failed to restore local deployment %s", deployment.id)
            deployment.status = DeploymentStatus.FAILED.value
            deployment.error = str(exc)
            restored += 1
        deployment.updated_at = _now()

    if restored:
        db.commit()
    return restored


def reconcile_deployments(db: Session, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    active_statuses = [
        DeploymentStatus.PENDING.value,
        DeploymentStatus.DEPLOYING.value,
        DeploymentStatus.UPDATING.value,
        DeploymentStatus.READY.value,
    ]
    deployments = db.query(InferenceDeployment).filter(InferenceDeployment.status.in_(active_statuses)).all()
    changed = 0
    for deployment in deployments:
        if deployment.status == DeploymentStatus.STOPPED.value:
            continue
        driver = _deployment_driver_for(deployment, settings)
        try:
            status, error = driver.read_status(deployment)
        except Exception as exc:
            status = DeploymentStatus.FAILED.value
            error = str(exc)
        if status != deployment.status or error != deployment.error:
            deployment.status = status
            deployment.error = error
            deployment.updated_at = _now()
            changed += 1
    if changed:
        db.commit()
    return changed


def resolve_endpoint(
    db: Session,
    *,
    name: str,
    version: str | None = None,
) -> InferenceDeployment:
    query = db.query(InferenceDeployment).filter(InferenceDeployment.name == name)
    if version is not None:
        query = query.filter(InferenceDeployment.version == version)
    else:
        query = query.filter(InferenceDeployment.active.is_(True))
    deployment = query.order_by(InferenceDeployment.updated_at.desc()).first()
    if not deployment:
        raise HTTPException(status_code=404, detail="No deployment found for model")
    if deployment.status != DeploymentStatus.READY.value:
        raise HTTPException(status_code=503, detail=f"Deployment not ready (status={deployment.status})")
    if not deployment.endpoint_url:
        raise HTTPException(status_code=503, detail="Deployment has no endpoint")
    return deployment


async def proxy_predict(
    deployment: InferenceDeployment,
    instances: list[dict],
    *,
    timeout: float = 60.0,
) -> list[dict]:
    url = f"{deployment.endpoint_url.rstrip('/')}/predict"
    # Feature instances may carry NaN/Inf (e.g. property_class_int when a property
    # row has no property_class). JSON cannot represent those, so coerce to null
    # before transport; the model treats missing features as null/NaN anyway.
    safe_instances = [{k: _json_safe_value(v) for k, v in inst.items()} for inst in instances]
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, json={"instances": safe_instances})
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text
        raise HTTPException(status_code=exc.response.status_code, detail=detail) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Inference request failed: {exc}") from exc
    predictions = payload.get("predictions")
    if not isinstance(predictions, list):
        raise HTTPException(status_code=502, detail="Invalid inference response")
    return predictions


def list_deployments(db: Session, *, name: str | None = None, limit: int = 50) -> list[InferenceDeployment]:
    query = db.query(InferenceDeployment).options(selectinload(InferenceDeployment.model_artifact)).order_by(InferenceDeployment.created_at.desc())
    if name:
        query = query.filter(InferenceDeployment.name == name)
    return query.limit(limit).all()


def get_deployment(db: Session, deployment_id: str) -> InferenceDeployment:
    return _get_deployment(db, deployment_id)


def _json_safe_value(value: Any) -> Any:
    if value is None or value is pd.NA:
        return None
    if isinstance(value, np.floating | float):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)
    if isinstance(value, np.integer | int):
        return int(value)
    if isinstance(value, np.bool_ | bool):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if pd.isna(value):
        return None
    return value


def load_sample_instance(db: Session, deployment_id: str) -> dict[str, Any]:
    deployment = _get_deployment(db, deployment_id)
    artifact = deployment.model_artifact
    if not artifact:
        raise HTTPException(status_code=404, detail="Model artifact not found for deployment")

    dataset = db.query(DatasetArtifact).filter(DatasetArtifact.experiment_run_id == artifact.experiment_run_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="No training dataset registered for this deployment")

    path = Path(dataset.uri)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Dataset file not found: {path}")

    frame = pd.read_parquet(path)
    if frame.empty:
        raise HTTPException(status_code=404, detail="Training dataset is empty")

    columns = list(dataset.feature_columns or [])
    if not columns:
        columns = [col for col in frame.columns if col != dataset.target_column]
    if dataset.target_column and dataset.target_column in columns:
        columns = [col for col in columns if col != dataset.target_column]

    missing = [col for col in columns if col not in frame.columns]
    if missing:
        raise HTTPException(status_code=500, detail=f"Dataset missing feature columns: {', '.join(missing)}")

    sample = frame[columns].sample(1).iloc[0]
    instance = {col: _json_safe_value(sample[col]) for col in columns}

    return {
        "instance": instance,
        "dataset_id": dataset.id,
        "dataset_name": dataset.name,
        "row_count": dataset.row_count,
    }


def _get_deployment(db: Session, deployment_id: str) -> InferenceDeployment:
    deployment = (
        db.query(InferenceDeployment)
        .options(selectinload(InferenceDeployment.model_artifact))
        .filter(InferenceDeployment.id == deployment_id)
        .first()
    )
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment


def _deactivate_siblings(db: Session, name: str, *, exclude_id: str) -> None:
    siblings = (
        db.query(InferenceDeployment)
        .filter(InferenceDeployment.name == name, InferenceDeployment.id != exclude_id, InferenceDeployment.active.is_(True))
        .all()
    )
    for sibling in siblings:
        sibling.active = False
        sibling.updated_at = _now()
