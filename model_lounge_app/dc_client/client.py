"""HTTP client for Data Concierge API."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from model_lounge_app.settings import get_settings


class DataConciergeClient:
    def __init__(self, base_url: str | None = None, admin_key: str | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.DATA_CONCIERGE_BASE_URL).rstrip("/")
        self.admin_key = admin_key or settings.DATA_CONCIERGE_ADMIN_API_KEY

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.admin_key:
            headers["X-Data-Concierge-Admin-Key"] = self.admin_key
        return headers

    async def list_signal_entities(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/signals/entities",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def list_signal_rows(
        self,
        slug: str,
        *,
        limit: int = 100,
        offset: int = 0,
        key_prefix: str | None = None,
        version: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if key_prefix:
            params["key_prefix"] = key_prefix
        if version:
            params["version"] = version
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/signals/entities/{slug}/rows",
                params=params,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def get_signal_row(self, slug: str, signal_key: str) -> dict[str, Any] | None:
        key = signal_key.strip()
        if not key:
            return None
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/signals/entities/{slug}/rows/{quote(key, safe='')}",
                headers=self._headers(),
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = resp.json()
        if not isinstance(data, dict):
            return None
        return data

    async def export_signal_rows(
        self,
        slug: str,
        *,
        limit: int = 10000,
        page_size: int = 500,
        version: str | None = None,
        key_prefix: str | None = None,
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        offset = 0
        while len(rows) < limit:
            batch_limit = min(page_size, limit - len(rows))
            data = await self.list_signal_rows(
                slug,
                limit=batch_limit,
                offset=offset,
                version=version,
                key_prefix=key_prefix,
            )
            items = data.get("items") or data.get("rows") or []
            if not items:
                break
            rows.extend(items)
            total = data.get("total")
            offset += len(items)
            if total is not None and offset >= total:
                break
            if len(items) < batch_limit:
                break
        return rows
