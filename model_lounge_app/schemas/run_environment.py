from __future__ import annotations

from pydantic import BaseModel, Field


class RunEnvironmentVariable(BaseModel):
    key: str
    configured: bool
    is_secret: bool
    value: str | None = None
    value_masked: str | None = None
    source: str | None = None  # profile | host


class RunStepEnvironment(BaseModel):
    step_id: str
    step_type: str
    execution_status: str
    training_env_name: str | None
    load_env_name: str | None
    training_env_exists: bool
    load_env_exists: bool
    training_variables: list[RunEnvironmentVariable] = Field(default_factory=list)
    load_variables: list[RunEnvironmentVariable] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RunEnvironmentResponse(BaseModel):
    experiment_id: str
    experiment_name: str | None = None
    default_training_env: str | None = None
    default_load_env: str | None = None
    run_training_env: str | None = None
    run_load_env: str | None = None
    steps: list[RunStepEnvironment] = Field(default_factory=list)
