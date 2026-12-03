from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class TrainingEnvVariableItem(BaseModel):
    key: str
    value: str = ""
    value_masked: str | None = None
    is_secret: bool = False


class TrainingEnvSummary(BaseModel):
    id: str
    name: str
    description: str | None
    variable_count: int
    created_at: datetime
    updated_at: datetime


class TrainingEnvDetail(TrainingEnvSummary):
    variables: list[TrainingEnvVariableItem] = Field(default_factory=list)


class TrainingEnvCreateRequest(BaseModel):
    name: str
    description: str | None = None


class TrainingEnvUpdateRequest(BaseModel):
    description: str | None = None


class TrainingEnvVariablesBulkUpdate(BaseModel):
    variables: list[TrainingEnvVariableItem]
