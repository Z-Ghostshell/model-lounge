from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class DatasetArtifactResponse(BaseModel):
    id: str
    experiment_id: str
    experiment_run_id: str
    step_id: str | None
    name: str
    uri: str
    format: str
    row_count: int
    feature_columns: list[str]
    categorical_columns: list[str]
    target_column: str | None
    column_statistics: dict[str, Any]
    label_statistics: dict[str, Any] | None
    source_signal_slugs: list[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class DatasetFileDeleteError(BaseModel):
    id: str
    uri: str
    error: str


class DatasetBulkDeleteRequest(BaseModel):
    ids: list[str]
    delete_files: bool = False


class DatasetBulkDeleteResponse(BaseModel):
    deleted_count: int
    not_found_ids: list[str]
    file_delete_errors: list[DatasetFileDeleteError]
