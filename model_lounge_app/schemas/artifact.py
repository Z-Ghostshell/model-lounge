from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ModelArtifactResponse(BaseModel):
    id: str
    experiment_id: str
    experiment_run_id: str
    name: str
    version: str
    uri: str
    format: str
    metrics: dict[str, Any] | None
    metadata: dict[str, Any] | None = Field(default=None, validation_alias="metadata_")
    source_signal_slugs: list[str]
    training_env: str | None
    load_env: str | None
    experiment_name: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}


class ModelArtifactCreateRequest(BaseModel):
    name: str
    version: str = "1"
    uri: str
    format: str = "unknown"
    metrics: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    source_signal_slugs: list[str] = Field(default_factory=list)
