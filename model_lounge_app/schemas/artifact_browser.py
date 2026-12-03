"""Schemas for run artifact browsing."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ArtifactFileEntry(BaseModel):
    path: str
    name: str
    size_bytes: int
    previewable: bool
    root: str


class ArtifactListResponse(BaseModel):
    run_id: str
    files: list[ArtifactFileEntry] = Field(default_factory=list)


class ArtifactContentResponse(BaseModel):
    path: str
    content: str
    media_type: str
    truncated: bool = False
    size_bytes: int
