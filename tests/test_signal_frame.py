from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from model_lounge_app.engine.context import RunContext
from model_lounge_app.settings import Settings
from model_lounge_app.steps.transform.signal_frame import SignalFrameStep


@pytest.mark.asyncio
async def test_signal_frame_writes_parquet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    export_path = tmp_path / "weather.jsonl"
    export_path.write_text(
        "\n".join(
            [
                json.dumps({"signal_key": "a", "payload": {"temp_min_c": 1.0, "precip_mm": 0.0, "temp_max_c": 4.0}}),
                json.dumps({"signal_key": "b", "payload": {"temp_min_c": 8.0, "precip_mm": 2.5, "temp_max_c": 12.0}}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "model_lounge_app.steps.transform.signal_frame.get_settings",
        lambda: Settings(ARTIFACT_LOCAL_ROOT=str(tmp_path / "artifacts")),
    )
    step = SignalFrameStep()
    step.params = {
        "columns": ["temp_min_c", "precip_mm", "temp_max_c"],
        "target_column": "temp_max_c",
    }
    ctx = RunContext(run_id="run-1", experiment_id="exp-1", experiment_name="weather_temp_lgbm")
    result = await step.execute(ctx, {"export_path": str(export_path), "source_signal_slugs": ["weather"]}, None, None)

    frame = pd.read_parquet(result["train_path"])
    assert list(frame["temp_max_c"]) == [4.0, 12.0]
    assert result["feature_columns"] == ["temp_min_c", "precip_mm"]
    assert result["target_column"] == "temp_max_c"
    assert result["row_count"] == 2
