"""Flatten a Data Concierge JSONL signal export into a parquet training frame."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from model_lounge_app.engine.context import RunContext
from model_lounge_app.settings import get_settings
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class SignalFrameStep(BaseStep):
    step_type = "transform.signal_frame"

    def validate_params(self, params: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        columns = params.get("columns")
        if columns is not None and not isinstance(columns, list):
            errors.append("columns must be a list of payload field names")
        return errors

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        export_path = inputs.get("export_path")
        if not export_path:
            raise ValueError("export_path is required (from source.dc_feature_export)")

        columns = [str(name) for name in (self.params.get("columns") or [])]
        target_column = self.params.get("target_column") or inputs.get("target_column")
        target_column = str(target_column).strip() if target_column else None

        rows: list[dict[str, Any]] = []
        with open(export_path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
                wanted = columns or list(payload.keys())
                flat = {key: payload.get(key) for key in wanted}
                if record.get("signal_key") is not None:
                    flat["signal_key"] = record["signal_key"]
                rows.append(flat)

        frame = pd.DataFrame(rows)
        if target_column and target_column not in frame.columns:
            raise ValueError(f"Target column {target_column!r} is not in the exported payload")

        settings = get_settings()
        out_dir = Path(settings.ARTIFACT_LOCAL_ROOT) / ctx.experiment_id / ctx.run_id / "frames"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "train.parquet"
        frame.to_parquet(out_path, index=False)

        feature_columns = [column for column in frame.columns if column not in {target_column, "signal_key"}]
        return {
            "train_path": str(out_path),
            "row_count": len(frame),
            "feature_columns": feature_columns,
            "target_column": target_column,
            "source_signal_slugs": inputs.get("source_signal_slugs") or [],
        }
