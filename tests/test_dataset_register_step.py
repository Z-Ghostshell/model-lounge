import math
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest

from model_lounge_app.database.models.dataset_artifact import DatasetArtifact
from model_lounge_app.engine.context import RunContext
from model_lounge_app.steps.sink.dataset_register import DatasetRegisterStep


@pytest.mark.asyncio
async def test_dataset_register_step_creates_artifact(tmp_path: Path) -> None:
    parquet_path = tmp_path / "train.parquet"
    frame = pd.DataFrame(
        {
            "signal_key": ["a", "b"],
            "input_chain": ["Marriott", "Hilton"],
            "log_rate": [math.log(100), math.log(200)],
        }
    )
    frame.to_parquet(parquet_path, index=False)

    run = MagicMock()
    run.id = "run-1"
    run.dataset_artifact = None

    db = MagicMock()

    step = DatasetRegisterStep()
    step.params = {"name": "test_train"}
    ctx = RunContext(
        run_id="run-1",
        experiment_id="exp-1",
        experiment_name="test_exp",
    )
    result = await step.execute(
        ctx,
        {
            "train_path": str(parquet_path),
            "feature_columns": ["input_chain"],
            "categorical_columns": ["input_chain"],
            "target_column": "log_rate",
            "train_count": 2,
            "source_signal_slugs": ["sample_entity"],
        },
        db,
        run,
    )

    assert result["registered"] is True
    assert result["row_count"] == 2
    assert result["target_column"] == "log_rate"
    assert "input_chain" in result["column_statistics"]
    assert result["label_statistics"] is not None
    assert result["label_statistics"]["present"] == 2

    db.add.assert_called_once()
    artifact = db.add.call_args.args[0]
    assert isinstance(artifact, DatasetArtifact)
    assert artifact.name == "test_train"
    db.commit.assert_called_once()
