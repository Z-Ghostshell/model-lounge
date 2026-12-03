"""Inference deployment routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from model_lounge_app.database.connection import get_db
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.deps.admin import require_admin_key
from model_lounge_app.schemas.deployment import (
    CreateDeploymentRequest,
    InferenceDeploymentResponse,
    PredictRequest,
    PredictResponse,
    SampleInstanceResponse,
    ScaleDeploymentRequest,
    UpdateDependenciesRequest,
)
from model_lounge_app.serving import dependencies as dependency_module
from model_lounge_app.serving import deployments as deployment_service

router = APIRouter(prefix="/api/v1/deployments", tags=["deployments"])


def _deployment_response(d: InferenceDeployment, db: Session) -> InferenceDeploymentResponse:
    artifact = d.model_artifact
    return InferenceDeploymentResponse(
        id=d.id,
        model_artifact_id=d.model_artifact_id,
        name=d.name,
        version=d.version,
        status=d.status,
        replicas=d.replicas,
        driver=d.driver,
        k8s_deployment_name=d.k8s_deployment_name,
        k8s_service_name=d.k8s_service_name,
        endpoint_url=d.endpoint_url,
        container_port=d.container_port,
        active=d.active,
        route_weights=d.route_weights,
        error=d.error,
        created_at=d.created_at,
        updated_at=d.updated_at,
        artifact_format=artifact.format if artifact else None,
        dependencies=dependency_module.normalize_dependencies(d.dependencies),
        required_roles=dependency_module.required_roles_for_artifact(artifact),
        dependency_status=dependency_module.dependency_status(db, d, artifact),
        dependents=dependency_module.dependents(db, d.name),
    )


@router.get("", response_model=list[InferenceDeploymentResponse])
def list_deployments(
    name: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[InferenceDeploymentResponse]:
    rows = deployment_service.list_deployments(db, name=name, limit=limit)
    return [_deployment_response(d, db) for d in rows]


@router.get("/{deployment_id}", response_model=InferenceDeploymentResponse)
def get_deployment(deployment_id: str, db: Session = Depends(get_db)) -> InferenceDeploymentResponse:
    deployment = deployment_service.get_deployment(db, deployment_id)
    return _deployment_response(deployment, db)


@router.get("/{deployment_id}/sample-instance", response_model=SampleInstanceResponse)
def sample_instance(deployment_id: str, db: Session = Depends(get_db)) -> SampleInstanceResponse:
    payload = deployment_service.load_sample_instance(db, deployment_id)
    return SampleInstanceResponse(**payload)


@router.post("", response_model=InferenceDeploymentResponse, dependencies=[Depends(require_admin_key)])
def create_deployment(body: CreateDeploymentRequest, db: Session = Depends(get_db)) -> InferenceDeploymentResponse:
    deployment = deployment_service.create_deployment(
        db,
        model_artifact_id=body.model_artifact_id,
        replicas=body.replicas,
        set_active=body.set_active,
        dependencies=[dep.model_dump() for dep in body.dependencies] if body.dependencies else None,
    )
    return _deployment_response(deployment, db)


@router.put("/{deployment_id}/dependencies", response_model=InferenceDeploymentResponse, dependencies=[Depends(require_admin_key)])
def update_dependencies(
    deployment_id: str,
    body: UpdateDependenciesRequest,
    db: Session = Depends(get_db),
) -> InferenceDeploymentResponse:
    deployment = deployment_service.update_dependencies(db, deployment_id, [dep.model_dump() for dep in body.dependencies])
    return _deployment_response(deployment, db)


@router.post("/{deployment_id}/scale", response_model=InferenceDeploymentResponse, dependencies=[Depends(require_admin_key)])
def scale_deployment(
    deployment_id: str,
    body: ScaleDeploymentRequest,
    db: Session = Depends(get_db),
) -> InferenceDeploymentResponse:
    deployment = deployment_service.scale_deployment(db, deployment_id, body.replicas)
    return _deployment_response(deployment, db)


@router.post("/{deployment_id}/promote", response_model=InferenceDeploymentResponse, dependencies=[Depends(require_admin_key)])
def promote_deployment(deployment_id: str, db: Session = Depends(get_db)) -> InferenceDeploymentResponse:
    deployment = deployment_service.promote_deployment(db, deployment_id)
    return _deployment_response(deployment, db)


@router.post("/{deployment_id}/stop", response_model=InferenceDeploymentResponse, dependencies=[Depends(require_admin_key)])
def stop_deployment(deployment_id: str, db: Session = Depends(get_db)) -> InferenceDeploymentResponse:
    deployment = deployment_service.stop_deployment(db, deployment_id)
    return _deployment_response(deployment, db)


@router.delete("/{deployment_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin_key)])
def delete_deployment(deployment_id: str, db: Session = Depends(get_db)) -> Response:
    deployment_service.delete_deployment(db, deployment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/by-name/{name}/predict", response_model=PredictResponse)
async def predict_active(name: str, body: PredictRequest, db: Session = Depends(get_db)) -> PredictResponse:
    deployment = deployment_service.resolve_endpoint(db, name=name)
    predictions = await deployment_service.proxy_predict(deployment, body.instances)
    return PredictResponse(predictions=predictions)


@router.post("/by-name/{name}/versions/{version}/predict", response_model=PredictResponse)
async def predict_version(
    name: str,
    version: str,
    body: PredictRequest,
    db: Session = Depends(get_db),
) -> PredictResponse:
    deployment = deployment_service.resolve_endpoint(db, name=name, version=version)
    predictions = await deployment_service.proxy_predict(deployment, body.instances)
    return PredictResponse(predictions=predictions)
