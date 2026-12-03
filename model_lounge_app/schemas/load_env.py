from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class LoadEnvVariableItem(BaseModel):
    key: str
    value: str = ""
    value_masked: str | None = None
    is_secret: bool = False


class LoadEnvSummary(BaseModel):
    id: str
    name: str
    description: str | None
    variable_count: int
    created_at: datetime
    updated_at: datetime


class LoadEnvDetail(LoadEnvSummary):
    variables: list[LoadEnvVariableItem] = Field(default_factory=list)


class LoadEnvCreateRequest(BaseModel):
    name: str
    description: str | None = None


class LoadEnvUpdateRequest(BaseModel):
    description: str | None = None


class LoadEnvVariablesBulkUpdate(BaseModel):
    variables: list[LoadEnvVariableItem]
