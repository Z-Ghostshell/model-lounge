"""Proxy read-only Data Concierge signal catalog for the UI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from model_lounge_app.dc_client.client import DataConciergeClient

router = APIRouter(prefix="/api/v1/features", tags=["features"])


@router.get("/entities")
async def list_dc_entities() -> list[dict[str, Any]]:
    client = DataConciergeClient()
    try:
        return await client.list_signal_entities()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Data Concierge unavailable: {exc}") from exc


@router.get("/entities/{slug}/rows")
async def list_dc_entity_rows(
    slug: str,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    version: str | None = Query(None),
) -> dict[str, Any]:
    client = DataConciergeClient()
    try:
        return await client.list_signal_rows(slug, limit=limit, offset=offset, version=version)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Data Concierge unavailable: {exc}") from exc
