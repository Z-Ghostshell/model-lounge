"""Bulk export signal rows from Data Concierge for training."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from model_lounge_app.dc_client.client import DataConciergeClient
from model_lounge_app.engine.context import RunContext
from model_lounge_app.settings import get_settings
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


def _str_param(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


class DcFeatureExportStep(BaseStep):
    step_type = "source.dc_feature_export"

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

        limit = int(self.params.get("limit") or 10000)
        version = _str_param(self.params.get("version"))
        key_prefix = _str_param(self.params.get("key_prefix"))
        client = DataConciergeClient()
        rows = await client.export_signal_rows(
            slug,
            limit=limit,
            version=version,
            key_prefix=key_prefix,
        )
        if version:
            mismatches = [str(row.get("signal_key") or "") for row in rows if row.get("version") not in (None, version)]
            if mismatches:
                sample = ", ".join(mismatches[:5])
                raise ValueError(
                    f"export of {slug!r} requested version {version!r} but {len(mismatches)} rows have a different version (e.g. {sample})"
                )

        settings = get_settings()
        out_dir = Path(settings.ARTIFACT_LOCAL_ROOT) / ctx.experiment_id / ctx.run_id / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{slug}.jsonl"
        with open(out_path, "w") as f:
            for row in rows:
                f.write(json.dumps(row, default=str) + "\n")

        return {
            "signal_slug": slug,
            "export_path": str(out_path),
            "row_count": len(rows),
            "version": version,
            "source_signal_slugs": [slug],
        }
