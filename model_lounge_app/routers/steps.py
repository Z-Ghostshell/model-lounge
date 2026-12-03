from __future__ import annotations

from fastapi import APIRouter

from model_lounge_app.engine.registry import get_registry

router = APIRouter(prefix="/api/v1/steps", tags=["steps"])


@router.get("")
def list_steps() -> list[dict]:
    get_registry().ensure_loaded()
    return get_registry().list_types()
