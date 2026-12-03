from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RunTriggerRequest(BaseModel):
    context: dict[str, Any] = Field(default_factory=dict)
    target_step_id: str | None = None
    training_env: str | None = None
    load_env: str | None = None


class StepExecutionResponse(BaseModel):
    id: str
    step_id: str
    step_type: str
    status: str
    error_message: str | None
    artifact_path: str | None
    duration_ms: int | None
    started_at: datetime | None
    finished_at: datetime | None


class RunResponse(BaseModel):
    id: str
    experiment_id: str
    experiment_name: str | None
    status: str
    context: dict[str, Any] | None
    training_env: str | None
    load_env: str | None
    target_step_id: str | None
    external_job_id: str | None
    external_job_provider: str | None
    started_at: datetime | None
    finished_at: datetime | None
    last_step_at: datetime | None = None
    created_at: datetime


class RunDetailResponse(RunResponse):
    step_executions: list[StepExecutionResponse] = Field(default_factory=list)


class RunLogLineResponse(BaseModel):
    seq: int
    ts: datetime
    level: str
    logger: str
    step_id: str | None
    message: str


class RunLogsResponse(BaseModel):
    lines: list[RunLogLineResponse]
    next_after_seq: int
    has_more: bool
