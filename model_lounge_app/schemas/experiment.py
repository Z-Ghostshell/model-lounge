from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class StepDefinition(BaseModel):
    id: str
    type: str
    params: dict = Field(default_factory=dict)
    materialize: bool = False
    max_retries: int = 0
    retry_delay_seconds: float = 5.0
    training_env: str | None = None
    load_env: str | None = None


class EdgeDefinition(BaseModel):
    source: str = Field(alias="from")
    target: str = Field(alias="to")
    output_key: str | None = None
    input_key: str | None = None

    model_config = {"populate_by_name": True}


class ContextFieldSchema(BaseModel):
    type: str = "string"
    required: bool = False
    default: Any | None = None
    description: str | None = None
    placeholder: str | None = None


class ExperimentDefinition(BaseModel):
    name: str
    description: str | None = None
    default_training_env: str | None = None
    default_load_env: str | None = None
    groups: list[str] | None = None
    context_schema: dict[str, ContextFieldSchema] = Field(default_factory=dict)
    nodes: list[StepDefinition] = Field(default_factory=list)
    edges: list[EdgeDefinition] = Field(default_factory=list)


class ExperimentResponse(BaseModel):
    id: str
    name: str
    description: str | None
    enabled: bool
    groups: list[str] = Field(default_factory=list)
    step_count: int
    edge_count: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExperimentDetailResponse(ExperimentResponse):
    definition: dict
    context_schema: dict | None


class ExperimentCreateRequest(BaseModel):
    definition: dict = Field(..., description="Full experiment YAML as JSON")


class ExperimentUpdateRequest(BaseModel):
    enabled: bool | None = None
    definition: dict | None = None
    groups: list[str] | None = None


class ExperimentYamlFile(BaseModel):
    path: str = Field(..., description="Relative path or filename for the YAML file")
    content: str = Field(..., description="Raw YAML file content")


class ExperimentLoadPreviewFile(BaseModel):
    path: str
    experiment_names: list[str]
    action: str
    errors: list[str] = Field(default_factory=list)


class ExperimentLoadPreviewRequest(BaseModel):
    files: list[ExperimentYamlFile]
    update: bool = False


class ExperimentLoadPreviewResponse(BaseModel):
    files: list[ExperimentLoadPreviewFile]


class ExperimentLoadRequest(BaseModel):
    files: list[ExperimentYamlFile]
    selected_paths: list[str] = Field(..., description="Paths from the preview to load")
    update: bool = False


class ExperimentLoadFileResult(BaseModel):
    path: str
    result: str
    experiment_names: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ExperimentLoadResponse(BaseModel):
    created: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0
    files: list[ExperimentLoadFileResult]
