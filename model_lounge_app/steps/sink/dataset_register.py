"""Register a tabular dataset artifact in the registry."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from model_lounge_app.database.models.dataset_artifact import DatasetArtifact
from model_lounge_app.dataset_profile import profile_dataframe, profile_label
from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.base import BaseStep

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from model_lounge_app.database.models.experiment_run import ExperimentRun


class DatasetRegisterStep(BaseStep):
    step_type = "sink.dataset_register"

    async def execute(
        self,
        ctx: RunContext,
        inputs: dict[str, Any],
        db: Session,
        run: ExperimentRun,
    ) -> dict[str, Any]:
        if run.dataset_artifact is not None:
            existing = run.dataset_artifact
            return {
                "dataset_id": existing.id,
                "uri": existing.uri,
                "row_count": existing.row_count,
                "already_registered": True,
            }

        path_key = str(self.params.get("dataset_path_key") or "train_path")
        dataset_path = self.params.get("dataset_path") or inputs.get(path_key)
        if not dataset_path:
            raise ValueError(f"Dataset path is required via params or inputs[{path_key!r}]")

        path = Path(str(dataset_path))
        if not path.exists():
            raise ValueError(f"Dataset file not found: {path}")

        frame = pd.read_parquet(path)
        feature_columns = list(self.params.get("feature_columns") or inputs.get("feature_columns") or [])
        categorical_columns = list(self.params.get("categorical_columns") or inputs.get("categorical_columns") or [])
        target_column = self.params.get("target_column") or inputs.get("target_column")
        source_signal_slugs = inputs.get("source_signal_slugs") or self.params.get("source_signal_slugs") or []
        if isinstance(source_signal_slugs, str):
            source_signal_slugs = [source_signal_slugs]

        row_count = int(self.params.get("row_count") or inputs.get("train_count") or len(frame))
        column_statistics = profile_dataframe(frame)
        label_statistics = None
        if target_column and target_column in frame.columns:
            label_statistics = profile_label(frame[target_column], column_name=str(target_column))

        name = str(self.params.get("name") or f"{ctx.experiment_name}_train")
        dataset_format = str(self.params.get("format") or "parquet")
        step_id = str(self.params.get("step_id") or inputs.get("step_id") or "")

        artifact = DatasetArtifact(
            id=str(uuid.uuid4()),
            experiment_id=ctx.experiment_id,
            experiment_run_id=run.id,
            step_id=step_id or None,
            name=name,
            uri=str(path),
            format=dataset_format,
            row_count=row_count,
            feature_columns=feature_columns,
            categorical_columns=categorical_columns,
            target_column=str(target_column) if target_column else None,
            column_statistics=column_statistics,
            label_statistics=label_statistics,
            source_signal_slugs=list(source_signal_slugs),
        )
        db.add(artifact)
        db.commit()

        return {
            "dataset_id": artifact.id,
            "uri": artifact.uri,
            "row_count": artifact.row_count,
            "feature_columns": artifact.feature_columns,
            "categorical_columns": artifact.categorical_columns,
            "target_column": artifact.target_column,
            "column_statistics": artifact.column_statistics,
            "label_statistics": artifact.label_statistics,
            "source_signal_slugs": artifact.source_signal_slugs,
            "registered": True,
        }
