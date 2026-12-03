"""Sample rows from a Data Concierge signal entity."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from model_lounge_app.dc_client.client import DataConciergeClient
from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


def _str_param(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


class DcSignalSampleStep(BaseStep):
    step_type = "source.dc_signal_sample"

    def validate_params(self, params: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        if not _str_param(params.get("signal_slug")):
            errors.append("signal_slug is required")
        return errors

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        slug = _str_param(self.params.get("signal_slug"))
        if not slug:
            raise ValueError("signal_slug is required")

        limit = int(self.params.get("limit") or 50)
        version = _str_param(self.params.get("version"))
        client = DataConciergeClient()
        data = await client.list_signal_rows(slug, limit=limit, offset=0, version=version)
        items = data.get("items") or data.get("rows") or []
        return {
            "signal_slug": slug,
            "rows": items,
            "count": len(items),
            "total": data.get("total"),
        }
