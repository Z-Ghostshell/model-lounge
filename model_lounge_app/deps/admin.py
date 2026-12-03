from __future__ import annotations

from fastapi import Header, HTTPException, status

from model_lounge_app.settings import get_settings


def require_admin_key(
    x_model_lounge_admin_key: str | None = Header(default=None, alias="X-Model-Lounge-Admin-Key"),
    authorization: str | None = Header(default=None),
) -> None:
    settings = get_settings()
    expected = (settings.MODEL_LOUNGE_ADMIN_API_KEY or "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MODEL_LOUNGE_ADMIN_API_KEY is not configured",
        )

    provided = (x_model_lounge_admin_key or "").strip()
    if not provided and authorization:
        prefix = "Bearer "
        if authorization.startswith(prefix):
            provided = authorization[len(prefix) :].strip()

    if provided != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin API key")
