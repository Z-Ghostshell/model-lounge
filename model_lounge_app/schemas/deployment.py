from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DeploymentDependency(BaseModel):
    role: str = Field(..., min_length=1, max_length=64)
    target_deployment: str = Field(..., min_length=1, max_length=255)


class DependencyStatus(BaseModel):
    role: str
    target_deployment: str | None = None
    required: bool = False
    satisfied: bool = False
    detail: str | None = None


class DependentDeployment(BaseModel):
    id: str
    name: str
    version: str
    role: str


class InferenceDeploymentResponse(BaseModel):
    id: str
    model_artifact_id: str
    name: str
    version: str
    status: str
    replicas: int
    driver: str
    k8s_deployment_name: str | None
    k8s_service_name: str | None
    endpoint_url: str | None
    container_port: int
    active: bool
    route_weights: dict[str, Any] | None
    error: str | None
    created_at: datetime
    updated_at: datetime
    artifact_format: str | None = None
    dependencies: list[DeploymentDependency] = Field(default_factory=list)
    required_roles: list[str] = Field(default_factory=list)
    dependency_status: list[DependencyStatus] = Field(default_factory=list)
    dependents: list[DependentDeployment] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class CreateDeploymentRequest(BaseModel):
    model_artifact_id: str
    replicas: int | None = Field(default=None, ge=0, le=32)
    set_active: bool = True
    dependencies: list[DeploymentDependency] | None = None


class UpdateDependenciesRequest(BaseModel):
    dependencies: list[DeploymentDependency]


class ScaleDeploymentRequest(BaseModel):
    replicas: int = Field(ge=0, le=32)


class PredictRequest(BaseModel):
    instances: list[dict[str, Any]] = Field(min_length=1)


class PredictResponse(BaseModel):
    predictions: list[dict[str, Any]]


class SampleInstanceResponse(BaseModel):
    instance: dict[str, Any]
    dataset_id: str
    dataset_name: str
    row_count: int
